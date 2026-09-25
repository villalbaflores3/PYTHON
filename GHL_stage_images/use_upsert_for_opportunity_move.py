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
node = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")

node["parameters"]["method"] = "POST"
node["parameters"]["url"] = "https://services.leadconnectorhq.com/opportunities/upsert"
node["parameters"].pop("jsonBody", None)
node["parameters"].pop("specifyBody", None)
node["parameters"]["bodyParameters"] = {"parameters": [
    {"name": "id", "value": "={{ $json.opportunityId }}"},
    {"name": "locationId", "value": "={{ $json.locationId }}"},
    {"name": "contactId", "value": "={{ $json.contactId }}"},
    {"name": "pipelineId", "value": "={{ $json.targetPipelineId }}"},
    {"name": "pipelineStageId", "value": "={{ $json.targetStageId }}"},
    {"name": "name", "value": "={{ $json.opportunityName }}"},
    {"name": "status", "value": "={{ $json.opportunityStatus || 'open' }}"},
    {"name": "monetaryValue", "value": "={{ Number($json.monetaryValue || 0) }}"},
    {"name": "followers", "value": "={{ [] }}"},
    {"name": "isRemoveAllFollowers", "value": "={{ false }}"},
    {"name": "followersActionType", "value": "add"},
]}

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_node = next(node for node in updated["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
fields = updated_node["parameters"]["bodyParameters"]["parameters"]
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "method": updated_node["parameters"]["method"],
    "url": updated_node["parameters"]["url"],
    "bodyFields": [field["name"] for field in fields],
    "allValuesConfigured": all(field.get("value") for field in fields),
}, indent=2, ensure_ascii=False))
