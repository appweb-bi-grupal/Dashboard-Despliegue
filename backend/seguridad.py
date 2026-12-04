import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import config

RUTA_BD_SQLITE = config.DATA_DIR / "usuarios.db"

def _es_postgres() -> bool:
    return bool(config.DATABASE_URL)

def _conectar():
    if _es_postgres():
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
    RUTA_BD_SQLITE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(RUTA_BD_SQLITE), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def _ph() -> str:
    return "%s" if _es_postgres() else "?"

def inicializar_bd():
    conn = _conectar()
    try:
        cur = conn.cursor()
        if _es_postgres():
            cur.execute("""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id SERIAL PRIMARY KEY,
                    usuario VARCHAR(80) NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    rol VARCHAR(20) NOT NULL DEFAULT 'usuario',
                    activo INTEGER NOT NULL DEFAULT 1,
                    creado_en VARCHAR(30) NOT NULL
                );
            """)
        else:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    rol TEXT NOT NULL DEFAULT 'usuario',
                    activo INTEGER NOT NULL DEFAULT 1,
                    creado_en TEXT NOT NULL
                );
            """)
        conn.commit()
    finally:
        conn.close()

    if len(listar_usuarios()) == 0:
        registrar_usuario_inicial("admin", "SIDPOL2026#", "admin")

def generar_hash_password(password: str) -> str:
    sal = secrets.token_bytes(16)
    derivado = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sal, 120000)
    return f"{sal.hex()}${derivado.hex()}"

def verificar_hash_password(password: str, almacenado: str) -> bool:
    try:
        sal_hex, hash_hex = almacenado.split("$", 1)
        sal = bytes.fromhex(sal_hex)
        esperado = bytes.fromhex(hash_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sal, 120000)
        return hmac.compare_digest(actual, esperado)
    except Exception:
        return False

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _b64url_decode(txt: str) -> bytes:
    pad = "=" * ((4 - len(txt) % 4) % 4)
    return base64.urlsafe_b64decode((txt + pad).encode("ascii"))

def crear_token_jwt(usuario: dict) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    ahora = int(time.time())
    payload_obj = {
        "sub": str(usuario["id"]),
        "usuario": usuario["usuario"],
        "rol": usuario["rol"],
        "iat": ahora,
        "exp": ahora + config.JWT_EXPIRE_HOURS * 3600,
    }
    payload = _b64url_encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(config.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"

def verificar_token_jwt(token: str):
    if not token:
        return None
    try:
        partes = token.split(".")
        if len(partes) != 3:
            return None
        header_b64, payload_b64, sig_b64 = partes
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(config.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return {"id": int(payload["sub"]), "usuario": payload["usuario"], "rol": payload["rol"]}
    except Exception:
        return None

def registrar_usuario_inicial(usuario: str, password: str, rol: str = "admin"):
    nombre = usuario.strip()
    pwd_hash = generar_hash_password(password)
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    p = _ph()
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id FROM usuarios WHERE LOWER(usuario) = LOWER({p})", (nombre,))
        existente = cur.fetchone()
        if existente:
            uid = existente["id"]
            cur.execute(
                f"UPDATE usuarios SET usuario = {p}, password_hash = {p}, rol = {p}, activo = 1 WHERE id = {p}",
                (nombre, pwd_hash, rol, uid),
            )
        else:
            cur.execute(
                f"INSERT INTO usuarios (usuario, password_hash, rol, activo, creado_en) VALUES ({p}, {p}, {p}, 1, {p})",
                (nombre, pwd_hash, rol, ahora),
            )
        conn.commit()
    finally:
        conn.close()

def autenticar_usuario(usuario: str, password: str):
    nombre = (usuario or "").strip()
    if not nombre or not password:
        return None, "Ingresa usuario y contraseña."
    p = _ph()
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            f"SELECT id, usuario, password_hash, rol, activo FROM usuarios WHERE LOWER(usuario) = LOWER({p})",
            (nombre,),
        )
        fila = cur.fetchone()
    finally:
        conn.close()

    if not fila or not verificar_hash_password(password, fila["password_hash"]):
        return None, "Usuario o contraseña incorrectos."
    if int(fila["activo"]) != 1:
        return None, "Esta cuenta se encuentra deshabilitada."
    return {"id": int(fila["id"]), "usuario": fila["usuario"], "rol": fila["rol"]}, ""

def listar_usuarios() -> list:
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, usuario, rol, activo, creado_en FROM usuarios ORDER BY id ASC")
        filas = cur.fetchall()
    finally:
        conn.close()
    return [
        {
            "id": int(r["id"]),
            "usuario": r["usuario"],
            "rol": r["rol"],
            "activo": bool(r["activo"]),
            "creado_en": str(r["creado_en"]),
        }
        for r in filas
    ]

def crear_usuario(usuario: str, password: str, rol: str = "usuario") -> dict:
    nombre = (usuario or "").strip()
    if len(nombre) < 3 or " " in nombre:
        raise ValueError("El usuario debe tener al menos 3 caracteres y sin espacios.")
    if len(password or "") < 4:
        raise ValueError("La contraseña debe tener al menos 4 caracteres.")
    if rol not in ("admin", "usuario"):
        raise ValueError("Rol inválido.")

    p = _ph()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pwd_hash = generar_hash_password(password)
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id FROM usuarios WHERE LOWER(usuario) = LOWER({p})", (nombre,))
        if cur.fetchone():
            raise ValueError("Ese nombre de usuario ya existe.")

        if _es_postgres():
            cur.execute(
                "INSERT INTO usuarios (usuario, password_hash, rol, activo, creado_en) VALUES (%s, %s, %s, 1, %s) RETURNING id",
                (nombre, pwd_hash, rol, ahora),
            )
            nuevo_id = cur.fetchone()["id"]
        else:
            cur.execute(
                "INSERT INTO usuarios (usuario, password_hash, rol, activo, creado_en) VALUES (?, ?, ?, 1, ?)",
                (nombre, pwd_hash, rol, ahora),
            )
            nuevo_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {"id": int(nuevo_id), "usuario": nombre, "rol": rol, "activo": True, "creado_en": ahora}

def cambiar_estado_usuario(usuario_id: int, activo: bool, id_actual: int):
    if usuario_id == id_actual and not activo:
        raise ValueError("No puedes desactivar tu propio usuario en sesión.")
    p = _ph()
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE usuarios SET activo = {p} WHERE id = {p}", (1 if activo else 0, usuario_id))
        conn.commit()
    finally:
        conn.close()

def cambiar_rol_usuario(usuario_id: int, rol: str, id_actual: int):
    if rol not in ("admin", "usuario"):
        raise ValueError("Rol inválido.")
    if usuario_id == id_actual and rol != "admin":
        raise ValueError("No puedes quitarte el rol de administrador.")
    p = _ph()
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE usuarios SET rol = {p} WHERE id = {p}", (rol, usuario_id))
        conn.commit()
    finally:
        conn.close()

def cambiar_password_usuario(usuario_id: int, nueva_password: str):
    if len(nueva_password or "") < 4:
        raise ValueError("La contraseña debe tener al menos 4 caracteres.")
    p = _ph()
    pwd_hash = generar_hash_password(nueva_password)
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE usuarios SET password_hash = {p} WHERE id = {p}", (pwd_hash, usuario_id))
        conn.commit()
    finally:
        conn.close()

def eliminar_usuario(usuario_id: int, id_actual: int):
    if usuario_id == id_actual:
        raise ValueError("No puedes eliminar tu propio usuario en sesión.")
    p = _ph()
    conn = _conectar()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM usuarios WHERE id = {p}", (usuario_id,))
        conn.commit()
    finally:
        conn.close()
