import json
import urllib.error
import urllib.request
import uuid


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base_url = env["N8N_BASE_URL"].rstrip("/")
api_key = env["N8N_API_KEY"]


def api(path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}",
        data=body,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-N8N-API-KEY": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


plans = [
    {
        "id": "cPKR5u6ns0EWgQKO",
        "trigger": "Horario LIBRES - 08 y 18 horas",
        "cron": "0 8,18 * * *",
        "position": [-1120, 80],
    },
    {
        "id": "JwO1rZoU7MVjiymq",
        "trigger": "Horario ULTRAS - 09 y 19 horas",
        "cron": "0 9,19 * * *",
        "position": [-1120, 80],
    },
]

processor_id = "fpqgX4p63GCFPKI5"
processor = api(f"/workflows/{processor_id}")
if not processor["active"]:
    processor = api(f"/workflows/{processor_id}/activate", "POST")

results = []
for plan in plans:
    workflow = api(f"/workflows/{plan['id']}")

    schedule_nodes = [
        node for node in workflow["nodes"]
        if node["type"] == "n8n-nodes-base.scheduleTrigger"
    ]
    if schedule_nodes:
        schedule = schedule_nodes[0]
        schedule["name"] = plan["trigger"]
        schedule["parameters"] = {
            "rule": {"interval": [{"field": "cronExpression", "expression": plan["cron"]}]}
        }
        schedule["position"] = plan["position"]
        for extra in schedule_nodes[1:]:
            workflow["nodes"].remove(extra)
            workflow["connections"].pop(extra["name"], None)
    else:
        schedule = {
            "parameters": {
                "rule": {"interval": [{"field": "cronExpression", "expression": plan["cron"]}]}
            },
            "id": str(uuid.uuid4()),
            "name": plan["trigger"],
            "type": "n8n-nodes-base.scheduleTrigger",
            "typeVersion": 1.2,
            "position": plan["position"],
        }
        workflow["nodes"].append(schedule)

    workflow["connections"][schedule["name"]] = {
        "main": [[{"node": "Configurar locations", "type": "main", "index": 0}]]
    }
    editable_settings = {}
    if "executionOrder" in workflow.get("settings", {}):
        editable_settings["executionOrder"] = workflow["settings"]["executionOrder"]

    payload = {
        "name": workflow["name"],
        "nodes": workflow["nodes"],
        "connections": workflow["connections"],
        "settings": editable_settings,
    }
    if workflow.get("staticData") is not None:
        payload["staticData"] = workflow["staticData"]

    updated = api(f"/workflows/{plan['id']}", "PUT", payload)
    if not updated["active"]:
        updated = api(f"/workflows/{plan['id']}/activate", "POST")

    results.append({
        "id": updated["id"],
        "name": updated["name"],
        "active": updated["active"],
        "cron": plan["cron"],
        "timezone": "Configuracion global de n8n",
        "scheduleNode": plan["trigger"],
    })

print(json.dumps(results, indent=2, ensure_ascii=False))
