from contextlib import asynccontextmanager
from typing import List, Optional
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

import config
import seguridad
from base_datos import cargar_tablas_datamart
from esquemas import (
    SolicitudChat,
    SolicitudCrearUsuario,
    SolicitudEstadoUsuario,
    SolicitudExportacion,
    SolicitudLogin,
    SolicitudPasswordUsuario,
    SolicitudPrediccionDistrito,
    SolicitudPronostico,
    SolicitudRolUsuario,
)
from servicios import analitica, aprendizaje, asistente, exportador

estado_app = {
    "datos": None,
    "modelos": None,
    "cache": {},
}

def construir_cache(datos: dict, modelos: dict) -> dict:
    return {
        "filtros": analitica.obtener_opciones_filtros(datos),
        "resumen_general": analitica.resumen_general(datos, {}),
        "tendencia_evolucion": analitica.resumen_tendencia_evolucion(datos, {}),
        "analisis_territorial": analitica.resumen_analisis_territorial(datos, {}),
        "jerarquia_geografica": analitica.resumen_jerarquia_geografica(datos, {}),
        "modalidades_delitos": analitica.resumen_modalidades_delitos(datos, {}),
        "estacionalidad_olap": analitica.resumen_estacionalidad_olap(datos, {}),
        "dax_indicadores": analitica.resumen_dax_indicadores(datos, {}),
        "dax_tiempo": analitica.resumen_dax_tiempo(datos, {}),
        "ml_resumen": {
            "metricas": modelos["metricas"],
            "pronostico_nacional": modelos["pronostico_nacional"],
            "clustering": modelos["clustering"],
            "anomalias_conteos": modelos["anomalias"]["conteos"],
        },
    }

@asynccontextmanager
async def ciclo_vida(app: FastAPI):
    seguridad.inicializar_bd()
    estado_app["datos"] = cargar_tablas_datamart()
    estado_app["modelos"] = aprendizaje.obtener_o_entrenar_modelos(estado_app["datos"])
    estado_app["cache"] = construir_cache(estado_app["datos"], estado_app["modelos"])
    yield

app = FastAPI(title="SIDPOL BI - API Desacoplada (UNCP - FIS - PNP)", lifespan=ciclo_vida)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

def requerir_usuario(request: Request) -> dict:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")
    token = auth.split(" ", 1)[1].strip()
    usuario = seguridad.verificar_token_jwt(token)
    if not usuario:
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada")
    return usuario

def requerir_admin(usuario: dict = Depends(requerir_usuario)) -> dict:
    if usuario.get("rol") != "admin":
        raise HTTPException(status_code=403, detail="Acceso solo para administradores")
    return usuario

def empaquetar_filtros(
    anio_desde: Optional[int] = None, anio_hasta: Optional[int] = None,
    anios: Optional[List[int]] = None, trimestres: Optional[List[int]] = None,
    meses: Optional[List[str]] = None, regiones: Optional[List[str]] = None,
    departamentos: Optional[List[str]] = None, provincias: Optional[List[str]] = None,
    distritos: Optional[List[str]] = None, grupos: Optional[List[str]] = None,
    modalidades: Optional[List[str]] = None, dias_semana: Optional[List[int]] = None, solo_anios_completos: bool = False,
) -> dict:
    return {
        "anio_desde": anio_desde, "anio_hasta": anio_hasta,
        "anios": anios, "trimestres": trimestres, "meses": meses,
        "regiones": regiones, "departamentos": departamentos,
        "provincias": provincias, "distritos": distritos,
        "grupos": grupos, "modalidades": modalidades, "dias_semana": dias_semana,
        "solo_anios_completos": solo_anios_completos,
    }

def hay_filtros(f: dict) -> bool:
    return any([
        f["anio_desde"] is not None, f["anio_hasta"] is not None,
        f["anios"], f["trimestres"], f["meses"], f["regiones"],
        f["departamentos"], f["provincias"], f["distritos"],
        f["grupos"], f["modalidades"], f["dias_semana"], f["solo_anios_completos"],
    ])

@app.get("/api/health")
def api_health():
    cubo = estado_app["datos"]["cubo"]
    return {
        "ok": True,
        "origen_datos": estado_app["datos"].get("origen", "datamart"),
        "filas_hechos": int(len(cubo)),
        "total_denuncias": int(cubo["cantidad"].sum()),
    }


@app.head("/api/health")
def api_health_head():
    return Response(status_code=200)

