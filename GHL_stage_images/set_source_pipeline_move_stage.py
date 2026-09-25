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
source_pipeline = "dUYKSt8FLLuvutkBf8nQ"
workflow = api(f"/workflows/{workflow_id}")

config = next(node for node in workflow["nodes"] if node["name"] == "Configurar locations")
code = config["parameters"]["jsCode"]
if "pipelineId:" not in code:
    code = code.replace(
        "stageId: '48376c5b-3761-478d-a003-cd5054b30dee',",
        f"pipelineId: '{source_pipeline}',\n    stageId: '48376c5b-3761-478d-a003-cd5054b30dee',",
    )
config["parameters"]["jsCode"] = code

search = next(node for node in workflow["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
params = search["parameters"]["queryParameters"]["parameters"]
params[:] = [param for param in params if param.get("name") != "pipelineId"]
stage_index = next((index for index, param in enumerate(params) if param.get("name") == "pipelineStageId"), 1)
params.insert(stage_index, {"name": "pipelineId", "value": "={{ $json.pipelineId }}"})

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_config = next(node for node in updated["nodes"] if node["name"] == "Configurar locations")
updated_search = next(node for node in updated["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
query_names = [param.get("name") for param in updated_search["parameters"]["queryParameters"]["parameters"]]
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "sourcePipelineConfigured": source_pipeline in updated_config["parameters"]["jsCode"],
    "searchFiltersByPipeline": "pipelineId" in query_names,
    "searchFiltersByStage": "pipelineStageId" in query_names,
}, indent=2, ensure_ascii=False))
