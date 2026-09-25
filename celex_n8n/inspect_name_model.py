"""Read only n8n node shapes needed for the name-classification stage."""

import json
from urllib.request import Request, urlopen

from add_celex_mapping import base, get_workflow, headers


for workflow_id in ("fv1kR8ip6tW7gBEE", "WQ86kVuBhGC3n0Ff", "rrwiNT6IHT0NKxWh"):
    if workflow_id == "fv1kR8ip6tW7gBEE":
        flow = get_workflow()
    else:
        request = Request(f"{base}/api/v1/workflows/{workflow_id}", headers=headers)
        with urlopen(request, timeout=30) as response:
            flow = json.load(response)
    print("FLOW", workflow_id, flow.get("versionId"), flow.get("active"))
    if workflow_id == "fv1kR8ip6tW7gBEE":
        print("LIVE_GRAPH", json.dumps({
            "nodes": [n.get("name") for n in flow.get("nodes", [])],
            "main_connections": {name: edge.get("main") for name, edge in flow.get("connections", {}).items() if "main" in edge},
            "mapper_code_has_api_outputs": "apiGeneradosEnTool" in next((n.get("parameters", {}).get("jsCode", "") for n in flow.get("nodes", []) if n.get("name") == "Mapear WISH a CELEX"), ""),
        }, ensure_ascii=False))
    for node in flow.get("nodes", []):
        if node.get("type") in ("@n8n/n8n-nodes-langchain.googleGemini", "@n8n/n8n-nodes-langchain.lmChatGoogleGemini") or "Message a model" in node.get("name", ""):
            print("MODEL_NODE", json.dumps({
                "name": node.get("name"), "type": node.get("type"), "typeVersion": node.get("typeVersion"),
                "parameters": node.get("parameters"), "credentials_present": bool(node.get("credentials")),
                "connections": flow.get("connections", {}).get(node.get("name")),
            }, ensure_ascii=False))
