import csv
import io
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

import config
from servicios import analitica, aprendizaje

PALETA_HEX = ["1E5B34", "E5A912", "C8102E", "257DE0", "9A6A2F", "0D9488"]

MAPA_PLANTILLAS = {
    "resumen_general": ("resumen_general.html", "Resumen Ejecutivo General"),
    "tendencia_evolucion": (
        "tendencia_evolucion.html",
        "Evolución Temporal y Variaciones Interanuales",
    ),
    "analisis_territorial": (
        "analisis_territorial.html",
        "Análisis Territorial y Mapa Geográfico",
    ),
    "jerarquia_geografica": (
        "jerarquia_geografica.html",
        "Matriz Jerárquica: Región -> Provincia -> Distrito",
    ),
    "modalidades_delitos": (
        "modalidades_delitos.html",
        "Modalidades Delictivas y Participación Territorial",
    ),
    "estacionalidad_olap": (
        "estacionalidad_olap.html",
        "Estacionalidad (Índice 100) y Explorador OLAP",
    ),
    "indicadores_dax_logica": (
        "indicadores_dax_logica.html",
        "Indicadores DAX: Lógica, Participación y Texto",
    ),
    "indicadores_dax_tiempo": (
        "indicadores_dax_tiempo.html",
        "Calendario DAX: Fecha y Cobertura Temporal",
    ),
    "anomalias_tendencias": (
        "anomalias_tendencias.html",
        "Detección de Anomalías Espacio-Temporales",
    ),
    "analitica_predictiva": (
        "analitica_predictiva.html",
        "Machine Learning, Pronósticos y Clustering Territorial",
    ),
}


def formatear_entero(val) -> str:
    return f"{int(round(float(val or 0))):,}"


def formatear_decimal(val, dec: int = 2) -> str:
    return f"{float(val or 0):,.{dec}f}"


def formatear_pct(val) -> str:
    return f"{float(val or 0):.2f}%"


def describir_filtros(filtros: dict) -> str:
    if not filtros:
        return "Todos los registros (2018-01 a 2026-07)"
    partes = []
    if filtros.get("anio_desde") and filtros.get("anio_hasta"):
        partes.append(f"Años: {filtros['anio_desde']}-{filtros['anio_hasta']}")
    etiquetas = [
        ("anios", "Año"),
        ("trimestres", "Trimestre"),
        ("dias_semana", "Día Sem."),
        ("meses", "Mes"),
        ("regiones", "Región"),
        ("departamentos", "Departamento"),
        ("provincias", "Provincia"),
        ("distritos", "Distrito"),
        ("grupos", "Grupo Delictivo"),
        ("modalidades", "Modalidad"),
    ]
    for clave, nombre in etiquetas:
        val = filtros.get(clave)
        if val and isinstance(val, list) and len(val) > 0:
            partes.append(f"{nombre}: {', '.join(str(x) for x in val)}")
    for clave, nombre in (
        ("region", "Región"),
        ("modalidad", "Modalidad"),
        ("tipo", "Tipo"),
    ):
        val = filtros.get(clave)
        if val and val not in ("TODAS", "TODOS"):
            partes.append(f"{nombre}: {val}")
    return " | ".join(partes) if partes else "Todos los registros (2018-01 a 2026-07)"


