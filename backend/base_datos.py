import argparse
import json
import pickle
import re
from pathlib import Path
import pandas as pd

import config

RUTA_COORDS_REG = config.DATA_DIR / "coordenadas_regiones.json"
RUTA_COORDS_PROV = config.DATA_DIR / "coordenadas_provincias.json"
RUTA_SNAPSHOT = config.DATA_DIR / "snapshot_dm.pkl"

MESES_CORTO = {
    1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Set", 10: "Oct", 11: "Nov", 12: "Dic",
}

CACHE_COORDS_REG = {}
CACHE_COORDS_PROV = {}

def limpiar_texto(valor):
    if valor is None or pd.isna(valor):
        return valor
    texto = str(valor).replace("\xa0", " ")
    texto = re.sub(r"\s+", " ", texto).strip()
    if "Ã" in texto or "Â" in texto:
        try:
            texto = texto.encode("latin-1").decode("utf-8")
        except Exception:
            pass
    return texto

def cargar_coordenadas():
    global CACHE_COORDS_REG, CACHE_COORDS_PROV
    if not CACHE_COORDS_REG and RUTA_COORDS_REG.exists():
        CACHE_COORDS_REG = json.loads(RUTA_COORDS_REG.read_text(encoding="utf-8"))
    if not CACHE_COORDS_PROV and RUTA_COORDS_PROV.exists():
        CACHE_COORDS_PROV = json.loads(RUTA_COORDS_PROV.read_text(encoding="utf-8"))
    return CACHE_COORDS_REG, CACHE_COORDS_PROV

def obtener_coord_territorio(region: str, provincia: str = "") -> tuple:
    reg_map, prov_map = cargar_coordenadas()
    if provincia:
        clave = f"{provincia}|{region}"
        if clave in prov_map:
            return tuple(prov_map[clave])
        for k, v in prov_map.items():
            if k.startswith(f"{provincia}|"):
                return tuple(v)
    if region in reg_map:
        return tuple(reg_map[region])
    return (-9.19, -75.015)

def conectar_sql_server(base_datos: str = None):
    import pyodbc
    db = base_datos or config.SQL_SERVER_DB
    drivers = [d for d in pyodbc.drivers() if "sql server" in d.lower()]
    drivers.sort(key=lambda d: (0 if "18" in d else (1 if "17" in d else 2), d))
    servidores = [config.SQL_SERVER_HOST] if config.SQL_SERVER_HOST else ["PC", "localhost", "."]
    errores = []
    for srv in servidores:
        for drv in drivers:
            extra = "TrustServerCertificate=yes;" if ("17" in drv or "18" in drv) else ""
            cadena = f"DRIVER={{{drv}}};SERVER={srv};DATABASE={db};Trusted_Connection=yes;{extra}"
            try:
                return pyodbc.connect(cadena, timeout=3)
            except Exception as exc:
                errores.append(f"[{srv} | {drv}] {exc}")
    raise RuntimeError("No se pudo conectar a SQL Server:\n" + "\n".join(errores[:5]))

def conectar_postgres():
    import psycopg
    return psycopg.connect(config.DATABASE_URL)

def consultar_dataframe_sql(conexion, sql: str) -> pd.DataFrame:
    cur = conexion.cursor()
    cur.execute(sql)
    cols = [c[0].lower() for c in cur.description]
    rows = cur.fetchall()
    return pd.DataFrame.from_records(rows, columns=cols)

