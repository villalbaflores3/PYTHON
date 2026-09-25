"""Patch GHL - WISH in n8n through the public API, without running or publishing it."""

import copy
import json
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
HOST = "n8n.srv1230788.hstgr.cloud"
MAIN_ID = "fv1kR8ip6tW7gBEE"
TOOL_ID = "WQ86kVuBhGC3n0Ff"


def load_env():
    values = {}
    for line in (ROOT / ".env.local").read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


config = load_env()
base = config["N8N_BASE_URL"].rstrip("/")
if urlparse(base).scheme != "https" or urlparse(base).hostname != HOST:
    raise SystemExit("La URL n8n del .env.local no coincide con la instancia solicitada")
headers = {"X-N8N-API-KEY": config["N8N_API_KEY"], "Accept": "application/json"}


def get_workflow(workflow_id):
    request = Request(f"{base}/api/v1/workflows/{workflow_id}", headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


main = get_workflow(MAIN_ID)
tool = get_workflow(TOOL_ID)
if main.get("name") != "GHL - WISH" or tool.get("name") != "TOOL WISHPOS   CAPTURA VENTAS":
    raise SystemExit("El ID ya no corresponde a los workflows revisados; se cancela")
if not main.get("active") or tool.get("active"):
    raise SystemExit("Cambió el estado esperado de los workflows; se cancela")
if any(n.get("name") in ("Validar datos CELEX", "Agente CELEX", "alta_celex") for n in main["nodes"]):
    raise SystemExit("El flujo principal ya parece conectado a CELEX; se cancela para evitar duplicados")
if not any(n.get("type") == "n8n-nodes-base.executeWorkflowTrigger" for n in tool["nodes"]):
    raise SystemExit("El tool no tiene Execute Sub-workflow Trigger")
auth_node = next(n for n in tool["nodes"] if n.get("name") == "Autorización CELEX")
if auth_node.get("credentials"):
    raise SystemExit("Cambió la configuración de credenciales CELEX; se cancela para revisar")

tool_example = next(n for n in tool["nodes"] if n.get("type") == "n8n-nodes-base.executeWorkflowTrigger")
actual_inputs = set(json.loads(tool_example["parameters"]["jsonExample"]).keys())
expected_inputs = {"confirmacion_cliente", "solicitud_id", "plan", "cliente", "tramite", "domicilio", "domicilio_envio", "documentos"}
if actual_inputs != expected_inputs:
    raise SystemExit("El esquema de entradas CELEX difiere del previsto; se cancela")

original_names = {n["name"] for n in main["nodes"]}
if not {"Webhook", "Code in JavaScript", "Message a model", "notificacion_whatsapp"}.issubset(original_names):
    raise SystemExit("El flujo principal cambió de estructura; se cancela")
original_edges = main["connections"]
if original_edges.get("Code in JavaScript", {}).get("main", [[]])[0][0].get("node") != "Message a model":
    raise SystemExit("La conexión principal cambió; se cancela")
gemini_node = next(n for n in main["nodes"] if n["name"] == "Message a model")
if not gemini_node.get("credentials", {}).get("googlePalmApi"):
    raise SystemExit("No se encontró la credencial Gemini existente")

prepared = json.loads((ROOT / "celex_n8n" / "flujo_principal_wish_celex.json").read_text(encoding="utf-8"))
validator = next(n for n in prepared["nodes"] if n["name"] == "Validar entrada CELEX")
agent = next(n for n in prepared["nodes"] if n["name"] == "Agente CELEX")
model = next(n for n in prepared["nodes"] if n["name"] == "Gemini Chat Model CELEX")
call_tool = next(n for n in prepared["nodes"] if n["name"] == "alta_celex")

patched = copy.deepcopy(main)
new_nodes = []

def clone_node(node, name=None, position=None):
    result = copy.deepcopy(node)
    result["id"] = str(uuid.uuid4())
    if name:
        result["name"] = name
    if position:
        result["position"] = position
    return result


new_nodes.append(clone_node(validator, "Validar datos CELEX", [400, -32]))
new_nodes.append({
    "id": str(uuid.uuid4()),
    "name": "Faltan datos WISH",
    "type": "n8n-nodes-base.if",
    "typeVersion": 2.2,
    "position": [128, -176],
    "parameters": {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{
                "id": str(uuid.uuid4()),
                "leftValue": "={{ $json.validacion.tieneNulos }}",
                "rightValue": "",
                "operator": {"type": "boolean", "operation": "true", "singleValue": True},
            }],
            "combinator": "and",
        },
        "options": {},
    },
})
celex_if = copy.deepcopy(new_nodes[-1])
celex_if["id"] = str(uuid.uuid4())
celex_if["name"] = "Faltan datos CELEX"
celex_if["position"] = [672, -32]
celex_if["parameters"]["conditions"]["conditions"][0]["id"] = str(uuid.uuid4())
new_nodes.append(celex_if)
new_nodes.append(clone_node(agent, position=[960, -32]))
model_copy = clone_node(model, position=[880, 208])
model_copy["credentials"] = {"googlePalmApi": copy.deepcopy(gemini_node["credentials"]["googlePalmApi"])}
new_nodes.append(model_copy)
new_nodes.append(clone_node(call_tool, position=[1120, 208]))

