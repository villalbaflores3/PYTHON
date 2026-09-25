"""Connect the valid WISH mapping path to the CELEX agent with execution guards."""

import json
import urllib.error
import urllib.request
from pathlib import Path


WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
AGENT = "Agente CELEX"
MAPPER = "Mapear WISH a CELEX"

PROMPT = """=Eres Kian. Atiende la solicitud WISH según los datos de entrada.

Nombre del cliente: {{ $json.body.nombre }}
Campos faltantes o inválidos: {{ JSON.stringify($json.validacion.camposNulos || []) }}
Datos CELEX mapeados: {{ JSON.stringify($json.celex || {}) }}
Si validacion.tieneNulos es true, usa únicamente notificacion_whatsapp para solicitar
los campos faltantes o inválidos. No uses alta_celex.

Si validacion.tieneNulos es false, revisa los datos mapeados. Usa alta_celex solo
cuando el tool tenga todos los campos exigidos por su contrato y no haya mapeos
sin resolver. Si falta alguna de estas condiciones, no llames alta_celex; explica
brevemente qué falta. No exijas confirmacion_cliente: el criterio de este flujo
es que estén completos los campos obligatorios.

Nunca inventes identificadores de plan ni datos del cliente.
No vuelvas a llamar alta_celex para reintentar una venta."""

SYSTEM = (
    "Eres un agente de ejecución CELEX. Nunca inventes ni modifiques datos. "
    "Notifica faltantes con notificacion_whatsapp. "
    "Solo puedes llamar alta_celex una vez, con un payload completo, validado "
    "y sin mapeos pendientes. No exijas confirmacion_cliente."
)


env = {}
for line in Path(".env.local").read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.lstrip().startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip("'\"")


def api(method, payload=None):
    req = urllib.request.Request(
        env["N8N_BASE_URL"].rstrip("/") + f"/api/v1/workflows/{WORKFLOW_ID}",
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-N8N-API-KEY": env["N8N_API_KEY"],
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"n8n API {error.code}: {error.read().decode('utf-8', errors='replace')}"
        ) from error


workflow = api("GET")
nodes = [node for node in workflow["nodes"] if node["name"] == AGENT]
if len(nodes) != 1:
    raise RuntimeError("No se encontró exactamente un Agente CELEX.")
connections = workflow["connections"]
existing = connections.get(MAPPER, {}).get("main", [[]])
if existing not in ([[]], [[{"node": AGENT, "type": "main", "index": 0}]]):
    raise RuntimeError("El mapeo ya tiene otra conexión; revisar antes de modificar.")
connections[MAPPER] = {"main": [[{"node": AGENT, "type": "main", "index": 0}]]}
nodes[0]["parameters"]["text"] = PROMPT
nodes[0]["parameters"].setdefault("options", {})["systemMessage"] = SYSTEM

payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": connections,
    "settings": {"executionOrder": workflow["settings"].get("executionOrder", "v1")},
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

api("PUT", payload)
verified = api("GET")
assert verified["connections"][MAPPER]["main"][0][0]["node"] == AGENT
agent = next(node for node in verified["nodes"] if node["name"] == AGENT)
assert agent["parameters"]["text"] == PROMPT
assert agent["parameters"]["options"]["systemMessage"] == SYSTEM
print(json.dumps({
    "workflow": verified["name"],
    "active": verified["active"],
    "versionId": verified.get("versionId"),
    "activeVersionId": verified.get("activeVersionId"),
    "connection": f"{MAPPER} -> {AGENT}",
    "toolConnected": any(
        item["node"] == AGENT
        for item in verified["connections"].get("alta_celex", {}).get("ai_tool", [[]])[0]
    ),
}, ensure_ascii=False, indent=2))
