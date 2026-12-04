import calendar
from datetime import date, datetime, timezone
import numpy as np
import pandas as pd

from base_datos import obtener_coord_territorio

ORDEN_MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Set", "Oct", "Nov", "Dic"]
ORDEN_MOD = ["Violencia familiar", "Hurto", "Robo", "Estafa", "Extorsión", "Secuestro", "Otros"]

def dividir_seguro(numerador: float, denominador: float, factor: float = 1.0) -> float:
    if not denominador:
        return 0.0
    return round(float(numerador) / float(denominador) * factor, 2)

def filtrar_cubo(df: pd.DataFrame, filtros: dict) -> pd.DataFrame:
    res = df
    if filtros.get("anio_desde") is not None:
        res = res[res["anio"] >= int(filtros["anio_desde"])]
    if filtros.get("anio_hasta") is not None:
        res = res[res["anio"] <= int(filtros["anio_hasta"])]
    if filtros.get("anios"):
        anios = [int(a) for a in filtros["anios"]]
        res = res[res["anio"].isin(anios)]
    if filtros.get("trimestres"):
        trims = [int(t) for t in filtros["trimestres"]]
        res = res[res["trimestre"].isin(trims)]
    if filtros.get("meses"):
        res = res[res["nombre_mes"].isin(filtros["meses"])]
    if filtros.get("regiones"):
        res = res[res["region"].isin(filtros["regiones"])]
    if filtros.get("departamentos"):
        res = res[res["departamento"].isin(filtros["departamentos"])]
    if filtros.get("provincias"):
        res = res[res["provincia"].isin(filtros["provincias"])]
    if filtros.get("distritos"):
        res = res[res["distrito"].isin(filtros["distritos"])]
    if filtros.get("grupos"):
        res = res[res["grupo_delictivo"].isin(filtros["grupos"])]
    if filtros.get("modalidades"):
        res = res[res["modalidad"].isin(filtros["modalidades"])]
    if filtros.get("solo_anios_completos"):
        res = res[res["anio_completo"] == 1]
    return res

def obtener_opciones_filtros(datos: dict) -> dict:
    dims = datos["dimensiones"]
    dt = dims["tiempo"]
    du = dims["ubicacion"]
    dm = dims["modalidad"]

    meses_presentes = [m for m in ORDEN_MESES if m in set(dt["nombre_mes"].astype(str))]
    mods_ordenadas = [m for m in ORDEN_MOD if m in set(dm["modalidad"].astype(str))]
    for m in sorted(dm["modalidad"].unique().tolist()):
        if m not in mods_ordenadas:
            mods_ordenadas.append(m)

    distritos_meta = [
        {
            "ubigeo": r["ubigeo"],
            "distrito": r["distrito"],
            "provincia": r["provincia"],
            "region": r["region"],
            "departamento": r["departamento"],
        }
        for _, r in du.sort_values(["region", "provincia", "distrito"]).iterrows()
    ]

    return {
        "anios": sorted([int(a) for a in dt["anio"].unique().tolist()]),
        "trimestres": [1, 2, 3, 4],
        "meses": meses_presentes,
        "regiones": sorted(du["region"].unique().tolist()),
        "departamentos": sorted(du["departamento"].unique().tolist()),
        "provincias": sorted(du["provincia"].unique().tolist()),
        "grupos": sorted(dm["grupo_delictivo"].unique().tolist()),
        "modalidades": mods_ordenadas,
        "distritos_meta": distritos_meta,
    }

def _variacion_interanual_mismos_meses(df: pd.DataFrame) -> tuple:
    if df.empty:
        return 0.0, 0, 0
    ult_anio = int(df["anio"].max())
    meses_ult = df.loc[df["anio"] == ult_anio, "mes"].unique()
    act = int(df.loc[df["anio"] == ult_anio, "cantidad"].sum())
    ant = int(df.loc[(df["anio"] == ult_anio - 1) & (df["mes"].isin(meses_ult)), "cantidad"].sum())
    var = dividir_seguro(act - ant, ant, 100.0) if ant else 0.0
    return var, ult_anio, len(meses_ult)

