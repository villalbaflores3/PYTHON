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
old_stage = "48376c5b-3761-478d-a003-cd5054b30dee"
source_stage = "76877b78-3b70-4e1c-9b9e-ea5cd7e7052e"
source_pipeline = "dUYKSt8FLLuvutkBf8nQ"
workflow = api(f"/workflows/{workflow_id}")

config = next(node for node in workflow["nodes"] if node["name"] == "Configurar locations")
config_code = config["parameters"]["jsCode"].replace(old_stage, source_stage)
config["parameters"]["jsCode"] = config_code

search = next(node for node in workflow["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
params = search["parameters"]["queryParameters"]["parameters"]
params[:] = [parameter for parameter in params if parameter.get("name") not in {"pipelineId", "pipelineStageId"}]
location_index = next(index for index, parameter in enumerate(params) if parameter.get("name") == "locationId")
params.insert(location_index + 1, {"name": "pipelineStageId", "value": "={{ $json.stageId }}"})

extract = next(node for node in workflow["nodes"] if node["name"] == "Extraer oportunidades con contacto")
lines = extract["parameters"]["jsCode"].splitlines()
lines = [line for line in lines if source_pipeline not in line or "opportunity.pipelineId" not in line]
extract_code = "\n".join(lines).replace(old_stage, source_stage)
extract["parameters"]["jsCode"] = extract_code

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_config = next(node for node in updated["nodes"] if node["name"] == "Configurar locations")
updated_search = next(node for node in updated["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
updated_extract = next(node for node in updated["nodes"] if node["name"] == "Extraer oportunidades con contacto")
query_names = [parameter["name"] for parameter in updated_search["parameters"]["queryParameters"]["parameters"]]
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "sourceStageConfigured": source_stage in updated_config["parameters"]["jsCode"],
    "apiFiltersByStage": "pipelineStageId" in query_names,
    "apiFiltersByPipeline": "pipelineId" in query_names,
    "localPipelineFilterRemoved": source_pipeline not in updated_extract["parameters"]["jsCode"],
}, indent=2, ensure_ascii=False))
