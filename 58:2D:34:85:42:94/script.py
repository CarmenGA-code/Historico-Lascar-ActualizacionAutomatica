import os, json, requests
from datetime import datetime, timedelta, timezone

r = requests.get(os.environ["QINGPING_URL"],
    headers={"Authorization": f"Bearer {os.environ['QINGPING_TOKEN']}"}, timeout=30)
r.raise_for_status()
resp = r.json()

NOMBRES = {"temperatura": ["temperature"],
           "humedad": ["humidity", "relativehumidity"],
           "co2": ["co2"]}
ARCHIVO = "58:2D:34:85:42:94/datos.json"

filas = {}
if os.path.exists(ARCHIVO):
    with open(ARCHIVO, encoding="utf-8") as f:
        filas = {x["fecha"]: x for x in json.load(f)}

ahora = datetime.now(timezone.utc).isoformat()
encontrados = 0
for entidad in resp if isinstance(resp, list) else [resp]:
    for clave, attr in entidad.items():
        corta = clave.split("/")[-1].lower()
        for campo, posibles in NOMBRES.items():
            if corta not in posibles:
                continue
            for dato in attr if isinstance(attr, list) else [attr]:
                if isinstance(dato, dict):
                    valor, fecha = dato.get("value"), dato.get("observedAt", ahora)
                else:
                    valor, fecha = dato, ahora
                if valor is not None:
                    filas.setdefault(fecha, {"fecha": fecha})[campo] = valor
                    encontrados += 1

if not encontrados:
    claves = list(resp[0] if isinstance(resp, list) and resp else resp)
    raise SystemExit(f"No reconozco los datos. Claves recibidas: {claves}")

limite = datetime.now(timezone.utc) - timedelta(days=7)
def leer(x):
    d = datetime.fromisoformat(x["fecha"].replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

salida = sorted((x for x in filas.values() if leer(x) >= limite), key=leer)
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump(salida, f, indent=2)
print(f"Guardadas {len(salida)} lecturas")
