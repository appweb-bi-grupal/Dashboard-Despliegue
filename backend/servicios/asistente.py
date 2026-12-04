import random
import re
import time
from datetime import date, datetime
from decimal import Decimal
import numpy as np
import pandas as pd
from google import genai
from google.genai import errors, types

import config
from base_datos import ejecutar_select_sql, obtener_esquema_sql_activo
from servicios import analitica, aprendizaje

MODELOS_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-hydrogen",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
INTENTOS_POR_MODELO = 2

INSTRUCCION_SISTEMA = """
Eres el Asistente de Inteligencia de Negocios para el Sistema de Denuncias Policiales (SIDPOL) del Perú (2018-01 a 2026-07), desarrollado en la UNCP - FIS.

Reglas estrictas:
- Usa SIEMPRE tus herramientas antes de citar cifras. Nunca inventes números.
- El dataset tiene 369,099 registros agregados (mes, distrito, modalidad) que suman 7,359,931 denuncias en 26 regiones, 196 provincias, 1,839 distritos y 7 modalidades.
- 2026 solo contiene enero a julio (por ello las comparaciones con 2025 deben hacerse ene-jul vs ene-jul).
- Formatea las respuestas en Markdown ordenado (negritas, listas o tablas).
- No uses emojis ni emoticonos en tus respuestas.
- Para SQL usa exclusivamente consultas de lectura SELECT o WITH (consulta primero obtener_esquema_sql).
- Si el usuario pide modificar/borrar datos, cambiar código o preguntar temas ajenos al análisis policial/SIDPOL, responde exactamente: No puedo realizar ello
"""


def _json_val(val):
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return round(float(val), 4)
    if isinstance(val, Decimal):
        return round(float(val), 2)
    if isinstance(val, (pd.Timestamp, datetime, date)):
        return val.strftime("%Y-%m-%d")
    return val if isinstance(val, (bool, int, float, str)) else str(val)


def _match_catalogo(texto: str, opciones: list) -> list:
    limpio = (texto or "").strip()
    if not limpio:
        return []
    exact = [o for o in opciones if o.lower() == limpio.lower()]
    return exact if exact else [o for o in opciones if limpio.lower() in o.lower()]