def resumen_general(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)
    total = int(df["cantidad"].sum())
    meses = int(df["tiempo_key"].nunique())
    prom_mensual = dividir_seguro(total, meses)
    var_ult, ult_anio, n_meses_ult = _variacion_interanual_mismos_meses(df)

    df_no_otros = df[df["modalidad"] != "Otros"]
    if not df_no_otros.empty:
        mod_top = str(df_no_otros.groupby("modalidad", observed=True)["cantidad"].sum().idxmax())
    else:
        mod_top = "-"

    reg_top = str(df.groupby("region", observed=True)["cantidad"].sum().idxmax()) if not df.empty else "-"

    anual = df.groupby(["anio", "anio_completo"], observed=True, as_index=False)["cantidad"].sum().sort_values("anio")
    mensual = df.groupby(["periodo", "fecha"], observed=True, as_index=False)["cantidad"].sum().sort_values("fecha")
    grupos = df.groupby("grupo_delictivo", observed=True, as_index=False)["cantidad"].sum().sort_values("cantidad", ascending=False)
    mods = df.groupby("modalidad", observed=True, as_index=False)["cantidad"].sum().sort_values("cantidad", ascending=True)
    top_reg = df.groupby("region", observed=True, as_index=False)["cantidad"].sum().sort_values("cantidad", ascending=False).head(15)

    tabla_mods = []
    for _, r in mods.sort_values("cantidad", ascending=False).iterrows():
        tabla_mods.append({
            "modalidad": str(r["modalidad"]),
            "denuncias": int(r["cantidad"]),
            "participacion": dividir_seguro(r["cantidad"], total, 100.0),
        })

    return {
        "kpis": {
            "total_denuncias": total,
            "meses_datos": meses,
            "promedio_mensual": prom_mensual,
            "var_ult_pct": var_ult,
            "ult_anio": ult_anio,
            "meses_ult_anio": n_meses_ult,
            "modalidad_principal": mod_top,
            "region_principal": reg_top,
        },
        "por_anio": {
            "categorias": [str(int(a)) for a in anual["anio"].tolist()],
            "valores": anual["cantidad"].astype(int).tolist(),
            "completos": anual["anio_completo"].astype(int).tolist(),
        },
        "por_mes": {
            "categorias": mensual["periodo"].astype(str).tolist(),
            "valores": mensual["cantidad"].astype(int).tolist(),
        },
        "por_grupo": [{"name": str(r["grupo_delictivo"]), "value": int(r["cantidad"])} for _, r in grupos.iterrows()],
        "por_modalidad": {
            "categorias": [str(m) for m in mods["modalidad"].tolist()],
            "valores": mods["cantidad"].astype(int).tolist(),
        },
        "top_regiones": {
            "categorias": [str(r) for r in top_reg["region"].tolist()[::-1]],
            "valores": top_reg["cantidad"].astype(int).tolist()[::-1],
        },
        "tabla_modalidades": tabla_mods,
    }

def resumen_tendencia_evolucion(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)

    anual = df.groupby("anio", observed=True, as_index=False).agg(
        denuncias=("cantidad", "sum"),
        meses=("mes", "nunique"),
        completo=("anio_completo", "max"),
    ).sort_values("anio")

    ene_jul = df[df["mes"] <= 7].groupby("anio", observed=True)["cantidad"].sum().to_dict()

    tabla_anual = []
    prev = None
    prev_ej = None
    for _, r in anual.iterrows():
        a = int(r["anio"])
        d = int(r["denuncias"])
        ej = int(ene_jul.get(a, 0))
        var_a = dividir_seguro(d - prev, prev, 100.0) if prev else None
        var_ej = dividir_seguro(ej - prev_ej, prev_ej, 100.0) if prev_ej else None
        tabla_anual.append({
            "anio": a,
            "meses": int(r["meses"]),
            "completo": bool(r["completo"]),
            "denuncias": d,
            "prom_mensual": dividir_seguro(d, int(r["meses"])),
            "var_anual": var_a,
            "ene_jul": ej,
            "var_ene_jul": var_ej,
        })
        prev = d
        prev_ej = ej

    piv_anio_mes = df.pivot_table(index="mes", columns="anio", values="cantidad", aggfunc="sum", observed=True)
    curvas_anuales = []
    for col in sorted(piv_anio_mes.columns):
        vals = [int(v) if pd.notna(v) else None for v in piv_anio_mes[col].reindex(range(1, 13)).tolist()]
        curvas_anuales.append({"name": str(int(col)), "data": vals})

    piv_grp = df.pivot_table(index="periodo", columns="grupo_delictivo", values="cantidad", aggfunc="sum", fill_value=0, observed=True).sort_index()
    series_grupo = [{"name": str(col), "data": piv_grp[col].astype(int).tolist()} for col in piv_grp.columns]

    m2018 = df[df["anio"] == 2018].groupby("modalidad", observed=True)["cantidad"].sum()
    m2025 = df[df["anio"] == 2025].groupby("modalidad", observed=True)["cantidad"].sum()
    crecimiento_mods = []
    for mod in ORDEN_MOD:
        v18 = int(m2018.get(mod, 0))
        v25 = int(m2025.get(mod, 0))
        crecimiento_mods.append({
            "modalidad": mod,
            "v2018": v18,
            "v2025": v25,
            "var_pct": dividir_seguro(v25 - v18, v18, 100.0) if v18 else 0.0,
        })

    return {
        "tabla_anual": tabla_anual,
        "meses_etiquetas": ORDEN_MESES,
        "curvas_anuales": curvas_anuales,
        "evolucion_grupos": {
            "categorias": [str(c) for c in piv_grp.index.tolist()],
            "series": series_grupo,
        },
        "crecimiento_modalidades": crecimiento_mods,
    }

