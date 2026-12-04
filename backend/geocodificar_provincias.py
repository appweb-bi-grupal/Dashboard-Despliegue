import json
import time
import urllib.parse
import urllib.request
from base_datos import RUTA_COORDS_PROV, cargar_tablas_datamart

datos = cargar_tablas_datamart()
du = datos["dimensiones"]["ubicacion"]
pares = sorted(set(zip(du["provincia"], du["departamento"])))

cache = {}
if RUTA_COORDS_PROV.exists():
    cache = json.loads(RUTA_COORDS_PROV.read_text(encoding="utf-8"))

for i, (prov, dep) in enumerate(pares, 1):
    clave = f"{prov}|{dep}"
    if clave in cache:
        continue
    for q in (f"Provincia de {prov}, {dep}, Peru", f"{prov}, {dep}, Peru"):
        url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(q)}&format=json&limit=1"
        req = urllib.request.Request(url, headers={"User-Agent": "SIDPOL-BI-UNCP/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                if res:
                    cache[clave] = [float(res[0]["lat"]), float(res[0]["lon"])]
                    print(f"[{i}/{len(pares)}] OK {clave} -> {cache[clave]}")
                    break
        except Exception:
            pass
        time.sleep(1.1)
    RUTA_COORDS_PROV.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")

print("Listo! Coordenadas guardadas en:", RUTA_COORDS_PROV)
