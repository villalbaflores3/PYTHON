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


workflow_id = "JwO1rZoU7MVjiymq"
workflow = api(f"/workflows/{workflow_id}")
node = next(node for node in workflow["nodes"] if node["name"] == "Resultado por contacto")
code = node["parameters"]["jsCode"]
old_filter = "contact.requiredCustomFieldIsEmpty && contact.hasImages"
if old_filter not in code and ".filter(contact => contact.hasImages)" not in code:
    raise RuntimeError("No se encontro el filtro esperado; no se hicieron cambios")
node["parameters"]["jsCode"] = code.replace(old_filter, "contact.hasImages")

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": settings,
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

updated = api(f"/workflows/{workflow_id}", "PUT", payload)
updated_node = next(node for node in updated["nodes"] if node["name"] == "Resultado por contacto")
updated_code = updated_node["parameters"]["jsCode"]
print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "filtersOnlyImages": ".filter(contact => contact.hasImages)" in updated_code,
    "stillValidatesEmptyField": old_filter in updated_code,
}, indent=2, ensure_ascii=False))