def resumen_analisis_territorial(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)
    total = int(df["cantidad"].sum())
    meses = max(1, int(df["tiempo_key"].nunique()))

    reg_grp = df.groupby("region", observed=True, as_index=False).agg(
        denuncias=("cantidad", "sum"),
        provincias=("provincia", "nunique"),
        distritos=("ubigeo", "nunique"),
    ).sort_values("denuncias", ascending=False)

    df_no_otros = df[df["modalidad"] != "Otros"]
    mod_pred_map = {}
    if not df_no_otros.empty:
        rm = df_no_otros.groupby(["region", "modalidad"], observed=True)["cantidad"].sum().reset_index()
        idx_max = rm.groupby("region", observed=True)["cantidad"].idxmax()
        for _, row in rm.loc[idx_max].iterrows():
            mod_pred_map[str(row["region"])] = str(row["modalidad"])

    regiones_lista = []
    mapa_regiones = []
    for _, r in reg_grp.iterrows():
        reg = str(r["region"])
        den = int(r["denuncias"])
        lat, lon = obtener_coord_territorio(reg)
        item = {
            "region": reg,
            "denuncias": den,
            "participacion": dividir_seguro(den, total, 100.0),
            "prom_mensual": dividir_seguro(den, meses),
            "provincias": int(r["provincias"]),
            "distritos": int(r["distritos"]),
            "modalidad_top": mod_pred_map.get(reg, "-"),
            "lat": lat,
            "lon": lon,
        }
        regiones_lista.append(item)
        mapa_regiones.append(item)

    top_prov = df.groupby(["provincia", "region"], observed=True, as_index=False)["cantidad"].sum().sort_values("cantidad", ascending=False).head(15)
    top3_pct = round(sum(x["participacion"] for x in regiones_lista[:3]), 2)

    return {
        "kpis": {
            "total_denuncias": total,
            "regiones_activas": int(df["region"].nunique()),
            "provincias_activas": int(df["provincia"].nunique()),
            "distritos_activos": int(df["ubigeo"].nunique()),
            "top3_concentracion": top3_pct,
            "region_lider": regiones_lista[0]["region"] if regiones_lista else "-",
        },
        "regiones": regiones_lista,
        "mapa_puntos": mapa_regiones,
        "top_provincias": {
            "categorias": [f"{r['provincia']} ({r['region']})" for _, r in top_prov.iterrows()][::-1],
            "nombres_prov": [str(r["provincia"]) for _, r in top_prov.iterrows()][::-1],
            "valores": top_prov["cantidad"].astype(int).tolist()[::-1],
        },
    }

