from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

ROOT = Path.cwd()
OUT = ROOT / "outputs" / "correspondencia_avaluo"
SOURCE = Path(r"C:\Users\ANALISTA_CC\Downloads\Solicitud_de_avaluo_inmobiliario_y_dictamen_tecnico_de_calidad+ (1)(1).docx")
DOCX = OUT / "Solicitud_avaluo_correspondencia.docx"
QA_DOCX = OUT / "Solicitud_avaluo_correspondencia_QA.docx"
XLSX = OUT / "Datos_correspondencia_avaluo.xlsx"

MAP = {
    "57160207353": ("NSS",), "Hernandez": ("Apellido_Paterno_DH",),
    "Martinez": ("Apellido_Materno_DH",), "Marcos Alejandro": ("Nombres_DH",),
    "Pdte": ("Domicilio_DH",), "e Calles #106": (), "La Barranca": ("Colonia_DH",),
    "San Pedro Garza García": ("Municipio_DH",), "66240": ("Codigo_Postal_DH",),
    "814377787": ("Telefono_Lada_DH", "Telefono_Numero_DH"), "Nuevo León": ("Estado_DH",),
    "DESARROLLOS INMOBILIARIOS DIV": ("Propietario_Razon_Social",),
    "DID171024SX3": ("Propietario_RFC",), "AVENIDA #400": ("Propietario_Domicilio",),
    "CALZADA DEL VALLE": ("Propietario_Colonia",),
    "SAN PEDRO GARZA GARCIA": ("Propietario_Municipio",),
    "66220": ("Propietario_Codigo_Postal",), "NUEVO LEÓN": ("Propietario_Estado",),
    "81         83466070": ("Propietario_Telefono_Lada", "Propietario_Telefono_Numero"),
    "RIO PAPAGAYO": ("Inmueble_Calle",), "171": ("Inmueble_Num_Ext",),
    "23": ("Inmueble_Num_Int",), "272": ("Inmueble_Lote",), "B": ("Inmueble_Manzana",),
    "LAGOS DE ZIRANDARO": ("Inmueble_Colonia",), "67277": ("Inmueble_Codigo_Postal",),
    "JUAREZ": ("Inmueble_Municipio",), "NUEVO LEON": ("Inmueble_Estado",),
    "Monterrey, Nuevo León": ("Ciudad_Firma",), "12": ("Dia_Firma",),
    "Agosto": ("Mes_Firma",), "6": ("Anio_Firma",),
}

RUN_RE = re.compile(r"<w:r(?:\s[^>]*)?>(?:(?!<w:r(?:\s|>)).)*?</w:r>", re.S)
TEXT_RE = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.S)
RPR_RE = re.compile(r"(<w:rPr>.*?</w:rPr>)", re.S)

def patch_document(raw: bytes) -> tuple[bytes, int, set[str]]:
    xml = raw.decode("utf-8")
    seen: set[str] = set()
    count = 0

    def replace_run(match: re.Match[str]) -> str:
        nonlocal count
        run = match.group(0)
        if not re.search(r'<w:color\b[^>]*w:val="1F497D"', run, re.I):
            return run
        values = TEXT_RE.findall(run)
        value = html.unescape("".join(values)).strip()
        if value not in MAP:
            return run
        seen.add(value)
        fields = MAP[value]
        if not fields:
            return ""
        rpr_match = RPR_RE.search(run)
        rpr = rpr_match.group(1) if rpr_match else ""
        pieces = []
        for i, field in enumerate(fields):
            if i:
                pieces.append(f'<w:r>{rpr}<w:t xml:space="preserve"> </w:t></w:r>')
            label = html.escape(f"«{field}»")
            pieces.append(
                f'<w:fldSimple w:instr=" MERGEFIELD {field} \\* MERGEFORMAT ">'
                f'<w:r>{rpr}<w:t>{label}</w:t></w:r></w:fldSimple>'
            )
        count += 1
        return "".join(pieces)

    xml = RUN_RE.sub(replace_run, xml)
    # The template fixes "202" and stores only the last digit in blue. Remove the fixed prefix
    # so the Excel source can contain a normal four-digit year.
    xml, year_prefix_count = re.subn(r">202</w:t>", r"></w:t>", xml, count=1)
    return xml.encode("utf-8"), count, set(MAP) - seen

def patched_settings(raw: bytes) -> bytes:
    xml = raw.decode("utf-8")
    xml = re.sub(r"<w:mailMerge>.*?</w:mailMerge>", "", xml, flags=re.S)
    xlsx_path = html.escape(str(XLSX.resolve()), quote=True)
    mm = (
        '<w:mailMerge>'
        '<w:mainDocumentType w:val="formLetters"/>'
        '<w:linkToQuery/>'
        '<w:dataType w:val="native"/>'
        f'<w:connectString w:val="Provider=Microsoft.ACE.OLEDB.12.0;User ID=Admin;Data Source={xlsx_path};Mode=Read;Extended Properties=&quot;HDR=YES;IMEX=1;&quot;;"/>'
        '<w:query w:val="SELECT * FROM `Datos$`"/>'
        '<w:dataSource r:id="rIdMailMergeSource"/>'
        '<w:activeRecord w:val="0"/><w:checkErrors w:val="0"/>'
        '</w:mailMerge>'
    )
    xml = re.sub(r"(<w:settings\b[^>]*>)", lambda m: m.group(1) + mm, xml, count=1)
    return xml.encode("utf-8")

def settings_rels() -> bytes:
    target = XLSX.resolve().as_uri().replace("&", "&amp;")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdMailMergeSource" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/mailMergeSource" '
        f'Target="{target}" TargetMode="External"/>'
        '</Relationships>'
    ).encode("utf-8")

def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SOURCE, "r") as zin:
        document, count, missing = patch_document(zin.read("word/document.xml"))
        for output, linked in [(DOCX, True), (QA_DOCX, False)]:
            with zipfile.ZipFile(output, "w") as zout:
                for item in zin.infolist():
                    if item.filename == "word/document.xml":
                        zout.writestr(item.filename, document, compress_type=item.compress_type)
                    elif item.filename == "word/settings.xml" and linked:
                        zout.writestr(item.filename, patched_settings(zin.read(item.filename)), compress_type=item.compress_type)
                    elif item.filename == "word/_rels/settings.xml.rels":
                        if linked:
                            zout.writestr(item.filename, settings_rels(), compress_type=item.compress_type)
                        else:
                            zout.writestr(item.filename, zin.read(item.filename), compress_type=item.compress_type)
                    else:
                        zout.writestr(item.filename, zin.read(item.filename), compress_type=item.compress_type)
                if linked and "word/_rels/settings.xml.rels" not in zin.namelist():
                    zout.writestr("word/_rels/settings.xml.rels", settings_rels())
    print(f"REPLACED={count}")
    print("MISSING=" + " | ".join(sorted(missing)))
    print(DOCX)

if __name__ == "__main__":
    build()
