import os, json, requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, unquote

ARCHIVO = "58:2D:34:85:42:94/datos.json"
NOMBRES = {"temperature": "temperatura", "relativehumidity": "humedad", "co2": "co2"}
limite = datetime.now(timezone.utc) - timedelta(days=7)

def a_fecha(texto):
    d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

p = urlsplit(os.environ["QINGPING_URL"].strip())
q = dict(parse_qsl(p.query))
q["options"] = "sysAttrs"            # incluye la hora de guardado
if "urn:" in unquote(p.path):
    q.pop("attrs", None)             # pide todas las medidas
if "timerel" in q:
    q["timerel"] = "after"
    q["timeAt"] = limite.strftime("%Y-%m-%dT%H:%M:%SZ")
    q.pop("endTimeAt", None)
url = urlunsplit(p._replace(query=urlencode(q, safe=":,/")))

r = requests.get(url, headers={"Authorization": f"Bearer {os.environ['QINGPING_TOKEN']}"}, timeout=60)
r.raise_for_status()
resp = r.json()

filas = {}
if os.path.exists(ARCHIVO):
    with open(ARCHIVO, encoding="utf-8") as f:
        filas = {x["fecha"]: x for x in json.load(f)}

recibidas = {}
for entidad in resp if isinstance(resp, list) else [resp]:
    for clave, attr in entidad.items():
        campo = NOMBRES.get(clave.split("/")[-1].split("#")[-1].lower())
        if not campo:
            continue
        for d in attr if isinstance(attr, list) else [attr]:
            valor = d.get("value")
            fecha = d.get("observedAt") or d.get("modifiedAt") or d.get("createdAt")
            if valor is None or not fecha:
                continue
            if campo == "humedad" and valor <= 1:
                valor = round(valor * 100, 1)
            fecha = a_fecha(fecha).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            filas.setdefault(fecha, {"fecha": fecha})[campo] = valor
            recibidas[campo] = recibidas.get(campo, 0) + 1

if not recibidas:
    raise SystemExit(f"Sin datos legibles: {str(resp)[:600]}")

salida = sorted((x for x in filas.values() if a_fecha(x["fecha"]) >= limite), key=lambda x: x["fecha"])
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump(salida, f, indent=2)
print(f"Recibidas: {recibidas}. Guardadas: {len(salida)}")
