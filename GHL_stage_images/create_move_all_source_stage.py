import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path


LOCATION_ID = "rOffiuhlTR58AGMnG1BF"
SOURCE_PIPELINE = "zOvZfrZhx9CizWRMOjIP"
SOURCE_STAGE = "2fe22ea0-bbb2-49ad-9f70-ae64a885e0ac"
TARGET_PIPELINE = "nRkKocmkVuJDYGV5N22H"
TARGET_STAGE = "6ab8f0cb-ff41-4cd8-b7e4-2949b66c8478"
CREDENTIAL = {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


ROOT = Path(__file__).resolve().parents[1]
ENV = load_env(ROOT / ".env.local")
BASE = ENV["N8N_BASE_URL"].rstrip("/")
HEADERS = {
    "X-N8N-API-KEY": ENV["N8N_API_KEY"],
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def api(path: str, method: str = "GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{BASE}/api/v1{path}", data=body, method=method, headers=HEADERS
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"n8n HTTP {error.code}: {detail}") from error
    return json.loads(content) if content else None


def node(name, node_type, parameters, position, type_version, **extra):
    result = {
        "parameters": parameters,
        "id": str(uuid.uuid4()),
        "name": name,
        "type": node_type,
        "typeVersion": type_version,
        "position": position,
    }
    result.update(extra)
    return result


def create_workflow():
    webhook_path = f"ghl-mover-stage-{uuid.uuid4().hex[:12]}"
    trigger = node(
        "Ejecutar movimiento unico",
        "n8n-nodes-base.webhook",
        {"httpMethod": "POST", "path": webhook_path, "responseMode": "lastNode", "options": {}},
        [0, 300],
        2,
        webhookId=str(uuid.uuid4()),
    )
    config = node(
        "Configurar origen y destino",
        "n8n-nodes-base.code",
        {"jsCode": f"""return [{{ json: {{
  locationId: '{LOCATION_ID}',
  sourcePipelineId: '{SOURCE_PIPELINE}',
  sourceStageId: '{SOURCE_STAGE}',
  targetPipelineId: '{TARGET_PIPELINE}',
  targetStageId: '{TARGET_STAGE}'
}} }}];"""},
        [240, 300],
        2,
    )
    search = node(
        "Descargar oportunidades del pipeline origen",
        "n8n-nodes-base.httpRequest",
        {
            "url": "https://services.leadconnectorhq.com/opportunities/search",
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "sendQuery": True,
            "queryParameters": {"parameters": [
                {"name": "locationId", "value": "={{ $json.locationId }}"},
                {"name": "pipelineId", "value": "={{ $json.sourcePipelineId }}"},
                {"name": "status", "value": "all"},
                {"name": "limit", "value": "100"},
            ]},
            "sendHeaders": True,
            "headerParameters": {"parameters": [
                {"name": "Accept", "value": "application/json"},
                {"name": "Version", "value": "v3"},
            ]},
            "options": {"pagination": {"pagination": {
                "parameters": {"parameters": [
                    {"name": "page", "value": "={{ $pageCount + 1 }}"}
                ]},
                "paginationCompleteWhen": "other",
                "completeExpression": "={{ ($response.body.opportunities || []).length < 100 }}",
                "limitPagesFetched": True,
                "maxRequests": 1000,
                "requestInterval": 500,
            }}},
        },
        [500, 300],
        4.2,
        retryOnFail=True,
        maxTries=5,
        waitBetweenTries=10000,
        credentials={"httpHeaderAuth": CREDENTIAL},
    )
    select = node(
        "Seleccionar solo el stage origen",
        "n8n-nodes-base.code",
        {"jsCode": f"""const SOURCE_PIPELINE = '{SOURCE_PIPELINE}';
const SOURCE_STAGE = '{SOURCE_STAGE}';
const TARGET_PIPELINE = '{TARGET_PIPELINE}';
const TARGET_STAGE = '{TARGET_STAGE}';
const selected = new Map();
for (const page of $input.all()) {{
  const opportunities = page.json.opportunities ?? page.json.body?.opportunities ?? [];
  for (const opportunity of opportunities) {{
    if (!opportunity.id) continue;
    if (opportunity.pipelineId !== SOURCE_PIPELINE) continue;
    if (opportunity.pipelineStageId !== SOURCE_STAGE) continue;
    selected.set(opportunity.id, {{
      opportunityId: opportunity.id,
      targetPipelineId: TARGET_PIPELINE,
      targetStageId: TARGET_STAGE
    }});
  }}
}}
return [...selected.values()].map(json => ({{ json }}));"""},
        [760, 300],
        2,
    )
    move = node(
        "Mover todas al pipeline y stage destino",
        "n8n-nodes-base.httpRequest",
        {
            "method": "PUT",
            "url": "={{ 'https://services.leadconnectorhq.com/opportunities/' + $json.opportunityId }}",
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [
                {"name": "Accept", "value": "application/json"},
                {"name": "Version", "value": "v3"},
                {"name": "Content-Type", "value": "application/json"},
            ]},
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": "={{ { pipelineId: $json.targetPipelineId, pipelineStageId: $json.targetStageId } }}",
            "options": {"batching": {"batch": {"batchSize": 5, "batchInterval": 1000}}},
        },
        [1020, 300],
        4.2,
        retryOnFail=True,
        maxTries=5,
        waitBetweenTries=10000,
        credentials={"httpHeaderAuth": CREDENTIAL},
    )
    summary = node(
        "Resumen final",
        "n8n-nodes-base.code",
        {"jsCode": f"""return [{{ json: {{
  completed: true,
  moved: $input.all().length,
  locationId: '{LOCATION_ID}',
  sourcePipelineId: '{SOURCE_PIPELINE}',
  sourceStageId: '{SOURCE_STAGE}',
  targetPipelineId: '{TARGET_PIPELINE}',
  targetStageId: '{TARGET_STAGE}'
}} }}];"""},
        [1280, 300],
        2,
    )
    nodes = [trigger, config, search, select, move, summary]
    connections = {
        trigger["name"]: {"main": [[{"node": config["name"], "type": "main", "index": 0}]]},
        config["name"]: {"main": [[{"node": search["name"], "type": "main", "index": 0}]]},
        search["name"]: {"main": [[{"node": select["name"], "type": "main", "index": 0}]]},
        select["name"]: {"main": [[{"node": move["name"], "type": "main", "index": 0}]]},
        move["name"]: {"main": [[{"node": summary["name"], "type": "main", "index": 0}]]},
    }
    created = api("/workflows", "POST", {
        "name": "GHL - Mover TODO stage origen a destino - ejecucion unica",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1"},
    })
    activated = api(f"/workflows/{created['id']}/activate", "POST")
    return activated, webhook_path


if __name__ == "__main__":
    workflow, path = create_workflow()
    print(json.dumps({
        "id": workflow["id"],
        "name": workflow["name"],
        "active": workflow["active"],
        "webhookUrl": f"{BASE}/webhook/{path}",
    }, ensure_ascii=True))