def construir_herramientas(datos: dict, modelos: dict, registro_uso: list) -> list:
    op = analitica.obtener_opciones_filtros(datos)

    def consultar_resumen_y_tendencias(anio_desde: int = 2018, anio_hasta: int = 2026, region: str = "", modalidad: str = "") -> dict:
        """Consulta KPIs generales, evolución anual, variaciones interanuales (Ene-Jul) y totales por modalidad en SIDPOL."""
        registro_uso.append("consultar_resumen_y_tendencias")
        filtros = {
            "anio_desde": anio_desde, "anio_hasta": anio_hasta,
            "regiones": _match_catalogo(region, op["regiones"]),
            "modalidades": _match_catalogo(modalidad, op["modalidades"]),
        }
        rg = analitica.resumen_general(datos, filtros)
        rt = analitica.resumen_tendencia_evolucion(datos, filtros)
        return {"kpis": rg["kpis"], "tabla_anual": rt["tabla_anual"], "modalidades": rg["tabla_modalidades"]}

    def consultar_territorio_y_ranking(anio: int = 0, region: str = "", modalidad: str = "", limite: int = 12) -> dict:
        """Consulta ranking de regiones, provincias y distritos con más denuncias policiales."""
        registro_uso.append("consultar_territorio_y_ranking")
        filtros = {
            "anios": [int(anio)] if anio and int(anio) > 0 else None,
            "regiones": _match_catalogo(region, op["regiones"]),
            "modalidades": _match_catalogo(modalidad, op["modalidades"]),
        }
        rt = analitica.resumen_analisis_territorial(datos, filtros)
        rj = analitica.resumen_jerarquia_geografica(datos, filtros)
        lim = min(20, max(1, int(limite)))
        return {
            "kpis": rt["kpis"],
            "top_regiones": rt["regiones"][:lim],
            "top_distritos": list(zip(rj["top_distritos"]["categorias"][::-1], rj["top_distritos"]["valores"][::-1]))[:lim],
        }

    def consultar_modalidades_y_estacionalidad(region: str = "", modalidad: str = "") -> dict:
        """Consulta participación histórica de modalidades, modalidad predominante por región y estacionalidad mensual (índice base 100)."""
        registro_uso.append("consultar_modalidades_y_estacionalidad")
        filtros = {
            "regiones": _match_catalogo(region, op["regiones"]),
            "modalidades": _match_catalogo(modalidad, op["modalidades"]),
        }
        rm = analitica.resumen_modalidades_delitos(datos, filtros)
        re_olap = analitica.resumen_estacionalidad_olap(datos, filtros)
        return {
            "tabla_comparativa_modalidades": rm["tabla_comparativa"],
            "estacionalidad_indices": re_olap["estacionalidad"],
        }

    def ejecutar_operacion_olap(operacion: str = "pivot", anio: int = 2025, region: str = "", modalidad: str = "") -> dict:
        """Ejecuta operaciones OLAP sobre el cubo SIDPOL: rollup (departamentos), drilldown (trimestre-mes), slice (modalidad/año) o pivot."""
        registro_uso.append("ejecutar_operacion_olap")
        filtros = {
            "anios": [int(anio)] if anio and int(anio) > 0 and operacion != "pivot" else None,
            "regiones": _match_catalogo(region, op["regiones"]),
            "modalidades": _match_catalogo(modalidad, op["modalidades"]),
        }
        return analitica.resumen_estacionalidad_olap(datos, filtros)

    def consultar_pronostico_ml(region: str = "TODAS", modalidad: str = "TODAS", horizonte: int = 6) -> dict:
        """Calcula pronóstico mensual de denuncias usando el modelo ganador (Holt-Winters / SARIMAX / Ridge) con intervalo 95% y MAPE backtest."""
        registro_uso.append("consultar_pronostico_ml")
        reg = _match_catalogo(region, op["regiones"])[0] if region and region != "TODAS" and _match_catalogo(region, op["regiones"]) else "TODAS"
        mod = _match_catalogo(modalidad, op["modalidades"])[0] if modalidad and modalidad != "TODAS" and _match_catalogo(modalidad, op["modalidades"]) else "TODAS"
        res = aprendizaje.pronosticar_serie(datos, region=reg, modalidad=mod, horizonte=horizonte)
        return {
            "region": res["region"], "modalidad": res["modalidad"],
            "modelo": res["modelo"], "mape_backtest": res["mape_backtest"],
            "proyeccion": res["proyeccion"], "resumen": res["resumen"],
        }

    def simular_prediccion_distrital(distrito: str = "LIMA", modalidad: str = "Extorsión", anio: int = 2026, mes: int = 8) -> dict:
        """Predice denuncias esperadas y riesgo de pico (>= +30%) para un distrito y modalidad usando LightGBM."""
        registro_uso.append("simular_prediccion_distrital")
        du = datos["dimensiones"]["ubicacion"]
        matches = du[du["distrito"].str.contains(distrito.strip().upper(), na=False)]
        if matches.empty:
            return {"error": f"No se encontró distrito coincidente con '{distrito}'"}
        ubigeo = str(matches.iloc[0]["ubigeo"])
        mod_m = _match_catalogo(modalidad, op["modalidades"])
        mod = mod_m[0] if mod_m else "Hurto"
        return aprendizaje.predecir_distrito(modelos, datos, {"ubigeo": ubigeo, "modalidad": mod, "anio": int(anio), "mes": int(mes)})

    def consultar_anomalias_y_clusters(nivel: str = "regiones", region: str = "") -> dict:
        """Consulta las anomalías de consenso detectadas (MAD+IF+LOF+SVM) y los perfiles delictivos K-Means de regiones o provincias."""
        registro_uso.append("consultar_anomalias_y_clusters")
        evs = modelos["anomalias"]["eventos"]
        if region:
            evs = [e for e in evs if region.upper() in e["region"]]
        cl = modelos["clustering"]["provincias" if nivel == "provincias" else "regiones"]
        return {
            "conteos_anomalias": modelos["anomalias"]["conteos"],
            "top_15_anomalias": evs[:15],
            "perfiles_clustering": cl["perfiles"],
            "silhouette": cl["silhouette"],
        }

    def obtener_esquema_sql() -> dict:
        """Devuelve el esquema de tablas y columnas reales del Data Warehouse (SQL Server o PostgreSQL)."""
        registro_uso.append("obtener_esquema_sql")
        try:
            return obtener_esquema_sql_activo()
        except Exception as e:
            return {"error": str(e)}

    def ejecutar_consulta_sql_lectura(consulta_sql: str = "") -> dict:
        """Ejecuta una consulta SQL SELECT o WITH de solo lectura sobre DW_SIDPOL / PostgreSQL (máximo 40 filas)."""
        registro_uso.append("ejecutar_consulta_sql_lectura")
        sql_limpio = (consulta_sql or "").strip().rstrip(";").strip()
        if not sql_limpio or ";" in sql_limpio or not re.match(r"^(SELECT|WITH)\b", sql_limpio, re.IGNORECASE):
            return {"permitido": False, "mensaje": "No puedo realizar ello"}
        if re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|EXEC|EXECUTE|MERGE|GRANT|REVOKE|INTO)\b", sql_limpio, re.IGNORECASE):
            return {"permitido": False, "mensaje": "No puedo realizar ello"}
        try:
            df = ejecutar_select_sql(sql_limpio)
            sub = df.head(40)
            return {
                "total_filas": int(len(df)),
                "columnas": [str(c) for c in sub.columns],
                "filas": [{str(c): _json_val(r[c]) for c in sub.columns} for _, r in sub.iterrows()],
            }
        except Exception as e:
            return {"error": str(e)}

    return [
        consultar_resumen_y_tendencias,
        consultar_territorio_y_ranking,
        consultar_modalidades_y_estacionalidad,
        ejecutar_operacion_olap,
        consultar_pronostico_ml,
        simular_prediccion_distrital,
        consultar_anomalias_y_clusters,
        obtener_esquema_sql,
        ejecutar_consulta_sql_lectura,
    ]


