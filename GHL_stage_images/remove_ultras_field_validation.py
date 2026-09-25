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
        f"{base_url}/api/v1{path}",
        data=body,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-N8N-API-KEY": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


workflow_id = "JwO1rZoU7MVjiymq"
workflow = api(f"/workflows/{workflow_id}")

contact_node = "Obtener contacto completo - ULTRAS"
filter_node = "Filtrar campo RNqq vacio"
conversation_node = "Buscar conversaciones - ULTRAS"
prepare_node = "Preparar conversaciones"

workflow["nodes"] = [
    node for node in workflow["nodes"]
    if node["name"] not in {contact_node, filter_node}
]
workflow["connections"].pop(contact_node, None)
workflow["connections"].pop(filter_node, None)
workflow["connections"]["Extraer contactos unicos"] = {
    "main": [[{"node": conversation_node, "type": "main", "index": 0}]]
}

prepare = next(node for node in workflow["nodes"] if node["name"] == prepare_node)
prepare["parameters"]["jsCode"] = prepare["parameters"]["jsCode"].replace(
    "$('Filtrar campo RNqq vacio').all()",
    "$('Extraer contactos unicos').all()",
)

payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": workflow.get("settings", {}),
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

updated = api(f"/workflows/{workflow_id}", "PUT", payload)
node_names = {node["name"] for node in updated["nodes"]}
next_node = updated["connections"]["Extraer contactos unicos"]["main"][0][0]["node"]
prepare = next(node for node in updated["nodes"] if node["name"] == prepare_node)

print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "removedContactLookup": contact_node not in node_names,
    "removedFieldValidation": filter_node not in node_names,
    "contactsConnectDirectlyTo": next_node,
    "prepareUsesAllContacts": "$('Extraer contactos unicos').all()" in prepare["parameters"]["jsCode"],
}, indent=2, ensure_ascii=False))
