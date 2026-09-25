import json
import urllib.error
import urllib.request
from pathlib import Path


WORKFLOW_ID = "D2Z2Gu8oNaPRSY6e"


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


root = Path(__file__).resolve().parents[1]
env = load_env(root / ".env.local")
base = env["N8N_BASE_URL"].rstrip("/")
headers = {
    "X-N8N-API-KEY": env["N8N_API_KEY"],
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def api(path: str, method: str = "GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base}/api/v1{path}", data=body, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"n8n HTTP {error.code}: {detail}") from error
    return json.loads(content) if content else None


workflow = api(f"/workflows/{WORKFLOW_ID}")
if workflow.get("active"):
    api(f"/workflows/{WORKFLOW_ID}/deactivate", "POST")
    workflow = api(f"/workflows/{WORKFLOW_ID}")
trigger = next(
    node
    for node in workflow["nodes"]
    if node["type"] in ("n8n-nodes-base.webhook", "n8n-nodes-base.manualTrigger")
)
old_name = trigger["name"]
new_name = "Ejecutar movimiento manualmente"
trigger["name"] = new_name
trigger["type"] = "n8n-nodes-base.manualTrigger"
trigger["typeVersion"] = 1
trigger["parameters"] = {}
trigger.pop("webhookId", None)

if old_name != new_name and old_name in workflow["connections"]:
    workflow["connections"][new_name] = workflow["connections"].pop(old_name)

payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
}
updated = api(f"/workflows/{WORKFLOW_ID}", "PUT", payload)

print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "triggerName": new_name,
    "triggerType": "manualTrigger",
}, ensure_ascii=True))
