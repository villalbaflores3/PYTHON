"""Keep CELEX response-derived IDs out of the WISH mapping node."""

import argparse
import json
from urllib.request import Request, urlopen

from add_celex_mapping import JS_CODE, get_workflow, headers, url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    workflow = get_workflow()
    nodes = [node for node in workflow.get("nodes", []) if node.get("name") == "Mapear WISH a CELEX"]
    if len(nodes) != 1:
        raise SystemExit("No se encontró exactamente un nodo de mapeo")
    current = nodes[0].get("parameters", {}).get("jsCode", "")
    if "Folio_Cotizacion: '', Renglon_ID: ''" not in current or "apiGeneradosEnTool" in current:
        raise SystemExit("El código del nodo cambió; no se sobrescribe")
    branches = workflow.get("connections", {}).get("Faltan datos WISH", {}).get("main", [])
    if len(branches) != 2 or not branches[1] or branches[1][0].get("node") != "Mapear WISH a CELEX":
        raise SystemExit("La rama false cambió; no se sobrescribe")
    nodes[0]["parameters"]["jsCode"] = JS_CODE
    if not args.apply:
        print("DRY_RUN: se quitarán IDs y folios vacíos del mapeo; quedarán documentados para el tool")
        return
    if get_workflow().get("versionId") != workflow.get("versionId"):
        raise SystemExit("Edición concurrente detectada; no se sobrescribe")
    payload = {
        "name": workflow["name"], "nodes": workflow["nodes"],
        "connections": workflow["connections"],
        "settings": {key: value for key, value in workflow.get("settings", {}).items() if key == "executionOrder"},
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        json.load(response)
    verified = get_workflow()
    node = next(node for node in verified["nodes"] if node["name"] == "Mapear WISH a CELEX")
    code = node["parameters"]["jsCode"]
    print("UPDATED", json.dumps({
        "active": verified["active"],
        "versionId": verified.get("versionId"),
        "tool_dependencies_marked": "apiGeneradosEnTool" in code,
        "blank_renglon_removed": "Folio_Cotizacion: '', Renglon_ID: ''" not in code,
        "tool_still_disconnected": "alta_celex" not in verified["connections"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
