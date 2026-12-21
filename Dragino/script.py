import os, json, requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

ID = os.environ.get("SENSOR_ID", "urn:ngsi-ld:IndoorEnvironmentObserved:urn:ngsi:UCLM_Draginov1")
ARCHIVO = os.environ.get("ARCHIVO", "dragino-despacho/datos.json")
NOMBRES = {"temperature": "temperatura", "relativehumidity": "humedad", "co2": "co2"}
limite = datetime.now(timezone.utc) - timedelta(days=7)
cabeceras = {"Authorization": f"Bearer {os.environ['QINGPING_TOKEN']}"}

def campo_de(clave):
    return NOMBRES.get(clave.split("/")[-1].split("#")[-1].lower())

def pedir(partes, path, params):
    url = urlunsplit(partes._replace(path=path, query=urlencode(params, safe=":,/")))
    r = requests.get(url, headers=cabeceras, timeout=60)
    if not r.ok:
        raise SystemExit(f"Error {r.status_code}: {r.text[:300]}")
    datos = r.json()
    return datos if isinstance(datos, list) else [datos]

def a_fecha(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))

p = urlsplit(os.environ["QINGPING_URL"].strip())
q = dict(parse_qsl(p.query))
q["id"] = ID

actual = [e for e in pedir(p, p.path.replace("/temporal/", "/"),
                           {k: q[k] for k in ("id", "type") if k in q})
          if e.get("id") == ID]
if not actual:
    raise SystemExit(f"No existe la entidad {ID}")
print("Atributos de la entidad:", sorted(k for k in actual[0] if k not in ("@context",)))
atributos = sorted({k for e in actual for k in e if campo_de(k)})
print("Atributos que se graficarán:", atributos)

q["options"] = "sysAttrs"
if "timerel" in q:
    q["timerel"] = "after"
    q["timeAt"] = limite.strftime("%Y-%m-%dT%H:%M:%SZ")
    q.pop("endTimeAt", None)

filas, recibidas = {}, {}
for a in atributos:
    q["attrs"] = a
    for entidad in pedir(p, p.path, q):
        if entidad.get("id") != ID:
            continue
        for clave, valores in entidad.items():
            campo = campo_de(clave)
            if not campo:
                continue
            valores = valores if isinstance(valores, list) else [valores]
            print("Muestra", campo, str(valores[:1])[:250])
            for d in valores:
                valor = d.get("value")
                texto = d.get("observedAt") or d.get("modifiedAt") or d.get("createdAt")
                if valor is None or not texto:
                    continue
                momento = a_fecha(texto)
                if momento.tzinfo is None:
                    momento = momento.replace(tzinfo=timezone.utc)
                if momento < limite:
                    continue
                if campo == "humedad" and valor <= 1:
                    valor = round(valor * 100, 1)
                fecha = momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                filas.setdefault(fecha, {"fecha": fecha})[campo] = valor
                recibidas[campo] = recibidas.get(campo, 0) + 1

print("Recibidas:", recibidas)
if not filas:
    raise SystemExit("No hay lecturas con fecha en los últimos 7 días")

os.makedirs(os.path.dirname(ARCHIVO) or ".", exist_ok=True)
with open(ARCHIVO, "w", encoding="utf-8") as f:
    json.dump([filas[k] for k in sorted(filas)], f, indent=2)
