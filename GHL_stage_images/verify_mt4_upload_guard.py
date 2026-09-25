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
    env["N8N_BASE_URL"].rstrip("/") + "/api/v1/workflows/MT4rXFLp5KqMWr6R",
    headers={"Accept": "application/json", "X-N8N-API-KEY": env["N8N_API_KEY"]},
)
with urllib.request.urlopen(request, timeout=60) as response:
    workflow = json.loads(response.read().decode("utf-8"))

validation = next(node for node in workflow["nodes"] if node["name"] == "Validar campo upload INE vacio")
validation_code = validation["parameters"]["jsCode"]
prepare_nodes = [
    node for node in workflow["nodes"]
    if node["type"] == "n8n-nodes-base.code"
    and "INE" in node["name"]
    and node["name"].startswith("Preparar actual")
]

branches = {}
for node in prepare_nodes:
    code = node["parameters"]["jsCode"]
    branches[node["name"]] = {
        "usesValidation": "Validar campo upload INE vacio" in code,
        "comparesCurrentFileField": "documento.fileFieldId !== validacionUpload.ineUploadFieldId" in code,
        "allowsEmptyProtectedField": "validacionUpload.ineUploadFieldIsEmpty === true" in code,
        "wrapsOnlyUploadPush": "if (shouldSaveUploadedFile)" in code,
        "stillBuildsOtherFields": all(token in code for token in ["CURP_FIELD_ID", "NOMBRE_COMPLETO_FIELD_ID", "camposDomicilio", "REGION_FIELD_ID"]),
    }

print(json.dumps({
    "id": workflow["id"],
    "active": workflow["active"],
    "versionId": workflow.get("versionId"),
    "activeVersionId": workflow.get("activeVersionId"),
    "draftMatchesPublished": workflow.get("versionId") == workflow.get("activeVersionId"),
    "fieldMapping": {
        "ULTRAS": "1C1dwKuTOiqiBWPz7cW5" in validation_code,
        "LIBRES": "RNqqp5NsB9BjxzMubcS5" in validation_code,
    },
    "validationContinuesTo": workflow["connections"]["Validar campo upload INE vacio"]["main"][0][0]["node"],
    "branches": branches,
}, indent=2, ensure_ascii=False))