def normalizar_datamart(dim_tiempo: pd.DataFrame, dim_ubicacion: pd.DataFrame,
                        dim_modalidad: pd.DataFrame, fact_denuncias: pd.DataFrame) -> dict:
    dt = dim_tiempo.copy()
    dt.columns = [c.lower() for c in dt.columns]
    dt["tiempo_key"] = dt["tiempo_key"].astype("int32")
    dt["anio"] = dt["anio"].astype("int16")
    dt["mes"] = dt["mes"].astype("int8")
    dt["semestre"] = dt["semestre"].astype("int8")
    dt["trimestre"] = dt["trimestre"].astype("int8")
    dt["anio_completo"] = dt["anio_completo"].astype("int8")
    dt["nombre_mes"] = dt["mes"].astype(int).map(MESES_CORTO)
    dt["periodo"] = dt["anio"].astype(str) + "-" + dt["mes"].astype(int).astype(str).str.zfill(2)
    dt["fecha"] = pd.to_datetime(dict(year=dt["anio"], month=dt["mes"], day=1))

    du = dim_ubicacion.copy()
    du.columns = [c.lower() for c in du.columns]
    du["ubicacion_key"] = du["ubicacion_key"].astype("int32")
    du["ubigeo"] = du["ubigeo"].astype(str).str.strip().str.zfill(6)
    for col in ("distrito", "provincia", "region", "departamento"):
        du[col] = du[col].apply(limpiar_texto).str.upper()

    dm = dim_modalidad.copy()
    dm.columns = [c.lower() for c in dm.columns]
    dm["modalidad_key"] = dm["modalidad_key"].astype("int32")
    if "modalidad_origen" not in dm.columns:
        dm["modalidad_origen"] = dm["modalidad"].apply(limpiar_texto)
    else:
        dm["modalidad_origen"] = dm["modalidad_origen"].apply(limpiar_texto)

    dm["modalidad"] = dm["modalidad"].apply(limpiar_texto).apply(
        lambda m: "Violencia familiar" if str(m).lower().startswith("violencia") else m
    )
    mapa_grupo = {
        "CONTRA EL PATRIMONIO": "Contra el patrimonio",
        "CONTRA LA LIBERTAD": "Contra la libertad",
        "VIOLENCIA CONTRA LA MUJER E INTEGRANTES DEL GRUPO FAMILIAR": "Violencia familiar",
        "VIOLENCIA FAMILIAR": "Violencia familiar",
        "OTROS": "Otros",
    }
    dm["grupo_delictivo"] = dm["grupo_delictivo"].apply(limpiar_texto).apply(
        lambda g: mapa_grupo.get(str(g).upper(), g)
    )

    fa = fact_denuncias.copy()
    fa.columns = [c.lower() for c in fa.columns]
    fa["tiempo_key"] = fa["tiempo_key"].astype("int32")
    fa["ubicacion_key"] = fa["ubicacion_key"].astype("int32")
    fa["modalidad_key"] = fa["modalidad_key"].astype("int32")
    fa["cantidad"] = fa["cantidad"].astype("int32")

    cubo = (
        fa.merge(dt, on="tiempo_key", how="left")
          .merge(du[["ubicacion_key", "ubigeo", "distrito", "provincia", "region", "departamento"]], on="ubicacion_key", how="left")
          .merge(dm[["modalidad_key", "modalidad", "modalidad_origen", "grupo_delictivo"]], on="modalidad_key", how="left")
    )

    for col in ("distrito", "provincia", "region", "departamento", "modalidad", "modalidad_origen", "grupo_delictivo", "nombre_mes", "periodo"):
        cubo[col] = cubo[col].astype("category")

    return {
        "cubo": cubo,
        "origen": "datamart",
        "dimensiones": {
            "tiempo": dt.sort_values("tiempo_key").reset_index(drop=True),
            "ubicacion": du.sort_values("ubicacion_key").reset_index(drop=True),
            "modalidad": dm.sort_values("modalidad_key").reset_index(drop=True),
        },
    }

def cargar_desde_postgres() -> dict:
    conn = conectar_postgres()
    try:
        dt = consultar_dataframe_sql(conn, "SELECT * FROM dim_tiempo")
        du = consultar_dataframe_sql(conn, "SELECT * FROM dim_ubicacion")
        dm = consultar_dataframe_sql(conn, "SELECT * FROM dim_modalidad")
        fa = consultar_dataframe_sql(conn, "SELECT * FROM fact_denuncias")
    finally:
        conn.close()
    res = normalizar_datamart(dt, du, dm, fa)
    res["origen"] = "Aiven PostgreSQL"
    return res