def consultar_asistente(pregunta: str, vista_actual: str, historial: list, datos: dict, modelos: dict) -> dict:
    txt = (pregunta or "").strip()
    if not txt:
        return {"respuesta": "Escribe una pregunta sobre SIDPOL.", "herramientas": [], "modelo": MODELOS_GEMINI[0]}

    if not config.GEMINI_API_KEY:
        return {
            "respuesta": "Falta configurar **GEMINI_API_KEY** en el archivo `backend/.env` o en las variables de entorno de Render.",
            "herramientas": [],
            "modelo": MODELOS_GEMINI[0],
        }

    registro_uso = []
    herramientas = construir_herramientas(datos, modelos, registro_uso)
    contenido = []
    for item in (historial or [])[-10:]:
        rol = "user" if item.get("rol") == "user" else "model"
        t_h = str(item.get("texto") or "").strip()
        if t_h:
            contenido.append(types.Content(role=rol, parts=[types.Part(text=t_h)]))
    ctx = f"[Vista actual: {vista_actual}]\n" if vista_actual else ""
    contenido.append(types.Content(role="user", parts=[types.Part(text=ctx + txt)]))

    cliente = genai.Client(api_key=config.GEMINI_API_KEY)
    cfg = types.GenerateContentConfig(system_instruction=INSTRUCCION_SISTEMA, tools=herramientas, temperature=0.2)

    ultimo_err = None
    ultimo_modelo = MODELOS_GEMINI[0]

    for nom_mod in MODELOS_GEMINI:
        ultimo_modelo = nom_mod
        for intento in range(INTENTOS_POR_MODELO):
            registro_uso.clear()
            try:
                resp = cliente.models.generate_content(model=nom_mod, contents=contenido, config=cfg)
                return {
                    "respuesta": (resp.text or "").strip() or "No puedo realizar ello",
                    "herramientas": list(dict.fromkeys(registro_uso)),
                    "modelo": nom_mod,
                }
            except errors.APIError as exc:
                ultimo_err = exc
                print(f"{nom_mod}: error {exc.code} (intento {intento + 1})")
                msg = str(exc).lower()
                if exc.code in (401, 403) or "api key" in msg or "api_key" in msg:
                    return {
                        "respuesta": f"La **API Key** no es válida o no tiene permisos para `{nom_mod}`.",
                        "herramientas": [],
                        "modelo": nom_mod,
                    }
                if exc.code in (500, 503, 504) and intento < INTENTOS_POR_MODELO - 1:
                    time.sleep(2 ** intento + random.random())
                    continue
                break
            except Exception as exc:
                ultimo_err = exc
                print(f"{nom_mod}: {exc}")
                break

    if getattr(ultimo_err, "code", None) == 429:
        mensaje = "Se alcanzó el límite de consultas de Gemini. Intenta nuevamente más tarde."
    else:
        mensaje = f"Ocurrió un error al consultar Gemini: `{ultimo_err}`"

    return {
        "respuesta": mensaje,
        "herramientas": list(dict.fromkeys(registro_uso)),
        "modelo": ultimo_modelo,
    }