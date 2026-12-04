from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler
from sklearn.svm import OneClassSVM
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

import config
from base_datos import obtener_coord_territorio

RUTA_MODELOS = config.MODEL_DIR / "paquete_ml_sidpol.joblib"

CAT_LOW = ["departamento", "modalidad", "grupo_delictivo"]
CAT_HIGH = ["ubigeo", "provincia", "region"]
NUM_COLS = [
    "mes", "trimestre", "sin_mes", "cos_mes",
    "lag_1", "lag_2", "lag_3", "lag_6", "lag_12",
    "roll_mean_3", "roll_mean_6", "roll_mean_12", "roll_std_6", "tendencia_3m",
]
FEATURES_PANEL = CAT_LOW + CAT_HIGH + NUM_COLS

def _construir_preprocesador() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(), NUM_COLS),
        ("cat_low", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_LOW),
        ("cat_high", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT_HIGH),
    ])

def _construir_panel_temporal(datos: dict) -> pd.DataFrame:
    cubo = datos["cubo"]
    dims = datos["dimensiones"]
    dt = dims["tiempo"][["tiempo_key", "anio", "mes", "trimestre"]].copy()
    dt["t_idx"] = (dt["anio"] - 2018) * 12 + (dt["mes"] - 1)

    fact_tmp = cubo[["ubicacion_key", "modalidad_key", "anio", "mes", "cantidad"]].copy()
    fact_tmp["t_idx"] = (fact_tmp["anio"].astype(int) - 2018) * 12 + (fact_tmp["mes"].astype(int) - 1)

    conteo = fact_tmp.groupby(["ubicacion_key", "modalidad_key"], observed=True).size()
    pares = conteo[conteo >= 12].index.to_frame(index=False)
    pares["k"] = 1
    dt["k"] = 1

    panel = pares.merge(dt, on="k").drop(columns=["k"])
    panel = panel.merge(
        fact_tmp[["ubicacion_key", "modalidad_key", "t_idx", "cantidad"]],
        on=["ubicacion_key", "modalidad_key", "t_idx"],
        how="left",
    )
    panel["cantidad"] = panel["cantidad"].fillna(0).astype(np.int32)
    panel = panel.sort_values(["ubicacion_key", "modalidad_key", "t_idx"]).reset_index(drop=True)

    grp = panel.groupby(["ubicacion_key", "modalidad_key"])["cantidad"]
    for l in (1, 2, 3, 6, 12):
        panel[f"lag_{l}"] = grp.shift(l).astype(np.float32)

    s1 = grp.shift(1)
    g_keys = [panel["ubicacion_key"], panel["modalidad_key"]]
    panel["roll_mean_3"] = s1.groupby(g_keys).transform(lambda s: s.rolling(3).mean()).astype(np.float32)
    panel["roll_mean_6"] = s1.groupby(g_keys).transform(lambda s: s.rolling(6).mean()).astype(np.float32)
    panel["roll_mean_12"] = s1.groupby(g_keys).transform(lambda s: s.rolling(12).mean()).astype(np.float32)
    panel["roll_std_6"] = s1.groupby(g_keys).transform(lambda s: s.rolling(6).std()).fillna(0).astype(np.float32)
    panel["tendencia_3m"] = (panel["lag_1"] - panel["lag_3"]).astype(np.float32)
    panel["sin_mes"] = np.sin(2 * np.pi * panel["mes"] / 12.0).astype(np.float32)
    panel["cos_mes"] = np.cos(2 * np.pi * panel["mes"] / 12.0).astype(np.float32)

    panel["alerta_pico"] = ((panel["cantidad"] >= panel["roll_mean_6"] * 1.30) & (panel["cantidad"] >= 5)).astype(np.int8)

    du = dims["ubicacion"][["ubicacion_key", "ubigeo", "provincia", "region", "departamento"]].copy()
    dm = dims["modalidad"][["modalidad_key", "modalidad", "grupo_delictivo"]].copy()
    panel = panel.merge(du, on="ubicacion_key").merge(dm, on="modalidad_key")
    panel = panel.dropna(subset=["lag_12"]).reset_index(drop=True)
    return panel

