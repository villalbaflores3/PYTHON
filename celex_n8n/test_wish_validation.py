"""Local synthetic checks for the n8n Code node; no webhook or CELEX calls."""

import ast
import json
import subprocess
from pathlib import Path


source = Path(__file__).with_name("update_wish_validation.py").read_text(encoding="utf-8")
tree = ast.parse(source)
code = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "JS_CODE" for target in node.targets))
valid = {name: "dato" for name in (
    "id location plan region nombre correo numeroTramitar numeroContacto tipoTramite "
    "numeroOficina curp rfc estado cp municipio colonia calle num_interior referencia "
    "ine_frente ine_reverso folio_ine img_chip"
).split()}
valid.update(nombre_ref1="Persona", numero_ref1="5512345678", ciudad="null", num_exterior="null", tipoTramite="NUEVA LINEA")
cases = [
    valid,
    {**valid, "numeroOficina": "null"},
    {key: value for key, value in valid.items() if key != "cp"},
    {**valid, "nombre_ref1": "null"},
    {**valid, "nombre_ref1": "null", "nombre_ref2": "Otra persona", "numero_ref2": "5599999999"},
    {**valid, "tipoTramite": "Telcel"},
    {**valid, "tipoTramite": "MIGRACIÓN"},
]
runner = "const fs=require('fs'); const input=JSON.parse(fs.readFileSync(0,'utf8')); const $input={all:()=>input.map(body=>({json:{body}}))}; const result=new Function('$input',inputCode)($input); process.stdout.write(JSON.stringify(result.map(x=>x.json)));"
script = "const inputCode = " + json.dumps(code) + "; " + runner
result = subprocess.run(["node", "-e", script], input=json.dumps(cases), text=True, capture_output=True, check=True)
output = json.loads(result.stdout)
assert output[0]["body"]["ciudad"] == "dato"
assert output[0]["validacion"]["tieneNulos"] is False
assert output[1]["validacion"]["camposNulos"] == ["numeroOficina"]
assert output[2]["validacion"]["camposNulos"] == ["cp"]
assert "una referencia completa" in output[3]["validacion"]["camposNulos"][0]
assert output[4]["validacion"]["tieneNulos"] is False
assert any(field.startswith("tipoTramite:") for field in output[5]["validacion"]["camposNulos"])
assert output[6]["validacion"]["tieneNulos"] is False
print("OK: ciudad, exterior opcional, campo null, campo ausente y referencias")
