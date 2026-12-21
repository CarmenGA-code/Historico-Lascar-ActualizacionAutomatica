todas = pedir(p, p.path.replace("/temporal/", "/"), {"type": "IndoorEnvironmentObserved", "limit": "100"})
print("Ids accesibles con el token:", sorted({e.get("id") for e in todas}))
