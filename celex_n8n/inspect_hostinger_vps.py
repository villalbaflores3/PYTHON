"""Read-only Hostinger VPS inventory; never display the API token."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BASE = "https://developers.hostinger.com/api/vps/v1"
token = os.environ.get("HOSTINGER_API_TOKEN")
if not token:
    raise SystemExit("HOSTINGER_API_TOKEN no está disponible")


def get(path):
    request = Request(BASE + path, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            payload = json.loads(error.read().decode("utf-8"))
            detail = {key: payload.get(key) for key in ("message", "error", "code") if key in payload}
            detail.update({key: payload.get(key) for key in ("title", "error_name", "error_code", "error_category", "what_you_should_do", "retryable", "owner_action_required") if key in payload})
            detail["response_keys"] = sorted(payload.keys()) if isinstance(payload, dict) else []
        except (ValueError, UnicodeDecodeError):
            detail = {}
        raise SystemExit(f"Hostinger API GET {path}: HTTP {error.code} content-type={error.headers.get('Content-Type')} {json.dumps(detail, ensure_ascii=False)}") from None


vms = get("/virtual-machines")
if isinstance(vms, dict):
    vms = vms.get("data") or vms.get("virtual_machines") or []
print("VPS_COUNT", len(vms))
for vm in vms:
    vm_id = vm.get("id") or vm.get("virtual_machine_id")
    detail = get(f"/virtual-machines/{vm_id}")
    if isinstance(detail, dict) and isinstance(detail.get("data"), dict):
        detail = detail["data"]
    print("VPS", json.dumps({
        "id": vm_id,
        "hostname": detail.get("hostname") or vm.get("hostname"),
        "state": detail.get("state") or vm.get("state"),
        "status": detail.get("status") or vm.get("status"),
        "template": detail.get("template") or detail.get("template_name") or vm.get("template"),
        "os": detail.get("operating_system") or detail.get("os") or vm.get("operating_system"),
        "data_center": detail.get("data_center") or vm.get("data_center"),
        "detail_keys": sorted(detail.keys()),
    }, ensure_ascii=False, default=str))
    try:
        projects = get(f"/virtual-machines/{vm_id}/docker")
    except SystemExit as error:
        print("DOCKER_PROJECTS_UNAVAILABLE", str(error).split(":")[-1].strip())
        continue
    if isinstance(projects, dict):
        projects = projects.get("data") or projects.get("projects") or []
    print("DOCKER_PROJECTS", json.dumps([
        {"name": project.get("name"), "status": project.get("status"),
         "containers": [{"name": c.get("name"), "image": c.get("image"), "status": c.get("status")}
                        for c in project.get("containers", [])]}
        for project in projects
    ], ensure_ascii=False, default=str))