patched["nodes"].extend(new_nodes)
patched["connections"]["Code in JavaScript"] = {"main": [[{"node": "Faltan datos WISH", "type": "main", "index": 0}]]}
patched["connections"]["Faltan datos WISH"] = {"main": [
    [{"node": "Message a model", "type": "main", "index": 0}],
    [{"node": "Validar datos CELEX", "type": "main", "index": 0}],
]}
patched["connections"]["Validar datos CELEX"] = {"main": [[{"node": "Faltan datos CELEX", "type": "main", "index": 0}]]}
patched["connections"]["Faltan datos CELEX"] = {"main": [
    [{"node": "Message a model", "type": "main", "index": 0}],
    [{"node": "Agente CELEX", "type": "main", "index": 0}],
]}
patched["connections"]["Gemini Chat Model CELEX"] = {"ai_languageModel": [[{"node": "Agente CELEX", "type": "ai_languageModel", "index": 0}]]}
patched["connections"]["alta_celex"] = {"ai_tool": [[{"node": "Agente CELEX", "type": "ai_tool", "index": 0}]]}

names = [n["name"] for n in patched["nodes"]]
if len(names) != len(set(names)):
    raise SystemExit("Nombres de nodos duplicados; se cancela")
for source, ports in patched["connections"].items():
    if source not in names:
        raise SystemExit(f"Conexión desde nodo inexistente: {source}")
    for targets in ports.values():
        for target_list in targets:
            for edge in target_list:
                if edge["node"] not in names:
                    raise SystemExit(f"Conexión a nodo inexistente: {edge['node']}")

print(json.dumps({
    "main_id": MAIN_ID,
    "previous_version": main.get("versionId"),
    "previous_nodes": len(main["nodes"]),
    "new_nodes": len(patched["nodes"]),
    "added": [n["name"] for n in new_nodes],
    "celex_tool_id": TOOL_ID,
    "celex_tool_active": tool["active"],
    "celex_auth_configured": bool(auth_node.get("credentials")),
    "publish": False,
    "settings_keys": sorted(main.get("settings", {}).keys()),
}, ensure_ascii=False, indent=2))

if "--apply" not in sys.argv and "--create-draft" not in sys.argv:
    print("DRY_RUN: no se guardó el workflow")
    raise SystemExit(0)

fresh = get_workflow(MAIN_ID)
if fresh.get("versionId") != main.get("versionId"):
    raise SystemExit("El workflow cambió durante la preparación; se cancela")

payload = {key: patched[key] for key in ("name", "nodes", "connections", "settings")}
payload["settings"] = {"executionOrder": patched.get("settings", {}).get("executionOrder", "v1")}
if patched.get("staticData") is not None:
    payload["staticData"] = patched["staticData"]
if "--create-draft" in sys.argv:
    list_request = Request(f"{base}/api/v1/workflows?limit=100", headers=headers)
    with urlopen(list_request, timeout=30) as response:
        existing = json.load(response)
    if any(w.get("name") == "GHL - WISH + CELEX (BORRADOR)" for w in existing.get("data", [])):
        raise SystemExit("Ya existe el borrador GHL - WISH + CELEX; se cancela para evitar duplicados")
    payload["name"] = "GHL - WISH + CELEX (BORRADOR)"
    webhook = next(n for n in payload["nodes"] if n["name"] == "Webhook")
    webhook["parameters"]["path"] = "wish-celex-borrador"
    webhook["webhookId"] = str(uuid.uuid4())
body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
put_headers = dict(headers, **{"Content-Type": "application/json"})
put_request = Request(
    f"{base}/api/v1/workflows" if "--create-draft" in sys.argv else f"{base}/api/v1/workflows/{MAIN_ID}?publishIfActive=false",
    data=body,
    headers=put_headers,
    method="POST" if "--create-draft" in sys.argv else "PUT",
)
try:
    with urlopen(put_request, timeout=40) as response:
        saved = json.load(response)
except HTTPError as error:
    raw = error.read().decode("utf-8", errors="replace")
    try:
        parsed_error = json.loads(raw)
        safe_message = str(parsed_error.get("message", "Error de validación sin mensaje"))
    except ValueError:
        safe_message = "Error de validación sin JSON"
    print("PUT_FAILED", error.code, safe_message[:500])
    raise SystemExit(1)
print("SAVED", json.dumps({
    "id": saved.get("id"),
    "versionId": saved.get("versionId"),
    "nodes": len(saved.get("nodes", [])),
    "active": saved.get("active"),
}, ensure_ascii=False))
