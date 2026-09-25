"""Read-only CELEX plan query with the configured n8n test credential.

Does not execute either n8n workflow or any CELEX selection/sale endpoint.
Never prints the credential or token.
"""

import json
import uuid
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from add_celex_mapping import base, get_workflow, headers


main = get_workflow()
tool = next(node for node in main["nodes"] if node["name"] == "alta_celex")
tool_id = tool["parameters"]["workflowId"]["value"]
with urlopen(Request(f"{base}/api/v1/workflows/{tool_id}", headers=headers), timeout=30) as response:
    workflow = json.load(response)
nodes = {node["name"]: node for node in workflow["nodes"]}
auth = nodes["Autorización CELEX"]["parameters"] if "Autorización CELEX" in nodes else next(node["parameters"] for node in workflow["nodes"] if "Autorizaci" in node["name"])
plans = nodes["Consultar planes"]["parameters"]
auth_url = auth["url"]
plans_url = plans["url"]
for endpoint in (auth_url, plans_url):
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or parsed.hostname != "serviciosespeciales.celex.com" or not parsed.path.startswith("/test/api/"):
        raise SystemExit("Endpoint CELEX inesperado; no se envía la consulta")

credentials = json.loads(auth["jsonBody"])
try:
    auth_request = Request(auth_url, data=json.dumps(credentials).encode("utf-8"),
                           headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(auth_request, timeout=20) as response:
        authorization = json.load(response)
    result = authorization.get("Result") or authorization.get("result") or {}
    if str(result.get("Codigo")) != "0" or not result.get("Token"):
        raise SystemExit("Autorización CELEX de prueba no devolvió token")

    query = [{
        "Proceso": "Andrea_Planes_Consulta", "Region": "R4",
        "Grupo_Plan": "Telcel Libre", "Controlado": "Si", "Usuario_ID": 22480,
        "UUID": str(uuid.uuid4()), "Aplicacion": "WEB", "Version": "1.00",
    }]
    request = Request(plans_url, data=b"", headers={
        "Authorization": str(result["Token"]),
        "JsonRequest": json.dumps(query, ensure_ascii=False, separators=(",", ":")),
    }, method="POST")
    with urlopen(request, timeout=65) as response:
        payload = json.load(response)
except HTTPError as error:
    raise SystemExit(f"CELEX devolvió HTTP {error.code}; no se intentó selección ni venta") from None

record = payload[0] if isinstance(payload, list) and payload else payload
if not isinstance(record, dict):
    raise SystemExit("La respuesta de planes no tiene la estructura esperada")
available = record.get("Planes") if isinstance(record.get("Planes"), list) else []
print(json.dumps({
    "request": {"Proceso": "Andrea_Planes_Consulta", "Region": "R4", "Grupo_Plan": "Telcel Libre", "Controlado": "Si"},
    "error_codigo": record.get("Error_Codigo"),
    "error_mensaje": str(record.get("Error_Mensaje", ""))[:300],
    "folio_cotizacion_present": bool(record.get("Folio_Cotizacion")),
    "planes_count": len(available),
    "top_level_keys": sorted(record.keys()),
    "plan_keys": sorted({key for plan in available if isinstance(plan, dict) for key in plan}),
    "candidate_descriptions": [
        {"Plan_Descripcion": plan.get("Plan_Descripcion"), "PlanID": plan.get("PlanID"), "Orden": plan.get("Orden"), "Renglon_ID": plan.get("Renglon_ID")}
        for plan in available if isinstance(plan, dict) and " 1" in str(plan.get("Plan_Descripcion", ""))
    ][:10],
}, ensure_ascii=False, indent=2))
