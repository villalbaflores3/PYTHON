# -*- coding: utf-8 -*-
"""
Carga y actualiza la tabla wish.wish_original (PostgreSQL) desde los Excel
de WISHPOS.

Comportamiento:
  * Toma por defecto los ULTIMOS 2 TRIMESTRES (los 2 archivos mas recientes
    de la carpeta WISHPOS, por nombre: <trimestre><anio>.xlsx).
  * Inserta las filas nuevas y actualiza las que ya existen.
  * La llave del upsert es (_archivo, _fila_origen), unica en la tabla.
  * El mapeo Excel -> columna de la base se pide a wish.wish_columnas,
    nunca por posicion.
  * Nunca envia _id, _hash ni _cargado_en (los calcula PostgreSQL).

Ejemplos:
    python WISH_ORIGINALES_SQL.py                 # ultimos 2 trimestres
    python WISH_ORIGINALES_SQL.py --todos         # todos los Excel de la carpeta
    python WISH_ORIGINALES_SQL.py --archivos 032026 042026
    python WISH_ORIGINALES_SQL.py --dry-run       # solo valida, no escribe

Reglas aplicadas (BOT_SPEC.md):
  - Todo texto; vacio -> NULL.
  - Fechas -> YYYY-MM-DD (dd/mm/aaaa en el Excel; 1900/1999 = relleno -> NULL).
  - Montos -> 1500.00 sin $ ni comas.
  - ICCID, IMEI, telefono, RFC, CP, folios: texto.
  - Lotes de 500 filas, una transaccion por archivo.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

try:
    import openpyxl
    import psycopg2
    from psycopg2 import sql
    from psycopg2.extras import execute_values
except ImportError as exc:  # dependencias de terceros
    raise SystemExit(
        "Faltan dependencias de Python:\n"
        f"  {exc}\n\n"
        "Instalalas con:\n"
        "    python -m pip install -r requirements_wish.txt\n"
        "o directamente:\n"
        "    python -m pip install psycopg2-binary openpyxl pandas"
    ) from exc

if sys.version_info < (3, 8):
    raise SystemExit(
        f"Se requiere Python 3.8 o superior (tienes {sys.version.split()[0]})."
    )

# ----------------------------------------------------------------------------
# Localizacion dinamica de rutas (sirve en cualquier usuario / maquina)
# ----------------------------------------------------------------------------

CARPETA_NOMBRE = ("REPORTE", "WISH", "WISHPOS")


def _carpetas_candidatas(partes):
    """Carpetas <base>/<partes> que existan, empezando por el perfil actual."""
    home = Path.home()
    bases = [home]
    try:
        bases += [p for p in home.iterdir() if p.is_dir()]
    except OSError:
        pass

    encontradas = []
    for base in bases:
        ruta = base.joinpath(*partes)
        try:
            if ruta.is_dir() and ruta not in encontradas:
                encontradas.append(ruta)
        except OSError:
            continue
    return encontradas


def resolver_carpeta(partes, variable_env, requeridos=(), patron=None):
    """Variable de entorno primero; si no, busqueda automatica en el perfil.

    Si hay varias carpetas con el mismo nombre (p. ej. una copia vieja de
    OneDrive y la biblioteca de SharePoint actual), se queda con la que
    tenga los archivos mas recientes.
    """
    import os

    valor = os.environ.get(variable_env)
    if valor:
        ruta = Path(valor)
        if ruta.is_dir():
            return ruta
        raise FileNotFoundError(f"{variable_env}='{valor}' no es una carpeta valida.")

    candidatas = _carpetas_candidatas(partes)
    if not candidatas:
        raise FileNotFoundError(
            f"No se encontro la carpeta {'/'.join(partes)} dentro de {Path.home()}.\n"
            f"Define la variable de entorno {variable_env} con la ruta correcta."
        )

    validas = [r for r in candidatas if all((r / a).exists() for a in requeridos)]
    if not validas:
        validas = candidatas
    if len(validas) > 1:
        def frescura(ruta):
            archivos = list(ruta.glob(patron or "*"))
            return max((a.stat().st_mtime for a in archivos), default=0)

        return max(validas, key=frescura)
    return validas[0]


def resolver_env():
    """Ubica access_sql.env sin depender del nombre del usuario de Windows."""
    import os

    valor = os.environ.get("WISH_ENV_FILE")
    if valor:
        return Path(valor)

    candidatas = [
        Path.home() / ".config" / "opencode" / "access_sql.env",
        Path(os.environ.get("APPDATA") or Path.home()) / "opencode" / "access_sql.env",
        Path.home() / "AppData" / "Roaming" / "opencode" / "access_sql.env",
        Path(__file__).resolve().parent / "access_sql.env",
    ]
    for ruta in candidatas:
        if ruta.exists():
            return ruta
    return candidatas[0]


# ----------------------------------------------------------------------------
# Configuracion
# ----------------------------------------------------------------------------

CARPETA = resolver_carpeta(CARPETA_NOMBRE, "WISH_WISHPOS_DIR", patron="*.xlsx")

# Raiz usada para calcular la ruta relativa que se guarda en _archivo
# (en la base los archivos ya estan como "WISHPOS\042026.xlsx").
RAIZ_ARCHIVOS = CARPETA.parent

ARCHIVO_ENV = resolver_env()

N_ARCHIVOS_DEFAULT = 2   # ultimos 2 trimestres
LOTE = 500               # filas por sentencia (105 columnas x 500 < 65535 params)
TIMEOUT_MS = 300_000       # timeout por consulta (milisegundos): 5 min, el servidor a veces responde lento

TABLA = sql.SQL("wish.wish_original")
COLUMNAS_META = ["_archivo", "_hoja", "_fila_origen", "_layout"]

# Columnas que el Excel trae como fecha dd/mm/aaaa y se guardan en ISO.
COLUMNAS_FECHA = {
    "fecha",
    "fecha_corte_diario",
    "fecha_activacion",
    "fecha_r01",
    "fecha_r02",
    "fecha_r03",
    "cc_visita_fecha",
    "cc_cita_fecha",
}

# Columnas monetarias: se normalizan a 2 decimales, sin $ ni comas.
COLUMNAS_MONTO = {
    "precio",
    "importe",
    "ahorro",
    "descuento_especial",
    "cuota",
    "pago_inicial",
    "renta_mensual",
    "financiamiento",
    "sobreprecio",
    "deposito",
    "circulo_azul_importe",
    "venta_plazos_anticipado_importe",
    "venta_plazos_anticipo_voluntario",
    "amigo_paguitos_credito_importe",
    "amigo_paguitos_enganche_importe",
    "amigo_paguitos_aportacion_importe",
}

# Valores que en el Excel son relleno y deben ir como NULL.
FECHAS_RELLENO = {"1900-01-01", "1999-01-01"}


# ----------------------------------------------------------------------------
# Utilidades de texto
# ----------------------------------------------------------------------------

def _norm(texto) -> str:
    """Normaliza un encabezado: sin acentos, sin '_', mayusculas y sin dobles
    espacios. Asi 'Serie_Venta', 'Serie Venta' y 'serie venta' son iguales."""
    s = "" if texto is None else str(texto)
    s = s.replace("\u00a0", " ")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip().upper()
    return s


def limpiar_texto(valor):
    """Convierte un valor de Excel a texto limpio o None."""
    if valor is None:
        return None

    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(valor, date):
        return valor.strftime("%Y-%m-%d")
    if isinstance(valor, bool):
        return "SI" if valor else "NO"
    if isinstance(valor, float):
        # Evita '1234.0' y notacion cientifica en ICCID/IMEI/telefonos.
        if valor.is_integer():
            return str(int(valor))
        return repr(valor)

    s = str(valor)
    # Quita saltos de linea, tabuladores y caracteres de control.
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    s = "".join(ch for ch in s if ch >= " " or ch == "")
    s = s.strip()
    if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
        return None
    return s


def _parse_fecha(valor):
    """Convierte fechas del Excel a 'YYYY-MM-DD'. Devuelve None si no aplica."""
    if valor is None:
        return None

    if isinstance(valor, datetime):
        fecha = valor.date()
    elif isinstance(valor, date):
        fecha = valor
    else:
        s = str(valor).strip()
        if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
            return None

        # Serial de Excel (p. ej. 46000)
        if re.fullmatch(r"\d{5}(\.0+)?", s):
            try:
                fecha = (datetime(1899, 12, 30) + __import__("datetime").timedelta(days=int(float(s)))).date()
            except Exception:
                return None
        else:
            # Quita 'a. m.' / 'p. m.' y normaliza separadores
            limpio = s.replace("a. m.", "").replace("p. m.", "")
            limpio = limpio.replace("a.m.", "").replace("p.m.", "")
            limpio = re.sub(r"[T]", " ", limpio).strip()
            limpio = re.sub(r"\s+", " ", limpio)

            if re.match(r"^\d{4}-\d{1,2}-\d{1,2}", limpio):
                partes = limpio[:10].split("-")
                fecha = date(int(partes[0]), int(partes[1]), int(partes[2]))
            elif re.match(r"^\d{1,2}[/-]\d{1,2}[/-]\d{4}", limpio):
                partes = re.split(r"[/-]", limpio[:10])
                fecha = date(int(partes[2]), int(partes[1]), int(partes[0]))
            else:
                return None

    texto = fecha.strftime("%Y-%m-%d")
    return None if texto in FECHAS_RELLENO else texto


def _parse_monto(valor):
    """Montos a '1500.00' sin $ ni comas de miles."""
    texto = limpiar_texto(valor)
    if texto is None:
        return None

    limpio = texto.replace("$", "").replace(",", "").replace(" ", "")
    if limpio in {"", "-", "."}:
        return None
    try:
        numero = float(limpio)
    except ValueError:
        return texto
    return f"{numero:.2f}"


# Identidad estable de una linea de venta. No depende del numero de fila,
# asi que el upsert sigue funcionando aunque el Excel se reordene.
CLAVE_CAMPOS = ("folio_wish", "articulo_codigo", "imei", "iccid", "numero_celular")


def _clave_linea(componentes, ocurrencia):
    base = "|".join(componentes)
    return hashlib.md5(f"{base}#{ocurrencia}".encode("utf-8")).hexdigest()


def _componentes(clave):
    return tuple("" if v is None else str(v) for v in clave)


def preparar_valor(columna, valor):
    """Aplica la regla de formato que corresponde a la columna."""
    if columna in COLUMNAS_FECHA:
        return _parse_fecha(valor)
    if columna in COLUMNAS_MONTO:
        return _parse_monto(valor)
    return limpiar_texto(valor)


# ----------------------------------------------------------------------------
# Conexion
# ----------------------------------------------------------------------------

def leer_url(archivo_env: Path) -> str:
    """Obtiene la cadena de conexion del archivo .env o de WISH_DB_URL."""
    import os

    url = os.environ.get("WISH_DB_URL")
    if url:
        return url.strip()

    if not archivo_env.exists():
        raise FileNotFoundError(f"No se encontro el archivo de credenciales: {archivo_env}")

    for linea in archivo_env.read_text(encoding="utf-8-sig").splitlines():
        if linea.strip().startswith("postgresql://"):
            return linea.strip()
    raise ValueError(f"No se encontro una URL postgresql:// en {archivo_env}")


def conectar(url: str):
    return psycopg2.connect(
        url,
        connect_timeout=60,
        application_name="WISH_ORIGINALES_SQL",
        options=f"-c statement_timeout={TIMEOUT_MS}",
    )


# ----------------------------------------------------------------------------
# Diccionario de columnas
# ----------------------------------------------------------------------------

def cargar_diccionario(cur):
    """Devuelve (mapa_encabezado -> columna_bd, orden_canonico)."""
    cur.execute(
        "SELECT orden, columna_bd, encabezado_a, encabezado_b "
        "FROM wish.wish_columnas ORDER BY orden"
    )
    filas = cur.fetchall()

    mapa, orden = {}, []
    for _orden, columna, enc_a, enc_b in filas:
        orden.append(columna)
        for encabezado in (enc_a, enc_b):
            if not encabezado:
                continue
            clave = _norm(encabezado)
            if clave in mapa and mapa[clave] != columna:
                print(
                    f"  AVISO: encabezado '{encabezado}' apunta a "
                    f"'{mapa[clave]}' y a '{columna}'; se conserva el primero."
                )
                continue
            mapa[clave] = columna

    if not orden:
        raise RuntimeError("wish.wish_columnas esta vacia.")
    return mapa, orden


# ----------------------------------------------------------------------------
# Lectura del Excel
# ----------------------------------------------------------------------------

def elegir_archivos(carpeta: Path, nombres=None, cuantos=N_ARCHIVOS_DEFAULT):
    """Selecciona los Excel a cargar (por defecto los ultimos N trimestres)."""
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No existe la carpeta: {carpeta}")

    disponibles = []
    for ruta in carpeta.glob("*.xlsx"):
        if ruta.name.startswith("~$"):
            continue
        m = re.match(r"^(?P<q>\d)(?P<anio>\d{4})$", ruta.stem)
        clave = (int(m.group("anio")), int(m.group("q"))) if m else (9999, 99)
        disponibles.append((clave, ruta))
    disponibles.sort(key=lambda x: (x[0], x[1].name.lower()))

    if nombres:
        buscados = {str(n).strip() for n in nombres}
        elegidos = [ruta for _, ruta in disponibles if ruta.stem in buscados]
        faltan = sorted(buscados - {ruta.stem for ruta in elegidos})
        if faltan:
            raise FileNotFoundError(f"No se encontraron los archivos: {', '.join(faltan)}")
        return elegidos

    if cuantos <= 0:
        return [ruta for _, ruta in disponibles]
    return [ruta for _, ruta in disponibles[-cuantos:]]


def archivos_por_anio(anios):
    """Todos los Excel historicos de esos anios.

    Busca en REPORTE\\WISH (2025), REPORTE\\WISH\\Pasados (2024) y
    REPORTE\\WISH\\WISHPOS (2026), de modo que _archivo quede igual que en la
    base ('012025.xlsx', 'Pasados\\012024.xlsx', 'WISHPOS\\042026.xlsx').
    """
    raiz = CARPETA.parent
    rutas = []
    for carpeta in (raiz, raiz / "Pasados", CARPETA):
        if not carpeta.is_dir():
            continue
        for ruta in carpeta.glob("*.xlsx"):
            if ruta.name.startswith("~$"):
                continue
            m = re.search(r"(\d{4})$", ruta.stem)
            if m and int(m.group(1)) in anios:
                rutas.append(ruta)
    return sorted(rutas, key=lambda r: r.name.lower())


def _sanear_xlsx(ruta: Path) -> Path:
    """Copia temporal del xlsx reemplazando referencias XML invalidas.

    Algunos archivos de 2025 traen caracteres de control (p. ej. &#x1F;) en
    sharedStrings y openpyxl no los puede leer. Se reemplazan por un espacio
    en la copia temporal; el archivo original no se toca.
    """
    import re as _re
    import tempfile
    import zipfile

    invalido = _re.compile(rb"&#(?:x([0-9A-Fa-f]+)|(\d+));")

    def limpiar(data):
        def reemplazar(m):
            cp = int(m.group(1), 16) if m.group(1) else int(m.group(2))
            if cp < 0x20 and cp not in (0x09, 0x0A, 0x0D):
                return b" "
            return m.group(0)

        return invalido.sub(reemplazar, data)

    destino = Path(tempfile.gettempdir()) / f"wish_sane_{ruta.stem}.xlsx"
    with zipfile.ZipFile(ruta) as zin, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/") and item.filename.endswith(".xml"):
                data = limpiar(data)
            zout.writestr(item, data)
    return destino


def _leer_hoja_de(ruta: Path):
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    try:
        if "Lista" in wb.sheetnames:
            hoja = "Lista"
        elif "Sheet1" in wb.sheetnames:
            hoja = "Sheet1"
        else:
            hoja = wb.sheetnames[0]
        ws = wb[hoja]

        iterador = ws.iter_rows(values_only=True)
        encabezados = list(next(iterador))

        # Caso especial del layout A: la columna 2 (indice 1) viene sin titulo
        # y corresponde a FolioWish.
        if len(encabezados) > 1 and not (encabezados[1] or "").strip():
            encabezados[1] = "FolioWish"

        filas = []
        for numero_fila, valores in enumerate(iterador, start=2):
            if valores is None:
                continue
            if all(v is None or str(v).strip() == "" for v in valores):
                continue
            filas.append((numero_fila, valores))
        return hoja, encabezados, filas
    finally:
        wb.close()


def leer_hoja(ruta: Path):
    """Devuelve (nombre_hoja, encabezados, filas) con el numero real de fila."""
    try:
        return _leer_hoja_de(ruta)
    except Exception as exc:
        if "invalid character" not in str(exc).lower():
            raise
        print(f"  AVISO: {ruta.name} trae caracteres XML invalidos; se lee una copia saneada.")
        return _leer_hoja_de(_sanear_xlsx(ruta))


def detectar_layout(encabezados) -> str:
    """'A' si el Excel trae columna ID; 'B' si es el layout nuevo."""
    normalizados = {_norm(h) for h in encabezados if h}
    return "A" if "ID" in normalizados else "B"


def ruta_archivo_bd(ruta: Path) -> str:
    """Nombre con el que se registra el archivo en _archivo (parte de la llave)."""
    try:
        return str(ruta.relative_to(RAIZ_ARCHIVOS))
    except ValueError:
        return ruta.name


def construir_registros(ruta: Path, mapa, orden):
    """Lee el Excel y devuelve (columnas, filas) listos para el upsert."""
    hoja, encabezados, filas = leer_hoja(ruta)
    layout = detectar_layout(encabezados)
    archivo_bd = ruta_archivo_bd(ruta)

    # indice del Excel -> columna_bd
    posiciones = {}
    desconocidos = []
    for indice, encabezado in enumerate(encabezados):
        if not encabezado:
            continue
        columna = mapa.get(_norm(encabezado))
        if columna:
            posiciones[indice] = columna
        else:
            desconocidos.append(encabezado)

    # Orden canonico de wish_columnas, solo las columnas presentes en el Excel
    presentes = set(posiciones.values())
    columnas = [c for c in orden if c in presentes]

    registros = []
    claves = []
    ocurrencias = {}
    for numero_fila, valores in filas:
        datos = {}
        for indice, columna in posiciones.items():
            valor = valores[indice] if indice < len(valores) else None
            datos[columna] = preparar_valor(columna, valor)

        tupla = tuple(datos.get(c) for c in columnas) + (
            archivo_bd,
            hoja,
            numero_fila,
            layout,
        )
        registros.append(tupla)

        # Identidad de la linea: campos de negocio + ocurrencia (para las
        # lineas repetidas legitimas del mismo folio).
        comp = _componentes(tuple(datos.get(c) for c in CLAVE_CAMPOS))
        oc = ocurrencias.get(comp, 0)
        ocurrencias[comp] = oc + 1
        claves.append(_clave_linea(comp, oc))

    info = {
        "archivo": ruta.name,
        "archivo_bd": archivo_bd,
        "hoja": hoja,
        "layout": layout,
        "filas": len(registros),
        "columnas": len(columnas),
        "desconocidos": desconocidos,
    }
    return columnas, registros, info, claves



# ----------------------------------------------------------------------------
# Llave estable (_clave) y reasignacion de _fila_origen
# ----------------------------------------------------------------------------

def existe_columna_clave(cur) -> bool:
    """Indica si la tabla ya tiene la columna _clave (DDL del administrador)."""
    cur.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'wish' AND table_name = 'wish_original' "
        "AND column_name = '_clave'"
    )
    return cur.fetchone() is not None


def _claves_en_bd(cur, archivos, usa_clave):
    """Mapa clave -> (_id, archivo, _fila_origen) de las filas ya cargadas.

    Se consultan los archivos que se estan cargando para poder detectar
    tambien los registros que se movieron de un trimestre a otro.
    """
    if usa_clave:
        cur.execute(
            "SELECT _id, _archivo, _clave, _fila_origen FROM wish.wish_original "
            "WHERE _archivo = ANY(%s) AND _clave IS NOT NULL",
            (list(archivos),),
        )
        return {
            clave: (ident, archivo, fila)
            for ident, archivo, clave, fila in cur.fetchall()
        }

    # Sin la columna: se recalculan las claves desde los datos guardados.
    cur.execute(
        "SELECT _id, _archivo, _fila_origen, folio_wish, articulo_codigo, imei, iccid, "
        "numero_celular FROM wish.wish_original WHERE _archivo = ANY(%s) "
        "ORDER BY _archivo, _fila_origen",
        (list(archivos),),
    )
    mapa, contador = {}, {}
    for ident, archivo, fila, *valores in cur.fetchall():
        comp = _componentes(valores)
        oc = contador.get((archivo, comp), 0)
        contador[(archivo, comp)] = oc + 1
        mapa[_clave_linea(comp, oc)] = (ident, archivo, fila)
    return mapa


def reasignar_filas(cur, registros, claves, archivos, usa_clave):
    """Mantiene el _fila_origen de las lineas ya cargadas.

    La llave real es la clave de la linea (folio + articulo + IMEI + ICCID +
    celular + ocurrencia). Si ya existe se reutiliza su _fila_origen; si
    cambio de archivo (porque la fecha paso de un trimestre a otro) la fila
    se mueve; si es nueva se le asigna un numero libre.

    Devuelve (registros, nuevos, reutilizadas, movidas, movimientos), donde
    movimientos es una lista de (id, archivo, fila) a aplicar antes del upsert.
    """
    if not registros:
        return registros, 0, 0, 0, []

    existentes = _claves_en_bd(cur, archivos, usa_clave)
    usadas = {}
    cur.execute(
        "SELECT _archivo, _fila_origen FROM wish.wish_original WHERE _archivo = ANY(%s)",
        (list(archivos),),
    )
    for archivo, fila in cur.fetchall():
        usadas.setdefault(archivo, set()).add(fila)

    nuevos = reutilizadas = movidas = 0
    movimientos = []
    resultado = []
    for reg, clave in zip(registros, claves):
        archivo, fila_origen = reg[-4], reg[-2]

        if clave in existentes:
            ident, archivo_prev, fila_prev = existentes[clave]
            if archivo_prev == archivo:
                fila_final = fila_prev
                reutilizadas += 1
            else:
                # El registro cambio de trimestre: se mueve de archivo.
                ocupadas = usadas.setdefault(archivo, set())
                fila_final = fila_origen
                if fila_final in ocupadas:
                    fila_final = (max(ocupadas) if ocupadas else 0) + 1
                    while fila_final in ocupadas:
                        fila_final += 1
                ocupadas.add(fila_final)
                usadas.setdefault(archivo_prev, set()).discard(fila_prev)
                movimientos.append((ident, archivo, fila_final))
                existentes[clave] = (ident, archivo, fila_final)
                movidas += 1
        else:
            ocupadas = usadas.setdefault(archivo, set())
            fila_final = fila_origen
            if fila_final in ocupadas:
                fila_final = (max(ocupadas) if ocupadas else 0) + 1
                while fila_final in ocupadas:
                    fila_final += 1
            ocupadas.add(fila_final)
            existentes[clave] = (None, archivo, fila_final)
            nuevos += 1

        nuevo_reg = reg[:-2] + (fila_final,) + reg[-1:]
        resultado.append(nuevo_reg + (clave,) if usa_clave else nuevo_reg)

    return resultado, nuevos, reutilizadas, movidas, movimientos


# ----------------------------------------------------------------------------
# Upsert
# ----------------------------------------------------------------------------

def construir_sql(columnas, usa_clave=False):
    meta = list(COLUMNAS_META) + (["_clave"] if usa_clave else [])
    todas = list(columnas) + meta

    insert_cols = sql.SQL(", ").join(sql.Identifier(c) for c in todas)
    set_clause = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c))
        for c in list(columnas) + (["_clave"] if usa_clave else [])
    )

    return sql.SQL(
        "INSERT INTO {tabla} ({columnas}) VALUES %s "
        "ON CONFLICT (_archivo, _fila_origen) DO UPDATE SET {sets} "
        "RETURNING (xmax = 0)"
    ).format(tabla=TABLA, columnas=insert_cols, sets=set_clause)


def upsert(cur, columnas, registros, etiqueta, usa_clave=False):
    if not registros:
        return 0, 0

    meta = len(COLUMNAS_META) + (1 if usa_clave else 0)
    plantilla = "(" + ", ".join(["%s"] * (len(columnas) + meta)) + ")"
    consulta = construir_sql(columnas, usa_clave).as_string(cur)

    insertadas = actualizadas = 0
    total = len(registros)

    for inicio in range(0, total, LOTE):
        lote = registros[inicio:inicio + LOTE]
        resultados = execute_values(
            cur, consulta, lote, template=plantilla, page_size=LOTE, fetch=True
        )
        for (es_nueva,) in resultados:
            if es_nueva:
                insertadas += 1
            else:
                actualizadas += 1

        procesadas = min(inicio + LOTE, total)
        if procesadas % 5000 == 0 or procesadas == total:
            print(f"    {etiqueta}: {procesadas:,}/{total:,} filas")

    return insertadas, actualizadas


# ----------------------------------------------------------------------------
# Principal
# ----------------------------------------------------------------------------

def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Carga/actualiza wish.wish_original desde los Excel de WISHPOS."
    )
    parser.add_argument(
        "--archivos", nargs="+", metavar="NOMBRE",
        help="Nombres sin extension a cargar (p. ej. 032026 042026).",
    )
    parser.add_argument(
        "--todos", action="store_true",
        help="Carga todos los Excel de la carpeta.",
    )
    parser.add_argument(
        "--ultimos", type=int, default=N_ARCHIVOS_DEFAULT,
        help=f"Cuantos archivos recientes cargar (default {N_ARCHIVOS_DEFAULT}).",
    )
    parser.add_argument(
        "--anios", nargs="+", type=int, metavar="ANIO",
        help="Todos los Excel historicos de esos anios (p. ej. --anios 2025 2026).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Lee y valida, pero no escribe en la base.",
    )
    args = parser.parse_args(argv)

    print("=" * 78)
    print("CARGA WISHPOS -> wish.wish_original")
    print("=" * 78)

    if args.anios:
        archivos = archivos_por_anio(set(args.anios))
        if not archivos:
            raise FileNotFoundError(f"No hay archivos Excel para los anios {args.anios}")
    else:
        cuantos = 0 if args.todos else args.ultimos
        archivos = elegir_archivos(CARPETA, args.archivos, cuantos)

    print(f"Carpeta : {CARPETA}")
    print(f"Archivos ({len(archivos)}):")
    for ruta in archivos:
        print(f"  - {ruta.name}  ({ruta.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"Modo    : {'DRY-RUN (no escribe)' if args.dry_run else 'INSERT + UPDATE'}")
    print()

    url = leer_url(ARCHIVO_ENV)
    conn = conectar(url)
    cur = conn.cursor()

    try:
        mapa, orden = cargar_diccionario(cur)
        print(f"Diccionario wish.wish_columnas: {len(orden)} columnas, "
              f"{len(mapa)} encabezados mapeados.\n")

        usa_clave = existe_columna_clave(cur)
        print(f"Llave estable _clave: {'SI (columna en la tabla)' if usa_clave else 'NO (se calcula en memoria)'}")

        # Todos los archivos de esta corrida: asi se detectan los registros
        # que se movieron de un trimestre a otro.
        archivos_bd = [ruta_archivo_bd(r) for r in archivos]
        print()

        resumen = []
        for ruta in archivos:
            print(f"[{ruta.name}]")
            columnas, registros, info, claves = construir_registros(ruta, mapa, orden)

            print(f"  hoja={info['hoja']}  layout={info['layout']}  "
                  f"filas={info['filas']:,}  columnas={info['columnas']}")
            if info["desconocidos"]:
                print(f"  AVISO encabezados sin mapeo: {info['desconocidos']}")

            registros, nuevas, reutilizadas, movidas, movimientos = reasignar_filas(
                cur, registros, claves, archivos_bd, usa_clave
            )
            print(f"  filas nuevas: {nuevas:,} | filas reutilizadas: {reutilizadas:,} | "
                  f"cambiaron de archivo: {movidas:,}")

            if args.dry_run:
                insertadas = actualizadas = 0
            else:
                try:
                    with conn:
                        if movimientos:
                            execute_values(
                                cur,
                                "UPDATE wish.wish_original AS o "
                                "SET _archivo = v.a, _fila_origen = v.f "
                                "FROM (VALUES %s) AS v(i, a, f) WHERE o._id = v.i",
                                movimientos,
                                template="(%s::bigint, %s::text, %s::integer)",
                            )
                            print(f"  movidas de archivo: {len(movimientos):,}")
                        insertadas, actualizadas = upsert(
                            cur, columnas, registros, ruta.name, usa_clave
                        )
                except Exception as exc:
                    conn.rollback()
                    print(f"  ERROR en {ruta.name}: {exc}")
                    print("  Se revirtio este archivo; los demas no se tocan.")
                    resumen.append((ruta.name, info["filas"], 0, 0, "ERROR"))
                    continue

                print(f"  OK: {insertadas:,} insertadas, "
                      f"{actualizadas:,} actualizadas.")

            resumen.append(
                (ruta.name, info["filas"], insertadas, actualizadas, "OK")
            )
            print()

        print("=" * 78)
        print("RESUMEN")
        print("=" * 78)
        print(f"{'Archivo':<16}{'Leidas':>10}{'Nuevas':>10}{'Actualizadas':>14}  Estado")
        for nombre, leidas, ins, act, estado in resumen:
            print(f"{nombre:<16}{leidas:>10,}{ins:>10,}{act:>14,}  {estado}")

        if not args.dry_run:
            cur.execute(
                "SELECT _archivo, count(*) FROM wish.wish_original "
                "GROUP BY 1 ORDER BY 1"
            )
            print("\nTotales en wish.wish_original:")
            for archivo_bd, total in cur.fetchall():
                print(f"  {archivo_bd:<28} {total:>9,}")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
