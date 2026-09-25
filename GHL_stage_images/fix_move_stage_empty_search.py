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

search = next(node for node in workflow["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
query = search["parameters"]["queryParameters"]["parameters"]
query[:] = [parameter for parameter in query if parameter.get("name") != "pipelineId"]
pagination = search["parameters"].setdefault("options", {}).setdefault("pagination", {}).setdefault("pagination", {})
pagination["paginationMode"] = "updateAParameterInEachRequest"
pagination["parameters"] = {"parameters": [{
    "type": "qs", "name": "page", "value": "={{ $pageCount + 1 }}"
}]}
pagination["paginationCompleteWhen"] = "other"
pagination["completeExpression"] = "={{ ($response.body.opportunities || []).length < 100 }}"
pagination["limitPagesFetched"] = True
pagination["maxRequests"] = 1000
pagination["requestInterval"] = 2000

contact = next(node for node in workflow["nodes"] if node["name"] == "Obtener contacto completo - LIBRES")
batch = contact["parameters"].setdefault("options", {}).setdefault("batching", {}).setdefault("batch", {})
batch["batchSize"] = 1
batch["batchInterval"] = 2000

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
})

updated_search = next(node for node in updated["nodes"] if node["name"] == "Buscar todas las oportunidades - LIBRES")
updated_contact = next(node for node in updated["nodes"] if node["name"] == "Obtener contacto completo - LIBRES")
query_names = [parameter["name"] for parameter in updated_search["parameters"]["queryParameters"]["parameters"]]
updated_pagination = updated_search["parameters"]["options"]["pagination"]["pagination"]
updated_batch = updated_contact["parameters"]["options"]["batching"]["batch"]
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "searchFilters": query_names,
    "originPipelineFilterRemoved": "pipelineId" not in query_names,
    "paginationMode": updated_pagination.get("paginationMode"),
    "paginationParameterType": updated_pagination["parameters"]["parameters"][0].get("type"),
    "paginationIntervalMs": updated_pagination.get("requestInterval"),
    "contactIntervalMs": updated_batch.get("batchInterval"),
}, indent=2, ensure_ascii=False))
