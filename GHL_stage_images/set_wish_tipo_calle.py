"""Set Tipo_Calle_ID to CALLE in both WISH to CELEX address mappings."""

import json
import urllib.error
import urllib.request
from pathlib import Path


WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
NODE_NAME = "Mapear WISH a CELEX"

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
nodes = [node for node in workflow["nodes"] if node["name"] == NODE_NAME]
if len(nodes) != 1:
    raise RuntimeError(f"Se esperó exactamente un nodo {NODE_NAME}.")
code = nodes[0]["parameters"]["jsCode"]
pending = "  pendientes.push('Tipo_Calle_ID: no viene como campo independiente');\n"
old_mapping = "Tipo_Calle_ID: ''"
if code.count(pending) != 1 or code.count(old_mapping) != 2:
    raise RuntimeError("El mapeo actual cambió; no se aplicó ningún cambio.")
code = code.replace(pending, "").replace(old_mapping, "Tipo_Calle_ID: 'CALLE'")
nodes[0]["parameters"]["jsCode"] = code

payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow["settings"].get("executionOrder", "v1")},
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

api("PUT", payload)
verified = api("GET")
verified_code = next(
    node["parameters"]["jsCode"] for node in verified["nodes"]
    if node["name"] == NODE_NAME
)
assert verified_code == code
assert verified_code.count("Tipo_Calle_ID: 'CALLE'") == 2
assert "pendientes.push('Tipo_Calle_ID:" not in verified_code
assert verified["connections"] == workflow["connections"]
print(json.dumps({
    "workflow": verified["name"],
    "active": verified["active"],
    "versionId": verified.get("versionId"),
    "mappedSections": ["domicilio", "domicilio_envio"],
    "Tipo_Calle_ID": "CALLE",
    "removedFromPendientesMapeo": True,
}, ensure_ascii=False, indent=2))