def cargar_desde_sql_server() -> dict:
    conn = conectar_sql_server()
    try:
        dt = consultar_dataframe_sql(conn, "SELECT * FROM dbo.DIM_TIEMPO")
        du = consultar_dataframe_sql(conn, "SELECT * FROM dbo.DIM_UBICACION")
        dm = consultar_dataframe_sql(conn, "SELECT * FROM dbo.DIM_MODALIDAD")
        fa = consultar_dataframe_sql(conn, "SELECT * FROM dbo.FACT_DENUNCIAS")
    finally:
        conn.close()
    res = normalizar_datamart(dt, du, dm, fa)
    res["origen"] = "SQL Server (DW_SIDPOL)"
    return res

def cargar_desde_csv() -> dict:
    dt = pd.read_csv(config.CSV_DIR / "dim_tiempo.csv")
    du = pd.read_csv(config.CSV_DIR / "dim_ubicacion.csv", dtype={"ubigeo": str})
    dm = pd.read_csv(config.CSV_DIR / "dim_modalidad.csv")
    fa = pd.read_csv(config.CSV_DIR / "fact_denuncias.csv")
    res = normalizar_datamart(dt, du, dm, fa)
    res["origen"] = "CSV Local (Data Mart)"
    return res

def cargar_tablas_datamart(forzar_origen: bool = False) -> dict:
    cargar_coordenadas()

    if config.DATABASE_URL:
        res = cargar_desde_postgres()
        return res

    if not forzar_origen and RUTA_SNAPSHOT.exists():
        try:
            with open(RUTA_SNAPSHOT, "rb") as f:
                return pickle.load(f)
        except Exception:
            pass

    try:
        res = cargar_desde_sql_server()
    except Exception:
        if (config.CSV_DIR / "fact_denuncias.csv").exists():
            res = cargar_desde_csv()
        elif RUTA_SNAPSHOT.exists():
            with open(RUTA_SNAPSHOT, "rb") as f:
                return pickle.load(f)
        else:
            raise RuntimeError("No se encontro SQL Server DW_SIDPOL, PostgreSQL ni CSVs en backend/datos/csv/")

    RUTA_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    with open(RUTA_SNAPSHOT, "wb") as f:
        pickle.dump(res, f)
    return res

def obtener_esquema_sql_activo() -> dict:
    if config.DATABASE_URL:
        conn = conectar_postgres()
        try:
            df = consultar_dataframe_sql(
                conn,
                """
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public'
                ORDER BY table_name, ordinal_position
                """,
            )
        finally:
            conn.close()
        motor = "PostgreSQL (Aiven)"
    else:
        conn = conectar_sql_server()
        try:
            df = consultar_dataframe_sql(
                conn,
                """
                SELECT TABLE_NAME AS table_name, COLUMN_NAME AS column_name, DATA_TYPE AS data_type
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_NAME <> 'sysdiagrams'
                ORDER BY TABLE_NAME, ORDINAL_POSITION
                """,
            )
        finally:
            conn.close()
        motor = f"SQL Server ({config.SQL_SERVER_DB})"

    esquema = {}
    for _, r in df.iterrows():
        esquema.setdefault(str(r["table_name"]), []).append(f"{r['column_name']} ({r['data_type']})")
    return {"motor": motor, "tablas": esquema}

def ejecutar_select_sql(sql_limpio: str) -> pd.DataFrame:
    if config.DATABASE_URL:
        conn = conectar_postgres()
    else:
        conn = conectar_sql_server()
    try:
        return consultar_dataframe_sql(conn, sql_limpio)
    finally:
        conn.close()

