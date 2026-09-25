"""Read-only summary of WISH->tool plan mapping (no credentials or customer data)."""

import json
from urllib.request import Request, urlopen

from add_celex_mapping import base, get_workflow, headers


main = get_workflow()
nodes = {node["name"]: node for node in main["nodes"]}
mapper_code = nodes["Mapear WISH a CELEX"]["parameters"]["jsCode"]
tool = nodes["alta_celex"]
target_id = tool["parameters"]["workflowId"]["value"]
with urlopen(Request(f"{base}/api/v1/workflows/{target_id}", headers=headers), timeout=30) as response:
    target = json.load(response)
target_nodes = {node["name"]: node for node in target["nodes"]}
print(json.dumps({
    "main_version": main.get("versionId"),
    "tool_version": target.get("versionId"),
    "main_mapper_plan_lines": [line.strip() for line in mapper_code.splitlines() if "Grupo_Plan" in line or "planBuscado" in line or "Controlado:" in line],
    "main_tool_workflow_input_expressions": tool["parameters"].get("workflowInputs", {}).get("value"),
    "tool_plan_required_fields": [line.strip() for line in target_nodes["Validar datos completos"]["parameters"]["jsCode"].splitlines() if "plan:" in line or "grupo_plan" in line],
    "tool_consulta_group_expression": [p.get("value") for p in target_nodes["Consultar planes"]["parameters"].get("headerParameters", {}).get("parameters", []) if p.get("name") == "JsonRequest"],
}, ensure_ascii=False, indent=2))
