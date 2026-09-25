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

search = next(node for node in workflow["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
params = search["parameters"]["queryParameters"]["parameters"]
params[:] = [
    parameter for parameter in params
    if parameter.get("name") not in {"pipelineId", "pipelineStageId"}
]
location_index = next(index for index, parameter in enumerate(params) if parameter.get("name") == "locationId")
params.insert(location_index + 1, {"name": "pipelineId", "value": "={{ $json.pipelineId }}"})

config = next(node for node in workflow["nodes"] if node["name"] == "Configurar locations")
if source_pipeline not in config["parameters"]["jsCode"]:
    raise RuntimeError("El pipeline de origen no esta configurado en Configurar locations")

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_search = next(node for node in updated["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
query_names = [parameter["name"] for parameter in updated_search["parameters"]["queryParameters"]["parameters"]]
field_filter = next(node for node in updated["nodes"] if node["name"] == "Filtrar RNqq con archivo")
update = next(node for node in updated["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "sourcePipelineConfigured": source_pipeline in config["parameters"]["jsCode"],
    "searchFiltersBySourcePipeline": "pipelineId" in query_names,
    "searchFiltersBySourceStage": "pipelineStageId" in query_names,
    "requiresRNqqWithFile": "if (isEmpty) continue" in field_filter["parameters"]["jsCode"],
    "updatesTargetPipelineAndStage": all(key in update["parameters"]["jsonBody"] for key in ["pipelineId", "pipelineStageId"]),
}, indent=2, ensure_ascii=False))