def construir_paquete_exportacion(
    vista: str, datos: dict, modelos: dict, filtros: dict
) -> dict:
    ftxt = describir_filtros(filtros)

    if vista == "resumen_general":
        r = analitica.resumen_general(datos, filtros)
        k = r["kpis"]
        tot_mods = sum(m["denuncias"] for m in r["tabla_modalidades"])
        return {
            "titulo": "Resumen Ejecutivo General - Denuncias Policiales SIDPOL",
            "filtros_texto": ftxt,
            "kpis": [
                ("Total Denuncias", formatear_entero(k["total_denuncias"]), "#1E5B34"),
                ("Meses con Datos", formatear_entero(k["meses_datos"]), "#171717"),
                (
                    "Promedio Mensual",
                    formatear_decimal(k["promedio_mensual"]),
                    "#171717",
                ),
                (
                    f"Variación {k['ult_anio']} vs {k['ult_anio']-1} ({k['meses_ult_anio']}m)",
                    formatear_pct(k["var_ult_pct"]),
                    "#D97706",
                ),
                ("Modalidad Principal", k["modalidad_principal"], "#1E5B34"),
                ("Región Principal", k["region_principal"], "#171717"),
            ],
            "graficos": [
                {
                    "titulo": "Evolución Anual de Denuncias",
                    "tipo": "barra",
                    "categorias": r["por_anio"]["categorias"],
                    "series": [
                        {"nombre": "Denuncias", "datos": r["por_anio"]["valores"]}
                    ],
                },
                {
                    "titulo": "Participación por Grupo Delictivo",
                    "tipo": "dona",
                    "categorias": [x["name"] for x in r["por_grupo"]],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [x["value"] for x in r["por_grupo"]],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Denuncias_Modalidad",
                    "columnas": ["Modalidad", "Denuncias", "Participación (%)"],
                    "tipos": ["texto", "entero", "porcentaje"],
                    "filas": [
                        [m["modalidad"], m["denuncias"], m["participacion"]]
                        for m in r["tabla_modalidades"]
                    ],
                    "totales": ["Total", tot_mods, 100.0 if tot_mods else 0.0],
                },
                {
                    "nombre": "Evolucion_Anual",
                    "columnas": ["Año", "Denuncias", "Año Completo"],
                    "tipos": ["texto", "entero", "texto"],
                    "filas": [
                        [a, v, "Sí" if c else "Parcial (Ene-Jul)"]
                        for a, v, c in zip(
                            r["por_anio"]["categorias"],
                            r["por_anio"]["valores"],
                            r["por_anio"]["completos"],
                        )
                    ],
                    "totales": ["Total", sum(r["por_anio"]["valores"]), ""],
                },
                {
                    "nombre": "Top_15_Regiones",
                    "columnas": ["Región", "Denuncias"],
                    "tipos": ["texto", "entero"],
                    "filas": [
                        [c, v]
                        for c, v in zip(
                            r["top_regiones"]["categorias"][::-1],
                            r["top_regiones"]["valores"][::-1],
                        )
                    ],
                    "totales": None,
                },
                {
                    "nombre": "Serie_Mensual",
                    "columnas": ["Periodo", "Denuncias"],
                    "tipos": ["centro", "entero"],
                    "filas": [
                        [c, v]
                        for c, v in zip(
                            r["por_mes"]["categorias"], r["por_mes"]["valores"]
                        )
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "tendencia_evolucion":
        r = analitica.resumen_tendencia_evolucion(datos, filtros)
        tot_d = sum(x["denuncias"] for x in r["tabla_anual"])
        return {
            "titulo": "Evolución Temporal y Variaciones Interanuales",
            "filtros_texto": ftxt,
            "kpis": [
                ("Años Analizados", str(len(r["tabla_anual"])), "#171717"),
                ("Total Denuncias Acumuladas", formatear_entero(tot_d), "#1E5B34"),
            ],
            "graficos": [
                {
                    "titulo": "Denuncias Anuales vs Ene-Jul",
                    "tipo": "barra",
                    "categorias": [str(x["anio"]) for x in r["tabla_anual"]],
                    "series": [
                        {
                            "nombre": "Año Registrado",
                            "datos": [x["denuncias"] for x in r["tabla_anual"]],
                        },
                        {
                            "nombre": "Ene-Jul",
                            "datos": [x["ene_jul"] for x in r["tabla_anual"]],
                        },
                    ],
                },
                {
                    "titulo": "Variación 2018 vs 2025 por Modalidad (%)",
                    "tipo": "barra_h",
                    "categorias": [
                        x["modalidad"] for x in r["crecimiento_modalidades"]
                    ],
                    "series": [
                        {
                            "nombre": "Variación %",
                            "datos": [
                                x["var_pct"] for x in r["crecimiento_modalidades"]
                            ],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Evolucion_Anual",
                    "columnas": [
                        "Año",
                        "Meses",
                        "Denuncias",
                        "Prom. Mensual",
                        "Var. Anual %",
                        "Ene-Jul",
                        "Var. Ene-Jul %",
                    ],
                    "tipos": [
                        "centro",
                        "entero",
                        "entero",
                        "decimal",
                        "porcentaje",
                        "entero",
                        "porcentaje",
                    ],
                    "filas": [
                        [
                            x["anio"],
                            x["meses"],
                            x["denuncias"],
                            x["prom_mensual"],
                            x["var_anual"] or 0.0,
                            x["ene_jul"],
                            x["var_ene_jul"] or 0.0,
                        ]
                        for x in r["tabla_anual"]
                    ],
                    "totales": [
                        "Total",
                        sum(x["meses"] for x in r["tabla_anual"]),
                        tot_d,
                        tot_d / max(1, sum(x["meses"] for x in r["tabla_anual"])),
                        0.0,
                        sum(x["ene_jul"] for x in r["tabla_anual"]),
                        0.0,
                    ],
                },
                {
                    "nombre": "Crecimiento_Modalidades",
                    "columnas": ["Modalidad", "2018", "2025", "Variación %"],
                    "tipos": ["texto", "entero", "entero", "porcentaje"],
                    "filas": [
                        [x["modalidad"], x["v2018"], x["v2025"], x["var_pct"]]
                        for x in r["crecimiento_modalidades"]
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "analisis_territorial":
        r = analitica.resumen_analisis_territorial(datos, filtros)
        k = r["kpis"]
        return {
            "titulo": "Análisis Territorial y Mapa Geográfico",
            "filtros_texto": ftxt,
            "kpis": [
                ("Total Denuncias", formatear_entero(k["total_denuncias"]), "#1E5B34"),
                ("Regiones Activas", str(k["regiones_activas"]), "#171717"),
                ("Provincias Activas", str(k["provincias_activas"]), "#171717"),
                (
                    "Distritos Activos",
                    formatear_entero(k["distritos_activos"]),
                    "#171717",
                ),
                (
                    "Concentración Top 3",
                    formatear_pct(k["top3_concentracion"]),
                    "#D97706",
                ),
                ("Región Líder", k["region_lider"], "#1E5B34"),
            ],
            "graficos": [
                {
                    "titulo": "Top 12 Regiones por Denuncias",
                    "tipo": "barra_h",
                    "categorias": [x["region"] for x in r["regiones"][:12][::-1]],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [x["denuncias"] for x in r["regiones"][:12][::-1]],
                        }
                    ],
                },
                {
                    "titulo": "Top 15 Provincias",
                    "tipo": "barra_h",
                    "categorias": r["top_provincias"]["categorias"],
                    "series": [
                        {"nombre": "Denuncias", "datos": r["top_provincias"]["valores"]}
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Resumen_Regiones",
                    "columnas": [
                        "Región",
                        "Denuncias",
                        "% Total",
                        "Prom. Mensual",
                        "Provincias",
                        "Distritos",
                        "Modalidad Principal",
                    ],
                    "tipos": [
                        "texto",
                        "entero",
                        "porcentaje",
                        "decimal",
                        "entero",
                        "entero",
                        "texto",
                    ],
                    "filas": [
                        [
                            x["region"],
                            x["denuncias"],
                            x["participacion"],
                            x["prom_mensual"],
                            x["provincias"],
                            x["distritos"],
                            x["modalidad_top"],
                        ]
                        for x in r["regiones"]
                    ],
                    "totales": [
                        "Total",
                        k["total_denuncias"],
                        100.0 if k["total_denuncias"] else 0.0,
                        0.0,
                        k["provincias_activas"],
                        k["distritos_activos"],
                        "",
                    ],
                },
                {
                    "nombre": "Top_15_Provincias",
                    "columnas": ["Provincia", "Denuncias"],
                    "tipos": ["texto", "entero"],
                    "filas": [
                        [c, v]
                        for c, v in zip(
                            r["top_provincias"]["categorias"][::-1],
                            r["top_provincias"]["valores"][::-1],
                        )
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "jerarquia_geografica":
        r = analitica.resumen_jerarquia_geografica(datos, filtros)
        t = r["totales"]
        filas = []
        for reg in r["matriz"]:
            filas.append(
                [
                    reg["region"],
                    "(Región)",
                    reg["denuncias"],
                    reg["participacion"],
                    reg["prom_mensual"],
                    reg["distritos_count"],
                ]
            )
            for p in reg["provincias"]:
                filas.append(
                    [
                        reg["region"],
                        p["provincia"],
                        p["denuncias"],
                        p["participacion"],
                        p["prom_mensual"],
                        p["distritos_count"],
                    ]
                )
        return {
            "titulo": "Matriz Jerárquica: Región -> Provincia -> Distrito",
            "filtros_texto": ftxt,
            "kpis": [
                ("Total Denuncias", formatear_entero(t["denuncias"]), "#1E5B34"),
                ("Promedio Mensual", formatear_decimal(t["prom_mensual"]), "#171717"),
                ("Regiones", str(t["regiones"]), "#171717"),
                ("Distritos", formatear_entero(t["distritos"]), "#171717"),
            ],
            "graficos": [
                {
                    "titulo": "Top 15 Distritos del Perú",
                    "tipo": "barra_h",
                    "categorias": r["top_distritos"]["categorias"],
                    "series": [
                        {"nombre": "Denuncias", "datos": r["top_distritos"]["valores"]}
                    ],
                },
                {
                    "titulo": "Denuncias por Región (Top 10)",
                    "tipo": "barra",
                    "categorias": [x["name"] for x in r["treemap_regiones"][:10]],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [x["value"] for x in r["treemap_regiones"][:10]],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Matriz_Region_Provincia",
                    "columnas": [
                        "Región",
                        "Provincia",
                        "Denuncias",
                        "% Total",
                        "Prom. Mensual",
                        "Distritos",
                    ],
                    "tipos": [
                        "texto",
                        "texto",
                        "entero",
                        "porcentaje",
                        "decimal",
                        "entero",
                    ],
                    "filas": filas,
                    "totales": [
                        "Total",
                        "",
                        t["denuncias"],
                        100.0 if t["denuncias"] else 0.0,
                        t["prom_mensual"],
                        t["distritos"],
                    ],
                },
                {
                    "nombre": "Top_15_Distritos",
                    "columnas": ["Distrito", "Denuncias"],
                    "tipos": ["texto", "entero"],
                    "filas": [
                        [c, v]
                        for c, v in zip(
                            r["top_distritos"]["categorias"][::-1],
                            r["top_distritos"]["valores"][::-1],
                        )
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "modalidades_delitos":
        r = analitica.resumen_modalidades_delitos(datos, filtros)
        tot_m = sum(x["total"] for x in r["tabla_comparativa"])
        return {
            "titulo": "Modalidades Delictivas y Participación Territorial",
            "filtros_texto": ftxt,
            "kpis": [
                ("Modalidades Evaluadas", str(len(r["tabla_comparativa"])), "#171717"),
                ("Total Denuncias", formatear_entero(tot_m), "#1E5B34"),
            ],
            "graficos": [
                {
                    "titulo": "Participación Anual por Modalidad (%)",
                    "tipo": "barra",
                    "categorias": r["apilado_anual"]["anios"],
                    "series": [
                        {"nombre": s["name"], "datos": s["data"]}
                        for s in r["apilado_anual"]["series"][:4]
                    ],
                },
                {
                    "titulo": "Top Regiones en Extorsión",
                    "tipo": "barra_h",
                    "categorias": r["extorsion_regiones"]["categorias"],
                    "series": [
                        {
                            "nombre": "Denuncias Extorsión",
                            "datos": r["extorsion_regiones"]["valores"],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Comparativa_Modalidades",
                    "columnas": [
                        "Modalidad",
                        "Total",
                        "%",
                        "2018",
                        "2020",
                        "2023",
                        "2025",
                        "2026 (Ene-Jul)",
                    ],
                    "tipos": [
                        "texto",
                        "entero",
                        "porcentaje",
                        "entero",
                        "entero",
                        "entero",
                        "entero",
                        "entero",
                    ],
                    "filas": [
                        [
                            x["modalidad"],
                            x["total"],
                            x["participacion"],
                            x["y2018"],
                            x["y2020"],
                            x["y2023"],
                            x["y2025"],
                            x["y2026"],
                        ]
                        for x in r["tabla_comparativa"]
                    ],
                    "totales": [
                        "Total",
                        tot_m,
                        100.0 if tot_m else 0.0,
                        sum(x["y2018"] for x in r["tabla_comparativa"]),
                        sum(x["y2020"] for x in r["tabla_comparativa"]),
                        sum(x["y2023"] for x in r["tabla_comparativa"]),
                        sum(x["y2025"] for x in r["tabla_comparativa"]),
                        sum(x["y2026"] for x in r["tabla_comparativa"]),
                    ],
                },
                {
                    "nombre": "Top_Regiones_Extorsion",
                    "columnas": ["Región", "Denuncias Extorsión", "% en Región"],
                    "tipos": ["texto", "entero", "porcentaje"],
                    "filas": [
                        [c, v, p]
                        for c, v, p in zip(
                            r["extorsion_regiones"]["categorias"][::-1],
                            r["extorsion_regiones"]["valores"][::-1],
                            r["extorsion_regiones"]["pcts"][::-1],
                        )
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "estacionalidad_olap":
        r = analitica.resumen_estacionalidad_olap(datos, filtros)
        piv = r["olap_pivot"]
        est = r["estacionalidad"]
        filas_est = []
        for y_i, mod_nom in enumerate(est["y"]):
            vals_m = [0.0] * 12
            for pt in est["data"]:
                if pt[1] == y_i:
                    vals_m[pt[0]] = pt[2]
            filas_est.append([mod_nom] + vals_m)

        return {
            "titulo": "Estacionalidad Mensual (Índice 100) y Explorador OLAP",
            "filtros_texto": ftxt,
            "kpis": [
                (
                    "Gran Total Cubo OLAP",
                    formatear_entero(piv["gran_total"]),
                    "#1E5B34",
                ),
                ("Años en Matriz Pivot", str(len(piv["anios"])), "#171717"),
            ],
            "graficos": [
                {
                    "titulo": "OLAP Roll-Up por Departamento (Top 10)",
                    "tipo": "barra_h",
                    "categorias": r["olap_rollup_depto"]["categorias"],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": r["olap_rollup_depto"]["valores"],
                        }
                    ],
                },
                {
                    "titulo": "Denuncias por Año (Pivot OLAP)",
                    "tipo": "linea",
                    "categorias": piv["anios"],
                    "series": [
                        {
                            "nombre": "Total Anual",
                            "datos": [piv["totales_col"][a] for a in piv["anios"]],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "OLAP_Pivot_Modalidad_Anio",
                    "columnas": ["Modalidad"] + piv["anios"] + ["Total"],
                    "tipos": ["texto"] + ["entero"] * (len(piv["anios"]) + 1),
                    "filas": [
                        [f["modalidad"]]
                        + [f["valores"][a] for a in piv["anios"]]
                        + [f["total"]]
                        for f in piv["filas"]
                    ],
                    "totales": ["Total"]
                    + [piv["totales_col"][a] for a in piv["anios"]]
                    + [piv["gran_total"]],
                },
                {
                    "nombre": "Indice_Estacionalidad_100",
                    "columnas": ["Modalidad"] + est["x"],
                    "tipos": ["texto"] + ["decimal"] * 12,
                    "filas": filas_est,
                    "totales": None,
                },
                {
                    "nombre": "OLAP_DrillDown_Trim_Mes",
                    "columnas": ["Trimestre", "Mes", "Denuncias"],
                    "tipos": ["centro", "texto", "entero"],
                    "filas": [
                        [d["trimestre"], d["mes"], d["denuncias"]]
                        for d in r["olap_drill_trimestre_mes"]
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "indicadores_dax_logica":
        r = analitica.resumen_dax_indicadores(datos, filtros)
        k = r["kpis"]
        return {
            "titulo": "Indicadores DAX: Lógica, Participación y Texto",
            "filtros_texto": ftxt,
            "kpis": [
                (
                    "COUNTROWS(FACT_DENUNCIAS)",
                    formatear_entero(k["countrows"]),
                    "#171717",
                ),
                ("Denuncias (SUM)", formatear_entero(k["total_denuncias"]), "#1E5B34"),
                (
                    "Focos >= 50 (CALCULATE+FILTER)",
                    formatear_entero(k["foco_alto"]),
                    "#1E5B34",
                ),
                ("Total Formateado (FORMAT)", k["total_formateado"], "#171717"),
                (
                    "Promedio Mensual (DIVIDE)",
                    formatear_decimal(k["promedio_mensual"]),
                    "#171717",
                ),
                ("Var % Anual", formatear_pct(k["var_anual_pct"]), "#D97706"),
            ],
            "graficos": [
                {
                    "titulo": "Patrimonio en Zonas Críticas (Operador &&)",
                    "tipo": "dona",
                    "categorias": [x["name"] for x in r["logica_and"]],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [x["value"] for x in r["logica_and"]],
                        }
                    ],
                },
                {
                    "titulo": "Alto Impacto (Operador ||)",
                    "tipo": "barra_h",
                    "categorias": r["logica_or"]["categorias"],
                    "series": [
                        {"nombre": "Denuncias", "datos": r["logica_or"]["valores"]}
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Matriz_DAX_Regiones",
                    "columnas": [
                        "Región",
                        "Total Denuncias",
                        f"Primer Año ({k['anio_min']})",
                        f"Últ. Completo ({k['anio_ult_comp']})",
                    ],
                    "tipos": ["texto", "entero", "entero", "entero"],
                    "filas": [
                        [
                            m["region"],
                            m["denuncias"],
                            m["primer_anio"],
                            m["ultimo_anio"],
                        ]
                        for m in r["matriz"]
                    ],
                    "totales": [
                        "Total",
                        sum(m["denuncias"] for m in r["matriz"]),
                        sum(m["primer_anio"] for m in r["matriz"]),
                        sum(m["ultimo_anio"] for m in r["matriz"]),
                    ],
                },
                {
                    "nombre": "Operadores_Logicos_DAX",
                    "columnas": ["Indicador DAX", "Categoría", "Denuncias"],
                    "tipos": ["texto", "texto", "entero"],
                    "filas": [
                        ["Operador &&", x["name"], x["value"]] for x in r["logica_and"]
                    ]
                    + [
                        ["Operador ||", c, v]
                        for c, v in zip(
                            r["logica_or"]["categorias"], r["logica_or"]["valores"]
                        )
                    ],
                    "totales": None,
                },
            ],
        }

    if vista == "indicadores_dax_tiempo":
        r = analitica.resumen_dax_tiempo(datos, filtros)
        k = r["kpis"]
        cont_q = {1: 0, 2: 0, 3: 0, 4: 0}
        for f in r["filas"]:
            cont_q[f["trimestre"]] = cont_q.get(f["trimestre"], 0) + f["denuncias"]
        return {
            "titulo": "Calendario DAX: Fecha y Cobertura Temporal (DIM_TIEMPO)",
            "filtros_texto": ftxt,
            "kpis": [
                ("Fecha/Hora Local (NOW)", k["now"], "#171717"),
                ("Fecha/Hora UTC (UTCNOW)", k["utcnow"], "#171717"),
                ("Rango Años (DATEDIFF)", f"{k['rango_anios']} años", "#1E5B34"),
                (
                    "Años Exactos (YEARFRAC)",
                    formatear_decimal(k["anios_exactos"]),
                    "#171717",
                ),
                ("Total Meses", str(k["total_meses"]), "#171717"),
                ("Meses en Años Completos", str(k["meses_completos"]), "#D97706"),
            ],
            "graficos": [
                {
                    "titulo": "Denuncias Últimos 24 Meses",
                    "tipo": "linea",
                    "categorias": [f["periodo"] for f in r["filas"][-24:]],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [f["denuncias"] for f in r["filas"][-24:]],
                        }
                    ],
                },
                {
                    "titulo": "Denuncias por Trimestre (QUARTER)",
                    "tipo": "barra",
                    "categorias": ["Q1", "Q2", "Q3", "Q4"],
                    "series": [
                        {
                            "nombre": "Denuncias",
                            "datos": [cont_q[q] for q in (1, 2, 3, 4)],
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "DIM_TIEMPO_DAX",
                    "columnas": [
                        "Periodo",
                        "Fecha",
                        "Día Sem.",
                        "Semestre Sig.",
                        "Fin de Mes",
                        "Trim.",
                        "Completo",
                        "Denuncias",
                    ],
                    "tipos": [
                        "centro",
                        "centro",
                        "entero",
                        "centro",
                        "centro",
                        "entero",
                        "entero",
                        "entero",
                    ],
                    "filas": [
                        [
                            f["periodo"],
                            f["fecha"],
                            f["dia_semana"],
                            f["semestre_sig"],
                            f["fin_mes"],
                            f["trimestre"],
                            f["anio_completo"],
                            f["denuncias"],
                        ]
                        for f in r["filas"]
                    ],
                    "totales": [
                        "Total",
                        "",
                        len(r["filas"]),
                        "",
                        "",
                        "",
                        k["meses_completos"],
                        sum(f["denuncias"] for f in r["filas"]),
                    ],
                },
            ],
        }

    if vista == "anomalias_tendencias":
        anom = modelos["anomalias"]
        evs = anom["eventos"]
        reg_f = filtros.get("region")
        mod_f = filtros.get("modalidad")
        tipo_f = filtros.get("tipo")
        if reg_f and reg_f != "TODAS":
            evs = [e for e in evs if e["region"] == reg_f]
        if mod_f and mod_f != "TODAS":
            evs = [e for e in evs if e["modalidad"] == mod_f]
        if tipo_f and tipo_f != "TODOS":
            evs = [e for e in evs if e["tipo"] == tipo_f]

        por_mes = {}
        for e in evs:
            por_mes[e["fecha"]] = por_mes.get(e["fecha"], 0) + 1
        meses_ord = sorted(por_mes.keys())
        return {
            "titulo": "Detección de Anomalías Espacio-Temporales (Consenso 4 Métodos)",
            "filtros_texto": ftxt,
            "kpis": [
                (
                    "Consenso (>= 3 de 4)",
                    str(anom["conteos"]["Consenso_3_de_4"]),
                    "#C8102E",
                ),
                ("Eventos Filtrados", str(len(evs)), "#1E5B34"),
                ("MAD Z-Score Robusto", str(anom["conteos"]["MAD_Robusto"]), "#171717"),
                (
                    "Isolation Forest",
                    str(anom["conteos"]["IsolationForest"]),
                    "#171717",
                ),
                ("Local Outlier Factor", str(anom["conteos"]["LOF"]), "#171717"),
                ("One-Class SVM", str(anom["conteos"]["OneClassSVM"]), "#171717"),
            ],
            "graficos": [
                {
                    "titulo": "Anomalías de Consenso por Mes",
                    "tipo": "barra",
                    "categorias": meses_ord[-24:],
                    "series": [
                        {
                            "nombre": "Eventos",
                            "datos": [por_mes[m] for m in meses_ord[-24:]],
                        }
                    ],
                },
                {
                    "titulo": "Anomalías Detectadas por Algoritmo",
                    "tipo": "barra",
                    "categorias": list(anom["conteos"].keys()),
                    "series": [
                        {
                            "nombre": "Detecciones",
                            "datos": list(anom["conteos"].values()),
                        }
                    ],
                },
            ],
            "tablas": [
                {
                    "nombre": "Eventos_Anomalos_Consenso",
                    "columnas": [
                        "Fecha",
                        "Región",
                        "Modalidad",
                        "Cantidad",
                        "Media 12m",
                        "Z-Local",
                        "Tipo",
                        "Votos",
                    ],
                    "tipos": [
                        "centro",
                        "texto",
                        "texto",
                        "entero",
                        "decimal",
                        "decimal",
                        "texto",
                        "entero",
                    ],
                    "filas": [
                        [
                            e["fecha"],
                            e["region"],
                            e["modalidad"],
                            e["cantidad"],
                            e["media_12m"],
                            e["z_local"],
                            e["tipo"],
                            e["votos"],
                        ]
                        for e in evs
                    ],
                    "totales": None,
                },
            ],
        }

    met = modelos["metricas"]
    ubigeo_sim = filtros.get("ubigeo") or "150101"
    mod_sim = filtros.get("modalidad") or "Extorsión"
    anio_sim = int(filtros.get("anio") or 2026)
    mes_sim = int(filtros.get("mes") or 8)
    prev_sim = filtros.get("denuncias_mes_previo")
    try:
        pred_dist = aprendizaje.predecir_distrito(
            modelos,
            datos,
            {
                "ubigeo": ubigeo_sim,
                "modalidad": mod_sim,
                "anio": anio_sim,
                "mes": mes_sim,
                "denuncias_mes_previo": prev_sim,
            },
        )
    except Exception:
        pred_dist = None

    pron_reg = filtros.get("pron_region") or "TODAS"
    pron_mod = filtros.get("pron_modalidad") or "TODAS"
    pron_h = int(filtros.get("pron_horizonte") or 6)
    pron = aprendizaje.pronosticar_serie(
        datos, region=pron_reg, modalidad=pron_mod, horizonte=pron_h
    )

    cl_nivel = filtros.get("cl_nivel") or "regiones"
    cl_data = modelos["clustering"][
        "provincias" if cl_nivel == "provincias" else "regiones"
    ]

    kpis_ml = [
        (
            "Pronóstico Serie (MAPE)",
            f"{pron['mape_backtest']}% ({pron['modelo']})",
            "#1E5B34",
        ),
        (
            "Regresión LightGBM R2",
            f"{met['demanda_distrital']['r2']} (MAE {met['demanda_distrital']['mae']})",
            "#1E5B34",
        ),
        (
            "Alerta Pico LightGBM AUC",
            f"{met['alerta_pico']['roc_auc']} (Recall {met['alerta_pico']['recall']}%)",
            "#D97706",
        ),
        (
            "Clustering Silueta",
            str(cl_data["silhouette"][str(cl_data["k_optimo"])]),
            "#171717",
        ),
    ]
    tablas_ml = []
    if pred_dist:
        u = pred_dist["ubicacion"]
        p = pred_dist["predicciones"]
        c = pred_dist["contexto_historico"]
        kpis_ml.insert(
            0,
            (
                f"Simulador ({u['distrito']} - {mod_sim})",
                f"{p['denuncias_estimadas']} den. | Pico {p['prob_alerta_pico']}% ({p['nivel_riesgo']})",
                "#1E5B34",
            ),
        )
        tablas_ml.append(
            {
                "nombre": "Simulador_Distrital_LightGBM",
                "columnas": ["Parámetro / Resultado", "Valor"],
                "tipos": ["texto", "texto"],
                "filas": [
                    [
                        "Ubicación",
                        f"{u['distrito']} ({u['provincia']} / {u['region']})",
                    ],
                    [
                        "Modalidad / Periodo",
                        f"{mod_sim} - {anio_sim}-{str(mes_sim).zfill(2)}",
                    ],
                    ["Denuncias Esperadas (LightGBM)", str(p["denuncias_estimadas"])],
                    [
                        "Probabilidad Alerta Pico (>= +30%)",
                        f"{p['prob_alerta_pico']}% ({p['nivel_riesgo']})",
                    ],
                    [
                        "Mes Previo Usado / Prom. 6m / Prom. 12m",
                        f"{c['lag_1_usado']} / {c['promedio_6m']} / {c['promedio_12m']}",
                    ],
                ],
                "totales": None,
            }
        )

    tablas_ml.extend(
        [
            {
                "nombre": "Pronostico_Serie",
                "columnas": ["Mes", "Pronóstico", "Mínimo 95%", "Máximo 95%"],
                "tipos": ["centro", "decimal", "decimal", "decimal"],
                "filas": [
                    [x["fecha"], x["pronostico"], x["min95"], x["max95"]]
                    for x in pron["proyeccion"]
                ],
                "totales": [
                    "Total Horizonte",
                    sum(x["pronostico"] for x in pron["proyeccion"]),
                    sum(x["min95"] for x in pron["proyeccion"]),
                    sum(x["max95"] for x in pron["proyeccion"]),
                ],
            },
            {
                "nombre": f"Clustering_{cl_nivel.title()}",
                "columnas": [
                    "Territorio",
                    "Perfil K-Means",
                    "Denuncias",
                    "Violencia %",
                    "Hurto %",
                    "Robo %",
                    "Extorsión %",
                ],
                "tipos": [
                    "texto",
                    "texto",
                    "entero",
                    "decimal",
                    "decimal",
                    "decimal",
                    "decimal",
                ],
                "filas": [
                    [
                        x["territorio"],
                        x["perfil"],
                        x["total_denuncias"],
                        x["violencia_pct"],
                        x["hurto_pct"],
                        x["robo_pct"],
                        x["extorsion_pct"],
                    ]
                    for x in cl_data["puntos"]
                ],
                "totales": None,
            },
            {
                "nombre": "Metricas_Modelos",
                "columnas": ["Tarea", "Algoritmo Ganador", "Métrica Clave"],
                "tipos": ["texto", "texto", "texto"],
                "filas": [
                    [
                        "Pronóstico Nacional",
                        met["pronostico_nacional"]["algoritmo"],
                        f"MAPE {met['pronostico_nacional']['mape_backtest']}%",
                    ],
                    [
                        met["demanda_distrital"]["nombre"],
                        met["demanda_distrital"]["algoritmo"],
                        f"R2 {met['demanda_distrital']['r2']} - MAE {met['demanda_distrital']['mae']}",
                    ],
                    [
                        met["alerta_pico"]["nombre"],
                        met["alerta_pico"]["algoritmo"],
                        f"ROC-AUC {met['alerta_pico']['roc_auc']} - Recall {met['alerta_pico']['recall']}%",
                    ],
                    [
                        "Anomalías Espacio-Temporales",
                        "MAD + IF + LOF + OneClassSVM",
                        f"{met['anomalias']['Consenso_3_de_4']} eventos consenso",
                    ],
                    [
                        "Clustering Regiones / Provincias",
                        "K-Means + PCA",
                        f"Silueta {met['clustering_regiones']['silhouette']} / {met['clustering_provincias']['silhouette']}",
                    ],
                ],
                "totales": None,
            },
        ]
    )

    return {
        "titulo": "Analítica Predictiva y Machine Learning - SIDPOL",
        "filtros_texto": f"Pronóstico: {pron_reg} / {pron_mod} ({pron_h}m) | Clustering: {cl_nivel}",
        "kpis": kpis_ml,
        "graficos": [
            {
                "titulo": f"Pronóstico ({pron_reg} - {pron_mod})",
                "tipo": "linea",
                "categorias": [x["fecha"] for x in pron["proyeccion"]],
                "series": [
                    {
                        "nombre": "Pronóstico",
                        "datos": [x["pronostico"] for x in pron["proyeccion"]],
                    }
                ],
            },
            {
                "titulo": "Top 10 Territorios en Clustering",
                "tipo": "barra_h",
                "categorias": [
                    x["territorio"][:22]
                    for x in sorted(
                        cl_data["puntos"],
                        key=lambda z: z["total_denuncias"],
                        reverse=True,
                    )[:10][::-1]
                ],
                "series": [
                    {
                        "nombre": "Denuncias",
                        "datos": [
                            x["total_denuncias"]
                            for x in sorted(
                                cl_data["puntos"],
                                key=lambda z: z["total_denuncias"],
                                reverse=True,
                            )[:10][::-1]
                        ],
                    }
                ],
            },
        ],
        "tablas": tablas_ml,
    }


def _parsear_filtros_query(query_str: str) -> dict:
    qs = urllib.parse.parse_qs(query_str)
    res = {}
    if "anio_desde" in qs:
        res["anio_desde"] = int(qs["anio_desde"][0])
    if "anio_hasta" in qs:
        res["anio_hasta"] = int(qs["anio_hasta"][0])
    for k in ("anios", "trimestres", "dias_semana"):
        if k in qs:
            res[k] = [int(v) for v in qs[k]]
    for k in (
        "meses",
        "regiones",
        "departamentos",
        "provincias",
        "distritos",
        "grupos",
        "modalidades",
    ):
        if k in qs:
            res[k] = qs[k]
    return res


def _encontrar_opera() -> str:
    if os.name != "nt":
        return ""
    import winreg
    candidatos = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Opera" / "opera.exe",
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Programs"
        / "Opera GX"
        / "opera.exe",
        Path(r"C:\Program Files\Opera\opera.exe"),
        Path(r"C:\Program Files (x86)\Opera\opera.exe"),
    ]
    for c in candidatos:
        if c.exists():
            return str(c)
    for root_k in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(
                root_k, r"Software\Microsoft\Windows\CurrentVersion\App Paths\opera.exe"
            ) as k:
                val, _ = winreg.QueryValueEx(k, None)
                if val and Path(val).exists():
                    return val
        except OSError:
            pass
    return ""


def _generar_pdf_playwright(
    vista: str, datos: dict, modelos: dict, filtros: dict
) -> bytes:
    from playwright.sync_api import sync_playwright

    archivo_html, _ = MAPA_PLANTILLAS.get(vista, MAPA_PLANTILLAS["resumen_general"])
    ruta_html = config.FRONTEND_DIR / archivo_html
    if not ruta_html.exists():
        raise FileNotFoundError(f"No existe plantilla: {ruta_html}")

    html_base = ruta_html.read_text(encoding="utf-8")
    cfg_json = json.dumps(
        {"vista": vista, "filtros": filtros or {}}, ensure_ascii=False
    )
    script_pdf = f'<script>window.__PDF_CONFIG__ = {cfg_json};</script>\n  <script src="./assets/js/comun.js"></script>'
    html_render = html_base.replace(
        '<script src="./assets/js/comun.js"></script>', script_pdf
    )

    def manejar_ruta(route):
        url = route.request.url
        parsed = urllib.parse.urlparse(url)
        if parsed.netloc != "app.local":
            route.continue_()
            return
        ruta = parsed.path

        if ruta == f"/{archivo_html}" or ruta == "/":
            route.fulfill(
                status=200,
                content_type="text/html; charset=utf-8",
                body=html_render.encode("utf-8"),
            )
            return

        if ruta == "/config.js":
            body = b'window.SIDPOL_CONFIG = { API_BASE: "" };'
            route.fulfill(
                status=200,
                content_type="application/javascript; charset=utf-8",
                body=body,
            )
            return

        if ruta.startswith("/assets/"):
            archivo = config.FRONTEND_DIR / ruta.lstrip("/")
            if archivo.exists() and archivo.is_file():
                tipo = (
                    mimetypes.guess_type(str(archivo))[0] or "application/octet-stream"
                )
                route.fulfill(status=200, content_type=tipo, body=archivo.read_bytes())
                return
            route.fulfill(status=404, body=b"")
            return

        if ruta == "/api/filtros":
            cuerpo = json.dumps(
                analitica.obtener_opciones_filtros(datos), ensure_ascii=False
            ).encode("utf-8")
            route.fulfill(status=200, content_type="application/json", body=cuerpo)
            return

        qs = urllib.parse.parse_qs(parsed.query)
        f_api = _parsear_filtros_query(parsed.query)
        mapa_api = {
            "/api/resumen-general": analitica.resumen_general,
            "/api/tendencia-evolucion": analitica.resumen_tendencia_evolucion,
            "/api/analisis-territorial": analitica.resumen_analisis_territorial,
            "/api/jerarquia-geografica": analitica.resumen_jerarquia_geografica,
            "/api/modalidades-delitos": analitica.resumen_modalidades_delitos,
            "/api/estacionalidad-olap": analitica.resumen_estacionalidad_olap,
            "/api/dax-indicadores": analitica.resumen_dax_indicadores,
            "/api/dax-tiempo": analitica.resumen_dax_tiempo,
        }
        if ruta in mapa_api:
            cuerpo = json.dumps(
                mapa_api[ruta](datos, f_api), ensure_ascii=False
            ).encode("utf-8")
            route.fulfill(status=200, content_type="application/json", body=cuerpo)
            return

        if ruta == "/api/ml/resumen":
            res = {
                "metricas": modelos["metricas"],
                "pronostico_nacional": modelos["pronostico_nacional"],
                "clustering": modelos["clustering"],
                "anomalias_conteos": modelos["anomalias"]["conteos"],
            }
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(res, ensure_ascii=False).encode("utf-8"),
            )
            return

        if ruta == "/api/ml/pronostico":
            pl = json.loads(route.request.post_data or "{}")
            res = aprendizaje.pronosticar_serie(
                datos,
                region=pl.get("region", "TODAS"),
                modalidad=pl.get("modalidad", "TODAS"),
                horizonte=int(pl.get("horizonte", 6)),
            )
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(res, ensure_ascii=False).encode("utf-8"),
            )
            return

        if ruta == "/api/ml/predecir-distrito":
            pl = json.loads(route.request.post_data or "{}")
            res = aprendizaje.predecir_distrito(modelos, datos, pl)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(res, ensure_ascii=False).encode("utf-8"),
            )
            return

        if ruta == "/api/ml/anomalias":
            anom = modelos["anomalias"]
            evs = anom["eventos"]
            reg = qs.get("region", ["TODAS"])[0]
            mod = qs.get("modalidad", ["TODAS"])[0]
            tipo = qs.get("tipo", ["TODOS"])[0]
            if reg != "TODAS":
                evs = [e for e in evs if e["region"] == reg]
            if mod != "TODAS":
                evs = [e for e in evs if e["modalidad"] == mod]
            if tipo != "TODOS":
                evs = [e for e in evs if e["tipo"] == tipo]
            pm = {}
            for e in evs:
                pm[e["fecha"]] = pm.get(e["fecha"], 0) + 1
            m_ord = sorted(pm.keys())
            res = {
                "conteos": anom["conteos"],
                "total_filtrado": len(evs),
                "por_mes": {"categorias": m_ord, "valores": [pm[m] for m in m_ord]},
                "eventos": evs[:150],
            }
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(res, ensure_ascii=False).encode("utf-8"),
            )
            return

        if ruta == "/api/ml/clustering":
            nivel = qs.get("nivel", ["regiones"])[0]
            res = modelos["clustering"][
                "provincias" if nivel == "provincias" else "regiones"
            ]
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(res, ensure_ascii=False).encode("utf-8"),
            )
            return

        route.fulfill(status=404, body=b"{}")

    ancho_pdf = 1366
    with sync_playwright() as pw:
        navegador = None
        for canal in ("msedge", "chrome"):
            try:
                navegador = pw.chromium.launch(channel=canal, headless=True)
                break
            except Exception:
                continue
        if navegador is None:
            try:
                navegador = pw.chromium.launch(headless=True)
            except Exception:
                opera = _encontrar_opera()
                if not opera:
                    raise RuntimeError(
                        "No hay navegador disponible para PDF Playwright"
                    )
                navegador = pw.chromium.launch(executable_path=opera, headless=True)

        contexto = navegador.new_context(viewport={"width": ancho_pdf, "height": 900})
        contexto.add_init_script("""
            localStorage.setItem('sidpol_token', 'pdf_token');
            localStorage.setItem('sidpol_usuario', JSON.stringify({id: 1, usuario: 'exportador', rol: 'usuario'}));
            localStorage.setItem('sidpol_tema_oscuro', '0');
        """)
        pagina = contexto.new_page()
        pagina.route("**/*", manejar_ruta)
        pagina.goto(
            f"http://app.local/{archivo_html}",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        try:
            pagina.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        pagina.wait_for_function(
            "() => { const ov = document.getElementById('overlay_cargando'); return !ov || ov.classList.contains('hidden'); }",
            timeout=20000,
        )
        pagina.evaluate("""() => {
            document.querySelectorAll('thead, tfoot').forEach((el) => {
                el.classList.remove('sticky');
                el.style.setProperty('position', 'static', 'important');
            });
            document.querySelectorAll('[class*="max-h-"]').forEach((el) => {
                const tbody = el.querySelector('tbody');
                if (tbody && tbody.rows.length > 35) {
                    const totalFilas = tbody.rows.length;
                    while (tbody.rows.length > 22) {
                        tbody.deleteRow(tbody.rows.length - 1);
                    }
                    const tr = document.createElement('tr');
                    const td = document.createElement('td');
                    td.colSpan = 10;
                    td.className = 'py-2 px-3 text-center text-[11px] font-medium text-neutral-500 bg-neutral-50';
                    td.textContent = 'Mostrando 22 de ' + totalFilas + ' registros (descarga Excel o CSV para el detalle completo)';
                    tr.appendChild(td);
                    tbody.appendChild(tr);
                }
                el.style.setProperty('max-height', 'none', 'important');
                el.style.setProperty('overflow', 'visible', 'important');
            });
            document.querySelectorAll('button[id^="btn_limpiar"], button[id^="btn_exp"], button[id^="btn_con"], #btn_reentrenar_ml, form button[type="submit"]').forEach((el) => {
                el.style.setProperty('display', 'none', 'important');
            });
            window.dispatchEvent(new Event('resize'));
        }""")
        pagina.wait_for_timeout(1200)
        pagina.emulate_media(media="screen")
        alto_px = pagina.evaluate(
            "() => Math.ceil(Math.max(document.documentElement.scrollHeight, document.body.scrollHeight))"
        )
        alto_final = min(18000, max(760, int(alto_px) + 20))
        pdf_bytes = pagina.pdf(
            width=f"{ancho_pdf}px",
            height=f"{alto_final}px",
            print_background=True,
            margin={"top": "0px", "right": "0px", "bottom": "0px", "left": "0px"},
        )
        contexto.close()
        navegador.close()
    return pdf_bytes


def _dibujar_grafico_png(spec: dict) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(8.2, 3.0), dpi=130)
    cats = [str(c)[:22] for c in spec["categorias"][:15]]
    s0 = spec["series"][0]["datos"][:15]
    if spec["tipo"] == "linea":
        for i, s in enumerate(spec["series"]):
            ax.plot(
                cats,
                s["datos"][:15],
                marker="o",
                linewidth=2,
                color="#" + PALETA_HEX[i % len(PALETA_HEX)],
                label=s["nombre"],
            )
        if len(spec["series"]) > 1:
            ax.legend(fontsize=8)
        ax.tick_params(axis="x", rotation=35, labelsize=8)
    elif spec["tipo"] == "barra_h":
        ax.barh(cats, s0, color="#1E5B34")
        ax.tick_params(axis="y", labelsize=8)
    elif spec["tipo"] == "dona":
        ax.pie(
            s0,
            labels=cats,
            autopct="%1.1f%%",
            colors=["#" + c for c in PALETA_HEX[: len(cats)]],
            textprops={"fontsize": 8},
        )
    else:
        ax.bar(cats, s0, color="#1E5B34")
        ax.tick_params(axis="x", rotation=30, labelsize=8)
    ax.set_title(spec["titulo"], fontsize=10, fontweight="bold", color="#1E5B34")
    ax.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def _generar_pdf_reportlab(
    vista: str, datos: dict, modelos: dict, filtros: dict
) -> bytes:
    paq = construir_paquete_exportacion(vista, datos, modelos, filtros)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm,
    )
    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "Tit",
        parent=styles["Title"],
        fontSize=14,
        textColor=colors.HexColor("#1E5B34"),
        spaceAfter=4,
    )
    st_sub = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=8,
    )
    st_h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#1E5B34"),
        spaceBefore=8,
        spaceAfter=4,
    )

    elems = [
        Paragraph(f"PNP SIDPOL - UNCP - FIS | {paq['titulo']}", st_titulo),
        Paragraph(
            f"Filtros: {paq['filtros_texto']}  |  Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            st_sub,
        ),
    ]
    kpi_rows = [["Indicador", "Valor"]] + [[k, v] for k, v, _ in paq["kpis"]]
    tk = Table(kpi_rows, colWidths=[9 * cm, 9 * cm])
    tk.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E5B34")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F9FAFB")],
                ),
            ]
        )
    )
    elems.append(tk)
    elems.append(Spacer(1, 0.35 * cm))
    if paq["graficos"]:
        elems.append(
            RLImage(
                _dibujar_grafico_png(paq["graficos"][0]), width=21 * cm, height=7.6 * cm
            )
        )
        elems.append(Spacer(1, 0.3 * cm))

    for tbl in paq["tablas"]:
        elems.append(Paragraph(tbl["nombre"].replace("_", " "), st_h2))
        data_t = [tbl["columnas"]]
        for row in tbl["filas"][:60]:
            data_t.append(
                [
                    formatear_celda_texto(val, tipo)
                    for val, tipo in zip(row, tbl["tipos"])
                ]
            )
        if tbl.get("totales"):
            data_t.append(
                [
                    formatear_celda_texto(val, tipo)
                    for val, tipo in zip(tbl["totales"], tbl["tipos"])
                ]
            )
        t_obj = Table(data_t, repeatRows=1)
        t_obj.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2A24")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#F8F5EA")],
                    ),
                ]
            )
        )
        elems.append(t_obj)
    doc.build(elems)
    buf.seek(0)
    return buf.getvalue()


def generar_pdf(vista: str, datos: dict, modelos: dict, filtros: dict) -> tuple:
    try:
        pdf_bytes = _generar_pdf_playwright(vista, datos, modelos, filtros)
        return pdf_bytes, f"SIDPOL_{vista}.pdf"
    except Exception:
        return (
            _generar_pdf_reportlab(vista, datos, modelos, filtros),
            f"SIDPOL_{vista}.pdf",
        )


def formatear_celda_texto(valor, tipo: str) -> str:
    if tipo == "entero":
        return formatear_entero(valor)
    if tipo == "decimal":
        return formatear_decimal(valor, 2)
    if tipo == "porcentaje":
        return formatear_pct(valor)
    return str(valor)


def crear_grafico_excel(spec: dict, hoja_datos, max_filas: int):
    if max_filas < 1 or not spec["series"]:
        return None
    n_ser = len(spec["series"])
    if spec["tipo"] == "linea":
        ch = LineChart()
        ch.varyColors = False
    elif spec["tipo"] == "dona":
        ch = DoughnutChart()
        ch.holeSize = 55
        ch.varyColors = True
    elif spec["tipo"] == "barra_h":
        ch = BarChart()
        ch.type = "bar"
        ch.varyColors = False
    else:
        ch = BarChart()
        ch.type = "col"
        ch.varyColors = False

    ch.title = spec["titulo"]
    ch.style = 10
    ch.height = 9.8
    ch.width = 16.0
    datos_ref = Reference(
        hoja_datos, min_col=2, min_row=1, max_col=1 + n_ser, max_row=1 + max_filas
    )
    cats_ref = Reference(hoja_datos, min_col=1, min_row=2, max_row=1 + max_filas)
    ch.add_data(datos_ref, titles_from_data=True)
    ch.set_categories(cats_ref)

    if spec["tipo"] != "dona":
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.x_axis.tickLblPos = "low"
        if spec["tipo"] == "linea":
            ch.y_axis.scaling.min = 0
        if n_ser == 1:
            ch.legend = None
        else:
            ch.legend.position = "r"
            ch.legend.overlay = False
    else:
        ch.legend.position = "r"
        ch.dataLabels = DataLabelList()
        ch.dataLabels.showPercent = True
        ch.dataLabels.showVal = False
        ch.dataLabels.showCatName = False
        ch.dataLabels.showSerName = False
        ch.dataLabels.showLegendKey = False
        ch.dataLabels.showLeaderLines = True

    for idx, serie in enumerate(ch.series):
        if spec["tipo"] == "linea":
            serie.graphicalProperties.line.solidFill = PALETA_HEX[idx % len(PALETA_HEX)]
        elif spec["tipo"] != "dona":
            serie.graphicalProperties.solidFill = PALETA_HEX[idx % len(PALETA_HEX)]
    return ch


def generar_excel(vista: str, datos: dict, modelos: dict, filtros: dict) -> tuple:
    paquete = construir_paquete_exportacion(vista, datos, modelos, filtros)
    wb = Workbook()
    ws_res = wb.active
    ws_res.title = "Resumen_KPIs"
    ws_res.views.sheetView[0].showGridLines = True

    fill_pnp = PatternFill("solid", fgColor="1E5B34")
    fill_oscuro = PatternFill("solid", fgColor="171717")
    fill_crema = PatternFill("solid", fgColor="ECFCCB")
    fill_zebra = PatternFill("solid", fgColor="FAFAFA")
    borde_fino = Border(
        left=Side(style="thin", color="E5E5E5"),
        right=Side(style="thin", color="E5E5E5"),
        top=Side(style="thin", color="E5E5E5"),
        bottom=Side(style="thin", color="E5E5E5"),
    )

    ws_res.merge_cells("A1:L1")
    ws_res["A1"] = f"PNP SIDPOL - UNCP FIS - {paquete['titulo']}"
    ws_res["A1"].font = Font(name="Segoe UI", size=13, bold=True, color="FFFFFF")
    ws_res["A1"].fill = fill_pnp
    ws_res["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_res.row_dimensions[1].height = 28

    ws_res.merge_cells("A2:L2")
    ws_res["A2"] = f"Filtros: {paquete['filtros_texto']}"
    ws_res["A2"].font = Font(name="Segoe UI", size=9, bold=True, color="1E5B34")
    ws_res["A2"].fill = fill_crema
    ws_res["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_res.row_dimensions[2].height = 20

    ws_res["A3"] = f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    ws_res["A3"].font = Font(name="Segoe UI", size=9, color="737373")

    ws_res["A5"] = "Indicador KPI"
    ws_res["B5"] = "Valor"
    for col_i in (1, 2):
        cel = ws_res.cell(row=5, column=col_i)
        cel.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        cel.fill = fill_oscuro
        cel.alignment = Alignment(
            horizontal="left" if col_i == 1 else "right", vertical="center"
        )

    fila_idx = 6
    for etiq, val, _ in paquete["kpis"]:
        c1 = ws_res.cell(row=fila_idx, column=1, value=etiq)
        c2 = ws_res.cell(row=fila_idx, column=2, value=val)
        c1.font = Font(name="Segoe UI", size=10, color="262626")
        c2.font = Font(name="Segoe UI", size=10, bold=True, color="171717")
        c2.alignment = Alignment(horizontal="right")
        c1.border = borde_fino
        c2.border = borde_fino
        if fila_idx % 2 == 1:
            c1.fill = fill_zebra
            c2.fill = fill_zebra
        fila_idx += 1

    ws_res.column_dimensions["A"].width = 36
    ws_res.column_dimensions["B"].width = 28
    ws_res.column_dimensions["C"].width = 4
    ws_res.column_dimensions["D"].width = 18

    for tbl in paquete["tablas"]:
        ws = wb.create_sheet(title=tbl["nombre"][:31])
        ws.freeze_panes = "A2"
        for col_i, nombre_col in enumerate(tbl["columnas"], 1):
            c = ws.cell(row=1, column=col_i, value=nombre_col)
            c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            c.fill = fill_pnp
            c.alignment = Alignment(
                horizontal=(
                    "left"
                    if tbl["tipos"][col_i - 1] == "texto"
                    else ("center" if tbl["tipos"][col_i - 1] == "centro" else "right")
                ),
                vertical="center",
                wrap_text=True,
            )
        ws.row_dimensions[1].height = 24

        f_actual = 2
        for fila in tbl["filas"]:
            for col_i, (val, tipo) in enumerate(zip(fila, tbl["tipos"]), 1):
                c = ws.cell(row=f_actual, column=col_i, value=val)
                c.font = Font(name="Segoe UI", size=9.5, color="262626")
                c.border = borde_fino
                if f_actual % 2 == 1:
                    c.fill = fill_zebra
                if tipo == "entero":
                    c.number_format = "#,##0"
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "decimal":
                    c.number_format = "#,##0.00"
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "porcentaje":
                    c.number_format = '0.00"%"'
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "centro":
                    c.alignment = Alignment(horizontal="center")
                else:
                    c.alignment = Alignment(horizontal="left")
            f_actual += 1

        if tbl.get("totales"):
            for col_i, (val, tipo) in enumerate(zip(tbl["totales"], tbl["tipos"]), 1):
                c = ws.cell(row=f_actual, column=col_i, value=val)
                c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
                c.fill = fill_oscuro
                if tipo == "entero":
                    c.number_format = "#,##0"
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "decimal":
                    c.number_format = "#,##0.00"
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "porcentaje":
                    c.number_format = '0.00"%"'
                    c.alignment = Alignment(horizontal="right")
                elif tipo == "centro":
                    c.alignment = Alignment(horizontal="center")
                else:
                    c.alignment = Alignment(horizontal="left")

        for col_i, nombre_col in enumerate(tbl["columnas"], 1):
            max_len = len(str(nombre_col))
            for f_val in tbl["filas"][:200]:
                max_len = max(
                    max_len,
                    len(
                        formatear_celda_texto(f_val[col_i - 1], tbl["tipos"][col_i - 1])
                    ),
                )
            ws.column_dimensions[get_column_letter(col_i)].width = min(
                46, max(13, max_len + 4)
            )

    for idx_g, g_spec in enumerate(paquete["graficos"][:2]):
        ws_graf = wb.create_sheet(title=f"Grafico_Datos_{idx_g + 1}")
        ws_graf.freeze_panes = "A2"
        ws_graf.row_dimensions[1].height = 24

        c_cat_h = ws_graf.cell(row=1, column=1, value="Categoría")
        c_cat_h.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c_cat_h.fill = fill_pnp
        c_cat_h.alignment = Alignment(
            horizontal="left", vertical="center", wrap_text=True
        )

        for s_i, s in enumerate(g_spec["series"], 2):
            c_ser_h = ws_graf.cell(row=1, column=s_i, value=s["nombre"])
            c_ser_h.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            c_ser_h.fill = fill_pnp
            c_ser_h.alignment = Alignment(
                horizontal="right", vertical="center", wrap_text=True
            )

        n_cats = len(g_spec["categorias"])
        for r_i, cat in enumerate(g_spec["categorias"], 2):
            c_cat = ws_graf.cell(row=r_i, column=1, value=cat)
            c_cat.font = Font(name="Segoe UI", size=9.5, color="262626")
            c_cat.border = borde_fino
            c_cat.alignment = Alignment(horizontal="left")
            if r_i % 2 == 1:
                c_cat.fill = fill_zebra

            for s_i, s in enumerate(g_spec["series"], 2):
                val_s = s["datos"][r_i - 2]
                c_val = ws_graf.cell(row=r_i, column=s_i, value=val_s)
                c_val.font = Font(name="Segoe UI", size=9.5, color="262626")
                c_val.border = borde_fino
                c_val.alignment = Alignment(horizontal="right")
                if r_i % 2 == 1:
                    c_val.fill = fill_zebra
                if isinstance(val_s, float) and not val_s.is_integer():
                    c_val.number_format = "#,##0.00"
                else:
                    c_val.number_format = "#,##0"

        for col_i in range(1, len(g_spec["series"]) + 2):
            max_w = max(
                len(str(ws_graf.cell(row=r, column=col_i).value or ""))
                for r in range(1, n_cats + 2)
            )
            ws_graf.column_dimensions[get_column_letter(col_i)].width = min(
                46, max(14, max_w + 5)
            )

        chart = crear_grafico_excel(g_spec, ws_graf, n_cats)
        if chart:
            ws_res.add_chart(chart, "D5" if idx_g == 0 else "D25")

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue(), f"SIDPOL_{vista}.xlsx"


def generar_csv(vista: str, datos: dict, modelos: dict, filtros: dict) -> tuple:
    paquete = construir_paquete_exportacion(vista, datos, modelos, filtros)
    salida = io.StringIO()
    escritor = csv.writer(salida)

    escritor.writerow([f"PNP SIDPOL - UNCP FIS | {paquete['titulo']}"])
    escritor.writerow(["Filtros aplicados", paquete["filtros_texto"]])
    escritor.writerow(["Generado", datetime.now().strftime("%d/%m/%Y %H:%M")])
    escritor.writerow([])

    escritor.writerow(["INDICADORES KPI", "VALOR"])
    for etiq, val, _ in paquete["kpis"]:
        escritor.writerow([etiq, val])

    for tbl in paquete["tablas"]:
        escritor.writerow([])
        escritor.writerow([f"TABLA: {tbl['nombre'].replace('_', ' ')}"])
        escritor.writerow(tbl["columnas"])
        for fila in tbl["filas"]:
            escritor.writerow(
                [formatear_celda_texto(v, t) for v, t in zip(fila, tbl["tipos"])]
            )
        if tbl.get("totales"):
            escritor.writerow(
                [
                    formatear_celda_texto(v, t)
                    for v, t in zip(tbl["totales"], tbl["tipos"])
                ]
            )

    return salida.getvalue().encode("utf-8-sig"), f"SIDPOL_{vista}.csv"
