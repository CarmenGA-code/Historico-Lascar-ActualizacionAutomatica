import os, json, requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

ARCHIVO = "58:2D:34:85:42:94/datos.json"
NOMBRES = {"temperature": "temperatura", "relativehumidity": "humedad", "co2": "co2"}
limite = datetime.now(timezone.utc) - timedelta(days=7)
cabeceras = {"Authorization": f"Bearer {os.environ['QINGPING_TOKEN']}"}

def campo_de(clave):
    return NOMBRES.get(clave.split("/")[-1].split("#")[-1].lower())

def a_fecha(texto):
    d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def pedir(partes, path, params):
    url = urlunsplit(partes._replace(path=path, query=urlencode(params, safe=":,/")))
    r = requests.get(url, headers=cabeceras, timeout=60)
    if not r.ok:
        raise SystemExit(f"Error {r.status_code}: {r.text[:300]}")
    datos = r.json()
    return datos if isinstance(datos, list) else [datos]

p = urlsplit(os.environ["QINGPING_URL"].strip())
q = dict(parse_qsl(p.query))

# 1. Nombres reales de los atributos (petición del valor actual)
actual = pedir(p, p.path.replace("/temporal/", "/"), {k: q[k] for k in ("id", "type") if k in q})
atributos = sorted({k for e in actual for k in e if campo_de(k)})
print("Atributos encontrados:", atributos)

# 2. Histórico de esos atributos
q["attrs"] = ",".join(atributos)
q.setdefault("options", "temporalValues")
if "timerel" in q:
    q["timerel"] = "after"
    q["timeAt"] = limite.strftime("%Y-%m-%dT%H:%M:%SZ")
    q.pop("endTimeAt", None)
historico = pedir(p, p.path, q)

filas = {}
if os.path.exists(ARCHIVO):
    with open(ARCHIVO, encoding="utf-8") as f:
        filas = {x["fecha"]: x for x in json.load(f)}

recibidas = {}
for entidad in historico:
    for clave, attr in entidad.items():
        campo = campo_de(clave)
        if not campo:
            continue
        for d in attr if isinstance(attr, list) else [attr]:
            pares = d["values"] if "values" in d else [(d.get("value"), d.get("observedAt") or d.get("modifiedAt"))]
            for valor, fecha in pares:
                if valor is None or not fecha:
                    continue
                if campo == "humedad" and valor <= 1:
                    valor = round(valor * 100, 1)
                fecha = a_fecha(fecha).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                filas.setdefault(fecha, {"fecha": fecha})[campo] = valor
                recibidas[campo] = recibidas.get(campo, 0) + 1

salida = sorted((x for x in filas.values() if a_fecha(x["fecha"]) >= limite), key=lambda x: x["fecha"])
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump(salida, f, indent=2)
print("Recibidas:", recibidas, "Guardadas:", len(salida))
