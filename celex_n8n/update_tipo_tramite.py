"""Validate the WISH trámite enum and map it to CELEX IDs in the active workflow."""

import argparse
import ast
import json
from pathlib import Path
from urllib.request import Request, urlopen

from add_celex_mapping import JS_CODE as MAPPER_CODE, get_workflow, headers, url


source = Path(__file__).with_name("update_wish_validation.py").read_text(encoding="utf-8")
tree = ast.parse(source)
VALIDATOR_CODE = next(ast.literal_eval(node.value) for node in tree.body
                      if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "JS_CODE" for target in node.targets))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    workflow = get_workflow()
    nodes = {node["name"]: node for node in workflow.get("nodes", [])}
    required = {"Validar campos WISH", "Faltan datos WISH", "Agente CELEX", "notificacion_whatsapp", "Mapear WISH a CELEX", "Message a model"}
    if not required.issubset(nodes):
        raise SystemExit("La estructura del flujo cambió; no se sobrescribe")
    validator = nodes["Validar campos WISH"]
    mapper = nodes["Mapear WISH a CELEX"]
    old_validation = validator.get("parameters", {}).get("jsCode", "")
    old_mapping = mapper.get("parameters", {}).get("jsCode", "")
    if "const required = [" not in old_validation or "const tramites = new Set" in old_validation:
        raise SystemExit("La validación cambió o ya está actualizada; no se sobrescribe")
    if "nameParts.Cliente_APaterno" not in old_mapping or "OC_Tipo_Tramite_ID: ''" not in old_mapping:
        raise SystemExit("El mapeo cambió o ya está actualizado; no se sobrescribe")
    branches = workflow.get("connections", {}).get("Faltan datos WISH", {}).get("main", [])
    if len(branches) != 2 or branches[0][0].get("node") != "Agente CELEX" or branches[1][0].get("node") != "Message a model":
        raise SystemExit("Las ramas de validación cambiaron; no se sobrescribe")
    if workflow.get("connections", {}).get("notificacion_whatsapp", {}).get("ai_tool", [[]])[0][0].get("node") != "Agente CELEX":
        raise SystemExit("La herramienta de notificación no está conectada")
    validator["parameters"]["jsCode"] = VALIDATOR_CODE
    mapper["parameters"]["jsCode"] = MAPPER_CODE
    agent = nodes["Agente CELEX"]
    prompt = agent.get("parameters", {}).get("text", "")
    prompt = prompt.replace("Campos faltantes:", "Campos faltantes o inválidos:")
    prompt = prompt.replace("Si existen campos faltantes,", "Si existen campos faltantes o inválidos,")
    prompt = prompt.replace("- Campos que faltan.", "- Campos que faltan o requieren corrección.")
    agent["parameters"]["text"] = prompt
    if not args.apply:
        print("DRY_RUN", json.dumps({"id": workflow.get("id"), "active": workflow.get("active"),
                                     "new_ids": ["586", "587", "588"], "invalid_branch": "Agente CELEX"}))
        return
    if get_workflow().get("versionId") != workflow.get("versionId"):
        raise SystemExit("Edición concurrente detectada; no se sobrescribe")
    payload = {"name": workflow["name"], "nodes": workflow["nodes"], "connections": workflow["connections"],
               "settings": {key: value for key, value in workflow.get("settings", {}).items() if key == "executionOrder"}}
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        json.load(response)
    verified = get_workflow()
    updated = {node["name"]: node for node in verified["nodes"]}
    print("UPDATED", json.dumps({
        "active": verified.get("active"), "versionId": verified.get("versionId"),
        "enum_validation": "const tramites = new Set" in updated["Validar campos WISH"]["parameters"]["jsCode"],
        "mapped_ids": "'NUEVA LINEA': '586'" in updated["Mapear WISH a CELEX"]["parameters"]["jsCode"],
        "whatsapp_connected": "notificacion_whatsapp" in verified.get("connections", {}),
        "alta_celex_connected": "alta_celex" in verified.get("connections", {}),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
