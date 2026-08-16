from __future__ import annotations

import copy
import os
import shutil
import tempfile
import urllib.parse
import zipfile
import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path.cwd()
OUT = ROOT / "outputs" / "correspondencia_avaluo"
SOURCE = Path(r"C:\Users\ANALISTA_CC\Downloads\Solicitud_de_avaluo_inmobiliario_y_dictamen_tecnico_de_calidad+ (1)(1).docx")
DOCX = OUT / "Solicitud_avaluo_correspondencia.docx"
XLSX = OUT / "Datos_correspondencia_avaluo.xlsx"
QA_DOCX = OUT / "Solicitud_avaluo_correspondencia_QA.docx"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WP14 = "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"

for prefix, uri in [("w", W), ("r", R), ("mc", MC), ("wp14", WP14), ("w14", W14), ("w15", W15)]:
    ET.register_namespace(prefix, uri)

def q(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"

def register_declared_namespaces(path: Path) -> None:
    raw = path.read_text(encoding="utf-8")
    for prefix, uri in re.findall(r'xmlns:([A-Za-z_][\w.-]*)="([^"]+)"', raw[:12000]):
        if prefix not in {"xml", "xmlns"}:
            try:
                ET.register_namespace(prefix, uri)
            except ValueError:
                pass

FIELD_MAP: dict[str, tuple[str, ...] | None] = {
    "57160207353": ("NSS",),
    "Hernandez": ("Apellido_Paterno_DH",),
    "Martinez": ("Apellido_Materno_DH",),
    "Marcos Alejandro": ("Nombres_DH",),
    "Pdte": ("Domicilio_DH",),
    "e Calles #106": None,
    "La Barranca": ("Colonia_DH",),
    "San Pedro Garza García": ("Municipio_DH",),
    "66240": ("Codigo_Postal_DH",),
    "814377787": ("Telefono_Lada_DH", "Telefono_Numero_DH"),
    "Nuevo León": ("Estado_DH",),
    "DESARROLLOS INMOBILIARIOS DIV": ("Propietario_Razon_Social",),
    "DID171024SX3": ("Propietario_RFC",),
    "AVENIDA #400": ("Propietario_Domicilio",),
    "CALZADA DEL VALLE": ("Propietario_Colonia",),
    "SAN PEDRO GARZA GARCIA": ("Propietario_Municipio",),
    "66220": ("Propietario_Codigo_Postal",),
    "NUEVO LEÓN": ("Propietario_Estado",),
    "81         83466070": ("Propietario_Telefono_Lada", "Propietario_Telefono_Numero"),
    "RIO PAPAGAYO": ("Inmueble_Calle",),
    "171": ("Inmueble_Num_Ext",),
    "23": ("Inmueble_Num_Int",),
    "272": ("Inmueble_Lote",),
    "B": ("Inmueble_Manzana",),
    "LAGOS DE ZIRANDARO": ("Inmueble_Colonia",),
    "67277": ("Inmueble_Codigo_Postal",),
    "JUAREZ": ("Inmueble_Municipio",),
    "NUEVO LEON": ("Inmueble_Estado",),
    "Monterrey, Nuevo León": ("Ciudad_Firma",),
    "12": ("Dia_Firma",),
    "Agosto": ("Mes_Firma",),
    "6": ("Anio_Firma",),
}

def field_node(name: str, rpr: ET.Element | None) -> ET.Element:
    fld = ET.Element(q(W, "fldSimple"), {q(W, "instr"): f" MERGEFIELD {name} \\* MERGEFORMAT "})
    run = ET.SubElement(fld, q(W, "r"))
    if rpr is not None:
        run.append(copy.deepcopy(rpr))
    text = ET.SubElement(run, q(W, "t"))
    text.text = f"«{name}»"
    return fld

def replacement_nodes(fields: tuple[str, ...], rpr: ET.Element | None) -> list[ET.Element]:
    nodes: list[ET.Element] = []
    for i, name in enumerate(fields):
        if i:
            run = ET.Element(q(W, "r"))
            if rpr is not None:
                run.append(copy.deepcopy(rpr))
            t = ET.SubElement(run, q(W, "t"), {"{http://www.w3.org/XML/1998/namespace}space": "preserve"})
            t.text = " "
            nodes.append(run)
        nodes.append(field_node(name, rpr))
    return nodes

def patch_document(path: Path) -> tuple[int, list[str]]:
    register_declared_namespaces(path)
    tree = ET.parse(path)
    root = tree.getroot()
    root.attrib.pop(q(MC, "Ignorable"), None)
    parent = {child: node for node in root.iter() for child in node}
    replaced = 0
    missing_values = set(FIELD_MAP)
    for run in list(root.iter(q(W, "r"))):
        color = run.find(f"./{q(W, 'rPr')}/{q(W, 'color')}")
        if color is None or color.get(q(W, "val"), "").upper() != "1F497D":
            continue
        text_value = "".join((t.text or "") for t in run.iter(q(W, "t")))
        normalized = text_value.strip()
        if not normalized or normalized not in FIELD_MAP:
            continue
        container = parent.get(run)
        if container is None:
            continue
        idx = list(container).index(run)
        rpr = run.find(q(W, "rPr"))
        container.remove(run)
        fields = FIELD_MAP[normalized]
        if fields:
            for node in reversed(replacement_nodes(fields, rpr)):
                container.insert(idx, node)
            replaced += 1
        missing_values.discard(normalized)

    for para in root.iter(q(W, "p")):
        full = "".join((t.text or "") for t in para.iter(q(W, "t")))
        if "Ciudad de" in full and "202" in full:
            for t in para.iter(q(W, "t")):
                if t.text and "202" in t.text:
                    t.text = t.text.replace("202", "")

    tree.write(path, encoding="UTF-8", xml_declaration=True)
    return replaced, sorted(missing_values)

def patch_settings(path: Path, rels_path: Path) -> None:
    register_declared_namespaces(path)
    tree = ET.parse(path)
    root = tree.getroot()
    root.attrib.pop(q(MC, "Ignorable"), None)
    for old in root.findall(q(W, "mailMerge")):
        root.remove(old)
    mm = ET.Element(q(W, "mailMerge"))
    ET.SubElement(mm, q(W, "mainDocumentType"), {q(W, "val"): "formLetters"})
    ET.SubElement(mm, q(W, "linkToQuery"))
    ET.SubElement(mm, q(W, "dataType"), {q(W, "val"): "native"})
    connection = f'Provider=Microsoft.ACE.OLEDB.12.0;User ID=Admin;Data Source={XLSX};Mode=Read;Extended Properties="HDR=YES;IMEX=1;";'
    ET.SubElement(mm, q(W, "connectString"), {q(W, "val"): connection})
    ET.SubElement(mm, q(W, "query"), {q(W, "val"): "SELECT * FROM `Datos$`"})
    ET.SubElement(mm, q(W, "dataSource"), {q(R, "id"): "rIdMailMergeSource"})
    ET.SubElement(mm, q(W, "activeRecord"), {q(W, "val"): "0"})
    ET.SubElement(mm, q(W, "checkErrors"), {q(W, "val"): "0"})
    root.insert(0, mm)
    tree.write(path, encoding="UTF-8", xml_declaration=True)

    if rels_path.exists():
        rel_tree = ET.parse(rels_path)
        rel_root = rel_tree.getroot()
    else:
        rel_root = ET.Element(q(REL, "Relationships"))
        rel_tree = ET.ElementTree(rel_root)
    for rel in list(rel_root):
        if rel.get("Id") == "rIdMailMergeSource" or rel.get("Type", "").endswith("/mailMergeSource"):
            rel_root.remove(rel)
    target = XLSX.resolve().as_uri()
    ET.SubElement(rel_root, q(REL, "Relationship"), {
        "Id": "rIdMailMergeSource",
        "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/mailMergeSource",
        "Target": target,
        "TargetMode": "External",
    })
    rels_path.parent.mkdir(parents=True, exist_ok=True)
    rel_tree.write(rels_path, encoding="UTF-8", xml_declaration=True)

def zip_dir(folder: Path, output: Path) -> None:
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        for file in folder.rglob("*"):
            if file.is_file():
                z.write(file, file.relative_to(folder).as_posix())

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp_name:
        tmp = Path(tmp_name)
        with zipfile.ZipFile(SOURCE) as z:
            z.extractall(tmp)
        original_settings = (tmp / "word" / "settings.xml").read_bytes()
        original_settings_rels = tmp / "word" / "_rels" / "settings.xml.rels"
        original_settings_rels_bytes = original_settings_rels.read_bytes() if original_settings_rels.exists() else None
        replaced, missing = patch_document(tmp / "word" / "document.xml")
        patch_settings(tmp / "word" / "settings.xml", tmp / "word" / "_rels" / "settings.xml.rels")
        zip_dir(tmp, DOCX)
        # QA copy retains fields but omits the external mail-merge connection to avoid a security prompt during rendering.
        (tmp / "word" / "settings.xml").write_bytes(original_settings)
        if original_settings_rels_bytes is None:
            (tmp / "word" / "_rels" / "settings.xml.rels").unlink(missing_ok=True)
        else:
            (tmp / "word" / "_rels" / "settings.xml.rels").write_bytes(original_settings_rels_bytes)
        zip_dir(tmp, QA_DOCX)
    print(f"REPLACED={replaced}")
    print("UNSEEN_BLUE_VALUES=" + " | ".join(missing))
    print(f"DOCX={DOCX}")
    print(f"QA_DOCX={QA_DOCX}")

if __name__ == "__main__":
    main()