def resumen_jerarquia_geografica(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)
    total = int(df["cantidad"].sum())
    meses = max(1, int(df["tiempo_key"].nunique()))

    reg_grp = df.groupby("region", observed=True, as_index=False).agg(
        denuncias=("cantidad", "sum"),
        distritos=("ubigeo", "nunique"),
    ).sort_values("denuncias", ascending=False)

    prov_grp = df.groupby(["region", "provincia"], observed=True, as_index=False).agg(
        denuncias=("cantidad", "sum"),
        distritos=("ubigeo", "nunique"),
    ).sort_values(["region", "denuncias"], ascending=[True, False])

    dist_grp = df.groupby(["region", "provincia", "ubigeo", "distrito"], observed=True, as_index=False)["cantidad"].sum()
    dist_grp = dist_grp.sort_values(["region", "provincia", "cantidad"], ascending=[True, True, False])

    matriz = []
    for _, reg_r in reg_grp.iterrows():
        rname = str(reg_r["region"])
        provs_hijas = prov_grp[prov_grp["region"] == rname]
        lista_provs = []
        for _, prov_r in provs_hijas.iterrows():
            pname = str(prov_r["provincia"])
            dists_hijos = dist_grp[(dist_grp["region"] == rname) & (dist_grp["provincia"] == pname)].head(20)
            lista_dists = [
                {
                    "ubigeo": str(dr["ubigeo"]),
                    "distrito": str(dr["distrito"]),
                    "denuncias": int(dr["cantidad"]),
                    "participacion": dividir_seguro(dr["cantidad"], total, 100.0),
                    "prom_mensual": dividir_seguro(dr["cantidad"], meses),
                }
                for _, dr in dists_hijos.iterrows()
            ]
            lista_provs.append({
                "provincia": pname,
                "denuncias": int(prov_r["denuncias"]),
                "participacion": dividir_seguro(prov_r["denuncias"], total, 100.0),
                "prom_mensual": dividir_seguro(prov_r["denuncias"], meses),
                "distritos_count": int(prov_r["distritos"]),
                "distritos": lista_dists,
            })

        matriz.append({
            "region": rname,
            "denuncias": int(reg_r["denuncias"]),
            "participacion": dividir_seguro(reg_r["denuncias"], total, 100.0),
            "prom_mensual": dividir_seguro(reg_r["denuncias"], meses),
            "distritos_count": int(reg_r["distritos"]),
            "provincias": lista_provs,
        })

    top_dist = dist_grp.sort_values("cantidad", ascending=False).head(15)

    return {
        "totales": {
            "denuncias": total,
            "prom_mensual": dividir_seguro(total, meses),
            "regiones": len(matriz),
            "distritos": int(df["ubigeo"].nunique()),
        },
        "matriz": matriz,
        "treemap_regiones": [{"name": str(r["region"]), "value": int(r["denuncias"])} for _, r in reg_grp.iterrows()],
        "top_distritos": {
            "categorias": [f"{r['distrito']} ({r['provincia']})" for _, r in top_dist.iterrows()][::-1],
            "nombres_dist": [str(r["distrito"]) for _, r in top_dist.iterrows()][::-1],
            "valores": top_dist["cantidad"].astype(int).tolist()[::-1],
        },
    }