@app.post("/api/auth/login")
def api_login(sol: SolicitudLogin):
    usuario, err = seguridad.autenticar_usuario(sol.usuario, sol.password)
    if not usuario:
        raise HTTPException(status_code=401, detail=err)
    token = seguridad.crear_token_jwt(usuario)
    return {"access_token": token, "token_type": "bearer", "usuario": usuario}

@app.get("/api/auth/me")
def api_me(usuario: dict = Depends(requerir_usuario)):
    return {"usuario": usuario, "origen_datos": estado_app["datos"].get("origen", "datamart")}

@app.get("/api/admin/usuarios")
def api_admin_listar(_: dict = Depends(requerir_admin)):
    return {"usuarios": seguridad.listar_usuarios()}

@app.post("/api/admin/usuarios")
def api_admin_crear(sol: SolicitudCrearUsuario, _: dict = Depends(requerir_admin)):
    try:
        return {"usuario": seguridad.crear_usuario(sol.usuario, sol.password, sol.rol)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.patch("/api/admin/usuarios/{usuario_id}/estado")
def api_admin_estado(usuario_id: int, sol: SolicitudEstadoUsuario, admin: dict = Depends(requerir_admin)):
    try:
        seguridad.cambiar_estado_usuario(usuario_id, sol.activo, admin["id"])
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.patch("/api/admin/usuarios/{usuario_id}/rol")
def api_admin_rol(usuario_id: int, sol: SolicitudRolUsuario, admin: dict = Depends(requerir_admin)):
    try:
        seguridad.cambiar_rol_usuario(usuario_id, sol.rol, admin["id"])
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.patch("/api/admin/usuarios/{usuario_id}/password")
def api_admin_password(usuario_id: int, sol: SolicitudPasswordUsuario, _: dict = Depends(requerir_admin)):
    try:
        seguridad.cambiar_password_usuario(usuario_id, sol.password)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/admin/usuarios/{usuario_id}")
def api_admin_eliminar(usuario_id: int, admin: dict = Depends(requerir_admin)):
    try:
        seguridad.eliminar_usuario(usuario_id, admin["id"])
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/filtros")
def api_filtros(_: dict = Depends(requerir_usuario)):
    return estado_app["cache"]["filtros"]

@app.post("/api/recargar")
def api_recargar(_: dict = Depends(requerir_admin)):
    estado_app["datos"] = cargar_tablas_datamart(forzar_origen=True)
    estado_app["modelos"] = aprendizaje.entrenar_todos_modelos(estado_app["datos"])
    estado_app["cache"] = construir_cache(estado_app["datos"], estado_app["modelos"])
    return {"estado": "actualizado", "origen": estado_app["datos"].get("origen")}

def _dep_filtros(
    anio_desde: Optional[int] = None, anio_hasta: Optional[int] = None,
    anios: Optional[List[int]] = Query(None), trimestres: Optional[List[int]] = Query(None),
    meses: Optional[List[str]] = Query(None), regiones: Optional[List[str]] = Query(None),
    departamentos: Optional[List[str]] = Query(None), provincias: Optional[List[str]] = Query(None),
    distritos: Optional[List[str]] = Query(None), grupos: Optional[List[str]] = Query(None),
    modalidades: Optional[List[str]] = Query(None), dias_semana: Optional[List[int]] = Query(None), solo_anios_completos: bool = False,
) -> dict:
    return empaquetar_filtros(
        anio_desde, anio_hasta, anios, trimestres, meses, regiones,
        departamentos, provincias, distritos, grupos, modalidades, dias_semana, solo_anios_completos,
    )

@app.get("/api/resumen-general")
def api_resumen_general(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["resumen_general"]
    return analitica.resumen_general(estado_app["datos"], filtros)

@app.get("/api/tendencia-evolucion")
def api_tendencia_evolucion(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["tendencia_evolucion"]
    return analitica.resumen_tendencia_evolucion(estado_app["datos"], filtros)

@app.get("/api/analisis-territorial")
def api_analisis_territorial(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["analisis_territorial"]
    return analitica.resumen_analisis_territorial(estado_app["datos"], filtros)

@app.get("/api/jerarquia-geografica")
def api_jerarquia_geografica(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["jerarquia_geografica"]
    return analitica.resumen_jerarquia_geografica(estado_app["datos"], filtros)

@app.get("/api/modalidades-delitos")
def api_modalidades_delitos(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["modalidades_delitos"]
    return analitica.resumen_modalidades_delitos(estado_app["datos"], filtros)

@app.get("/api/estacionalidad-olap")
def api_estacionalidad_olap(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["estacionalidad_olap"]
    return analitica.resumen_estacionalidad_olap(estado_app["datos"], filtros)

@app.get("/api/dax-indicadores")
def api_dax_indicadores(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["dax_indicadores"]
    return analitica.resumen_dax_indicadores(estado_app["datos"], filtros)

@app.get("/api/dax-tiempo")
def api_dax_tiempo(filtros: dict = Depends(_dep_filtros), _: dict = Depends(requerir_usuario)):
    if not hay_filtros(filtros):
        return estado_app["cache"]["dax_tiempo"]
    return analitica.resumen_dax_tiempo(estado_app["datos"], filtros)

@app.get("/api/ml/resumen")
def api_ml_resumen(_: dict = Depends(requerir_usuario)):
    return estado_app["cache"]["ml_resumen"]

@app.post("/api/ml/pronostico")
def api_ml_pronostico(sol: SolicitudPronostico, _: dict = Depends(requerir_usuario)):
    return aprendizaje.pronosticar_serie(
        estado_app["datos"], region=sol.region, modalidad=sol.modalidad, horizonte=sol.horizonte
    )

@app.post("/api/ml/predecir-distrito")
def api_ml_predecir_distrito(sol: SolicitudPrediccionDistrito, _: dict = Depends(requerir_usuario)):
    try:
        return aprendizaje.predecir_distrito(estado_app["modelos"], estado_app["datos"], sol.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/ml/anomalias")
def api_ml_anomalias(
    region: Optional[str] = None,
    modalidad: Optional[str] = None,
    anio: Optional[int] = None,
    tipo: Optional[str] = None,
    _: dict = Depends(requerir_usuario),
):
    anom = estado_app["modelos"]["anomalias"]
    eventos = anom["eventos"]
    if region and region != "TODAS":
        eventos = [e for e in eventos if e["region"] == region]
    if modalidad and modalidad != "TODAS":
        eventos = [e for e in eventos if e["modalidad"] == modalidad]
    if anio and anio > 0:
        eventos = [e for e in eventos if e["anio"] == int(anio)]
    if tipo and tipo != "TODOS":
        eventos = [e for e in eventos if e["tipo"] == tipo]

    por_mes = {}
    por_reg_mod = {}
    for e in eventos:
        por_mes[e["fecha"]] = por_mes.get(e["fecha"], 0) + 1
        key = (e["region"], e["modalidad"])
        por_reg_mod[key] = por_reg_mod.get(key, 0) + 1

    meses_ord = sorted(por_mes.keys())
    return {
        "conteos": anom["conteos"],
        "total_filtrado": len(eventos),
        "por_mes": {"categorias": meses_ord, "valores": [por_mes[m] for m in meses_ord]},
        "eventos": eventos[:150],
    }

@app.get("/api/ml/clustering")
def api_ml_clustering(nivel: str = "regiones", _: dict = Depends(requerir_usuario)):
    cl = estado_app["modelos"]["clustering"]
    return cl["provincias" if nivel == "provincias" else "regiones"]

@app.post("/api/ml/reentrenar")
def api_ml_reentrenar(_: dict = Depends(requerir_admin)):
    estado_app["modelos"] = aprendizaje.entrenar_todos_modelos(estado_app["datos"])
    estado_app["cache"] = construir_cache(estado_app["datos"], estado_app["modelos"])
    return {"estado": "reentrenado", "metricas": estado_app["modelos"]["metricas"]}

@app.post("/api/exportar/{formato}")
def api_exportar(formato: str, sol: SolicitudExportacion, _: dict = Depends(requerir_usuario)):
    fmt = formato.lower()
    if fmt == "pdf":
        contenido, nombre = exportador.generar_pdf(sol.vista, estado_app["datos"], estado_app["modelos"], sol.filtros)
        media = "application/pdf"
    elif fmt == "xlsx":
        contenido, nombre = exportador.generar_excel(sol.vista, estado_app["datos"], estado_app["modelos"], sol.filtros)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "csv":
        contenido, nombre = exportador.generar_csv(sol.vista, estado_app["datos"], estado_app["modelos"], sol.filtros)
        media = "text/csv; charset=utf-8"
    else:
        raise HTTPException(status_code=400, detail="Formato no soportado")

    return Response(
        content=contenido,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )

@app.post("/api/chatbot")
def api_chatbot(sol: SolicitudChat, _: dict = Depends(requerir_usuario)):
    return asistente.consultar_asistente(
        pregunta=sol.pregunta,
        vista_actual=sol.vista_actual or "",
        historial=[m.model_dump() for m in sol.historial],
        datos=estado_app["datos"],
        modelos=estado_app["modelos"],
    )

if config.FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