def _evaluar_pronostico_serie(serie: pd.Series, modelo_preferido: str = "AUTO") -> dict:
    s = serie.asfreq("MS").fillna(0.0)
    if len(s) < 30:
        return {"modelo": "Insuficiente", "mape": 0.0, "historico": [], "proyeccion": []}

    s_post = s["2021-01-01":] if s.index.min() <= pd.Timestamp("2021-01-01") else s
    if len(s_post) >= 28:
        tr_bt = s_post.iloc[:-12]
        te_bt = s_post.iloc[-12:]
    else:
        tr_bt = s_post.iloc[:-6]
        te_bt = s_post.iloc[-6:]

    def _fit_forecast(tr_s: pd.Series, steps: int, tipo: str):
        if tipo == "SARIMAX":
            mod = SARIMAX(tr_s, order=(1, 1, 1), seasonal_order=(1, 1, 0, 12),
                          enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
            pred = np.maximum(0.0, mod.forecast(steps).values)
            resid_std = float(np.std(tr_s.values - mod.fittedvalues.values))
            return pred, resid_std, "SARIMAX(1,1,1)(1,1,0,12)"
        if tipo == "RIDGE":
            df_s = pd.DataFrame({"y": tr_s})
            for l in (1, 2, 3, 6, 12):
                df_s[f"lag_{l}"] = df_s["y"].shift(l)
            df_s["roll3"] = df_s["y"].shift(1).rolling(3).mean()
            df_s["roll6"] = df_s["y"].shift(1).rolling(6).mean()
            df_s["sin_m"] = np.sin(2 * np.pi * df_s.index.month / 12)
            df_s["cos_m"] = np.cos(2 * np.pi * df_s.index.month / 12)
            df_s["t"] = np.arange(len(df_s))
            df_s = df_s.dropna()
            reg = Ridge(alpha=1.0).fit(df_s.drop(columns=["y"]), df_s["y"])
            s_tmp = tr_s.copy()
            preds = []
            for _ in range(steps):
                nxt = s_tmp.index[-1] + pd.DateOffset(months=1)
                row = pd.DataFrame({
                    "lag_1": [s_tmp.iloc[-1]], "lag_2": [s_tmp.iloc[-2]], "lag_3": [s_tmp.iloc[-3]],
                    "lag_6": [s_tmp.iloc[-6]], "lag_12": [s_tmp.iloc[-12]],
                    "roll3": [s_tmp.iloc[-3:].mean()], "roll6": [s_tmp.iloc[-6:].mean()],
                    "sin_m": [np.sin(2 * np.pi * nxt.month / 12)],
                    "cos_m": [np.cos(2 * np.pi * nxt.month / 12)],
                    "t": [len(s_tmp)],
                })
                p = max(0.0, float(reg.predict(row)[0]))
                preds.append(p)
                s_tmp.loc[nxt] = p
            fitted = reg.predict(df_s.drop(columns=["y"]))
            resid_std = float(np.std(df_s["y"].values - fitted))
            return np.array(preds), resid_std, "Ridge Autoregresivo"

        if tipo == "NAIVE":
            vals = tr_s.values
            pred = np.array([vals[-12 + (i % 12)] if len(vals) >= 12 else vals[-1] for i in range(steps)], dtype=float)
            fitted_diff = vals[12:] - vals[:-12] if len(vals) > 12 else np.diff(vals)
            resid_std = float(np.std(fitted_diff)) if len(fitted_diff) else 0.0
            return np.maximum(0.0, pred), resid_std, "SeasonalNaive (Año Anterior)"

        hw = ExponentialSmoothing(tr_s, trend="add", damped_trend=True, seasonal="add", seasonal_periods=12).fit()
        pred = np.maximum(0.0, hw.forecast(steps).values)
        resid_std = float(np.std(tr_s.values - hw.fittedvalues.values))
        return pred, resid_std, "Holt-Winters (Aditivo Amortiguado)"

    candidatos = ["HOLT_WINTERS"] if modelo_preferido == "HOLT_WINTERS" else (
        [modelo_preferido] if modelo_preferido in ("SARIMAX", "RIDGE", "NAIVE") else ["HOLT_WINTERS", "SARIMAX", "RIDGE", "NAIVE"]
    )
    mejor = None
    for cand in candidatos:
        try:
            bt_pred, _, nombre_leg = _fit_forecast(tr_bt, len(te_bt), cand)
            y_t = te_bt.values
            mask = y_t > 0
            mape = float(np.mean(np.abs((y_t[mask] - bt_pred[mask]) / y_t[mask])) * 100.0) if mask.any() else 0.0
            if mejor is None or mape < mejor[0]:
                mejor = (mape, cand, nombre_leg)
        except Exception:
            continue

    if mejor is None:
        mejor = (0.0, "HOLT_WINTERS", "Holt-Winters (Respaldo)")

    return {"mape_backtest": round(mejor[0], 2), "clave_modelo": mejor[1], "nombre_modelo": mejor[2], "fit_fn": _fit_forecast}

def pronosticar_serie(datos: dict, region: str = "TODAS", modalidad: str = "TODAS", horizonte: int = 6) -> dict:
    cubo = datos["cubo"]
    sub = cubo
    if region and region != "TODAS":
        sub = sub[sub["region"] == region]
    if modalidad and modalidad != "TODAS":
        sub = sub[sub["modalidad"] == modalidad]

    if sub.empty:
        return {"modelo": "-", "mape_backtest": 0.0, "historico": [], "proyeccion": [], "resumen": {}}

    serie = sub.groupby("fecha", observed=True)["cantidad"].sum().asfreq("MS").fillna(0.0)
    pref = "AUTO"
    if region == "TODAS":
        if modalidad == "TODAS":
            pref = "HOLT_WINTERS"
        elif modalidad in ("Otros", "Secuestro"):
            pref = "SARIMAX"
        elif modalidad == "Extorsión":
            pref = "RIDGE"
        elif modalidad in ("Violencia familiar", "Hurto", "Robo", "Estafa"):
            pref = "HOLT_WINTERS"

    info = _evaluar_pronostico_serie(serie, pref)
    s_post = serie["2021-01-01":] if serie.index.min() <= pd.Timestamp("2021-01-01") else serie
    h = max(1, min(18, int(horizonte)))

    try:
        preds, resid_std, nombre_mod = info["fit_fn"](s_post, h, info["clave_modelo"])
    except Exception:
        hw = ExponentialSmoothing(s_post, trend="add", damped_trend=True, seasonal="add", seasonal_periods=12).fit()
        preds = np.maximum(0.0, hw.forecast(h).values)
        resid_std = float(np.std(s_post.values - hw.fittedvalues.values))
        nombre_mod = "Holt-Winters (Aditivo)"

    ultima_fecha = serie.index[-1]
    fechas_fut = [ultima_fecha + pd.DateOffset(months=i + 1) for i in range(h)]
    band_inf = np.maximum(0.0, preds - 1.96 * resid_std)
    band_sup = preds + 1.96 * resid_std

    hist_reciente = serie["2021-01-01":] if len(serie) > 48 else serie
    historico = [{"fecha": d.strftime("%Y-%m"), "valor": int(round(v))} for d, v in hist_reciente.items()]
    proyeccion = [
        {
            "fecha": d.strftime("%Y-%m"),
            "pronostico": round(float(p), 1),
            "min95": round(float(lo), 1),
            "max95": round(float(hi), 1),
        }
        for d, p, lo, hi in zip(fechas_fut, preds, band_inf, band_sup)
    ]

    anio_ult = int(ultima_fecha.year)
    real_anio_ult = int(serie[serie.index.year == anio_ult].sum())
    pron_mismo_anio = sum(p["pronostico"] for p in proyeccion if p["fecha"].startswith(str(anio_ult)))

    return {
        "region": region,
        "modalidad": modalidad,
        "modelo": nombre_mod,
        "mape_backtest": info["mape_backtest"],
        "historico": historico,
        "proyeccion": proyeccion,
        "resumen": {
            "total_real_ult_anio": real_anio_ult,
            "pronostico_horizonte_total": round(float(np.sum(preds)), 0),
            "estimado_cierre_anio": round(real_anio_ult + pron_mismo_anio, 0),
        },
    }

def _detectar_anomalias(cubo: pd.DataFrame) -> dict:
    reg_mes = cubo.groupby(["region", "modalidad", "fecha"], observed=True, as_index=False)["cantidad"].sum()
    reg_mes = reg_mes.sort_values(["region", "modalidad", "fecha"]).reset_index(drop=True)
    g_rm = reg_mes.groupby(["region", "modalidad"], observed=True)["cantidad"]
    reg_mes["media_12m"] = g_rm.transform(lambda s: s.shift(1).rolling(12, min_periods=3).mean())
    reg_mes["std_12m"] = g_rm.transform(lambda s: s.shift(1).rolling(12, min_periods=3).std()).replace(0, np.nan)
    reg_mes["lag_12"] = g_rm.shift(12)
    reg_mes = reg_mes.dropna(subset=["media_12m", "lag_12"]).copy()

    reg_mes["z_local"] = ((reg_mes["cantidad"] - reg_mes["media_12m"]) / reg_mes["std_12m"].fillna(1.0)).clip(-10, 10)
    reg_mes["ratio_anual"] = ((reg_mes["cantidad"] + 1) / (reg_mes["lag_12"] + 1)).clip(0, 10)
    reg_mes["diff_abs"] = reg_mes["cantidad"] - reg_mes["media_12m"]

    X_anom = StandardScaler().fit_transform(reg_mes[["cantidad", "z_local", "ratio_anual", "diff_abs"]])
    med = np.median(reg_mes["z_local"])
    mad = np.median(np.abs(reg_mes["z_local"] - med)) or 1.0
    z_mad = 0.6745 * (reg_mes["z_local"] - med) / mad

    reg_mes["anom_MAD"] = (np.abs(z_mad) > 3.5).astype(int)
    reg_mes["anom_IF"] = (IsolationForest(contamination=0.03, random_state=42).fit_predict(X_anom) == -1).astype(int)
    reg_mes["anom_LOF"] = (LocalOutlierFactor(n_neighbors=25, contamination=0.03).fit_predict(X_anom) == -1).astype(int)
    reg_mes["anom_SVM"] = (OneClassSVM(nu=0.03, kernel="rbf").fit_predict(X_anom) == -1).astype(int)
    reg_mes["votos"] = reg_mes[["anom_MAD", "anom_IF", "anom_LOF", "anom_SVM"]].sum(axis=1)

    conteos_metodo = {
        "MAD_Robusto": int(reg_mes["anom_MAD"].sum()),
        "IsolationForest": int(reg_mes["anom_IF"].sum()),
        "LOF": int(reg_mes["anom_LOF"].sum()),
        "OneClassSVM": int(reg_mes["anom_SVM"].sum()),
        "Consenso_3_de_4": int((reg_mes["votos"] >= 3).sum()),
    }

    consenso = reg_mes[reg_mes["votos"] >= 3].sort_values("z_local", key=abs, ascending=False).copy()
    eventos = [
        {
            "fecha": r["fecha"].strftime("%Y-%m"),
            "anio": int(r["fecha"].year),
            "region": str(r["region"]),
            "modalidad": str(r["modalidad"]),
            "cantidad": int(r["cantidad"]),
            "media_12m": round(float(r["media_12m"]), 1),
            "z_local": round(float(r["z_local"]), 2),
            "ratio_anual": round(float(r["ratio_anual"]), 2),
            "tipo": "Pico al alza" if r["z_local"] > 0 else "Caída atípica",
            "votos": int(r["votos"]),
        }
        for _, r in consenso.iterrows()
    ]
    return {"conteos": conteos_metodo, "eventos": eventos}

def _calcular_clustering_nivel(cubo: pd.DataFrame, col_nivel: str, k_fijo: int = 3) -> dict:
    tabla = cubo[cubo["modalidad"] != "Otros"].pivot_table(
        index=col_nivel, columns="modalidad", values="cantidad", aggfunc="sum", fill_value=0, observed=True
    )
    totales = cubo.groupby(col_nivel, observed=True)["cantidad"].sum().to_dict()
    reg_de_prov = {}
    if col_nivel == "provincia":
        for _, r in cubo[["provincia", "region"]].drop_duplicates().iterrows():
            reg_de_prov[str(r["provincia"])] = str(r["region"])

    cols_m = [c for c in tabla.columns]
    X_pct = tabla.div(tabla.sum(axis=1).replace(0, 1), axis=0) * 100.0
    Xs = StandardScaler().fit_transform(X_pct)
    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(Xs)

    siluetas = {}
    for k in range(2, 6):
        lbl_k = KMeans(n_clusters=k, n_init=20, random_state=42).fit_predict(Xs)
        siluetas[str(k)] = round(float(silhouette_score(Xs, lbl_k)), 4)

    km = KMeans(n_clusters=k_fijo, n_init=20, random_state=42)
    etiquetas = pd.Series(km.fit_predict(Xs), index=X_pct.index)
    centros = pd.DataFrame(km.cluster_centers_, columns=cols_m)

    nombres = {}
    usados = set()
    for g in centros.sum(axis=1).sort_values().index:
        for m in centros.loc[g].sort_values(ascending=False).index:
            if m not in usados:
                usados.add(m)
                nombres[int(g)] = f"Mayor peso en {str(m).lower()}"
                break

    perfiles_tbl = []
    mean_by_c = X_pct.groupby(etiquetas).mean()
    for cid, row in mean_by_c.iterrows():
        n_terr = int((etiquetas == cid).sum())
        item = {"cluster_id": int(cid), "perfil": nombres.get(int(cid), f"Cluster {cid}"), "territorios": n_terr}
        for m in cols_m:
            item[str(m)] = round(float(row[m]), 1)
        perfiles_tbl.append(item)

    puntos = []
    for i, terr in enumerate(X_pct.index):
        t_str = str(terr)
        cid = int(etiquetas.loc[terr])
        reg_ref = t_str if col_nivel == "region" else reg_de_prov.get(t_str, "")
        lat, lon = obtener_coord_territorio(reg_ref, "" if col_nivel == "region" else t_str)
        puntos.append({
            "territorio": t_str,
            "region": reg_ref,
            "pc1": round(float(coords[i, 0]), 3),
            "pc2": round(float(coords[i, 1]), 3),
            "cluster_id": cid,
            "perfil": nombres.get(cid, f"Cluster {cid}"),
            "total_denuncias": int(totales.get(terr, 0)),
            "lat": lat,
            "lon": lon,
            "violencia_pct": round(float(X_pct.loc[terr].get("Violencia familiar", 0)), 1),
            "hurto_pct": round(float(X_pct.loc[terr].get("Hurto", 0)), 1),
            "robo_pct": round(float(X_pct.loc[terr].get("Robo", 0)), 1),
            "extorsion_pct": round(float(X_pct.loc[terr].get("Extorsión", 0)), 1),
        })

    return {
        "k_optimo": k_fijo,
        "silhouette": siluetas,
        "varianza_pca": [round(float(v * 100), 1) for v in pca.explained_variance_ratio_],
        "perfiles": perfiles_tbl,
        "puntos": puntos,
    }

def entrenar_todos_modelos(datos: dict) -> dict:
    print("[ML] Construyendo panel temporal y entrenando modelos ganadores...")
    cubo = datos["cubo"]
    panel = _construir_panel_temporal(datos)

    train_p = panel[panel["anio"] <= 2024]
    test_p = panel[panel["anio"] >= 2025]

    X_tr, y_tr_r = train_p[FEATURES_PANEL], train_p["cantidad"].values
    X_te, y_te_r = test_p[FEATURES_PANEL], test_p["cantidad"].values
    y_tr_c, y_te_c = train_p["alerta_pico"].values, test_p["alerta_pico"].values

    print("[ML] Entrenando LightGBM Regresor (Demanda distrital)...")
    pipe_reg_bt = Pipeline([
        ("prep", _construir_preprocesador()),
        ("mod", LGBMRegressor(n_estimators=250, max_depth=8, learning_rate=0.06, n_jobs=-1, verbose=-1, random_state=42)),
    ])
    pipe_reg_bt.fit(X_tr, y_tr_r)
    pred_r = np.maximum(0.0, pipe_reg_bt.predict(X_te))
    met_reg = {
        "nombre": "Predictor de Demanda Distrital",
        "algoritmo": "LightGBM Regressor",
        "mae": round(float(mean_absolute_error(y_te_r, pred_r)), 3),
        "medae": round(float(median_absolute_error(y_te_r, pred_r)), 3),
        "rmse": round(float(np.sqrt(mean_squared_error(y_te_r, pred_r))), 3),
        "r2": round(float(r2_score(y_te_r, pred_r)), 4),
        "registros_train": int(len(train_p)),
        "registros_test": int(len(test_p)),
    }
    pipe_reg = Pipeline([
        ("prep", _construir_preprocesador()),
        ("mod", LGBMRegressor(n_estimators=250, max_depth=8, learning_rate=0.06, n_jobs=-1, verbose=-1, random_state=42)),
    ])
    pipe_reg.fit(panel[FEATURES_PANEL], panel["cantidad"].values)

    print("[ML] Entrenando LightGBM Clasificador (Alerta de picos delictivos)...")
    pipe_clf_bt = Pipeline([
        ("prep", _construir_preprocesador()),
        ("mod", LGBMClassifier(n_estimators=200, max_depth=7, learning_rate=0.06, class_weight="balanced", n_jobs=-1, verbose=-1, random_state=42)),
    ])
    pipe_clf_bt.fit(X_tr, y_tr_c)
    prob_c = pipe_clf_bt.predict_proba(X_te)[:, 1]
    pred_c = (prob_c >= 0.5).astype(int)
    met_clf = {
        "nombre": "Clasificador de Alerta de Pico (>= +30%)",
        "algoritmo": "LightGBM Classifier",
        "roc_auc": round(float(roc_auc_score(y_te_c, prob_c)), 4),
        "pr_auc": round(float(average_precision_score(y_te_c, prob_c)), 4),
        "f1": round(float(f1_score(y_te_c, pred_c) * 100), 2),
        "precision": round(float(precision_score(y_te_c, pred_c, zero_division=0) * 100), 2),
        "recall": round(float(recall_score(y_te_c, pred_c) * 100), 2),
        "accuracy": round(float(accuracy_score(y_te_c, pred_c) * 100), 2),
        "prevalencia_test": round(float(y_te_c.mean() * 100), 2),
    }
    pipe_clf = Pipeline([
        ("prep", _construir_preprocesador()),
        ("mod", LGBMClassifier(n_estimators=200, max_depth=7, learning_rate=0.06, class_weight="balanced", n_jobs=-1, verbose=-1, random_state=42)),
    ])
    pipe_clf.fit(panel[FEATURES_PANEL], panel["alerta_pico"].values)

    del panel, train_p, test_p

    print("[ML] Calculando pronostico base (Holt-Winters) y anomalias de consenso...")
    pron_nacional = pronosticar_serie(datos, region="TODAS", modalidad="TODAS", horizonte=6)

    anomalias = _detectar_anomalias(cubo)

    print("[ML] Calculando clustering territorial (Regiones y Provincias)...")
    cluster_reg = _calcular_clustering_nivel(cubo, "region", k_fijo=3)
    cluster_prov = _calcular_clustering_nivel(cubo, "provincia", k_fijo=3)

    paquete = {
        "modelo_demanda": pipe_reg,
        "modelo_alerta": pipe_clf,
        "metricas": {
            "pronostico_nacional": {
                "nombre": "Pronóstico Mensual Nacional",
                "algoritmo": pron_nacional["modelo"],
                "mape_backtest": pron_nacional["mape_backtest"],
            },
            "demanda_distrital": met_reg,
            "alerta_pico": met_clf,
            "anomalias": anomalias["conteos"],
            "clustering_regiones": {
                "k": cluster_reg["k_optimo"],
                "silhouette": cluster_reg["silhouette"]["3"],
            },
            "clustering_provincias": {
                "k": cluster_prov["k_optimo"],
                "silhouette": cluster_prov["silhouette"]["3"],
            },
        },
        "pronostico_nacional": pron_nacional,
        "anomalias": anomalias,
        "clustering": {
            "regiones": cluster_reg,
            "provincias": cluster_prov,
        },
    }

    RUTA_MODELOS.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(paquete, RUTA_MODELOS)
    print("[ML] Paquete ML guardado en:", RUTA_MODELOS)
    return paquete

def obtener_o_entrenar_modelos(datos: dict) -> dict:
    if RUTA_MODELOS.exists():
        try:
            return joblib.load(RUTA_MODELOS)
        except Exception:
            pass
    return entrenar_todos_modelos(datos)

def _nivel_semaforo(prob_pct: float) -> str:
    if prob_pct < 25.0:
        return "Bajo"
    if prob_pct < 55.0:
        return "Medio"
    return "Alto"

def predecir_distrito(paquete: dict, datos: dict, entrada: dict) -> dict:
    du = datos["dimensiones"]["ubicacion"]
    dm = datos["dimensiones"]["modalidad"]
    cubo = datos["cubo"]

    ubigeo = str(entrada["ubigeo"]).strip().zfill(6)
    mod_nombre = str(entrada["modalidad"]).strip()
    anio = int(entrada["anio"])
    mes = int(entrada["mes"])

    fila_u = du[du["ubigeo"] == ubigeo]
    if fila_u.empty:
        raise ValueError(f"Ubigeo no encontrado: {ubigeo}")
    u_info = fila_u.iloc[0]

    fila_m = dm[dm["modalidad"] == mod_nombre]
    if fila_m.empty:
        raise ValueError(f"Modalidad no encontrada: {mod_nombre}")
    m_info = fila_m.iloc[0]

    sub = cubo[(cubo["ubicacion_key"] == int(u_info["ubicacion_key"])) &
               (cubo["modalidad_key"] == int(m_info["modalidad_key"]))]

    t_target = (anio - 2018) * 12 + (mes - 1)
    max_hist_t = int((cubo["anio"].max() - 2018) * 12 + (cubo.loc[cubo["anio"] == cubo["anio"].max(), "mes"].max() - 1))
    base_t = min(t_target - 1, max_hist_t)

    mapa_vals = {}
    for _, r in sub.iterrows():
        ti = (int(r["anio"]) - 2018) * 12 + (int(r["mes"]) - 1)
        mapa_vals[ti] = int(r["cantidad"])

    serie_12 = [float(mapa_vals.get(base_t - i, 0)) for i in range(12)]
    if entrada.get("denuncias_mes_previo") is not None:
        serie_12[0] = max(0.0, float(entrada["denuncias_mes_previo"]))

    lag_1, lag_2, lag_3 = serie_12[0], serie_12[1], serie_12[2]
    lag_6, lag_12 = serie_12[5], serie_12[11]
    roll_3 = float(np.mean(serie_12[:3]))
    roll_6 = float(np.mean(serie_12[:6]))
    roll_12 = float(np.mean(serie_12[:12]))
    std_6 = float(np.std(serie_12[:6], ddof=1)) if len(serie_12[:6]) > 1 else 0.0
    tendencia_3m = lag_1 - lag_3
    trimestre = (mes - 1) // 3 + 1

    X_row = pd.DataFrame([{
        "departamento": str(u_info["departamento"]),
        "modalidad": str(m_info["modalidad"]),
        "grupo_delictivo": str(m_info["grupo_delictivo"]),
        "ubigeo": ubigeo,
        "provincia": str(u_info["provincia"]),
        "region": str(u_info["region"]),
        "mes": mes,
        "trimestre": trimestre,
        "sin_mes": float(np.sin(2 * np.pi * mes / 12.0)),
        "cos_mes": float(np.cos(2 * np.pi * mes / 12.0)),
        "lag_1": lag_1,
        "lag_2": lag_2,
        "lag_3": lag_3,
        "lag_6": lag_6,
        "lag_12": lag_12,
        "roll_mean_3": roll_3,
        "roll_mean_6": roll_6,
        "roll_mean_12": roll_12,
        "roll_std_6": std_6,
        "tendencia_3m": tendencia_3m,
    }])

    den_est = max(0.0, float(paquete["modelo_demanda"].predict(X_row)[0]))
    prob_pico = float(paquete["modelo_alerta"].predict_proba(X_row)[0][1]) * 100.0

    dt_df = datos["dimensiones"]["tiempo"]
    t_map = {(int(r["anio"]) - 2018) * 12 + (int(r["mes"]) - 1): str(r["periodo"]) for _, r in dt_df.iterrows()}
    ult_12 = [
        {"periodo": t_map.get(base_t - i, f"T-{i+1}"), "valor": int(mapa_vals.get(base_t - i, 0))}
        for i in range(11, -1, -1)
    ]

    return {
        "ubicacion": {
            "ubigeo": ubigeo,
            "distrito": str(u_info["distrito"]),
            "provincia": str(u_info["provincia"]),
            "region": str(u_info["region"]),
            "departamento": str(u_info["departamento"]),
        },
        "parametros": {"modalidad": mod_nombre, "anio": anio, "mes": mes},
        "predicciones": {
            "denuncias_estimadas": round(den_est, 1),
            "denuncias_redondeadas": int(round(den_est)),
            "prob_alerta_pico": round(prob_pico, 1),
            "nivel_riesgo": _nivel_semaforo(prob_pico),
            "umbral_pico_30": round(roll_6 * 1.30, 1),
        },
        "contexto_historico": {
            "lag_1_usado": round(lag_1, 1),
            "promedio_6m": round(roll_6, 1),
            "promedio_12m": round(roll_12, 1),
            "mismo_mes_anio_ant": int(lag_12),
            "max_historico": int(sub["cantidad"].max()) if not sub.empty else 0,
            "serie_12m": ult_12,
        },
    }
