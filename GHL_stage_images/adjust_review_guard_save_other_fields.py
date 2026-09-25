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


workflow_id = "jRDuHqa0JiZXtNfi"
workflow = api(f"/workflows/{workflow_id}")

# La validación siempre deja continuar. Su resultado se usa después para omitir
# solamente el campo upload que ya tiene contenido.
remove_names = {"Campo upload INE esta vacio", "Omitir contacto - INE ya guardada"}
workflow["nodes"] = [node for node in workflow["nodes"] if node["name"] not in remove_names]
for name in remove_names:
    workflow["connections"].pop(name, None)
workflow["connections"]["Validar campo upload INE vacio"] = {
    "main": [[{"node": "Separar attachments1", "type": "main", "index": 0}]]
}

def is_prepare_ine_node(node):
    name = node["name"]
    return (
        node["type"] == "n8n-nodes-base.code"
        and "INE" in name
        and (name.startswith("Preparar actual") or name == "Preparar actualizacIion INE1")
    )


for node in workflow["nodes"]:
    if not is_prepare_ine_node(node):
        continue
    code = node["parameters"]["jsCode"]
    if "const shouldSaveUploadedFile" not in code:
        marker = "const customFields = [];"
        addition = """const customFields = [];

// No reemplazar el campo upload protegido si ya contiene un archivo.
// Los demás campos personalizados sí se siguen actualizando.
const validacionUpload = $('Validar campo upload INE vacio').item.json;
const shouldSaveUploadedFile =
  documento.fileFieldId !== validacionUpload.ineUploadFieldId ||
  validacionUpload.ineUploadFieldIsEmpty === true;"""
        if marker not in code:
            raise RuntimeError(f"No se encontro customFields en {node['name']}")
        code = code.replace(marker, addition, 1)

        start = "customFields.push({\n  id: documento.fileFieldId,"
        replacement = "if (shouldSaveUploadedFile) {\ncustomFields.push({\n  id: documento.fileFieldId,"
        if start not in code:
            raise RuntimeError(f"No se encontro el bloque upload en {node['name']}")
        code = code.replace(start, replacement, 1)

        closing = "  ]\n});\n\n// Normalizar CURP."
        replacement_closing = "  ]\n});\n}\n\n// Normalizar CURP."
        if closing not in code:
            raise RuntimeError(f"No se encontro el cierre upload en {node['name']}")
        code = code.replace(closing, replacement_closing, 1)
        node["parameters"]["jsCode"] = code

settings = {}
if "executionOrder" in workflow.get("settings", {}):
    settings["executionOrder"] = workflow["settings"]["executionOrder"]
payload = {
    "name": workflow["name"], "nodes": workflow["nodes"],
    "connections": workflow["connections"], "settings": settings,
}
updated = api(f"/workflows/{workflow_id}", "PUT", payload)

updated_names = {node["name"] for node in updated["nodes"]}
checks = {}
for node in updated["nodes"]:
    if is_prepare_ine_node(node):
        checks[node["name"]] = "const shouldSaveUploadedFile" in node["parameters"]["jsCode"]

print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "validationContinuesTo": updated["connections"]["Validar campo upload INE vacio"]["main"][0][0]["node"],
    "obsoleteStopNodesRemoved": not bool(remove_names & updated_names),
    "conditionalUploadImplemented": checks,
}, indent=2, ensure_ascii=False))
