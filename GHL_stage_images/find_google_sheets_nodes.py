import json
import urllib.parse
import urllib.request


def load_env(path):
    values = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


env = load_env(".env.local")
base = env["N8N_BASE_URL"].rstrip("/")
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json"}


def get(path):
    request = urllib.request.Request(f"{base}/api/v1{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflows = []
cursor = None
while True:
    suffix = "?limit=100"
    if cursor:
        suffix += "&cursor=" + urllib.parse.quote(cursor)
    page = get("/workflows" + suffix)
    workflows.extend(page.get("data", []))
    cursor = page.get("nextCursor")
    if not cursor:
        break

matches = []
for summary in workflows:
    workflow = get(f"/workflows/{summary['id']}")
    for node in workflow.get("nodes", []):
        if "googleSheets" not in node.get("type", ""):
            continue
        params = node.get("parameters", {})
        matches.append({
            "workflowId": workflow["id"],
            "workflowName": workflow["name"],
            "nodeName": node.get("name"),
            "credential": node.get("credentials", {}),
            "operation": params.get("operation"),
            "documentId": params.get("documentId"),
            "sheetName": params.get("sheetName"),
        })

print(json.dumps(matches[:30], indent=2, ensure_ascii=True))
