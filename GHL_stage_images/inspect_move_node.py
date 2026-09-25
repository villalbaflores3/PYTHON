import json
import urllib.request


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
request = urllib.request.Request(
    env["N8N_BASE_URL"].rstrip("/") + "/api/v1/workflows/6dnHoGflilptN420",
    headers={"Accept": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]},
)
with urllib.request.urlopen(request, timeout=60) as response:
    workflow = json.loads(response.read().decode("utf-8"))
node = next(node for node in workflow["nodes"] if node["name"] == "Mover oportunidad al nuevo stage")
print(json.dumps({
    "active": workflow["active"],
    "versionId": workflow.get("versionId"),
    "nodeId": node["id"],
    "parameters": node["parameters"],
}, indent=2, ensure_ascii=False))
