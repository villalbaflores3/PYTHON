import json
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base = env["N8N_BASE_URL"].rstrip("/")
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json", "Content-Type": "application/json"}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "6dnHoGflilptN420"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
connections = workflow["connections"]

sheet = next(node for node in nodes if node["name"] == "Guardar datos en Google Sheet")
sheet["parameters"]["columns"] = {
    "mappingMode": "defineBelow",
    "value": {
        "CONTACTO": "={{ $json.contactId }}",
        "RFC": "={{ $json.rfc }}",
    },
    "matchingColumns": [],
    "schema": [
        {"id": "CONTACTO", "displayName": "CONTACTO", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
        {"id": "RFC", "displayName": "RFC", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
    ],
    "attemptToConvertTypes": False,
    "convertFieldsToString": True,
}

# The workflow ends after all qualifying rows are appended to Google Sheets.
connections["Filtrar RNqq con archivo"] = {"main": [[{"node": sheet["name"], "type": "main", "index": 0}]]}
connections.pop(sheet["name"], None)
connections.pop("Recuperar todos para mover", None)
connections.pop("Una oportunidad a la vez", None)
connections.pop("Esperar 1.5 segundos", None)
connections.pop("Mover oportunidad al nuevo stage", None)

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "GHL - LIBRES guardar Contact ID y RFC en Sheet",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})

print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "sheetColumns": ["CONTACTO", "RFC"],
    "contactoValue": "contactId",
    "hasPutPath": "Mover oportunidad al nuevo stage" in updated["connections"],
}, indent=2, ensure_ascii=False))
