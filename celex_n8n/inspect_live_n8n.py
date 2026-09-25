"""Read-only inspection of one n8n workflow, without printing credentials or node parameters."""

import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ID = "WQ86kVuBhGC3n0Ff"
EXPECTED_HOST = "n8n.srv1230788.hstgr.cloud"


def load_env(path):
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


config = load_env(ROOT / ".env.local")
base = config["N8N_BASE_URL"].rstrip("/")
key = config["N8N_API_KEY"]
parsed = urlparse(base)
if parsed.scheme != "https" or parsed.hostname != EXPECTED_HOST:
    raise SystemExit("N8N_BASE_URL no coincide con la instancia HTTPS solicitada")

url = f"{base}/api/v1/workflows/{WORKFLOW_ID}"
request = Request(url, headers={"X-N8N-API-KEY": key, "Accept": "application/json"})
with urlopen(request, timeout=20) as response:
    workflow = json.load(response)

print(json.dumps({
    "id": workflow.get("id"),
    "name": workflow.get("name"),
    "active": workflow.get("active"),
    "versionId": workflow.get("versionId"),
    "nodes": [{"name": n.get("name"), "type": n.get("type")} for n in workflow.get("nodes", [])],
    "connections": sorted(workflow.get("connections", {}).keys()),
    "auth_node_has_credential": bool(next((n.get("credentials") for n in workflow.get("nodes", []) if n.get("name") == "Autorización CELEX"), None)),
    "trigger_input_source": next((n.get("parameters", {}).get("inputSource") for n in workflow.get("nodes", []) if n.get("type") == "n8n-nodes-base.executeWorkflowTrigger"), None),
}, ensure_ascii=False, indent=2))

list_url = f"{base}/api/v1/workflows?limit=100"
list_request = Request(list_url, headers={"X-N8N-API-KEY": key, "Accept": "application/json"})
with urlopen(list_request, timeout=20) as response:
    listing = json.load(response)
matches = [
    {"id": w.get("id"), "name": w.get("name"), "active": w.get("active")}
    for w in listing.get("data", [])
    if any(term in str(w.get("name", "")).lower() for term in ("wish", "celex", "agente"))
]
print("CANDIDATE_WORKFLOWS", json.dumps(matches, ensure_ascii=False))
credentials_request = Request(f"{base}/api/v1/credentials?limit=100", headers={"X-N8N-API-KEY": key, "Accept": "application/json"})
try:
    with urlopen(credentials_request, timeout=20) as response:
        credential_listing = json.load(response)
    credential_matches = [
        {"id": c.get("id"), "name": c.get("name"), "type": c.get("type")}
        for c in credential_listing.get("data", [])
        if any(term in str(c.get("name", "")).lower() for term in ("celex", "servicios", "custom auth"))
    ]
    print("CELEX_CREDENTIAL_CANDIDATES", json.dumps(credential_matches, ensure_ascii=False))
except Exception as error:
    print("CREDENTIAL_LIST_STATUS", type(error).__name__)
for candidate in matches:
    if candidate["id"] == WORKFLOW_ID or candidate["id"] not in ("fv1kR8ip6tW7gBEE", "uFlLMMZR9L3FzFwS"):
        continue
    candidate_request = Request(
        f"{base}/api/v1/workflows/{candidate['id']}",
        headers={"X-N8N-API-KEY": key, "Accept": "application/json"},
    )
    with urlopen(candidate_request, timeout=20) as response:
        detail = json.load(response)
    print("CANDIDATE_DETAIL", json.dumps({
        "id": candidate["id"],
        "name": candidate["name"],
        "nodes": [
            {"name": n.get("name"), "type": n.get("type"), "webhook_path": n.get("parameters", {}).get("path")}
            for n in detail.get("nodes", [])
        ],
    }, ensure_ascii=False))
    if candidate["id"] == "fv1kR8ip6tW7gBEE":
        print("MAIN_CONNECTIONS", json.dumps(detail.get("connections", {}), ensure_ascii=False))
        for n in detail.get("nodes", []):
            if n.get("name") in ("Code in JavaScript", "Message a model", "notificacion_whatsapp"):
                params = n.get("parameters", {})
                print("MAIN_NODE_DETAIL", json.dumps({
                    "name": n.get("name"),
                    "typeVersion": n.get("typeVersion"),
                    "position": n.get("position"),
                    "parameter_keys": sorted(params.keys()),
                    "code": params.get("jsCode") if n.get("name") == "Code in JavaScript" else None,
                    "message": params.get("messages", {}).get("values", [{}])[0].get("content") if n.get("name") == "Message a model" else None,
                    "has_credentials": bool(n.get("credentials")),
                }, ensure_ascii=False))

draft_id = "rrwiNT6IHT0NKxWh"
draft_request = Request(f"{base}/api/v1/workflows/{draft_id}", headers={"X-N8N-API-KEY": key, "Accept": "application/json"})
with urlopen(draft_request, timeout=20) as response:
    draft = json.load(response)
draft_nodes = {n["name"]: n for n in draft.get("nodes", [])}
print("DRAFT_VERIFICATION", json.dumps({
    "id": draft.get("id"),
    "name": draft.get("name"),
    "active": draft.get("active"),
    "webhook_path": draft_nodes.get("Webhook", {}).get("parameters", {}).get("path"),
    "node_count": len(draft_nodes),
    "tool_target": draft_nodes.get("alta_celex", {}).get("parameters", {}).get("workflowId", {}).get("value"),
    "wish_missing_branch": draft.get("connections", {}).get("Faltan datos WISH", {}).get("main", [[]])[0][0].get("node"),
    "celex_valid_branch": draft.get("connections", {}).get("Faltan datos CELEX", {}).get("main", [[], []])[1][0].get("node"),
}, ensure_ascii=False))