def resumen_modalidades_delitos(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)
    total = int(df["cantidad"].sum())

    piv_an = df.pivot_table(index="anio", columns="modalidad", values="cantidad", aggfunc="sum", fill_value=0, observed=True).sort_index()
    cols_m = [m for m in ORDEN_MOD if m in piv_an.columns]
    piv_an = piv_an[cols_m]
    piv_an_pct = piv_an.div(piv_an.sum(axis=1), axis=0).fillna(0) * 100.0

    df_sin = df[df["modalidad"] != "Otros"]
    mods_sin = [m for m in ORDEN_MOD if m != "Otros"]
    piv_rm = df_sin.pivot_table(index="region", columns="modalidad", values="cantidad", aggfunc="sum", fill_value=0, observed=True)
    piv_rm = piv_rm.reindex(columns=[m for m in mods_sin if m in piv_rm.columns], fill_value=0)
    piv_rm_pct = piv_rm.div(piv_rm.sum(axis=1), axis=0).fillna(0) * 100.0
    if "Violencia familiar" in piv_rm_pct.columns:
        piv_rm_pct = piv_rm_pct.sort_values("Violencia familiar", ascending=True)

    heatmap_data = []
    reg_list = [str(x) for x in piv_rm_pct.index.tolist()]
    mod_list = [str(x) for x in piv_rm_pct.columns.tolist()]
    for y_i, reg in enumerate(reg_list):
        for x_i, mod in enumerate(mod_list):
            heatmap_data.append([x_i, y_i, round(float(piv_rm_pct.iloc[y_i, x_i]), 1)])

    ext_reg = df[df["modalidad"] == "Extorsión"].groupby("region", observed=True)["cantidad"].sum()
    tot_reg = df.groupby("region", observed=True)["cantidad"].sum()
    ext_df = pd.DataFrame({"ext": ext_reg, "tot": tot_reg}).fillna(0)
    ext_df["pct"] = np.where(ext_df["tot"] > 0, ext_df["ext"] / ext_df["tot"] * 100.0, 0.0)
    ext_df = ext_df.sort_values("ext", ascending=False).head(12)

    piv_comp = df.pivot_table(index="modalidad", columns="anio", values="cantidad", aggfunc="sum", fill_value=0, observed=True)
    tabla_comp = []
    for mod in cols_m:
        row_tot = int(piv_comp.loc[mod].sum()) if mod in piv_comp.index else 0
        tabla_comp.append({
            "modalidad": mod,
            "total": row_tot,
            "participacion": dividir_seguro(row_tot, total, 100.0),
            "y2018": int(piv_comp.loc[mod, 2018]) if (mod in piv_comp.index and 2018 in piv_comp.columns) else 0,
            "y2020": int(piv_comp.loc[mod, 2020]) if (mod in piv_comp.index and 2020 in piv_comp.columns) else 0,
            "y2023": int(piv_comp.loc[mod, 2023]) if (mod in piv_comp.index and 2023 in piv_comp.columns) else 0,
            "y2025": int(piv_comp.loc[mod, 2025]) if (mod in piv_comp.index and 2025 in piv_comp.columns) else 0,
            "y2026": int(piv_comp.loc[mod, 2026]) if (mod in piv_comp.index and 2026 in piv_comp.columns) else 0,
        })

    return {
        "apilado_anual": {
            "anios": [str(int(a)) for a in piv_an_pct.index.tolist()],
            "series": [{"name": m, "data": [round(float(v), 2) for v in piv_an_pct[m].tolist()]} for m in piv_an_pct.columns],
        },
        "heatmap_region_mod": {
            "x": mod_list,
            "y": reg_list,
            "data": heatmap_data,
        },
        "extorsion_regiones": {
            "categorias": [str(r) for r in ext_df.index.tolist()[::-1]],
            "valores": ext_df["ext"].astype(int).tolist()[::-1],
            "pcts": [round(float(v), 2) for v in ext_df["pct"].tolist()[::-1]],
        },
        "tabla_comparativa": tabla_comp,
    }

def resumen_estacionalidad_olap(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)

    df_comp = df[df["anio_completo"] == 1]
    if df_comp.empty:
        df_comp = df

    n_anios_comp = max(1, int(df_comp["anio"].nunique()))
    prom_mm = (
        df_comp.groupby(["modalidad", "mes"], observed=True)["cantidad"].sum() / n_anios_comp
    ).unstack(fill_value=0)
    mods_presentes = [m for m in ORDEN_MOD if m in prom_mm.index]
    prom_mm = prom_mm.reindex(index=mods_presentes, columns=range(1, 13), fill_value=0)
    indice_100 = prom_mm.div(prom_mm.mean(axis=1).replace(0, np.nan), axis=0).fillna(0) * 100.0

    estac_data = []
    for y_i, mod in enumerate(mods_presentes):
        for x_i in range(12):
            estac_data.append([x_i, y_i, round(float(indice_100.iloc[y_i, x_i]), 1)])

    rollup_dep = df.groupby("departamento", observed=True, as_index=False)["cantidad"].sum().sort_values("cantidad", ascending=False).head(10)

    drill_tm = df.groupby(["trimestre", "mes", "nombre_mes"], observed=True, as_index=False)["cantidad"].sum().sort_values(["trimestre", "mes"])

    piv_olap = df.pivot_table(index="modalidad", columns="anio", values="cantidad", aggfunc="sum", fill_value=0, observed=True)
    anios_cols = [int(a) for a in sorted(piv_olap.columns)]
    filas_pivot = []
    totales_col = {str(a): 0 for a in anios_cols}
    gran_total = 0
    for mod in [m for m in ORDEN_MOD if m in piv_olap.index]:
        vals = {}
        row_sum = 0
        for a in anios_cols:
            v = int(piv_olap.loc[mod, a])
            vals[str(a)] = v
            totales_col[str(a)] += v
            row_sum += v
        gran_total += row_sum
        filas_pivot.append({"modalidad": mod, "valores": vals, "total": row_sum})

    return {
        "estacionalidad": {
            "x": ORDEN_MESES,
            "y": mods_presentes,
            "data": estac_data,
        },
        "olap_rollup_depto": {
            "categorias": [str(d) for d in rollup_dep["departamento"].tolist()[::-1]],
            "valores": rollup_dep["cantidad"].astype(int).tolist()[::-1],
        },
        "olap_drill_trimestre_mes": [
            {
                "trimestre": f"T{int(r['trimestre'])}",
                "mes": str(r["nombre_mes"]),
                "denuncias": int(r["cantidad"]),
            }
            for _, r in drill_tm.iterrows()
        ],
        "olap_pivot": {
            "anios": [str(a) for a in anios_cols],
            "filas": filas_pivot,
            "totales_col": totales_col,
            "gran_total": gran_total,
        },
    }

