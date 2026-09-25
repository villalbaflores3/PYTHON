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
pipeline_id = "FUA73YGtOIuzqGWhf3c3"
workflow = api(f"/workflows/{workflow_id}")
nodes = workflow["nodes"]
connections = workflow["connections"]

config = next(node for node in nodes if node["name"] == "Configurar pipelines a comparar")
config["name"] = "Configurar solo pipeline FUA"
config["parameters"]["jsCode"] = f"""return [{{ json: {{
  pipelineId: '{pipeline_id}',
  locationId: 'rOffiuhlTR58AGMnG1BF'
}} }}];"""

search = next(node for node in nodes if node["name"] == "Descargar oportunidades de los 3 pipelines")
search["name"] = "Descargar oportunidades pipeline FUA"

compare = next(node for node in nodes if node["name"] == "Cruzar Sheet y excluir otros pipelines")
compare["name"] = "Contactos del Sheet que no están en FUA"
compare["parameters"]["jsCode"] = """const sheetRows = $('Leer Contact ID y RFC del Sheet').all();
const contactsInFua = new Set();
for (const page of $input.all()) {
  const opportunities = page.json.opportunities ?? page.json.body?.opportunities ?? [];
  for (const opportunity of opportunities) {
    const contactId = opportunity.contactId ?? opportunity.contact?.id;
    if (contactId) contactsInFua.add(String(contactId).trim());
  }
}

const unique = new Map();
for (const item of sheetRows) {
  const contactId = String(item.json.CONTACTO ?? item.json.contacto ?? item.json.contactId ?? '').trim();
  if (!contactId || contactsInFua.has(contactId) || unique.has(contactId)) continue;
  unique.set(contactId, {
    contactId,
    rfc: item.json.RFC ?? item.json.rfc ?? '',
    appearsInFua: false
  });
}
return [...unique.values()].map(json => ({ json }));"""

# Rebuild only the active comparison path. Movement nodes remain available but disconnected.
connections = {
    "Ejecutar FASE 2 manualmente": {"main": [[{"node": "Leer Contact ID y RFC del Sheet", "type": "main", "index": 0}]]},
    "Leer Contact ID y RFC del Sheet": {"main": [[{"node": config["name"], "type": "main", "index": 0}]]},
    config["name"]: {"main": [[{"node": search["name"], "type": "main", "index": 0}]]},
    search["name"]: {"main": [[{"node": compare["name"], "type": "main", "index": 0}]]},
}

updated = api(f"/workflows/{workflow_id}", "PUT", {
    "name": "FASE 2 - Cruzar Sheet contra pipeline FUA",
    "nodes": nodes, "connections": connections,
    "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
})
print(json.dumps({
    "id": updated["id"], "name": updated["name"], "active": updated["active"],
    "pipelineId": pipeline_id, "queriesOnlyOnePipeline": True,
    "output": "Contactos del Sheet que no aparecen en FUA", "movesOpportunities": False,
}, indent=2, ensure_ascii=False))
