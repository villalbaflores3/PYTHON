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


workflow_id = "6dnHoGflilptN420"
workflow = api(f"/workflows/{workflow_id}")

field_filter = next(node for node in workflow["nodes"] if node["name"] == "Filtrar RNqq con archivo")
code = field_filter["parameters"]["jsCode"]
code = code.replace("return output.slice(0, 1);", "return output;")
code = code.replace("return output;", "// MODO PRUEBA: procesar solamente una oportunidad.\nreturn output.slice(0, 1);", 1)
field_filter["parameters"]["jsCode"] = code

move = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
move["parameters"].setdefault("options", {})["response"] = {
    "response": {
        "fullResponse": True,
        "neverError": True,
        "responseFormat": "json",
    }
}
move["retryOnFail"] = False

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"] + " - PRUEBA 1 OPORTUNIDAD",
    "nodes": workflow["nodes"], "connections": workflow["connections"], "settings": settings,
})

updated_filter = next(node for node in updated["nodes"] if node["name"] == "Filtrar RNqq con archivo")
updated_move = next(node for node in updated["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
response_options = updated_move["parameters"]["options"]["response"]["response"]
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "limitedToOneOpportunity": "output.slice(0, 1)" in updated_filter["parameters"]["jsCode"],
    "fullResponse": response_options.get("fullResponse"),
    "neverError": response_options.get("neverError"),
    "retryOnFail": updated_move.get("retryOnFail"),
}, indent=2, ensure_ascii=False))