def resumen_dax_indicadores(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)

    countrows = int(len(df))
    total_den = int(df["cantidad"].sum())
    meses_datos = int(df["tiempo_key"].nunique())
    prom_mensual = dividir_seguro(total_den, meses_datos)
    var_ult, ult_anio, _ = _variacion_interanual_mismos_meses(df)

    foco_alto = int(df.loc[df["cantidad"] >= 50, "cantidad"].sum())
    filas_altas = int((df["cantidad"] >= 50).sum())

    zonas_crit = {"LIMA METROPOLITANA", "LA LIBERTAD", "PIURA", "LAMBAYEQUE", "PROV. CONST. DEL CALLAO"}
    cond_and = (df["grupo_delictivo"] == "Contra el patrimonio") & (df["region"].isin(zonas_crit))
    den_and = int(df.loc[cond_and, "cantidad"].sum())
    den_no_and = total_den - den_and

    cond_or = df["modalidad"].isin(["Extorsión", "Secuestro", "Robo"])
    den_or = int(df.loc[cond_or, "cantidad"].sum())
    den_no_or = total_den - den_or

    anio_min = int(df["anio"].min()) if not df.empty else 2018
    anio_max_comp = int(df[df["anio_completo"] == 1]["anio"].max()) if (not df.empty and (df["anio_completo"] == 1).any()) else (int(df["anio"].max()) if not df.empty else 2025)

    reg_an = df.pivot_table(index="region", columns="anio", values="cantidad", aggfunc="sum", fill_value=0, observed=True)
    reg_tot = df.groupby("region", observed=True)["cantidad"].sum().sort_values(ascending=False)

    dist_tot = df.groupby(["region", "ubigeo", "distrito"], observed=True)["cantidad"].sum().reset_index()
    dist_an = df.pivot_table(index=["region", "ubigeo", "distrito"], columns="anio", values="cantidad", aggfunc="sum", fill_value=0, observed=True)

    matriz = []
    for reg, tot_r in reg_tot.items():
        rname = str(reg)
        prim_r = int(reg_an.loc[reg, anio_min]) if (reg in reg_an.index and anio_min in reg_an.columns) else 0
        ult_r = int(reg_an.loc[reg, anio_max_comp]) if (reg in reg_an.index and anio_max_comp in reg_an.columns) else 0
        sub_d = dist_tot[dist_tot["region"] == reg].sort_values("cantidad", ascending=False).head(30)
        hijos = []
        for _, dr in sub_d.iterrows():
            key_d = (dr["region"], dr["ubigeo"], dr["distrito"])
            prim_d = int(dist_an.loc[key_d, anio_min]) if (key_d in dist_an.index and anio_min in dist_an.columns) else 0
            ult_d = int(dist_an.loc[key_d, anio_max_comp]) if (key_d in dist_an.index and anio_max_comp in dist_an.columns) else 0
            hijos.append({
                "ubigeo": str(dr["ubigeo"]),
                "distrito": str(dr["distrito"]),
                "denuncias": int(dr["cantidad"]),
                "primer_anio": prim_d,
                "ultimo_anio": ult_d,
            })
        matriz.append({
            "region": rname,
            "denuncias": int(tot_r),
            "primer_anio": prim_r,
            "ultimo_anio": ult_r,
            "items": hijos,
        })

    return {
        "kpis": {
            "countrows": countrows,
            "total_denuncias": total_den,
            "total_formateado": f"{total_den:,} denuncias",
            "foco_alto": foco_alto,
            "filas_altas": filas_altas,
            "promedio_mensual": prom_mensual,
            "var_anual_pct": var_ult,
            "anio_min": anio_min,
            "anio_ult_comp": anio_max_comp,
        },
        "logica_and": [
            {"name": "Patrimonio en Zonas Críticas (&&)", "value": den_and},
            {"name": "Resto de Denuncias", "value": den_no_and},
        ],
        "logica_or": {
            "categorias": ["Alto Impacto (Robo || Extorsión || Secuestro)", "Otras Modalidades"],
            "valores": [den_or, den_no_or],
        },
        "matriz": matriz,
    }

