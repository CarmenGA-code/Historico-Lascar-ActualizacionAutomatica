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

def limpio(v):
    if isinstance(v, dict):
        return limpio(v.get("@value", v.get("value")))
    if isinstance(v, list) and len(v) == 1:
        return limpio(v[0])
    return v

def buscar_pares(x):
    """Encuentra los pares (valor, fecha) sea cual sea el formato."""
    if isinstance(x, list):
        if len(x) == 2:
            valor, fecha = limpio(x[0]), limpio(x[1])
            if isinstance(valor, (int, float)) and isinstance(fecha, str):
                yield valor, fecha
                return
        for i in x:
            yield from buscar_pares(i)
    elif isinstance(x, dict):
        fecha = limpio(x.get("observedAt") or x.get("modifiedAt"))
        if "value" in x and fecha:
            yield limpio(x["value"]), fecha
        else:
            for v in x.values():
                yield from buscar_pares(v)

def pedir(partes, path, params):
    url = urlunsplit(partes._replace(path=path, query=urlencode(params, safe=":,/")))
    r = requests.get(url, headers=cabeceras, timeout=60)
    if not r.ok:
        raise SystemExit(f"Error {r.status_code}: {r.text[:300]}")
    datos = r.json()
    return datos if isinstance(datos, list) else [datos]

def contar(res):
    return sum(1 for e in res for k, v in e.items() if campo_de(k) for _ in buscar_pares(v))

p = urlsplit(os.environ["QINGPING_URL"].strip())
q = dict(parse_qsl(p.query))

# Nombres reales de los atributos
actual = pedir(p, p.path.replace("/temporal/", "/"), {k: q[k] for k in ("id", "type") if k in q})
atributos = sorted({k for e in actual for k in e if campo_de(k)})
print("Atributos encontrados:", atributos)

q.setdefault("options", "temporalValues")
if "timerel" in q:
    q["timerel"] = "after"
    q["timeAt"] = limite.strftime("%Y-%m-%dT%H:%M:%SZ")
    q.pop("endTimeAt", None)

# Histórico, una medida cada vez
historico = []
for a in atributos:
    q["attrs"] = a
    res = pedir(p, p.path, q)
    print(campo_de(a), "por observedAt:", contar(res), str(res)[:300])
    if contar(res) < 2:
        otra = {**q, "timeproperty": "modifiedAt", "timerel": "after",
                "timeAt": limite.strftime("%Y-%m-%dT%H:%M:%SZ")}
        try:
            res2 = pedir(p, p.path, otra)
            print(campo_de(a), "por modifiedAt:", contar(res2), str(res2)[:300])
            res += res2
        except SystemExit as error:
            print(campo_de(a), "modifiedAt no funciona:", error)
    historico += res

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
        for valor, fecha in buscar_pares(attr):
            if not isinstance(valor, (int, float)):
                continue
            fecha = a_fecha(fecha).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            filas.setdefault(fecha, {"fecha": fecha})[campo] = valor
            recibidas[campo] = recibidas.get(campo, 0) + 1

# La humedad llega entre 0 y 1: se pasa a porcentaje
for fila in filas.values():
    if "humedad" in fila and fila["humedad"] <= 1:
        fila["humedad"] = round(fila["humedad"] * 100, 1)

salida = sorted((x for x in filas.values() if a_fecha(x["fecha"]) >= limite), key=lambda x: a_fecha(x["fecha"]))
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump(salida, f, indent=2)
print("Recibidas:", recibidas, "Guardadas:", len(salida))
