import json
import urllib.request
import uuid


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base = env["N8N_BASE_URL"].rstrip("/")
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json", "Content-Type": "application/json"}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


manual_name = "Ejecutar actualización manualmente"
request_name = "Obtener todos los pipelines LIBRES"
flatten_name = "Una fila por cada stage"
sheet_name = "Actualizar catálogo en Google Sheets"

nodes = [
    {
        "parameters": {}, "id": str(uuid.uuid4()), "name": manual_name,
        "type": "n8n-nodes-base.manualTrigger", "typeVersion": 1, "position": [0, 260],
    },
    {
        "parameters": {
            "url": "https://services.leadconnectorhq.com/opportunities/pipelines",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendQuery": True,
            "queryParameters": {"parameters": [{"name": "locationId", "value": "rOffiuhlTR58AGMnG1BF"}]},
            "sendHeaders": True,
            "headerParameters": {"parameters": [
                {"name": "Accept", "value": "application/json"},
                {"name": "Version", "value": "2021-07-28"},
            ]},
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": request_name,
        "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [250, 260],
        "retryOnFail": True, "maxTries": 5, "waitBetweenTries": 10000,
        "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
    },
    {
        "parameters": {
            "jsCode": """const rows = [];
for (const item of $input.all()) {
  const pipelines = item.json.pipelines ?? item.json.body?.pipelines ?? [];
  for (const pipeline of pipelines) {
    for (const stage of (pipeline.stages ?? [])) {
      if (!pipeline.id || !stage.id) continue;
      rows.push({ json: {
        pipeline_id: pipeline.id,
        pipeline_nombre: pipeline.name ?? '',
        stage_id: stage.id,
        stage_nombre: stage.name ?? ''
      }});
    }
  }
}
return rows;"""
        },
        "id": str(uuid.uuid4()), "name": flatten_name,
        "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [500, 260],
    },
    {
        "parameters": {
            "operation": "appendOrUpdate",
            "documentId": {
                "__rl": True, "value": "1lfPrW5uUqEl2KYsgk4UAZqO12kLZyUvFqdWjy0GqHII", "mode": "list",
                "cachedResultName": "USUARIOS",
                "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1lfPrW5uUqEl2KYsgk4UAZqO12kLZyUvFqdWjy0GqHII/edit",
            },
            "sheetName": {
                "__rl": True, "value": 1830191067, "mode": "list",
                "cachedResultName": "pipelines",
                "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1lfPrW5uUqEl2KYsgk4UAZqO12kLZyUvFqdWjy0GqHII/edit#gid=1830191067",
            },
            "columns": {
                "mappingMode": "defineBelow",
                "value": {
                    "pipeline_id": "={{ $json.pipeline_id }}",
                    "pipeline_nombre": "={{ $json.pipeline_nombre }}",
                    "stage_id": "={{ $json.stage_id }}",
                    "stage_nombre": "={{ $json.stage_nombre }}",
                },
                "matchingColumns": ["stage_id"],
                "schema": [
                    {"id": name, "displayName": name, "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True}
                    for name in ("pipeline_id", "pipeline_nombre", "stage_id", "stage_nombre")
                ],
                "attemptToConvertTypes": False, "convertFieldsToString": False,
            },
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": sheet_name,
        "type": "n8n-nodes-base.googleSheets", "typeVersion": 4.7, "position": [750, 260],
        "credentials": {"googleSheetsOAuth2Api": {"id": "frP8awUUuEnoLq9D", "name": "Google Sheets account"}},
    },
]

connections = {
    manual_name: {"main": [[{"node": request_name, "type": "main", "index": 0}]]},
    request_name: {"main": [[{"node": flatten_name, "type": "main", "index": 0}]]},
    flatten_name: {"main": [[{"node": sheet_name, "type": "main", "index": 0}]]},
}

created = api("/workflows", "POST", {
    "name": "GHL - Actualizar catálogo de pipelines LIBRES en Sheet",
    "nodes": nodes, "connections": connections, "settings": {"executionOrder": "v1"},
})
print(json.dumps({
    "id": created["id"], "name": created["name"], "active": created["active"],
    "matchColumn": "stage_id", "updatedColumns": ["pipeline_id", "pipeline_nombre", "stage_id", "stage_nombre"],
    "untouchedColumn": "TIPO",
}, indent=2, ensure_ascii=False))
