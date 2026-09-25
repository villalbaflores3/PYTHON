import copy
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


source_id = "cPKR5u6ns0EWgQKO"
ultras_location = "rv3G4e27lyqoptqQIXZr"
ultras_stage = "cdddf1f7-f558-4807-bb59-d2afe901432b"
ultras_front_field = "1C1dwKuTOiqiBWPz7cW5"
ultras_credential = {
    "id": "3z0sWg0zXGxZ67R9",
    "name": "GHL notificador ULTRA",
}
new_name = "GHL - Contactos e imagenes por stage LIMPIEZA IMAGENES - ULTRAS"

source = api(f"/workflows/{source_id}")
workflow = copy.deepcopy(source)

rename = {}
for node in workflow["nodes"]:
    old_name = node["name"]
    new_node_name = old_name.replace("LIBRES", "ULTRAS")
    rename[old_name] = new_node_name
    node["name"] = new_node_name

    parameters_text = json.dumps(node.get("parameters", {}), ensure_ascii=False)
    parameters_text = parameters_text.replace(
        "rOffiuhlTR58AGMnG1BF", ultras_location
    )
    parameters_text = parameters_text.replace(
        "48376c5b-3761-478d-a003-cd5054b30dee", ultras_stage
    )
    parameters_text = parameters_text.replace(
        "RNqqp5NsB9BjxzMubcS5", ultras_front_field
    )
    parameters_text = parameters_text.replace(
        "credentialRoute: 'LIBRES'", "credentialRoute: 'ULTRAS'"
    )
    parameters_text = parameters_text.replace(
        '"rightValue": "LIBRES"', '"rightValue": "ULTRAS"'
    )
    parameters_text = parameters_text.replace("Location principal", "ULTRAS")
    node["parameters"] = json.loads(parameters_text)

    if node["type"] == "n8n-nodes-base.httpRequest":
        credentials = node.get("credentials", {})
        if "httpHeaderAuth" in credentials:
            credentials["httpHeaderAuth"] = copy.deepcopy(ultras_credential)

new_connections = {}
for old_from, outputs in workflow["connections"].items():
    new_from = rename.get(old_from, old_from)
    cloned_outputs = copy.deepcopy(outputs)
    for branch in cloned_outputs.get("main", []):
        for edge in branch:
            edge["node"] = rename.get(edge["node"], edge["node"])
    new_connections[new_from] = cloned_outputs

payload = {
    "name": new_name,
    "nodes": workflow["nodes"],
    "connections": new_connections,
    "settings": {
        "executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")
    },
}

created = api("/workflows", "POST", payload)
config_node = next(
    node for node in created["nodes"] if node["name"] == "Configurar locations"
)
filter_node = next(
    node for node in created["nodes"] if node["name"] == "Filtrar campo RNqq vacio"
)
http_nodes = [
    node for node in created["nodes"] if node["type"] == "n8n-nodes-base.httpRequest"
]
execute_node = next(
    node
    for node in created["nodes"]
    if node["name"] == "Enviar a Guardar datos Campos INEs"
)

print(
    json.dumps(
        {
            "id": created["id"],
            "name": created["name"],
            "active": created["active"],
            "nodes": len(created["nodes"]),
            "locationConfigured": ultras_location in config_node["parameters"]["jsCode"],
            "stageConfigured": ultras_stage in config_node["parameters"]["jsCode"],
            "frontFieldConfigured": ultras_front_field
            in filter_node["parameters"]["jsCode"],
            "allHttpCredentialsAreUltras": all(
                node.get("credentials", {}).get("httpHeaderAuth", {}).get("id")
                == ultras_credential["id"]
                for node in http_nodes
            ),
            "targetWorkflowId": execute_node["parameters"]["workflowId"]["value"],
        },
        indent=2,
    )
)
