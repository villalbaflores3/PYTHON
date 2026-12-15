# -*- coding: utf-8 -*-
"""
Carga a wish.glh_leads los leads de GHL Auditor que faltan por dia.

Origen:
    G:\\Mi unidad\\Aplicaciones\\GHL Auditor\\downloads\\<anio>\\<mes>\\detalle_general.csv
    (o cualquier .csv debajo de downloads; cada archivo trae la columna Fecha).

Logica:
    * Lee todos los CSV de la carpeta downloads.
    * Consulta las fechas que YA estan en wish.glh_leads.
    * Sube unicamente las filas de los dias que faltan (los que ya estan se
      saltan completos).
    * Upsert por (_archivo, _fila); si una fila choca con una llave existente
      se le asigna un numero libre.

Columnas:
    Las 19 columnas del CSV -> columnas de la tabla (mapeo por encabezado,
    sin acentos ni mayusculas). Meta: _archivo, _mes, _fila, _hash.
    _hash = md5 de las 19 columnas unidas con '|' (vacio = '').
    _id y _cargado_en los pone PostgreSQL.

Uso:
    python WISH_LEADS_GHL_SQL.py
    python WISH_LEADS_GHL_SQL.py --dry-run

La carpeta se puede forzar con la variable de entorno WISH_GHL_DOWNLOADS_DIR.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

try:
    import pandas as pd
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
# Localizacion dinamica de rutas
# ----------------------------------------------------------------------------

RELATIVA_DOWNLOADS = ("Mi unidad", "Aplicaciones", "GHL Auditor", "downloads")
ARCHIVO_ENV_CANDIDATOS = [
    Path.home() / ".config" / "opencode" / "access_sql.env",
    Path(__import__("os").environ.get("APPDATA") or Path.home()) / "opencode" / "access_sql.env",
    Path.home() / "AppData" / "Roaming" / "opencode" / "access_sql.env",
]


def _carpetas_downloads():
    """Todas las carpetas downloads candidatas (en cualquier unidad)."""
    import os
    import string

    candidatas = []
    valor = os.environ.get("WISH_GHL_DOWNLOADS_DIR")
    if valor:
        ruta = Path(valor)
        if not ruta.is_dir():
            raise FileNotFoundError(
                f"WISH_GHL_DOWNLOADS_DIR='{valor}' no es una carpeta valida."
            )
        return [ruta]

    for letra in string.ascii_uppercase:
        raiz = Path(f"{letra}:/")
        try:
            if not raiz.is_dir():
                continue
        except OSError:
            continue
        ruta = raiz.joinpath(*RELATIVA_DOWNLOADS)
        try:
            if ruta.is_dir() and ruta not in candidatas:
                candidatas.append(ruta)
        except OSError:
            continue

    # Tambien Google Drive sincronizado dentro del perfil (si no es unidad)
    for base in (Path.home(), Path.home() / "Google Drive"):
        ruta = base.joinpath(*RELATIVA_DOWNLOADS)
        try:
            if ruta.is_dir() and ruta not in candidatas:
                candidatas.append(ruta)
        except OSError:
            continue
    return candidatas


def resolver_downloads():
    candidatas = _carpetas_downloads()
    if not candidatas:
        raise FileNotFoundError(
            "No se encontro la carpeta 'Mi unidad/Aplicaciones/GHL Auditor/downloads' "
            "en ninguna unidad.\nDefine la variable WISH_GHL_DOWNLOADS_DIR."
        )
    if len(candidatas) > 1:
        def frescura(ruta):
            try:
                return max((a.stat().st_mtime for a in ruta.rglob("*.csv")), default=0)
            except OSError:
                return 0
        return max(candidatas, key=frescura)
    return candidatas[0]


def resolver_env():
    import os

    valor = os.environ.get("WISH_ENV_FILE")
    if valor:
        return Path(valor)
    for ruta in ARCHIVO_ENV_CANDIDATOS:
        if ruta.exists():
            return ruta
    por_script = Path(__file__).resolve().parent / "access_sql.env"
    return por_script if por_script.exists() else ARCHIVO_ENV_CANDIDATOS[0]


DOWNLOADS = resolver_downloads()
ARCHIVO_ENV = resolver_env()

TABLA = sql.SQL("wish.glh_leads")
COLUMNAS_META = ["_archivo", "_mes", "_fila", "_hash"]

LOTE = 1000
TIMEOUT_MS = 300_000

# Encabezado del CSV (normalizado) -> columna de la base
MAPEO = {
    "FECHA": "fecha",
    "SUBCUENTA": "subcuenta",
    "IDENTIFICADO": "identificado",
    "VENDEDOR ID": "vendedor_id",
    "VENDEDOR": "vendedor",
    "OPORTUNIDAD ID": "oportunidad_id",
    "OPORTUNIDAD": "oportunidad",
    "CONTACTO ID": "contacto_id",
    "TELEFONO CONTACTO": "telefono_contacto",
    "NUMERO A TRAMITAR": "numero_a_tramitar",
    "DUENO CONTACTO ID": "dueno_contacto_id",
    "DUENO CONTACTO": "dueno_contacto",
    "ESTADO VALIDACION": "estado_validacion",
    "FUENTE VALIDACION": "fuente_validacion",
    "TIENE VENTA": "tiene_venta",
    "VENTAS (FOLIOS)": "ventas_folios",
    "FOLIOS DE VENTA": "folios_venta",
    "ETAPA 4 PARTE 2": "etapa_4_parte_2",
    "FILTROKIAN": "filtrokian",
}

# Orden canonico de las columnas de datos en la tabla
COLUMNAS_DATOS = [
    "fecha", "subcuenta", "identificado", "vendedor_id", "vendedor",
    "oportunidad_id", "oportunidad", "contacto_id", "telefono_contacto",
    "numero_a_tramitar", "dueno_contacto_id", "dueno_contacto",
    "estado_validacion", "fuente_validacion", "tiene_venta", "ventas_folios",
    "folios_venta", "etapa_4_parte_2", "filtrokian",
]


# ----------------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------------

def _norm(texto) -> str:
    s = "" if texto is None else str(texto)
    s = s.replace("\u00a0", " ")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip().upper()
    return s


def limpiar_texto(valor):
    if valor is None:
        return None
    try:
        if not isinstance(valor, str) and pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass
    s = str(valor)
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    s = "".join(ch for ch in s if ch >= " ").strip()
    if s == "":
        return None
    return s


def _fecha_iso(valor):
    """'2026-12-01' -> '2026-12-01' (o None)."""
    s = limpiar_texto(valor)
    if s is None:
        return None
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


def _entero(valor):
    s = limpiar_texto(valor)
    if s is None:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _hash_fila(valores):
    """md5 de las 19 columnas de datos unidas con '|' (vacio = '')."""
    texto = "|".join("" if v is None else str(v) for v in valores)
    return hashlib.md5(texto.encode("utf-8")).hexdigest()


def _mes_de_archivo(relativa: Path, fechas):
    """_mes 'YYYY-MM' a partir de la ruta (2026/12/detalle.csv) o de la fecha."""
    partes = relativa.parts
    for i in range(len(partes) - 1):
        if re.fullmatch(r"\d{4}", partes[i]) and re.fullmatch(r"\d{2}", partes[i + 1]):
            return f"{partes[i]}-{partes[i + 1]}"
    for f in fechas:
        if f:
            return f[:7]
    return None


# ----------------------------------------------------------------------------
# Conexion
# ----------------------------------------------------------------------------

def leer_url(archivo_env: Path) -> str:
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
        application_name="WISH_LEADS_GHL_SQL",
        options=f"-c statement_timeout={TIMEOUT_MS}",
    )


# ----------------------------------------------------------------------------
# Lectura de los CSV
# ----------------------------------------------------------------------------

def leer_csv(ruta: Path, archivo_bd: str):
    """Devuelve lista de dicts con las columnas de datos + _fila/_mes."""
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]

    # encabezado normalizado -> columna de la base
    posiciones = {}
    for col in df.columns:
        destino = MAPEO.get(_norm(col))
        if destino:
            posiciones[col] = destino

    faltan = [c for c in COLUMNAS_DATOS if c not in posiciones.values()]
    if faltan:
        raise ValueError(f"{ruta.name}: faltan columnas en el CSV: {faltan}")

    registros = []
    for n, (_, fila) in enumerate(df.iterrows(), start=1):
        datos = {}
        for col, destino in posiciones.items():
            valor = fila[col]
            if destino == "fecha":
                datos[destino] = _fecha_iso(valor)
            elif destino == "ventas_folios":
                datos[destino] = _entero(valor)
            else:
                datos[destino] = limpiar_texto(valor)
        registros.append((n, datos))

    fechas = sorted({d["fecha"] for _, d in registros if d["fecha"]})
    mes = _mes_de_archivo(Path(archivo_bd), fechas)
    return registros, fechas, mes


# ----------------------------------------------------------------------------
# Upsert
# ----------------------------------------------------------------------------

def construir_sql(columnas):
    todas = list(columnas) + COLUMNAS_META
    insert_cols = sql.SQL(", ").join(sql.Identifier(c) for c in todas)
    set_clause = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c))
        for c in list(columnas) + ["_mes", "_hash"]
    )
    return sql.SQL(
        "INSERT INTO {tabla} ({columnas}) VALUES %s "
        "ON CONFLICT (_archivo, _fila) DO UPDATE SET {sets} "
        "RETURNING (xmax = 0)"
    ).format(tabla=TABLA, columnas=insert_cols, sets=set_clause)


def upsert(cur, columnas, registros, etiqueta):
    if not registros:
        return 0, 0

    plantilla = "(" + ", ".join(["%s"] * (len(columnas) + len(COLUMNAS_META))) + ")"
    consulta = construir_sql(columnas).as_string(cur)

    insertadas = actualizadas = 0
    total = len(registros)
    for inicio in range(0, total, LOTE):
        lote = registros[inicio:inicio + LOTE]
        resultados = execute_values(
            cur, consulta, lote, template=plantilla, page_size=LOTE, fetch=True
        )
        for (es_nueva,) in resultados:
            insertadas += 1 if es_nueva else 0
            actualizadas += 0 if es_nueva else 1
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
        description="Sube a wish.glh_leads los dias de GHL Auditor que faltan."
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Lee y valida, pero no escribe en la base.")
    args = parser.parse_args(argv)

    print("=" * 78)
    print("LEADS GHL AUDITOR -> wish.glh_leads")
    print("=" * 78)
    print(f"Origen: {DOWNLOADS}")

    archivos = sorted(DOWNLOADS.rglob("*.csv"))
    if not archivos:
        print("No hay archivos CSV en la carpeta.")
        return 0
    print(f"Archivos CSV: {len(archivos)}")
    for a in archivos:
        print(f"  - {a.relative_to(DOWNLOADS).as_posix()}  ({a.stat().st_size/1024:.0f} KB)")
    print()

    url = leer_url(ARCHIVO_ENV)
    conn = conectar(url)
    cur = conn.cursor()

    try:
        # Dias que ya estan en la base
        cur.execute("SELECT DISTINCT fecha FROM wish.glh_leads WHERE fecha IS NOT NULL")
        dias_cargados = {r[0].isoformat() for r in cur.fetchall()}
        print(f"Dias ya cargados en la base: {len(dias_cargados)} "
              f"({min(dias_cargados) if dias_cargados else '-'} .. "
              f"{max(dias_cargados) if dias_cargados else '-'})\n")

        # Llaves (_archivo, _fila) ya ocupadas, para no pisar otra fila
        cur.execute("SELECT _archivo, _fila FROM wish.glh_leads")
        ocupadas = {}
        for archivo_bd, fila in cur.fetchall():
            ocupadas.setdefault(archivo_bd, set()).add(fila)

        resumen = []
        for ruta in archivos:
            archivo_bd = ruta.relative_to(DOWNLOADS).as_posix()
            registros, fechas, mes = leer_csv(ruta, archivo_bd)
            fechas_nuevas = [f for f in fechas if f not in dias_cargados]
            fechas_viejas = [f for f in fechas if f in dias_cargados]

            filas_nuevas = [(n, d) for n, d in registros if d["fecha"] in fechas_nuevas]
            print(f"[{archivo_bd}]  mes={mes}  filas={len(registros):,}")
            print(f"  dias en el archivo: {len(fechas):,} | ya cargados: {len(fechas_viejas):,} "
                  f"| faltan: {len(fechas_nuevas):,}")
            if fechas_nuevas:
                print(f"  dias nuevos: {', '.join(fechas_nuevas)}")

            # armar filas para el insert
            usadas = ocupadas.setdefault(archivo_bd, set())
            siguiente = (max(usadas) if usadas else 0) + 1
            filas_insert = []
            for n, d in filas_nuevas:
                fila_final = n
                if fila_final in usadas:
                    fila_final = siguiente
                    siguiente += 1
                usadas.add(fila_final)
                valores = [d.get(c) for c in COLUMNAS_DATOS]
                filas_insert.append(
                    tuple(valores) + (archivo_bd, mes, fila_final, _hash_fila(valores))
                )

            if args.dry_run or not filas_insert:
                insertadas = actualizadas = 0
            else:
                try:
                    with conn:
                        insertadas, actualizadas = upsert(
                            cur, COLUMNAS_DATOS, filas_insert, archivo_bd
                        )
                    print(f"  OK: {insertadas:,} insertadas, {actualizadas:,} actualizadas.")
                    for f in fechas_nuevas:
                        dias_cargados.add(f)
                except Exception as exc:
                    conn.rollback()
                    print(f"  ERROR en {archivo_bd}: {exc}")
                    resumen.append((archivo_bd, len(filas_insert), 0, "ERROR"))
                    continue

            if filas_insert and args.dry_run:
                print(f"  DRY-RUN: se insertarian {len(filas_insert):,} filas")
            resumen.append((archivo_bd, len(filas_insert), insertadas if filas_insert else 0, "OK"))
            print()

        print("=" * 78)
        print("RESUMEN")
        print("=" * 78)
        for archivo_bd, pendientes, insertadas, estado in resumen:
            print(f"{archivo_bd:<32} filas nuevas={pendientes:>6,}  insertadas={insertadas:>6,}  {estado}")
        if args.dry_run:
            print("\nDRY-RUN: no se escribio nada.")

        cur.execute("SELECT count(*), min(fecha), max(fecha) FROM wish.glh_leads")
        n, f1, f2 = cur.fetchone()
        print(f"\nwish.glh_leads: {n:,} filas  ({f1} .. {f2})")
    finally:
        cur.close()
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
