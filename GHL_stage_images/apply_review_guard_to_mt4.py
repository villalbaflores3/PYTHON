import json
import urllib.error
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
base_url = env["N8N_BASE_URL"].rstrip("/")
api_key = env["N8N_API_KEY"]


def api(path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}", data=body, method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json", "X-N8N-API-KEY": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{error.code} {content}") from error
    return json.loads(content) if content else None


target_id = "MT4rXFLp5KqMWr6R"
review_id = "jRDuHqa0JiZXtNfi"
target = api(f"/workflows/{target_id}")
review = api(f"/workflows/{review_id}")

settings = {}
if "executionOrder" in target.get("settings", {}):
    settings["executionOrder"] = target["settings"]["executionOrder"]

updated = api(f"/workflows/{target_id}", "PUT", {
    "name": target["name"],
    "nodes": review["nodes"],
    "connections": review["connections"],
    "settings": settings,
})

def is_prepare_ine_node(node):
    return (
        node["type"] == "n8n-nodes-base.code"
        and "INE" in node["name"]
        and node["name"].startswith("Preparar actual")
    )

guards = {}
for node in updated["nodes"]:
    if is_prepare_ine_node(node):
        code = node["parameters"].get("jsCode", "")
        guards[node["name"]] = "const shouldSaveUploadedFile" in code

names = {node["name"] for node in updated["nodes"]}
print(json.dumps({
    "id": updated["id"],
    "name": updated["name"],
    "active": updated["active"],
    "publishedVersionId": updated.get("activeVersionId"),
    "validationNodePresent": "Validar campo upload INE vacio" in names,
    "libresAndUltrasConditionalUpload": guards,
    "continuesProcessingAfterValidation": updated["connections"]["Validar campo upload INE vacio"]["main"][0][0]["node"],
}, indent=2, ensure_ascii=False))