def _yearfrac(d1: date, d2: date) -> float:
    if d2 <= d1:
        return 0.0
    anios = range(d1.year, d2.year + 1)
    prom = sum(366 if calendar.isleap(a) else 365 for a in anios) / len(anios)
    return round((d2 - d1).days / prom, 2)

def resumen_dax_tiempo(datos: dict, filtros: dict) -> dict:
    df = filtrar_cubo(datos["cubo"], filtros)
    dt = datos["dimensiones"]["tiempo"].copy()

    activos = set(df["tiempo_key"].unique().tolist())
    dt = dt[dt["tiempo_key"].isin(activos)].copy()
    if filtros.get("dias_semana"):
        dias = [int(x) for x in filtros["dias_semana"]]
        dt = dt[(dt["fecha"].dt.weekday + 1).isin(dias)]
    dt = dt.sort_values("fecha")

    den_por_mes = df.groupby("tiempo_key", observed=True)["cantidad"].sum().to_dict()

    ahora_local = datetime.now()
    ahora_utc = datetime.now(timezone.utc)

    if dt.empty:
        return {
            "kpis": {
                "now": ahora_local.strftime("%d/%m/%Y %H:%M:%S"),
                "today": ahora_local.strftime("%d/%m/%Y"),
                "utcnow": ahora_utc.strftime("%d/%m/%Y %H:%M:%S"),
                "utctoday": ahora_utc.strftime("%d/%m/%Y"),
                "rango_anios": 0,
                "anios_exactos": 0.0,
                "total_meses": 0,
                "meses_completos": 0,
                "fecha_min": "-",
                "fecha_max": "-",
            },
            "filas": [],
        }

    f_min = dt["fecha"].min().date()
    f_max = dt["fecha"].max().date()
    filas = []
    for _, r in dt.iterrows():
        f = r["fecha"]
        sem_sig = f + pd.DateOffset(months=6)
        fin_mes = f + pd.offsets.MonthEnd(0)
        filas.append({
            "tiempo_key": int(r["tiempo_key"]),
            "periodo": str(r["periodo"]),
            "fecha": f.strftime("%d/%m/%Y"),
            "dia_semana": int(f.weekday() + 1),
            "semestre_sig": sem_sig.strftime("%d/%m/%Y"),
            "fin_mes": fin_mes.strftime("%d/%m/%Y"),
            "trimestre": int(r["trimestre"]),
            "anio_completo": int(r["anio_completo"]),
            "denuncias": int(den_por_mes.get(int(r["tiempo_key"]), 0)),
        })

    return {
        "kpis": {
            "now": ahora_local.strftime("%d/%m/%Y %H:%M:%S"),
            "today": ahora_local.strftime("%d/%m/%Y"),
            "utcnow": ahora_utc.strftime("%d/%m/%Y %H:%M:%S"),
            "utctoday": ahora_utc.strftime("%d/%m/%Y"),
            "rango_anios": int(f_max.year - f_min.year),
            "anios_exactos": _yearfrac(f_min, f_max),
            "total_meses": len(filas),
            "meses_completos": int((dt["anio_completo"] == 1).sum()),
            "fecha_min": f_min.strftime("%d/%m/%Y"),
            "fecha_max": f_max.strftime("%d/%m/%Y"),
        },
        "filas": filas,
    }
