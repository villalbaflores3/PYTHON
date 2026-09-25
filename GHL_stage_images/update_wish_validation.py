"""Update WISH webhook validation while preserving the workflow's existing branches."""

import json
import urllib.error
import urllib.request
from pathlib import Path


WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
CODE = """const body = { ...($json.body ?? {}) };

const estaVacio = (valor) =>
  valor === null ||
  valor === undefined ||
  (typeof valor === 'string' &&
    ['', 'null', 'undefined'].includes(valor.trim().toLowerCase()));

// Cuando no se recibe ciudad, usar el municipio en el resto del flujo.
if (estaVacio(body.ciudad) && !estaVacio(body.municipio)) {
  body.ciudad = body.municipio;
}

// Se requiere por lo menos una referencia con nombre y numero del mismo par.
const referencia1Completa = !estaVacio(body.nombre_ref1) && !estaVacio(body.numero_ref1);
const referencia2Completa = !estaVacio(body.nombre_ref2) && !estaVacio(body.numero_ref2);

const camposOpcionales = new Set([
  'num_exterior',
  'nombre_ref1', 'numero_ref1',
  'nombre_ref2', 'numero_ref2',
]);

const camposNulos = Object.entries(body)
  .filter(([campo, valor]) => !camposOpcionales.has(campo) && estaVacio(valor))
  .map(([campo]) => campo);

if (!referencia1Completa && !referencia2Completa) {
  camposNulos.push('referencia: nombre_ref1 y numero_ref1, o nombre_ref2 y numero_ref2');
}

return {
  json: {
    ...$json,
    body,
    validacion: {
      correcto: camposNulos.length === 0,
      tieneNulos: camposNulos.length > 0,
      camposNulos,
    },
  },
};"""


env = {}
for line in Path(".env.local").read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.lstrip().startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip("'\"")


def api(method, payload=None):
    request = urllib.request.Request(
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
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"n8n API {error.code}: {error.read().decode('utf-8', errors='replace')}"
        ) from error


workflow = api("GET")
nodes = [node for node in workflow["nodes"] if node["name"] == "Code in JavaScript"]
if len(nodes) != 1:
    raise RuntimeError("No se encontró exactamente un nodo Code in JavaScript.")
if "Hay campos nulos - conectar WhatsApp" not in {
    node["name"] for node in workflow["nodes"]
}:
    raise RuntimeError("No se encontró la rama de WhatsApp existente.")

nodes[0]["parameters"]["jsCode"] = CODE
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
    if node["name"] == "Code in JavaScript"
)
assert verified_code == CODE
assert verified["connections"] == workflow["connections"]
print(json.dumps({
    "workflow": verified["name"],
    "active": verified["active"],
    "versionId": verified.get("versionId"),
    "referenceRule": "Un par completo de nombre y numero",
    "cityFallback": "municipio",
    "optional": ["num_exterior"],
    "connectionsPreserved": True,
}, ensure_ascii=False, indent=2))
