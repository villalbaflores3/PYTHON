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
base = env["N8N_BASE_URL"].rstrip("/")
headers = {"X-N8N-API-KEY": env["N8N_API_KEY"], "Accept": "application/json", "Content-Type": "application/json"}


def api(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(f"{base}/api/v1{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


workflow_id = "Bs8Y56NZGqXSLpKa"
workflow = api(f"/workflows/{workflow_id}")
move = next(node for node in workflow["nodes"] if node["name"] == "Mover al pipeline y stage destino")

move["retryOnFail"] = True
move["maxTries"] = 5
move["waitBetweenTries"] = 10000
move["onError"] = "continueRegularOutput"
move["parameters"].setdefault("options", {})["response"] = {
    "response": {"fullResponse": True, "neverError": True}
}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
updated_move = next(node for node in updated["nodes"] if node["name"] == move["name"])
print(json.dumps({
    "id": updated["id"], "active": updated["active"],
    "retryOnFail": updated_move.get("retryOnFail"),
    "maxTries": updated_move.get("maxTries"),
    "waitBetweenTriesMs": updated_move.get("waitBetweenTries"),
    "onFinalError": updated_move.get("onError"),
    "continuesLoop": updated_move["name"] in updated["connections"],
}, indent=2))
