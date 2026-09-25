"""Synthetic local checks for the field mapping; no network calls."""

import ast
import json
import subprocess
from pathlib import Path


tree = ast.parse(Path(__file__).with_name("add_celex_mapping.py").read_text(encoding="utf-8"))
code = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "JS_CODE" for t in node.targets))
body = {
    "id": "contact-1", "location": "location-1", "plan": "TELCEL CONTROLADO 1",
    "region": "4", "nombre": "NOMBRE APELLIDO APELLIDO", "correo": "demo@example.com",
    "numeroTramitar": "5511111111", "numeroContacto": "5522222222",
    "tipoTramite": "NUEVA LINEA", "numeroOficina": "12", "curp": "CURP-DEMO", "rfc": "RFC-DEMO",
    "estado": "TAMPS", "ciudad": "EL MANTE", "cp": "89819", "municipio": "EL MANTE",
    "colonia": "CENTRO", "calle": "CALLE DEMO", "num_interior": "802",
    "num_exterior": "null", "nombre_ref1": "PERSONA UNO", "numero_ref1": "5533333333",
    "nombre_ref2": "null", "numero_ref2": "null", "referencia": "CASA ROSA",
    "ine_frente": "https://example.com/frente.jpg", "ine_reverso": "Recibido",
    "folio_ine": "12345", "img_chip": "https://example.com/chip.jpg",
}
runner = "const fs=require('fs');const body=JSON.parse(fs.readFileSync(0,'utf8'));const $input={all:()=>[{json:{content:{parts:[{text:JSON.stringify({Cliente_Nombre:'NOMBRE',Cliente_APaterno:'APELLIDO',Cliente_AMaterno:'APELLIDO'})}]}}}]};const $=()=>({first:()=>({json:{body}})});const result=new Function('$input','$',inputCode)($input,$);process.stdout.write(JSON.stringify(result[0].json.celex));"
result = subprocess.run(["node", "-e", "const inputCode=" + json.dumps(code) + ";" + runner], input=json.dumps(body), text=True, capture_output=True, check=True)
mapped = json.loads(result.stdout)
assert mapped["plan"]["Region"] == "R4"
assert mapped["plan"]["Controlado"] == "Si"
assert mapped["domicilio"]["Ciudad"] == "EL MANTE"
assert mapped["domicilio"]["Numero_Exterior"] == ""
assert mapped["domicilio"]["Referencia_1_Celular"] == "5533333333"
assert mapped["documentos"]["URL_Anverso_Nombre"] == "frente.jpg"
assert mapped["documentos"]["URL_Reverso"] == ""
assert any("URL_Reverso" in pending for pending in mapped["pendientesMapeo"])
assert mapped["orden"]["OC_Tipo_Tramite_ID"] == "586"
assert mapped["cliente"]["Cliente_Nombre"] == "NOMBRE"
assert mapped["cliente"]["Cliente_APaterno"] == "APELLIDO"
assert mapped["cliente"]["Cliente_AMaterno"] == "APELLIDO"
assert "Renglon_ID" not in mapped["plan"]
assert "Cliente_ID" not in mapped["cliente"]
assert "FolioSerieID" not in mapped["domicilio"]
assert any("Renglon_ID" in field for field in mapped["apiGeneradosEnTool"]["seleccionPlanEntrada"])
bad_runner = runner.replace("Cliente_AMaterno:'APELLIDO'", "Cliente_AMaterno:'INVENTADO'")
bad = subprocess.run(["node", "-e", "const inputCode=" + json.dumps(code) + ";" + bad_runner], input=json.dumps(body), text=True, capture_output=True)
assert bad.returncode != 0
for label, expected in (("PORTABILIDAD", "587"), ("MIGRACIÓN", "588")):
    alternative = {**body, "tipoTramite": label}
    execution = subprocess.run(["node", "-e", "const inputCode=" + json.dumps(code) + ";" + runner], input=json.dumps(alternative), text=True, capture_output=True, check=True)
    assert json.loads(execution.stdout)["orden"]["OC_Tipo_Tramite_ID"] == expected
print("OK: grupos CELEX, región, domicilio, referencias, documentos y pendientes")
