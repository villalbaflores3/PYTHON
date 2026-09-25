import json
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
request = urllib.request.Request(
    f"{env['N8N_BASE_URL'].rstrip('/')}/api/v1/workflows/3EBNxMeV0JYiV3To",
    headers={"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json"},
)
with urllib.request.urlopen(request, timeout=60) as response:
    workflow = json.loads(response.read().decode("utf-8"))
node = next(item for item in workflow["nodes"] if item["name"] == "Append row in sheet")
print(json.dumps({"type": node["type"], "typeVersion": node["typeVersion"], "parameters": node["parameters"], "credentials": node.get("credentials")}, indent=2, ensure_ascii=True))
