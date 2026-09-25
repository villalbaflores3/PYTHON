import json
import urllib.error
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base_url = env["N8N_BASE_URL"].rstrip("/")
api_key = env["N8N_API_KEY"]


def api(path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}", data=body, method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json", "X-N8N-API-KEY": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


workflow_id = "MT4rXFLp5KqMWr6R"
workflow = api(f"/workflows/{workflow_id}")
guard_names = {
    "Preparar validacion campo INE", "Elegir cuenta para validar INE",
    "Consultar contacto LIBRES - validar INE", "Consultar contacto ULTRAS - validar INE",
    "Validar campo upload INE vacio", "Campo upload INE esta vacio",
    "Omitir contacto - INE ya guardada",
}

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]

# Conservar la propuesta completa en una copia inactiva para revisión.
review = api("/workflows", "POST", {
    "name": "GHL Guardar datos Campos INE's - REVISION VALIDACION UPLOAD",
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": settings,
})

# Restaurar en el original la ruta exacta Webhook -> Separar attachments1.
restored_nodes = [node for node in workflow["nodes"] if node["name"] not in guard_names]
restored_connections = {
    name: value for name, value in workflow["connections"].items() if name not in guard_names
}
restored_connections["Webhook"] = {
    "main": [[{"node": "Separar attachments1", "type": "main", "index": 0}]]
}
restored = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"],
    "nodes": restored_nodes,
    "connections": restored_connections,
    "settings": settings,
})

restored_names = {node["name"] for node in restored["nodes"]}
webhook_target = restored["connections"]["Webhook"]["main"][0][0]["node"]
print(json.dumps({
    "original": {
        "id": restored["id"], "active": restored["active"],
        "guardNodesRemoved": not bool(guard_names & restored_names),
        "webhookConnectsTo": webhook_target,
    },
    "reviewCopy": {
        "id": review["id"], "name": review["name"], "active": review["active"],
        "guardNodesPresent": guard_names.issubset({node["name"] for node in review["nodes"]}),
    },
}, indent=2, ensure_ascii=False))
