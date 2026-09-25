"""Align the CELEX tool contract with the validated WISH payload."""

import json
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ID = "WQ86kVuBhGC3n0Ff"
env = {}
for line in (ROOT / ".env.local").read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.lstrip().startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip("'\"")


def api(method, payload=None):
    req = urllib.request.Request(
        env["N8N_BASE_URL"].rstrip("/") + f"/api/v1/workflows/{WORKFLOW_ID}",
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "X-N8N-API-KEY": env["N8N_API_KEY"]},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"n8n API {error.code}: {error.read().decode('utf-8', errors='replace')}"
        ) from error


VALIDATE_INPUT = r"""const d = $input.first().json;
const empty = v => v === null || v === undefined ||
  (typeof v === 'string' && ['', 'null', 'undefined'].includes(v.trim().toLowerCase()));
if (empty(d.solicitud_id)) throw new Error('CELEX: falta solicitud_id');
const required = {
  plan: ['region', 'grupo_plan', 'controlado', 'plan_buscado'],
  cliente: ['nombre', 'apellido_paterno', 'apellido_materno', 'email', 'celular'],
  tramite: ['tipo_id', 'lada'],
  domicilio: ['curp', 'rfc', 'folio_ine', 'estado', 'ciudad', 'municipio', 'cp',
    'colonia', 'calle', 'tipo_calle_id', 'referencias'],
  domicilio_envio: ['estado', 'ciudad', 'municipio', 'cp', 'colonia', 'calle',
    'tipo_calle_id', 'referencias'],
  documentos: ['tipo', 'url_anverso', 'url_reverso', 'nombre_anverso',
    'nombre_reverso', 'folio_identificacion'],
};
const missing = [];
for (const [group, fields] of Object.entries(required)) {
  for (const field of fields) {
    if (empty(d[group]?.[field])) missing.push(group + '.' + field);
  }
}
const a = d.domicilio || {};
const ref1 = !empty(a.referencia_1_nombre) && !empty(a.referencia_1_celular);
const ref2 = !empty(a.referencia_2_nombre) && !empty(a.referencia_2_celular);
if (!ref1 && !ref2) missing.push('domicilio: una referencia con nombre y celular');
if (missing.length) throw new Error('CELEX: datos faltantes: ' + missing.join(', '));
if (!['586', '587', '588'].includes(String(d.tramite.tipo_id))) {
  throw new Error('CELEX: tramite.tipo_id invalido');
}
if (!['INE', 'PASAPORTE'].includes(String(d.documentos.tipo).toUpperCase())) {
  throw new Error('CELEX: documentos.tipo invalido');
}
for (const group of ['domicilio', 'domicilio_envio']) {
  if (!/^\d{5}$/.test(String(d[group].cp))) throw new Error('CELEX: ' + group + '.cp invalido');
}
for (const field of ['url_anverso', 'url_reverso']) {
  if (!/^https:\/\//i.test(String(d.documentos[field]))) {
    throw new Error('CELEX: documentos.' + field + ' debe ser HTTPS');
  }
}
if (String(d.tramite.tipo_id) === '587' && empty(d.tramite.nip)) {
  throw new Error('CELEX: portabilidad sin NIP');
}
const uuid = () => 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
  const r = Math.floor(Math.random() * 16);
  return (c === 'x' ? r : (r & 3 | 8)).toString(16);
});
const uuids = Object.fromEntries(
  ['planes', 'seleccion', 'cliente', 'orden', 'domicilio', 'envio', 'documentos']
    .map(k => [k, uuid()]));
return [{ json: { data: d, uuids } }];"""


