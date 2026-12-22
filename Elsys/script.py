import os, json, requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

ARCHIVO = "Elsys/datos.json"
NOMBRES = {"temperature": "temperatura", "relativehumidity": "humedad", "humidity": "humedad", "co2": "co2"}
limite = datetime.now(timezone.utc) - timedelta(days=7)
cabeceras = {"Authorization": f"Bearer {os.environ['QINGPING_TOKEN']}"}

def campo_de(clave):
    return NOMBRES.get(clave.split("/")[-1].split("#")[-1].lower())

def pedir(path, params):
    url = urlunsplit(p._replace(path=path, query=urlencode(params, safe=":,/")))
    r = requests.get(url, headers=cabeceras, timeout=60)
    if not r.ok:
        raise SystemExit(f"Error {r.status_code}")
    datos = r.json()
    return datos if isinstance(datos, list) else [datos]

p = urlsplit(os.environ["QINGPING_URL"].strip())
q = dict(parse_qsl(p.query))
actual_path = p.path.replace("/temporal/", "/")
tipo = q.get("type", "IndoorEnvironmentObserved")

ID = os.environ.get("SENSOR_ID")
if not ID:
    ids = [e["id"] for e in pedir(actual_path, {"type": tipo, "limit": 100})]
    encontrados = [i for i in ids if "elsys" in i.lower()]
    if len(encontrados) != 1:
        print("IDs disponibles:", *ids, sep="\n")
        raise SystemExit("No sé cuál es el Elsys: pon su ID en SENSOR_ID en elsys.yml")
    ID = encontrados[0]
print("Sensor:", ID)

q["id"] = ID
actual = [e for e in pedir(actual_path, {"id": ID, "type": tipo}) if e.get("id") == ID]
if not actual:
    raise SystemExit(f"No existe la entidad {ID}")
atributos = sorted({k for e in actual for k in e if campo_de(k)})

q["options"] = "sysAttrs"
if "timerel" in q:
    q["timerel"] = "after"
    q["timeAt"] = limite.strftime("%Y-%m-%dT%H:%M:%SZ")
    q.pop("endTimeAt", None)

filas = {}
for a in atributos:
    q["attrs"] = a
    for entidad in pedir(p.path, q):
        if entidad.get("id") != ID:
            continue
        for clave, valores in entidad.items():
            campo = campo_de(clave)
            if not campo:
                continue
            for d in valores if isinstance(valores, list) else [valores]:
                valor = d.get("value")
                texto = d.get("observedAt") or d.get("modifiedAt") or d.get("createdAt")
                if valor is None or not texto:
                    continue
                momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
                if momento.tzinfo is None:
                    momento = momento.replace(tzinfo=timezone.utc)
                if momento < limite:
                    continue
                if campo == "humedad" and valor <= 1:
                    valor = round(valor * 100, 1)
                fecha = momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                filas.setdefault(fecha, {"fecha": fecha})[campo] = valor

if not filas:
    raise SystemExit("No hay lecturas en los últimos 7 días")

os.makedirs("Elsys", exist_ok=True)
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump([filas[k] for k in sorted(filas)], f, indent=2)
print("Lecturas guardadas:", len(filas))
