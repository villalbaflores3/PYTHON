# -*- coding: utf-8 -*-
"""
Carga y actualiza wish.wish_migraciones (PostgreSQL) replicando en Python el
proceso de Power Query "M" que hoy se hace a mano.

Flujo (traducido del M):
  1. Lee CC2\\Ventas_Con_Vendedor.xlsx (hoja Sheet1).
  2. Mes a minusculas, Day = dia de Fecha.
  3. Filtra Fecha >= 2025-12-01, tipo = 'Ventas_Externas' y categoria = 'TARIFARIO'.
  4. Reemplaza 'ZC' -> 'C' en EstatusWish.
  5. dia activacion = dia de Fecha_Activacion.
  6. Excluye CC_Visita_Asesor = 'ERIKA PENELOPE SANCHEZ BONEQUI'.
  7. Quita duplicados por FolioWish (conserva el primero).
  8. Concatena CC2\\data_wishpos_recuperacion.csv (sin otros filtros).
  9. TipoPlan = 'Ultra' si Plan contiene ULTRA, si no 'Libre'.
 10. Excluye DivisionWish = 'TIENDA'.
 11. Excluye TipoActivacion 'Cambio oferta con equipo libre - Voz' y
     'Cambio oferta sin equipo libre - Voz'.
 12. Calcula columnas de Excel:
       REGION2 = MID(ICCID,12,1); si es '0' usa Region.
       LADAS   = LEFT(NumeroCelular,3)
       Tipo2   = 'Si' si Plan contiene ULTRA, si no 'No'
 13. Upsert en wish.wish_migraciones por (_archivo, _fila_origen).

Ejemplos:
    python WISH_MIGRACIONES_SQL.py
    python WISH_MIGRACIONES_SQL.py --dry-run

Notas:
  * _id, _hash y _cargado_en los maneja PostgreSQL; nunca se envian.
  * Fechas ISO; 1900-01-01 / 1999-01-01 son relleno y van como NULL.
  * Vacio = NULL.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from datetime import date, datetime
from datetime import time as dt_time
from pathlib import Path

try:
    import pandas as pd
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

CARPETA_NOMBRE = ("HISTORICO - Documentos", "CC2")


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

CARPETA = resolver_carpeta(
    CARPETA_NOMBRE,
    "WISH_CC2_DIR",
    requeridos=("Ventas_Con_Vendedor.xlsx",),
)
ORIGEN_XLSX = CARPETA / "Ventas_Con_Vendedor.xlsx"
ORIGEN_CSV = CARPETA / "data_wishpos_recuperacion.csv"

ARCHIVO_ENV = resolver_env()

TABLA = sql.SQL("wish.wish_migraciones")
COLUMNAS_META = ["_archivo", "_hoja", "_fila_origen", "_layout"]

LOTE = 1000
TIMEOUT_MS = 300_000       # timeout por consulta (milisegundos): 5 min, el servidor a veces responde lento

# Filtros del proceso M
FECHA_MINIMA = pd.Timestamp("2025-12-01")
TIPO_VALIDO = "Ventas_Externas"
CATEGORIA_VALIDA = "TARIFARIO"
ASESOR_EXCLUIDO = "ERIKA PENELOPE SANCHEZ BONEQUI"
DIVISION_EXCLUIDA = "TIENDA"
TIPOS_ACTIVACION_EXCLUIDOS = {
    "Cambio oferta con equipo libre - Voz",
    "Cambio oferta sin equipo libre - Voz",
}

COLUMNAS_FECHA = {"fecha", "fecha_activacion", "fecha_corte_diario"}
FECHAS_RELLENO = {"1900-01-01", "1999-01-01"}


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
    """Valor de Excel/CSV -> texto limpio o None."""
    try:
        if valor is None or (not isinstance(valor, (str, bytes)) and pd.isna(valor)):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(valor, (pd.Timestamp, datetime)):
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(valor, date):
        return valor.strftime("%Y-%m-%d")
    if isinstance(valor, bool):
        return "SI" if valor else "NO"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)

    s = str(valor)
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    s = "".join(ch for ch in s if ch >= " ")
    s = s.strip()
    if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
        return None
    # Numeros que vienen como '391500000000009.0'
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _parse_fecha(valor, permitir_hora=False):
    """Fecha -> 'YYYY-MM-DD'. Con permitir_hora, conserva 'HH:MM:SS'."""
    if valor is None:
        return None
    try:
        if not isinstance(valor, (str, bytes)) and pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(valor, (pd.Timestamp, datetime)):
        fecha, hora = valor.date(), valor.strftime("%H:%M:%S")
    elif isinstance(valor, date):
        fecha, hora = valor, None
    else:
        s = str(valor).strip()
        if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
            return None
        s = s.replace("a. m.", "").replace("p. m.", "").replace("a.m.", "").replace("p.m.", "")
        s = s.replace("T", " ").strip()
        try:
            if re.match(r"^\d{4}-\d{1,2}-\d{1,2}", s):
                partes = s[:10].split("-")
                fecha, hora = date(int(partes[0]), int(partes[1]), int(partes[2])), None
            elif re.match(r"^\d{1,2}[/-]\d{1,2}[/-]\d{4}", s):
                partes = re.split(r"[/-]", s[:10])
                fecha, hora = date(int(partes[2]), int(partes[1]), int(partes[0])), None
            elif re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", s):
                return s if permitir_hora else None
            else:
                return None
        except (ValueError, IndexError):
            return None
        # hora suelta si viene con formato HH:MM:SS
        m = re.search(r"(\d{1,2}:\d{2}:\d{2})", s)
        hora = m.group(1) if m else None

    texto = fecha.strftime("%Y-%m-%d")
    if texto in FECHAS_RELLENO:
        # Hora suelta de Excel (epoch 1899-12-30): se conserva como hora.
        if permitir_hora and hora and hora != "00:00:00":
            return hora
        return None
    return texto


def preparar_valor(columna, valor):
    if columna == "fecha_activacion":
        return _parse_fecha(valor, permitir_hora=True)
    if columna in COLUMNAS_FECHA:
        return _parse_fecha(valor)
    return limpiar_texto(valor)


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
        application_name="WISH_MIGRACIONES_SQL",
        options=f"-c statement_timeout={TIMEOUT_MS}",
    )


def cargar_diccionario(cur):
    cur.execute(
        "SELECT orden, columna_bd, encabezado_original "
        "FROM wish.wish_migraciones_columnas ORDER BY orden"
    )
    filas = cur.fetchall()
    mapa, orden = {}, []
    for _orden, columna, encabezado in filas:
        orden.append(columna)
        if encabezado:
            mapa[_norm(encabezado)] = columna
    if not orden:
        raise RuntimeError("wish.wish_migraciones_columnas esta vacia.")
    return mapa, orden


# ----------------------------------------------------------------------------
# Lectura y proceso M
# ----------------------------------------------------------------------------

def leer_xlsx(ruta: Path) -> pd.DataFrame:
    """Lee la hoja con numero de fila real (encabezado = 1)."""
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    try:
        ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb[wb.sheetnames[0]]
        it = ws.iter_rows(values_only=True)
        encabezados = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(next(it))]
        filas, numeros = [], []
        for n, valores in enumerate(it, start=2):
            if valores is None or all(v is None for v in valores):
                continue
            filas.append(valores)
            numeros.append(n)
    finally:
        wb.close()

    df = pd.DataFrame(filas, columns=encabezados)
    df["_fila"] = numeros
    return df


def leer_csv(ruta: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    df["_fila"] = range(2, len(df) + 2)
    return df


def _texto_serie(serie: pd.Series) -> pd.Series:
    return serie.map(limpiar_texto)


def _normalizar_fa(valor):
    """Convierte el relleno 1900-01-01 de Fecha_Activacion en hora 00:00:00.

    En el Excel esas celdas tienen formato de hora, y Power Query las deja
    como '00:00:00' (y su dia resulta 31).
    """
    if isinstance(valor, (pd.Timestamp, datetime)) and valor.date() == date(1900, 1, 1):
        return dt_time(0, 0)
    return valor


def _dia_activacion(valor):
    """Dia de Fecha_Activacion replicando a Power Query.

    Si la celda es una hora suelta (00:00:00), Power Query la convierte a
    serial 1 -> 1899-12-31, por eso devuelve dia 31.
    """
    if isinstance(valor, dt_time):
        return 31
    if valor is None:
        return None
    try:
        if pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return pd.Timestamp(valor).day
    except (ValueError, TypeError):
        return None


def transformar(df_xlsx: pd.DataFrame, df_csv: pd.DataFrame) -> pd.DataFrame:
    """Aplica paso a paso lo que hace el query M."""
    df = df_xlsx.copy()

    # Tipos basicos (Fecha_Activacion se deja cruda: puede ser hora suelta)
    df["Fecha"] = pd.to_datetime(df["Fecha"], errors="coerce")
    df["Fecha_Corte_Diario"] = pd.to_datetime(df["Fecha_Corte_Diario"], errors="coerce")
    df["Mes"] = df["Mes"].astype(str).str.lower().replace({"nan": None})
    df["Day"] = df["Fecha"].dt.day
    df["Fecha_Activacion"] = df["Fecha_Activacion"].map(_normalizar_fa)
    df["dia activacion"] = df["Fecha_Activacion"].map(_dia_activacion)

    # Filtros
    df = df[df["Fecha"] >= FECHA_MINIMA]
    df = df[df["tipo"].astype(str).str.strip() == TIPO_VALIDO]
    df = df[df["categoria"].astype(str).str.strip() == CATEGORIA_VALIDA]

    # 'ZC' -> 'C'
    df["EstatusWish"] = df["EstatusWish"].astype(str).str.replace("ZC", "C", regex=False)

    # Excluir asesor
    df = df[df["CC_Visita_Asesor"].astype(str).str.strip().str.upper() != ASESOR_EXCLUIDO]

    # Deduplicar por folio (conserva el primero)
    df = df.drop_duplicates(subset="FolioWish", keep="first")

    # Datos de origen
    df["Name"] = ORIGEN_XLSX.name
    df["_archivo"] = ORIGEN_XLSX.name
    df["_hoja"] = "Sheet1"

    # Append del query data_wishpos_recuperacion. Ese query no expone Name,
    # tipo, dias_transcurridos, Day ni "dia activacion" (en el Excel salen
    # vacios) y conserva el Mes original sin minusculas.
    csv = df_csv.copy()
    csv["_archivo"] = ORIGEN_CSV.name
    csv["_hoja"] = "csv"
    for columna in ("Name", "tipo", "dias_transcurridos", "Day", "dia activacion"):
        csv[columna] = None

    columnas = list(dict.fromkeys(list(df.columns) + list(csv.columns)))
    df = pd.concat(
        [df.reindex(columns=columnas), csv.reindex(columns=columnas)],
        ignore_index=True,
    )

    # Tabla.Distinct global por FolioWish: gana el primer registro, es decir
    # se conservan todas las filas de Ventas_Con_Vendedor.xlsx y del query de
    # recuperacion solo los folios que no existian.
    df = df.drop_duplicates(subset="FolioWish", keep="first").reset_index(drop=True)

    # Fecha_Activacion: las celdas con 1900-01-01 en realidad son hora suelta
    # (00:00:00) y Power Query las trata como dia 31.
    # (la conversion se hace al inicio, antes de calcular "dia activacion")

    # TipoPlan / Tipo2 (Ultra si el plan contiene ULTRA)
    plan = df["Plan"].astype(str).str.upper()
    es_ultra = plan.str.contains("ULTRA", regex=False)
    df["TipoPlan"] = es_ultra.map({True: "Ultra", False: "Libre"})
    df["Tipo2"] = es_ultra.map({True: "Sí", False: "No"})

    # REGION2 y LADAS (formulas de Excel)
    #   REGION2 = IFERROR(IF(LEFT(RIGHT(ICCID,8),1)="0", Region, LEFT(RIGHT(ICCID,8),1))*1, Region)
    #   LADAS   = LEFT(NumeroCelular,3)
    iccid = df["ICCID"].map(limpiar_texto).fillna("").astype(str)
    region = df["Region"].map(limpiar_texto)
    caracter = iccid.str.slice(-8, -7)  # LEFT(RIGHT(ICCID,8),1)
    df["REGION2"] = [
        (r if (c == "0" or c == "") else c)
        for c, r in zip(caracter, region)
    ]
    df["LADAS"] = df["NumeroCelular"].map(limpiar_texto).fillna("").astype(str).str.slice(0, 3)

    # Filtros finales
    df = df[df["DivisionWish"].astype(str).str.strip() != DIVISION_EXCLUIDA]
    df = df[~df["TipoActivacion"].astype(str).str.strip().isin(TIPOS_ACTIVACION_EXCLUIDOS)]

    return df.reset_index(drop=True)


def construir_registros(df: pd.DataFrame, mapa, orden):
    """Mapea encabezados -> columnas de la base y arma las tuplas."""
    posiciones, desconocidos = {}, []
    for columna in df.columns:
        destino = mapa.get(_norm(columna))
        if destino:
            posiciones[columna] = destino
        elif not columna.startswith("_"):
            desconocidos.append(columna)

    presentes = set(posiciones.values())
    columnas = [c for c in orden if c in presentes]

    registros = []
    for fila in df.itertuples(index=False):
        datos = dict(zip(df.columns, fila))
        limpio = {
            posiciones[origen]: preparar_valor(posiciones[origen], valor)
            for origen, valor in datos.items()
            if origen in posiciones
        }
        registros.append(
            tuple(limpio.get(c) for c in columnas)
            + (
                datos.get("_archivo"),
                datos.get("_hoja"),
                int(datos.get("_fila")),
                "W",
            )
        )

    return columnas, registros, desconocidos


# ----------------------------------------------------------------------------
# Upsert
# ----------------------------------------------------------------------------

def reasignar_filas(cur, columnas, registros):
    """Define el _fila_origen definitivo respetando los folios ya cargados.

    La tabla tiene el indice unico (_archivo, _fila_origen) y el Excel se
    regenera a diario cambiando el orden de las filas. Por eso la llave real
    es (archivo, folio_wish): si el folio ya existe se reutiliza su
    _fila_origen (UPDATE en su lugar); si es nuevo se le asigna un numero
    libre. Asi el upsert nunca duplica ni pisa registros de otro folio.

    Devuelve (registros, folios_nuevos, filas_reutilizadas).
    """
    if not registros:
        return registros, 0, 0

    cur.execute("SELECT _archivo, folio_wish, _fila_origen FROM wish.wish_migraciones")
    existentes = {}
    usadas = {}
    for archivo, folio, fila in cur.fetchall():
        usadas.setdefault(archivo, set()).add(fila)
        if folio is not None and (archivo, folio) not in existentes:
            existentes[(archivo, folio)] = fila

    indice_folio = columnas.index("folio_wish")

    nuevos = reutilizadas = 0
    resultado = []
    for reg in registros:
        archivo, fila_origen = reg[-4], reg[-2]
        folio = reg[indice_folio]
        clave = (archivo, folio)

        if clave in existentes:
            fila_final = existentes[clave]
            reutilizadas += 1
        else:
            ocupadas = usadas.setdefault(archivo, set())
            fila_final = fila_origen
            if fila_final in ocupadas:
                fila_final = (max(ocupadas) if ocupadas else 0) + 1
                while fila_final in ocupadas:
                    fila_final += 1
            ocupadas.add(fila_final)
            existentes[clave] = fila_final
            nuevos += 1

        resultado.append(reg[:-2] + (fila_final,) + reg[-1:])

    return resultado, nuevos, reutilizadas


def construir_sql(columnas):
    todas = list(columnas) + COLUMNAS_META
    insert_cols = sql.SQL(", ").join(sql.Identifier(c) for c in todas)
    set_clause = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in columnas
    )
    return sql.SQL(
        "INSERT INTO {tabla} ({columnas}) VALUES %s "
        "ON CONFLICT (_archivo, _fila_origen) DO UPDATE SET {sets} "
        "RETURNING (xmax = 0)"
    ).format(tabla=TABLA, columnas=insert_cols, sets=set_clause)


def upsert(cur, columnas, registros):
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
        print(f"    {min(inicio + LOTE, total):,}/{total:,} filas")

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
        description="Carga wish.wish_migraciones desde CC2 (Ventas_Con_Vendedor.xlsx + recuperacion)."
    )
    parser.add_argument("--dry-run", action="store_true", help="Lee y valida, no escribe.")
    args = parser.parse_args(argv)

    print("=" * 78)
    print("MIGRACIONES -> wish.wish_migraciones")
    print("=" * 78)

    for ruta in (ORIGEN_XLSX, ORIGEN_CSV):
        if not ruta.exists():
            raise FileNotFoundError(f"No existe: {ruta}")
        print(f"  {ruta.name:<32} {ruta.stat().st_size / 1024 / 1024:>7.2f} MB")

    url = leer_url(ARCHIVO_ENV)
    conn = conectar(url)
    cur = conn.cursor()

    try:
        mapa, orden = cargar_diccionario(cur)
        print(f"\nDiccionario: {len(orden)} columnas.\n")

        print("Leyendo Excel...")
        df_xlsx = leer_xlsx(ORIGEN_XLSX)
        print(f"  filas crudas: {len(df_xlsx):,}")

        print("Leyendo recuperacion...")
        df_csv = leer_csv(ORIGEN_CSV)
        print(f"  filas crudas: {len(df_csv):,}")

        print("Aplicando proceso M...")
        df = transformar(df_xlsx, df_csv)
        print(f"  filas finales: {len(df):,}")
        print("  por archivo:")
        for nombre, total in df["_archivo"].value_counts().items():
            print(f"    {nombre:<34} {total:>7,}")

        columnas, registros, desconocidos = construir_registros(df, mapa, orden)
        print(f"  columnas enviadas: {len(columnas)}")
        if desconocidos:
            print(f"  AVISO columnas sin mapeo: {desconocidos}")

        # La llave real es (archivo, folio_wish): se conserva el _fila_origen
        # de los folios ya cargados para no duplicar ni pisar registros.
        registros, folios_nuevos, filas_reutilizadas = reasignar_filas(
            cur, columnas, registros
        )
        print(f"  folios nuevos: {folios_nuevos:,} | "
              f"filas reutilizadas: {filas_reutilizadas:,}")

        if args.dry_run:
            print("\nDRY-RUN: no se escribio nada.")
            print("\nMuestra (primera fila):")
            for c, v in zip(columnas, registros[0][:len(columnas)]):
                print(f"  {c} = {v!r}")
            return

        with conn:
            insertadas, actualizadas = upsert(cur, columnas, registros)
        print(f"\nOK: {insertadas:,} insertadas, {actualizadas:,} actualizadas.")

        cur.execute(
            "SELECT _archivo, count(*) FROM wish.wish_migraciones GROUP BY 1 ORDER BY 1"
        )
        print("\nTotales en wish.wish_migraciones:")
        for archivo, total in cur.fetchall():
            print(f"  {archivo:<34} {total:>7,}")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