VALIDATE_PLAN = r"""const raw = $input.all().map(i => i.json);
const r = Array.isArray(raw[0]) ? raw[0][0] : raw[0];
if (!r || String(r.Error_Codigo) !== '0') {
  throw new Error('CELEX planes: ' + (r?.Error_Mensaje || JSON.stringify(r)));
}
if (!r.Folio_Cotizacion || !Array.isArray(r.Planes)) {
  throw new Error('CELEX planes: faltan Folio_Cotizacion o Planes');
}
const requested = $('Validar datos completos').first().json.data.plan.plan_buscado;
const normalize = value => String(value || '').normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '').toUpperCase()
  .replace(/[^A-Z0-9]+/g, ' ').trim();
const base = value => normalize(String(value || '').split('|')[0]);
let matches = r.Planes.filter(p => base(p.Plan_Descripcion) === normalize(requested));
if (matches.length !== 1) {
  const generic = value => base(value).split(' ')
    .filter(token => !['LIBRE', 'ULTRA', 'CONTROLADO'].includes(token)).join(' ');
  matches = r.Planes.filter(p => generic(p.Plan_Descripcion) === generic(requested));
}
if (matches.length !== 1 || matches[0].Orden === undefined) {
  throw new Error('CELEX planes: no se encontro un plan unico para ' + requested);
}
return [{ json: { ...r, planSeleccionado: matches[0], renglon_id: String(matches[0].Orden) } }];"""


workflow = api("GET")
nodes = {node["name"]: node for node in workflow["nodes"]}
for name in ("Entrada herramienta CELEX", "Validar datos completos", "Validar consulta", "Seleccionar plan"):
    if name not in nodes:
        raise RuntimeError(f"Falta el nodo {name}")

trigger = nodes["Entrada herramienta CELEX"]["parameters"]
example = json.loads(trigger["jsonExample"])
example.pop("confirmacion_cliente", None)
example["plan"].pop("renglon_id", None)
example["plan"]["plan_buscado"] = "TELCEL LIBRE 1"
example["domicilio"]["numero_exterior"] = ""
example["domicilio"]["referencia_2_nombre"] = ""
example["domicilio"]["referencia_2_celular"] = ""
example["domicilio"]["tipo_calle_id"] = "50"
example["domicilio_envio"]["numero_exterior"] = ""
example["domicilio_envio"]["entre_calles"] = ""
example["domicilio_envio"]["tipo_calle_id"] = "50"
trigger["jsonExample"] = json.dumps(example, ensure_ascii=False, indent=2)

nodes["Validar datos completos"]["parameters"]["jsCode"] = VALIDATE_INPUT
nodes["Validar consulta"]["parameters"]["jsCode"] = VALIDATE_PLAN
headers = nodes["Seleccionar plan"]["parameters"]["headerParameters"]["parameters"]
json_header = next(item for item in headers if item["name"] == "JsonRequest")
old_expr = "String(d.plan.renglon_id)"
if old_expr not in json_header["value"]:
    raise RuntimeError("La expresión de Renglon_ID cambió")
json_header["value"] = json_header["value"].replace(
    old_expr, "$('Validar consulta').first().json.renglon_id"
)

payload = {"name": workflow["name"], "nodes": workflow["nodes"],
           "connections": workflow["connections"],
           "settings": {"executionOrder": workflow["settings"].get("executionOrder", "v1")}}
if workflow.get("staticData") is not None:
    payload["staticData"] = workflow["staticData"]
api("PUT", payload)
verified = api("GET")
verified_nodes = {node["name"]: node for node in verified["nodes"]}
assert verified_nodes["Validar datos completos"]["parameters"]["jsCode"] == VALIDATE_INPUT
assert verified_nodes["Validar consulta"]["parameters"]["jsCode"] == VALIDATE_PLAN
assert "renglon_id" in verified_nodes["Seleccionar plan"]["parameters"]["headerParameters"]["parameters"][1]["value"]
print(json.dumps({"workflow": verified["name"], "active": verified["active"],
                  "versionId": verified.get("versionId"),
                  "authCredentialConfigured": bool(verified_nodes["Autorización CELEX"].get("credentials")),
                  "renglonFromConsulta": True, "confirmationRequired": False,
                  "optional": ["numero_exterior", "entre_calles", "second_reference_pair"]},
                 ensure_ascii=False, indent=2))
