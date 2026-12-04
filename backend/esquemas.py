from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class SolicitudPrediccionDistrito(BaseModel):
    ubigeo: str
    modalidad: str
    anio: int
    mes: int
    denuncias_mes_previo: Optional[float] = None

class SolicitudPronostico(BaseModel):
    region: str = "TODAS"
    modalidad: str = "TODAS"
    horizonte: int = 6

class SolicitudExportacion(BaseModel):
    vista: str
    filtros: Dict[str, Any] = {}

class MensajeChat(BaseModel):
    rol: str
    texto: str

class SolicitudChat(BaseModel):
    pregunta: str
    vista_actual: Optional[str] = ""
    historial: List[MensajeChat] = []

class SolicitudLogin(BaseModel):
    usuario: str
    password: str

class SolicitudCrearUsuario(BaseModel):
    usuario: str
    password: str
    rol: str = "usuario"

class SolicitudEstadoUsuario(BaseModel):
    activo: bool

class SolicitudRolUsuario(BaseModel):
    rol: str

class SolicitudPasswordUsuario(BaseModel):
    password: str
