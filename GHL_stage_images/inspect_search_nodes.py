import json
import urllib.request


def load_env(path):
    result = {}
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                result[key.strip()] = value.strip().strip("'\"")
    return result


env = load_env(".env.local")
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json"}


def workflow(workflow_id):
    request = urllib.request.Request(f"{env['N8N_BASE_URL'].rstrip('/')}/api/v1/workflows/{workflow_id}", headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


for workflow_id, node_name in [
    ("6dnHoGflilptN420", "Buscar todas las oportunidades - LIBRES"),
    ("4c86iWvLX3MF6Q60", "Buscar primera oportunidad real del stage"),
]:
    data = workflow(workflow_id)
    node = next(item for item in data["nodes"] if item["name"] == node_name)
    print(json.dumps({"workflow": workflow_id, "parameters": node["parameters"]}, indent=2, ensure_ascii=False))
