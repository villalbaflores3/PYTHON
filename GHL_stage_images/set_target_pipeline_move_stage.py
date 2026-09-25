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
pipeline_id = "zOvZfrZhx9CizWRMOjIP"
stage_id = "d6a4b6a0-b5fa-4ded-ada9-d4d6e34185f1"
workflow = api(f"/workflows/{workflow_id}")

extract = next(node for node in workflow["nodes"] if node["name"] == "Extraer oportunidades con contacto")
code = extract["parameters"]["jsCode"]
if "targetPipelineId" not in code:
    code = code.replace(
        f"targetStageId: '{stage_id}',",
        f"targetPipelineId: '{pipeline_id}',\n      targetStageId: '{stage_id}',",
    )
extract["parameters"]["jsCode"] = code

update = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
update["parameters"]["jsonBody"] = "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}"

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_extract = next(node for node in updated["nodes"] if node["name"] == "Extraer oportunidades con contacto")
updated_http = next(node for node in updated["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "targetPipelineConfigured": pipeline_id in updated_extract["parameters"]["jsCode"],
    "targetStageConfigured": stage_id in updated_extract["parameters"]["jsCode"],
    "requestUpdatesPipelineAndStage": all(value in updated_http["parameters"]["jsonBody"] for value in ["pipelineId", "pipelineStageId"]),
}, indent=2, ensure_ascii=False))
