import json
import urllib.error
import urllib.request
import uuid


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


workflow_id = "MT4rXFLp5KqMWr6R"
workflow = api(f"/workflows/{workflow_id}")
published_version_before = workflow.get("activeVersionId")

new_names = {
    "Preparar validacion campo INE",
    "Elegir cuenta para validar INE",
    "Consultar contacto LIBRES - validar INE",
    "Consultar contacto ULTRAS - validar INE",
    "Validar campo upload INE vacio",
    "Campo upload INE esta vacio",
    "Omitir contacto - INE ya guardada",
}
workflow["nodes"] = [node for node in workflow["nodes"] if node["name"] not in new_names]
for name in new_names:
    workflow["connections"].pop(name, None)

prepare_name = "Preparar validacion campo INE"
switch_name = "Elegir cuenta para validar INE"
get_libres_name = "Consultar contacto LIBRES - validar INE"
get_ultras_name = "Consultar contacto ULTRAS - validar INE"
validate_name = "Validar campo upload INE vacio"
if_name = "Campo upload INE esta vacio"
skip_name = "Omitir contacto - INE ya guardada"

new_nodes = [
    {
        "parameters": {
            "jsCode": """const entrada = $json;
const datos = entrada.body ?? entrada;
const contactId = datos.contactId ?? datos.contact_id;
const locationId = datos.locationId ?? datos.location_id;
if (!contactId) throw new Error('No se recibio contactId para validar el campo INE');
if (!locationId) throw new Error('No se recibio locationId para validar el campo INE');
return [{ json: { ...entrada, contactId, locationId } }];"""
        },
        "id": str(uuid.uuid4()), "name": prepare_name,
        "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [-2520, 3504],
    },
    {
        "parameters": {
            "rules": {"values": [
                {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 3}, "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.locationId }}", "rightValue": "rv3G4e27lyqoptqQIXZr", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 3}, "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.locationId }}", "rightValue": "rOffiuhlTR58AGMnG1BF", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
            ]},
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": switch_name,
        "type": "n8n-nodes-base.switch", "typeVersion": 3.2, "position": [-2290, 3504],
    },
    {
        "parameters": {
            "url": "={{ 'https://services.leadconnectorhq.com/contacts/' + $json.contactId }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}, {"name": "Version", "value": "2021-07-28"}]},
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": get_ultras_name,
        "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [-2050, 3420],
        "credentials": {"httpHeaderAuth": {"id": "3z0sWg0zXGxZ67R9", "name": "GHL notificador ULTRA"}},
    },
    {
        "parameters": {
            "url": "={{ 'https://services.leadconnectorhq.com/contacts/' + $json.contactId }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}, {"name": "Version", "value": "2021-07-28"}]},
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": get_libres_name,
        "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [-2050, 3590],
        "credentials": {"httpHeaderAuth": {"id": "NRNKh9fE6dSik4zO", "name": "GHL Private Token - HTTP"}},
    },
    {
        "parameters": {
            "jsCode": """const entrada = $('Preparar validacion campo INE').item.json;
const contact = $json.contact ?? $json;
const FIELD_BY_LOCATION = {
  'rv3G4e27lyqoptqQIXZr': '1C1dwKuTOiqiBWPz7cW5',
  'rOffiuhlTR58AGMnG1BF': 'RNqqp5NsB9BjxzMubcS5'
};
const fieldId = FIELD_BY_LOCATION[String(entrada.locationId)];
if (!fieldId) throw new Error(`Location no configurada para validar INE: ${entrada.locationId}`);
const fields = Array.isArray(contact.customFields) ? contact.customFields : [];
const field = fields.find(item => item.id === fieldId || item.fieldId === fieldId);
const value = field?.value ?? field?.fieldValue ?? field?.field_value ?? null;
const isEmpty = value === null || value === undefined ||
  (typeof value === 'string' && value.trim() === '') ||
  (Array.isArray(value) && value.length === 0) ||
  (typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0);
return [{ json: {
  ...entrada,
  ineUploadFieldId: fieldId,
  ineUploadFieldIsEmpty: isEmpty,
  ineUploadAlreadyExists: !isEmpty
} }];"""
        },
        "id": str(uuid.uuid4()), "name": validate_name,
        "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [-1810, 3504],
    },
    {
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 3},
                "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.ineUploadFieldIsEmpty }}", "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                "combinator": "and",
            },
            "options": {},
        },
        "id": str(uuid.uuid4()), "name": if_name,
        "type": "n8n-nodes-base.if", "typeVersion": 2.2, "position": [-1580, 3504],
    },
    {
        "parameters": {}, "id": str(uuid.uuid4()), "name": skip_name,
        "type": "n8n-nodes-base.noOp", "typeVersion": 1, "position": [-1340, 3650],
    },
]
workflow["nodes"].extend(new_nodes)

workflow["connections"]["Webhook"] = {"main": [[{"node": prepare_name, "type": "main", "index": 0}]]}
workflow["connections"][prepare_name] = {"main": [[{"node": switch_name, "type": "main", "index": 0}]]}
workflow["connections"][switch_name] = {"main": [
    [{"node": get_ultras_name, "type": "main", "index": 0}],
    [{"node": get_libres_name, "type": "main", "index": 0}],
]}
workflow["connections"][get_ultras_name] = {"main": [[{"node": validate_name, "type": "main", "index": 0}]]}
workflow["connections"][get_libres_name] = {"main": [[{"node": validate_name, "type": "main", "index": 0}]]}
workflow["connections"][validate_name] = {"main": [[{"node": if_name, "type": "main", "index": 0}]]}
workflow["connections"][if_name] = {"main": [
    [{"node": "Separar attachments1", "type": "main", "index": 0}],
    [{"node": skip_name, "type": "main", "index": 0}],
]}

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
payload = {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

updated = api(f"/workflows/{workflow_id}", "PUT", payload)
names = {node["name"] for node in updated["nodes"]}
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "draftVersionId": updated.get("versionId"),
    "publishedVersionBefore": published_version_before,
    "publishedVersionAfter": updated.get("activeVersionId"),
    "publishedVersionUnchanged": updated.get("activeVersionId") == published_version_before,
    "draftGuardNodesPresent": new_names.issubset(names),
    "wasPublishedByThisScript": False,
}, indent=2, ensure_ascii=False))
