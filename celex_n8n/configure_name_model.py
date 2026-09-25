"""Configure the existing Gemini node to classify a full name for CELEX."""

import argparse
import json
from urllib.request import Request, urlopen

from add_celex_mapping import JS_CODE, get_workflow, headers, url


PROMPT = """=Analiza únicamente el nombre completo de la persona para los campos de CELEX.
Nombre original: {{ $json.body.nombre }}

Devuelve EXCLUSIVAMENTE un objeto JSON válido, sin Markdown ni explicación, con estas claves:
{"Cliente_Nombre":"...","Cliente_APaterno":"...","Cliente_AMaterno":"...","ambiguo":false}

Reglas:
- Cliente_Nombre: todos los nombres de pila.
- Cliente_APaterno: apellido paterno, incluso si tiene partículas o varias palabras (por ejemplo DE LA CRUZ).
- Cliente_AMaterno: apellido materno, incluso si es compuesto.
- Conserva literalmente todas las palabras del nombre original, sin inventar, omitir ni corregir ninguna.
- No uses CURP, correo ni otros campos para inventar apellidos; clasifica solo el nombre proporcionado.
- Si no puedes determinar una separación confiable, devuelve las tres partes propuestas y "ambiguo":true.
- Si hay un solo apellido o falta alguna parte, pon "ambiguo":true y deja la parte desconocida vacía.
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    workflow = get_workflow()
    nodes = {node["name"]: node for node in workflow.get("nodes", [])}
    required = {"Message a model", "Mapear WISH a CELEX", "Faltan datos WISH", "Validar campos WISH"}
    if not required.issubset(nodes):
        raise SystemExit("Faltan nodos esperados; no se sobrescribe")
    model = nodes["Message a model"]
    mapper = nodes["Mapear WISH a CELEX"]
    if model["type"] != "@n8n/n8n-nodes-langchain.googleGemini" or not model.get("credentials"):
        raise SystemExit("El nodo Gemini o su credencial cambió")
    old_prompt = model.get("parameters", {}).get("messages", {}).get("values", [{}])[0].get("content")
    if old_prompt != "Encargate del nombre ":
        raise SystemExit("El prompt del modelo cambió; no se sobrescribe")
    old_code = mapper.get("parameters", {}).get("jsCode", "")
    if "const b = item.json.body || {};" not in old_code or "apiGeneradosEnTool" not in old_code:
        raise SystemExit("El mapeo cambió; no se sobrescribe")
    edges = workflow.get("connections", {})
    if edges.get("Faltan datos WISH", {}).get("main", [[], []])[1][0].get("node") != "Message a model" or edges.get("Message a model", {}).get("main", [[]])[0][0].get("node") != "Mapear WISH a CELEX":
        raise SystemExit("La cadena del modelo cambió; no se sobrescribe")
    model["parameters"]["messages"]["values"][0]["content"] = PROMPT
    mapper["parameters"]["jsCode"] = JS_CODE
    if not args.apply:
        print("DRY_RUN: Gemini clasifica nombre -> mapeo CELEX valida y utiliza las tres partes")
        return
    if get_workflow().get("versionId") != workflow.get("versionId"):
        raise SystemExit("Edición concurrente detectada; no se sobrescribe")
    payload = {
        "name": workflow["name"], "nodes": workflow["nodes"], "connections": workflow["connections"],
        "settings": {key: value for key, value in workflow.get("settings", {}).items() if key == "executionOrder"},
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={**headers, "Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=40) as response:
        json.load(response)
    verified = get_workflow()
    updated = {node["name"]: node for node in verified["nodes"]}
    print("UPDATED", json.dumps({
        "active": verified["active"], "versionId": verified.get("versionId"),
        "name_prompt_configured": updated["Message a model"]["parameters"]["messages"]["values"][0]["content"] == PROMPT,
        "mapper_consumes_classification": "nameParts.Cliente_APaterno" in updated["Mapear WISH a CELEX"]["parameters"]["jsCode"],
        "alta_celex_connected": "alta_celex" in verified["connections"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
