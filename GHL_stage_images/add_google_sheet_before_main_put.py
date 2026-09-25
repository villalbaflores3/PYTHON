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


workflow_id = "6dnHoGflilptN420"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
connections = workflow["connections"]

field_filter = next(node for node in nodes if node["name"] == "Filtrar RNqq con archivo")
field_filter["parameters"]["jsCode"] = """const responses = $input.all();
const opportunities = $('Extraer oportunidades con contacto').all();
const requiredFileId = 'RNqqp5NsB9BjxzMubcS5';
const sheetFields = {
  nombre: 'GZeHhQZKb4StafBMfyli',
  rfc: 'ZFoUiPRAezcDHdHyCpts',
  contacto: 'teUoFGMlyHLTELESixYb'
};
const readValue = (fields, fieldId) => {
  const field = fields.find(entry => entry.id === fieldId || entry.fieldId === fieldId);
  const value = field?.value ?? field?.fieldValue ?? field?.field_value ?? '';
  if (Array.isArray(value)) return value.join(', ');
  if (value && typeof value === 'object') return JSON.stringify(value);
  return value ?? '';
};
const isEmpty = value => value === null || value === undefined ||
  (typeof value === 'string' && value.trim() === '') ||
  (Array.isArray(value) && value.length === 0) ||
  (typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0);
const output = [];
for (let index = 0; index < responses.length; index++) {
  const source = opportunities[index]?.json ?? {};
  const contact = responses[index].json.contact ?? responses[index].json;
  const fields = Array.isArray(contact.customFields) ? contact.customFields : [];
  const fileValue = readValue(fields, requiredFileId);
  if (isEmpty(fileValue)) continue;
  output.push({ json: {
    ...source,
    checkedFieldId: requiredFileId,
    fieldHasFile: true,
    nombre: readValue(fields, sheetFields.nombre),
    rfc: readValue(fields, sheetFields.rfc),
    contacto: readValue(fields, sheetFields.contacto)
  } });
}
return output;"""

sheet_name = "Guardar datos en Google Sheet"
nodes = [node for node in nodes if node["name"] != sheet_name]
sheet = {
    "parameters": {
        "operation": "append",
        "documentId": {
            "__rl": True,
            "value": "1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E",
            "mode": "list",
            "cachedResultName": "Registro oportunidades antes de mover",
            "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E/edit",
        },
        "sheetName": {
            "__rl": True,
            "value": "gid=0",
            "mode": "list",
            "cachedResultName": "Hoja 1",
            "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1XXx6lfI9B_8D17Lh19SYA1nFCeHjndczwZgnLc2tk2E/edit#gid=0",
        },
        "columns": {
            "mappingMode": "defineBelow",
            "value": {
                "nombre": "={{ $json.nombre }}",
                "rfc": "={{ $json.rfc }}",
                "contacto": "={{ $json.contacto }}",
            },
            "matchingColumns": [],
            "schema": [
                {"id": name, "displayName": name, "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True}
                for name in ("nombre", "rfc", "contacto")
            ],
            "attemptToConvertTypes": False,
            "convertFieldsToString": True,
        },
        "options": {},
    },
    "id": str(uuid.uuid4()),
    "name": sheet_name,
    "type": "n8n-nodes-base.googleSheets",
    "typeVersion": 4.7,
    "position": [820, 352],
    "credentials": {"googleSheetsOAuth2Api": {"id": "frP8awUUuEnoLq9D", "name": "Google Sheets account"}},
}
nodes.append(sheet)

wait = next(node for node in nodes if node["name"] == "Esperar 1.5 segundos")
move = next(node for node in nodes if node["name"] == "Mover oportunidad al nuevo stage")
wait["position"] = [1040, 352]
move["position"] = [1280, 352]

# Sheet must succeed before the delay and PUT occur.
connections["Una oportunidad a la vez"]["main"][1] = [{"node": sheet_name, "type": "main", "index": 0}]
connections[sheet_name] = {"main": [[{"node": wait["name"], "type": "main", "index": 0}]]}
connections[wait["name"]] = {"main": [[{"node": move["name"], "type": "main", "index": 0}]]}

# Google Sheets only returns mapped columns, so reference the current loop item for the PUT.
move["parameters"]["url"] = "={{ 'https://services.leadconnectorhq.com/opportunities/' + $('Una oportunidad a la vez').item.json.opportunityId }}"
move["parameters"]["jsonBody"] = "={{ { pipelineId: $('Una oportunidad a la vez').item.json.targetPipelineId, pipelineStageId: $('Una oportunidad a la vez').item.json.targetStageId } }}"

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "sheetNodeAdded": any(node["name"] == sheet_name for node in updated["nodes"]),
    "columns": ["nombre", "rfc", "contacto"],
    "beforePut": updated["connections"].get(sheet_name, {}).get("main", [[]])[0][0].get("node") == wait["name"],
    "delaySeconds": wait["parameters"].get("amount"),
}, indent=2, ensure_ascii=False))
