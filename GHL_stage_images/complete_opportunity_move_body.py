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

extract = next(node for node in workflow["nodes"] if node["name"] == "Extraer oportunidades con contacto")
code = extract["parameters"]["jsCode"]
marker = "      opportunityName: opportunity.name || '',\n"
addition = """      opportunityName: opportunity.name || '',
      opportunityStatus: opportunity.status || 'open',
      monetaryValue: opportunity.monetaryValue ?? 0,
      assignedTo: opportunity.assignedTo || null,
"""
if "opportunityStatus:" not in code:
    if marker not in code:
        raise RuntimeError("No se encontro opportunityName en el extractor")
    code = code.replace(marker, addition, 1)
extract["parameters"]["jsCode"] = code

update = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
update["parameters"].pop("jsonBody", None)
update["parameters"].pop("specifyBody", None)
update["parameters"]["bodyParameters"] = {"parameters": [
    {"name": "pipelineId", "value": "={{ $json.targetPipelineId }}"},
    {"name": "pipelineStageId", "value": "={{ $json.targetStageId }}"},
    {"name": "name", "value": "={{ $json.opportunityName }}"},
    {"name": "status", "value": "={{ $json.opportunityStatus || 'open' }}"},
    {"name": "monetaryValue", "value": "={{ Number($json.monetaryValue || 0) }}"},
]}

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_extract = next(node for node in updated["nodes"] if node["name"] == "Extraer oportunidades con contacto")
updated_http = next(node for node in updated["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
body_fields = updated_http["parameters"]["bodyParameters"]["parameters"]
body_names = [field.get("name") for field in body_fields]
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "extractsOriginalOpportunityData": all(value in updated_extract["parameters"]["jsCode"] for value in ["opportunityStatus", "monetaryValue", "assignedTo"]),
    "bodyMode": "Using Fields Below",
    "updateBodyFields": {field: field in body_names for field in ["pipelineId", "pipelineStageId", "name", "status", "monetaryValue"]},
    "allBodyValuesPresent": all(field.get("value") for field in body_fields),
    "legacyJsonBodyRemoved": "jsonBody" not in updated_http["parameters"],
}, indent=2, ensure_ascii=False))
