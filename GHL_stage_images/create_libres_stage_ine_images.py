import copy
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


source_id = "cPKR5u6ns0EWgQKO"
new_stage = "bd4a7836-93b9-4895-bb74-181775ed13e5"
old_stage = "48376c5b-3761-478d-a003-cd5054b30dee"
new_name = "GHL - LIBRES stage INE e imagenes"

source = api(f"/workflows/{source_id}")
nodes = copy.deepcopy(source["nodes"])
connections = copy.deepcopy(source["connections"])

# El flujo nuevo será manual e inactivo hasta verificar el volumen real.
schedule_names = {node["name"] for node in nodes if node["type"] == "n8n-nodes-base.scheduleTrigger"}
remove_names = schedule_names | {"Obtener contacto completo - LIBRES", "Filtrar campo RNqq vacio"}
nodes = [node for node in nodes if node["name"] not in remove_names]
for name in remove_names:
    connections.pop(name, None)

# Omitir la lectura del contacto/campo personalizado.
connections["Extraer contactos unicos"] = {
    "main": [[{"node": "Buscar conversaciones - LIBRES", "type": "main", "index": 0}]]
}

for node in nodes:
    parameters_text = json.dumps(node.get("parameters", {}), ensure_ascii=False)
    parameters_text = parameters_text.replace(old_stage, new_stage)
    node["parameters"] = json.loads(parameters_text)

config = next(node for node in nodes if node["name"] == "Configurar locations")
config["parameters"]["jsCode"] = config["parameters"]["jsCode"].replace(
    "Location principal", "LIBRES - busqueda INE"
)

search = next(node for node in nodes if node["name"] == "Buscar conversaciones - LIBRES")
query_parameters = search["parameters"]["queryParameters"]["parameters"]
query_parameters[:] = [item for item in query_parameters if item.get("name") != "query"]
query_parameters.append({"name": "query", "value": "INE"})
search["parameters"].setdefault("options", {}).setdefault("batching", {}).setdefault("batch", {})
search["parameters"]["options"]["batching"]["batch"].update({"batchSize": 1, "batchInterval": 250})

prepare = next(node for node in nodes if node["name"] == "Preparar conversaciones")
prepare["parameters"]["jsCode"] = prepare["parameters"]["jsCode"].replace(
    "$('Filtrar campo RNqq vacio').all()", "$('Extraer contactos unicos').all()"
)

detect = next(node for node in nodes if node["name"] == "Detectar imagenes entrantes")
detect["parameters"]["jsCode"] = """const context = $('Preparar conversaciones').item.json;
const messages = $json.messages?.messages ?? [];
const textOf = message => [message.body, message.message, message.text, message.subject, message.html]
  .filter(value => value !== null && value !== undefined)
  .join(' ');
const mentionsINE = messages.some(message => /\\bINE\\b/i.test(textOf(message)));
const imagePattern = /\\.(jpg|jpeg|png|gif|webp|heic|svg)(?:\\?.*)?$/i;
const images = [];
if (mentionsINE) {
  for (const message of messages) {
    if (message.direction !== 'inbound') continue;
    for (const attachment of message.attachments ?? []) {
      const url = typeof attachment === 'string' ? attachment : attachment.url;
      if (!url) continue;
      const mime = typeof attachment === 'object' ? (attachment.contentType || attachment.mimeType || '') : '';
      if (mime.startsWith('image/') || String(message.contentType || '').startsWith('image/') || imagePattern.test(url)) {
        images.push({ messageId: message.id, dateAdded: message.dateAdded, messageType: message.messageType, imageUrl: url });
      }
    }
  }
}
return { json: { ...context, recordType: 'conversationResult', mentionsINE, images } };"""

result = next(node for node in nodes if node["name"] == "Resultado por contacto")
result_code = result["parameters"]["jsCode"]
result_code = result_code.replace(
    "contact.requiredCustomFieldIsEmpty && contact.hasImages", "contact.hasImages"
)
result["parameters"]["jsCode"] = result_code

settings = {}
if "executionOrder" in source.get("settings", {}):
    settings["executionOrder"] = source["settings"]["executionOrder"]

created = api("/workflows", "POST", {
    "name": new_name,
    "nodes": nodes,
    "connections": connections,
    "settings": settings,
})

created_names = {node["name"] for node in created["nodes"]}
created_search = next(node for node in created["nodes"] if node["name"] == "Buscar conversaciones - LIBRES")
created_detect = next(node for node in created["nodes"] if node["name"] == "Detectar imagenes entrantes")
print(json.dumps({
    "id": created["id"],
    "name": created["name"],
    "active": created["active"],
    "stageConfigured": new_stage in config["parameters"]["jsCode"],
    "queryINEConfigured": any(p.get("name") == "query" and p.get("value") == "INE" for p in created_search["parameters"]["queryParameters"]["parameters"]),
    "verifiesINEInMessages": "mentionsINE" in created_detect["parameters"]["jsCode"],
    "removedCustomFieldValidation": "Filtrar campo RNqq vacio" not in created_names,
    "hasManualTrigger": any(node["type"] == "n8n-nodes-base.manualTrigger" for node in created["nodes"]),
    "hasScheduleTrigger": any(node["type"] == "n8n-nodes-base.scheduleTrigger" for node in created["nodes"]),
}, indent=2, ensure_ascii=False))
