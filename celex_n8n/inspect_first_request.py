"""Read-only CELEX first-request inspection; never print credentials."""

import json
from urllib.request import Request, urlopen

from add_celex_mapping import base, get_workflow, headers


main = get_workflow()
tool = next((node for node in main["nodes"] if node.get("name") == "alta_celex"), None)
target = (tool or {}).get("parameters", {}).get("workflowId", {})
target_id = target.get("value") if isinstance(target, dict) else target
print("MAIN", json.dumps({
    "id": main.get("id"), "active": main.get("active"), "versionId": main.get("versionId"),
    "tool_target": target_id, "tool_connected": "alta_celex" in main.get("connections", {}),
    "map_out": main.get("connections", {}).get("Mapear WISH a CELEX", {}).get("main"),
}, ensure_ascii=False))
if not target_id:
    raise SystemExit("No hay destino configurado para alta_celex")
with urlopen(Request(f"{base}/api/v1/workflows/{target_id}", headers=headers), timeout=30) as response:
    workflow = json.load(response)
print("TOOL", json.dumps({
    "id": workflow.get("id"), "name": workflow.get("name"), "active": workflow.get("active"),
    "versionId": workflow.get("versionId"),
    "nodes": [n.get("name") for n in workflow.get("nodes", [])],
}, ensure_ascii=False))
for name in ("Entrada herramienta CELEX", "Validar datos completos", "Consultar planes", "Validar consulta", "Seleccionar plan"):
    node = next((node for node in workflow["nodes"] if node.get("name") == name), None)
    if not node:
        print("MISSING", name)
        continue
    params = node.get("parameters", {})
    header = [entry.get("value") for entry in params.get("headerParameters", {}).get("parameters", []) if entry.get("name") == "JsonRequest"]
    print("NODE", json.dumps({
        "name": name, "type": node.get("type"),
        "input_groups": sorted(json.loads(params["jsonExample"]).keys()) if name == "Entrada herramienta CELEX" and params.get("jsonExample") else None,
        "code": params.get("jsCode") if name in ("Validar datos completos", "Validar consulta") else None,
        "jsonRequest_expression": header[0] if header else None,
        "next": workflow.get("connections", {}).get(name, {}).get("main"),
    }, ensure_ascii=False))
