"""Add an empty WhatsApp branch to the WISH webhook draft."""

import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path


WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
IF_NAME = "Hay campos nulos - conectar WhatsApp"


def load_env():
    values = {}
    for raw_line in Path(".env.local").read_text(encoding="utf-8-sig").splitlines():
        if raw_line.strip() and not raw_line.lstrip().startswith("#") and "=" in raw_line:
            key, value = raw_line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env()
base_url = env["N8N_BASE_URL"].rstrip("/")


def api(method, path, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}",
        data=body,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-N8N-API-KEY": env["N8N_API_KEY"],
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"n8n API {error.code}: {error.read().decode('utf-8', errors='replace')}") from error


workflow = api("GET", f"/workflows/{WORKFLOW_ID}")
node_by_name = {node["name"]: node for node in workflow["nodes"]}
if IF_NAME in node_by_name:
    raise SystemExit("La rama de validación ya existe; no se duplicó.")
if "Code in JavaScript" not in node_by_name:
    raise RuntimeError("No se encontró el nodo Code de validación.")
if workflow["connections"].get("Code in JavaScript", {}).get("main", [[]])[0]:
    raise RuntimeError("El nodo Code ya tiene una salida conectada; revisar antes de cambiarla.")

code = node_by_name["Code in JavaScript"]
old_code = code["parameters"]["jsCode"]
expected = "correcto: camposNulos.length === 0,\n      camposNulos,"
if expected not in old_code:
    raise RuntimeError("La validación actual cambió; revisar antes de editarla.")
code["parameters"]["jsCode"] = old_code.replace(
    expected,
    "correcto: camposNulos.length === 0,\n      tieneNulos: camposNulos.length > 0,\n      camposNulos,",
)

workflow["nodes"].append({
    "parameters": {
        "conditions": {
            "options": {
                "caseSensitive": True,
                "leftValue": "",
                "typeValidation": "strict",
                "version": 3,
            },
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
    "id": str(uuid.uuid4()),
    "name": IF_NAME,
    "type": "n8n-nodes-base.if",
    "typeVersion": 2.2,
    "position": [80, -176],
})
workflow["connections"]["Code in JavaScript"] = {
    "main": [[{"node": IF_NAME, "type": "main", "index": 0}]]
}
workflow["connections"][IF_NAME] = {"main": [[], []]}

payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow["settings"].get("executionOrder", "v1")},
}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]

updated = api("PUT", f"/workflows/{WORKFLOW_ID}", payload)
check = api("GET", f"/workflows/{WORKFLOW_ID}")
assert IF_NAME in {node["name"] for node in check["nodes"]}
assert check["connections"]["Code in JavaScript"]["main"][0][0]["node"] == IF_NAME
print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "draftVersionId": check.get("versionId"),
    "publishedVersionId": check.get("activeVersionId"),
    "trueBranch": "Campos nulos -> WhatsApp (sin conectar)",
    "falseBranch": "Sin campos nulos -> API (sin conectar)",
}, ensure_ascii=False, indent=2))