def migrar_datamart_a_postgres():
    if not config.DATABASE_URL:
        raise ValueError("Define DATABASE_URL en .env apuntando a Aiven PostgreSQL antes de migrar.")
    try:
        datos = cargar_desde_sql_server()
    except Exception:
        datos = cargar_desde_csv()

    dims = datos["dimensiones"]
    cubo = datos["cubo"]
    fact = cubo[["tiempo_key", "ubicacion_key", "modalidad_key", "cantidad"]].copy()
    dt = dims["tiempo"][["tiempo_key", "anio", "semestre", "trimestre", "mes", "nombre_mes", "periodo", "anio_completo"]]
    du = dims["ubicacion"][["ubicacion_key", "ubigeo", "distrito", "provincia", "departamento", "region"]]
    dm = dims["modalidad"][["modalidad_key", "modalidad", "grupo_delictivo"]]

    conn = conectar_postgres()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                DROP TABLE IF EXISTS fact_denuncias CASCADE;
                DROP TABLE IF EXISTS dim_tiempo CASCADE;
                DROP TABLE IF EXISTS dim_ubicacion CASCADE;
                DROP TABLE IF EXISTS dim_modalidad CASCADE;

                CREATE TABLE dim_tiempo (
                    tiempo_key INTEGER PRIMARY KEY,
                    anio SMALLINT NOT NULL,
                    semestre SMALLINT NOT NULL,
                    trimestre SMALLINT NOT NULL,
                    mes SMALLINT NOT NULL,
                    nombre_mes VARCHAR(12) NOT NULL,
                    periodo CHAR(7) NOT NULL,
                    anio_completo SMALLINT NOT NULL
                );
                CREATE TABLE dim_ubicacion (
                    ubicacion_key INTEGER PRIMARY KEY,
                    ubigeo CHAR(6) UNIQUE NOT NULL,
                    distrito VARCHAR(60) NOT NULL,
                    provincia VARCHAR(50) NOT NULL,
                    departamento VARCHAR(50) NOT NULL,
                    region VARCHAR(50) NOT NULL
                );
                CREATE TABLE dim_modalidad (
                    modalidad_key INTEGER PRIMARY KEY,
                    modalidad VARCHAR(80) UNIQUE NOT NULL,
                    grupo_delictivo VARCHAR(80) NOT NULL
                );
                CREATE TABLE fact_denuncias (
                    tiempo_key INTEGER NOT NULL REFERENCES dim_tiempo(tiempo_key),
                    ubicacion_key INTEGER NOT NULL REFERENCES dim_ubicacion(ubicacion_key),
                    modalidad_key INTEGER NOT NULL REFERENCES dim_modalidad(modalidad_key),
                    cantidad INTEGER NOT NULL,
                    PRIMARY KEY (tiempo_key, ubicacion_key, modalidad_key)
                );
            """)
            with cur.copy("COPY dim_tiempo FROM STDIN") as copy:
                for row in dt.itertuples(index=False, name=None):
                    copy.write_row([x.item() if hasattr(x, "item") else x for x in row])
            with cur.copy("COPY dim_ubicacion FROM STDIN") as copy:
                for row in du.itertuples(index=False, name=None):
                    copy.write_row([x.item() if hasattr(x, "item") else x for x in row])
            with cur.copy("COPY dim_modalidad FROM STDIN") as copy:
                for row in dm.itertuples(index=False, name=None):
                    copy.write_row([x.item() if hasattr(x, "item") else x for x in row])
            with cur.copy("COPY fact_denuncias FROM STDIN") as copy:
                for row in fact.itertuples(index=False, name=None):
                    copy.write_row([x.item() if hasattr(x, "item") else x for x in row])

            cur.execute("CREATE INDEX ix_fact_ubi ON fact_denuncias(ubicacion_key);")
            cur.execute("CREATE INDEX ix_fact_mod ON fact_denuncias(modalidad_key);")
        conn.commit()
        print(f"Migracion completa a PostgreSQL: {len(fact):,} hechos y total {int(fact['cantidad'].sum()):,} denuncias.")
    finally:
        conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--migrar-postgres", action="store_true")
    args = parser.parse_args()
    if args.migrar_postgres:
        migrar_datamart_a_postgres()
