"""Inspect or update the active GHL-WISH validation without exposing credentials."""

import argparse
import json
import uuid
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
EXPECTED_HOST = "n8n.srv1230788.hstgr.cloud"


def load_env():
    values = {}
    for line in (ROOT / ".env.local").read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip().strip('"').strip("'")
    return values


config = load_env()
base = config["N8N_BASE_URL"].rstrip("/")
if urlparse(base).scheme != "https" or urlparse(base).hostname != EXPECTED_HOST:
    raise SystemExit("La instancia n8n no coincide con la URL solicitada")
headers = {"X-N8N-API-KEY": config["N8N_API_KEY"], "Accept": "application/json"}
url = f"{base}/api/v1/workflows/{WORKFLOW_ID}"


def get_workflow():
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


workflow = get_workflow()
parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()

print(json.dumps({
    "id": workflow.get("id"),
    "name": workflow.get("name"),
    "active": workflow.get("active"),
    "versionId": workflow.get("versionId"),
    "nodes": [n.get("name") for n in workflow.get("nodes", [])],
}, ensure_ascii=False, indent=2))

EXPECTED_NODES = {"Webhook", "Agente CELEX", "Gemini Chat Model CELEX", "notificacion_whatsapp", "alta_celex"}
if {n["name"] for n in workflow["nodes"]} != EXPECTED_NODES:
    raise SystemExit("El flujo cambió; no se sobrescribe automáticamente")
if workflow["connections"].get("Webhook", {}).get("main", [[]])[0][0]["node"] != "Agente CELEX":
    raise SystemExit("La conexión de entrada cambió; no se sobrescribe")

JS_CODE = r'''const required = [
  'id', 'location', 'plan', 'region', 'nombre', 'correo',
  'numeroTramitar', 'numeroContacto', 'tipoTramite', 'numeroOficina',
  'curp', 'rfc', 'estado', 'ciudad', 'cp', 'municipio', 'colonia',
  'calle', 'num_interior', 'referencia', 'ine_frente',
  'ine_reverso', 'folio_ine', 'img_chip'
];
const missing = value => value === null || value === undefined ||
  (typeof value === 'string' && ['', 'null', 'undefined'].includes(value.trim().toLowerCase()));
const normalizeTramite = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .trim().replace(/\s+/g, ' ').toUpperCase();
const tramites = new Set(['NUEVA LINEA', 'PORTABILIDAD', 'MIGRACION']);
return $input.all().map(item => {
  const raw = item.json.body;
  const body = raw && typeof raw === 'object' && !Array.isArray(raw) ? {...raw} : {};
  if (missing(body.ciudad) && !missing(body.municipio)) body.ciudad = body.municipio;
  const camposNulos = required.filter(name => missing(body[name]));
  if (!missing(body.tipoTramite) && !tramites.has(normalizeTramite(body.tipoTramite))) {
    camposNulos.push('tipoTramite: valor inválido; usar NUEVA LINEA, PORTABILIDAD o MIGRACION');
  }
  const ref1 = !missing(body.nombre_ref1) && !missing(body.numero_ref1);
  const ref2 = !missing(body.nombre_ref2) && !missing(body.numero_ref2);
  if (!ref1 && !ref2) camposNulos.push('una referencia completa (nombre_ref1 + numero_ref1 o nombre_ref2 + numero_ref2)');
  return {
    json: {
      ...item.json,
      body,
      validacion: {
        tieneNulos: camposNulos.length > 0,
        camposNulos,
        referenciaValida: ref1 || ref2
      }
    }
  };
});'''

workflow["nodes"].extend([
    {
        "id": str(uuid.uuid4()), "name": "Validar campos WISH",
        "type": "n8n-nodes-base.code", "typeVersion": 2,
        "position": [-304, -176], "parameters": {"jsCode": JS_CODE},
    },
    {
        "id": str(uuid.uuid4()), "name": "Faltan datos WISH",
        "type": "n8n-nodes-base.if", "typeVersion": 2.2,
        "position": [-48, -176],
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
    },
    {
        "id": str(uuid.uuid4()), "name": "Datos completos - pendiente mapeo CELEX",
        "type": "n8n-nodes-base.noOp", "typeVersion": 1,
        "position": [448, -48], "parameters": {},
    },
])
workflow["connections"]["Webhook"] = {"main": [[{"node": "Validar campos WISH", "type": "main", "index": 0}]]}
workflow["connections"]["Validar campos WISH"] = {"main": [[{"node": "Faltan datos WISH", "type": "main", "index": 0}]]}
workflow["connections"]["Faltan datos WISH"] = {"main": [
    [{"node": "Agente CELEX", "type": "main", "index": 0}],
    [{"node": "Datos completos - pendiente mapeo CELEX", "type": "main", "index": 0}],
]}
# La herramienta de alta queda visible para el mapeo futuro, pero inaccesible al agente de errores.
workflow["connections"].pop("alta_celex", None)

if args.apply:
    latest = get_workflow()
    if latest.get("versionId") != workflow.get("versionId"):
        raise SystemExit("Hubo una edición concurrente; no se sobrescribe")
    payload = {
        "name": workflow["name"],
        "nodes": workflow["nodes"],
        "connections": workflow["connections"],
        "settings": {k: v for k, v in workflow.get("settings", {}).items() if k in ("executionOrder",)},
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        saved = json.load(response)
    verified = get_workflow()
    print("UPDATED", json.dumps({
        "id": saved.get("id"),
        "active": verified.get("active"),
        "versionId": verified.get("versionId"),
        "nodes": [n["name"] for n in verified["nodes"]],
        "webhook_next": verified["connections"]["Webhook"]["main"][0][0]["node"],
        "missing_next": verified["connections"]["Faltan datos WISH"]["main"][0][0]["node"],
        "complete_next": verified["connections"]["Faltan datos WISH"]["main"][1][0]["node"],
        "alta_connected": "alta_celex" in verified["connections"],
    }, ensure_ascii=False))
else:
    print("DRY_RUN: listo para aplicar; no se realizaron cambios")
