"""Add an inert field-by-field CELEX mapping after the valid WISH branch."""

import argparse
import json
import uuid
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ID = "fv1kR8ip6tW7gBEE"
config = {}
for line in (ROOT / ".env.local").read_text(encoding="utf-8-sig").splitlines():
    if line.strip() and not line.lstrip().startswith("#") and "=" in line:
        name, value = line.split("=", 1)
        config[name.strip()] = value.strip().strip('"').strip("'")
base = config["N8N_BASE_URL"].rstrip("/")
if urlparse(base).scheme != "https" or urlparse(base).hostname != "n8n.srv1230788.hstgr.cloud":
    raise SystemExit("Instancia n8n inesperada")
url = f"{base}/api/v1/workflows/{WORKFLOW_ID}"
headers = {"X-N8N-API-KEY": config["N8N_API_KEY"], "Accept": "application/json"}


def get_workflow():
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


JS_CODE = r'''// Solo prepara las fases CELEX: este nodo no consulta ni registra ventas.
const clean = value => value === null || value === undefined ||
  (typeof value === 'string' && ['', 'null', 'undefined'].includes(value.trim().toLowerCase()))
    ? '' : String(value).trim();
const isUrl = value => /^https:\/\/[^\s]+$/i.test(value);
const fileName = value => {
  if (!isUrl(value)) return '';
  try { return decodeURIComponent(new URL(value).pathname.split('/').pop() || ''); }
  catch { return ''; }
};
return $input.all().map(item => {
  // Gemini reemplaza el item de entrada; recuperamos el webhook ya validado.
  const source = $('Validar campos WISH').first().json;
  const b = source.body || {};
  const normalizeTramite = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .trim().replace(/\s+/g, ' ').toUpperCase();
  const tramiteIds = {'NUEVA LINEA': '586', 'PORTABILIDAD': '587', 'MIGRACION': '588'};
  const tramiteId = tramiteIds[normalizeTramite(b.tipoTramite)];
  if (!tramiteId) throw new Error('tipoTramite inválido: no se puede mapear a CELEX');
  const response = item.json || {};
  const raw = response.text ?? response.output ??
    (typeof response.content === 'string' ? response.content : undefined) ??
    response.content?.parts?.map(part => part.text || '').join('') ??
    response.candidates?.[0]?.content?.parts?.map(part => part.text || '').join('');
  let nameParts;
  try {
    if (raw && typeof raw === 'object') nameParts = raw;
    else nameParts = JSON.parse(String(raw || '').trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, ''));
  } catch {
    throw new Error('Gemini no devolvió un JSON válido para el nombre; se detiene el mapeo CELEX');
  }
  const fields = ['Cliente_Nombre', 'Cliente_APaterno', 'Cliente_AMaterno'];
  if (!fields.every(key => typeof nameParts[key] === 'string' && nameParts[key].trim())) {
    throw new Error('La clasificación del nombre está incompleta; se detiene el mapeo CELEX');
  }
  if (nameParts.ambiguo === true) {
    throw new Error('Gemini marcó ambiguo el nombre; se requiere revisión antes de mapear CELEX');
  }
  const tokens = text => String(text).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toUpperCase().match(/[A-ZÑ]+/g)?.sort().join('|') || '';
  if (tokens(fields.map(key => nameParts[key]).join(' ')) !== tokens(b.nombre)) {
    throw new Error('La clasificación cambió palabras del nombre original; se detiene el mapeo CELEX');
  }
  const val = name => clean(b[name]);
  const ciudad = val('municipio'); // regla solicitada: Ciudad = Municipio
  const region = val('region').replace(/^R/i, '');
  const reverso = val('ine_reverso');
  const anverso = val('ine_frente');
  const pendientes = [];
  if (!region || !/^\d+$/.test(region)) pendientes.push('region: confirmar código CELEX R1-R9');
  pendientes.push('Grupo_Plan y Renglon_ID: seleccionar resultado real de Consulta de Planes según plan');
  pendientes.push('Tipo_Calle_ID: no viene como campo independiente');
  if (!isUrl(anverso)) pendientes.push('URL_Anverso: ine_frente debe ser URL HTTPS');
  if (!isUrl(reverso)) pendientes.push('URL_Reverso: ine_reverso debe ser URL HTTPS; "Recibido" no sirve');
  if (val('estado').length < 5) pendientes.push('Estado: confirmar nombre completo a partir de abreviatura');
  const mapped = {
    origen: {
      id: val('id'), location: val('location'),
      numeroOficina: val('numeroOficina'), tipoTramite: val('tipoTramite'),
      img_chip: val('img_chip'), // sin destino documentado en CELEX
    },
    plan: {
      Proceso: 'Andrea_Planes_Consulta',
      Region: region ? `R${region}` : '',
      Grupo_Plan: '', // pendiente: no inferir a partir de la descripción
      Controlado: /CONTROLADO/i.test(val('plan')) ? 'Si' : 'No',
      planBuscado: val('plan'),
    },
    cliente: {
      Proceso: 'Andrea_Folio_Cliente',
      nombreCompleto: val('nombre'),
      Cliente_Nombre: nameParts.Cliente_Nombre.trim(),
      Cliente_APaterno: nameParts.Cliente_APaterno.trim(),
      Cliente_AMaterno: nameParts.Cliente_AMaterno.trim(),
      Cliente_Mail: val('correo'), Cliente_Celular: val('numeroContacto'),
    },
    orden: {
      Proceso: 'Andrea_Ordenes_Genera',
      Correo_Electronico: val('correo'),
      Celular: val('numeroContacto'), OC_Tipo_Tramite_ID: tramiteId,
      OC_Lada: '', OC_Celular: val('numeroTramitar'),
      OC_Prepago: '', OC_NIP: '', OC_Carrier_ID: '',
      OC_ICCID_Anterior: '', OC_Clave_Robo: '', OC_Misma_SIM: '',
    },
    domicilio: {
      Proceso: 'Andrea_Folio_Cliente_Domicilio',
      CURP: val('curp'), RFC: val('rfc'), Folio_INE: val('folio_ine'),
      Estado: val('estado'), Ciudad: ciudad, Municipio: ciudad,
      CP: val('cp'), Colonia: val('colonia'), Calle: val('calle'),
      Numero_Exterior: val('num_exterior'), Numero_Interior: val('num_interior'),
      Referencia_1_Nombre: val('nombre_ref1'), Referencia_1_Celular: val('numero_ref1'),
      Referencia_2_Nombre: val('nombre_ref2'), Referencia_2_Celular: val('numero_ref2'),
      Tipo_Calle_ID: '', Referencias: val('referencia'),
    },
    domicilio_envio: {
      Proceso: 'Andrea_Folio_Cliente_Domicilio_Envio',
      Estado: val('estado'), Ciudad: ciudad, Municipio: ciudad,
      CP: val('cp'), Colonia: val('colonia'), Calle: val('calle'),
      Numero_Exterior: val('num_exterior'), Numero_Interior: val('num_interior'),
      Tipo_Calle_ID: '', Referencias: val('referencia'), Entre_Calles: '',
    },
    documentos: {
      Proceso: 'Andrea_Folio_Documentos', Tipo: 'INE',
      URL_Anverso: isUrl(anverso) ? anverso : '',
      URL_Reverso: isUrl(reverso) ? reverso : '',
      URL_Anverso_Nombre: fileName(anverso), URL_Reverso_Nombre: fileName(reverso),
      Folio_Identificacion: val('folio_ine'),
    },
    apiGeneradosEnTool: {
      consultaPlanes: ['Folio_Cotizacion', 'Planes[]'],
      seleccionPlanEntrada: ['Renglon_ID (resolver desde Planes[])'],
      seleccionPlanRespuesta: ['Region_ID'],
      registroCliente: ['Cliente_ID'],
      generaOrden: ['FolioSerieID'],
      // El tool toma Renglon_ID del renglón seleccionado en la respuesta de planes;
      // no se supone que sea igual a Orden o PlanID sin verificar el contrato real.
    },
    pendientesMapeo: pendientes,
    // Usuario_ID, UUID, Aplicacion y Version se agregarán al implementar llamadas.
  };
  return {json: {...source, celex: mapped}};
});'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    workflow = get_workflow()
    names = {node["name"] for node in workflow["nodes"]}
    print("CURRENT", json.dumps({
        "versionId": workflow.get("versionId"), "active": workflow.get("active"),
        "nodes": sorted(names),
        "validation_branches": workflow.get("connections", {}).get("Faltan datos WISH", {}).get("main"),
        "alta_connected": "alta_celex" in workflow.get("connections", {}),
    }, ensure_ascii=False))
    required = {"Webhook", "Validar campos WISH", "Faltan datos WISH", "Agente CELEX", "alta_celex"}
    if not required.issubset(names) or "Mapear WISH a CELEX" in names:
        raise SystemExit("La estructura cambió o el mapeo ya existe; no se sobrescribe")
    branches = workflow["connections"].get("Faltan datos WISH", {}).get("main", [])
    if len(branches) != 2 or branches[0][0]["node"] != "Agente CELEX" or branches[1]:
        raise SystemExit("La rama de validación cambió; no se sobrescribe")
    workflow["nodes"].append({
        "id": str(uuid.uuid4()), "name": "Mapear WISH a CELEX",
        "type": "n8n-nodes-base.code", "typeVersion": 2,
        "position": [208, -48], "parameters": {"jsCode": JS_CODE},
    })
    workflow["connections"]["Faltan datos WISH"]["main"][1] = [{"node": "Mapear WISH a CELEX", "type": "main", "index": 0}]
    if not args.apply:
        print("DRY_RUN", workflow["id"], workflow["active"], "false -> Mapear WISH a CELEX (terminal)")
        return
    if get_workflow().get("versionId") != workflow.get("versionId"):
        raise SystemExit("Edición concurrente detectada; no se sobrescribe")
    payload = {"name": workflow["name"], "nodes": workflow["nodes"], "connections": workflow["connections"],
               "settings": {key: value for key, value in workflow.get("settings", {}).items() if key == "executionOrder"}}
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        json.load(response)
    verified = get_workflow()
    print("UPDATED", json.dumps({
        "id": verified["id"], "active": verified["active"],
        "false_next": verified["connections"]["Faltan datos WISH"]["main"][1][0]["node"],
        "map_terminal": "Mapear WISH a CELEX" not in verified["connections"],
        "celex_tool_connected": "alta_celex" in verified["connections"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
