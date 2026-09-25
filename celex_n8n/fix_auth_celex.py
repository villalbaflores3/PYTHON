"""Inspect or fix only the first CELEX authorization request in n8n."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from add_celex_mapping import base, get_workflow, headers


ATTACHMENTS = [
    Path(r"C:\Users\ANALISTA_CC\.codex\attachments\90a88181-3204-4245-b593-31c33979ed95\pasted-text.txt"),
    Path(r"C:\Users\ANALISTA_CC\.codex\attachments\25d4c14f-0239-4102-874f-a1b5c207d202\pasted-text.txt"),
]


def auth_node(flow):
    matches = [node for node in flow["nodes"] if node.get("type") == "n8n-nodes-base.httpRequest"
               and node.get("parameters", {}).get("url", "").rstrip("/").endswith("/api/login/authorization")]
    if len(matches) != 1:
        raise SystemExit("No se encontró exactamente un nodo de autorización CELEX")
    return matches[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    main_flow = get_workflow()
    tool_node = next(node for node in main_flow["nodes"] if node.get("name") == "alta_celex")
    workflow_id = tool_node["parameters"]["workflowId"]["value"]
    url = f"{base}/api/v1/workflows/{workflow_id}"

    def get_target():
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return json.load(response)

    workflow = get_target()
    node = auth_node(workflow)
    params = node["parameters"]
    entries = params.get("headerParameters", {}).get("parameters", [])
    body = params.get("jsonBody")
    print("CURRENT", json.dumps({
        "workflow_id": workflow_id, "active": workflow.get("active"), "versionId": workflow.get("versionId"),
        "method": params.get("method"), "url": params.get("url"),
        "sendBody": params.get("sendBody", False), "specifyBody": params.get("specifyBody"),
        "body_present": bool(body),
        "body_keys": sorted(json.loads(body).keys()) if body else [],
        "header_names": [entry.get("name") for entry in entries],
    }, ensure_ascii=False))
    if params.get("method") != "POST" or not params.get("url", "").startswith("https://serviciosespeciales.celex.com/test/"):
        raise SystemExit("Método o URL inesperados; no se sobrescribe")

    # Recover the user's existing authorization body if the edited live node lost it.
    if not body:
        for attachment in ATTACHMENTS:
            attached = json.loads(attachment.read_text(encoding="utf-8"))
            body = auth_node(attached)["parameters"].get("jsonBody")
            if body:
                break
    if not body:
        raise SystemExit("Ninguna versión compartida contiene el cuerpo de autorización")
    credentials = json.loads(body)
    if not all(credentials.get(key) for key in ("Username", "Password")):
        raise SystemExit("El cuerpo de autorización no contiene Username y Password")
    params["sendBody"] = True
    params["specifyBody"] = "json"
    params["jsonBody"] = body
    params["sendHeaders"] = True
    params["headerParameters"] = {"parameters": [{"name": "Content-Type", "value": "application/json"}]}
    if not args.apply:
        print("DRY_RUN: POST /authorization con JSON Username+Password y solo Content-Type")
        return
    if get_target().get("versionId") != workflow.get("versionId"):
        raise SystemExit("Edición concurrente detectada; no se sobrescribe")
    payload = {"name": workflow["name"], "nodes": workflow["nodes"], "connections": workflow["connections"],
               "settings": {key: value for key, value in workflow.get("settings", {}).items() if key == "executionOrder"}}
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        json.load(response)
    saved = get_target()
    fixed = auth_node(saved)["parameters"]
    print("UPDATED", json.dumps({
        "active": saved.get("active"), "versionId": saved.get("versionId"),
        "sendBody": fixed.get("sendBody"), "specifyBody": fixed.get("specifyBody"),
        "header_names": [entry.get("name") for entry in fixed.get("headerParameters", {}).get("parameters", [])],
        "body_present": bool(fixed.get("jsonBody")),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
