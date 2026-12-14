# -*- coding: utf-8 -*-
"""
Carga y actualiza wish.wish_portabilidad (PostgreSQL) replicando el query
de Power Query "Portabilidad" del libro MIGRACIONES.xlsx.

Origenes (CC2):
    Portabilidad.csv      (reporte del dia, 22 columnas)
    Portabilidad2025.csv  (historico 2025, 19 columnas)
Catalogos:
    CATALOGOS/pnn_Publico_08_12_2024.csv   -> NIRSERIE -> ESTADO
    CATALOGOS/Regiones.csv                 -> Estado  -> REGION

Proceso (traducido del M):
  1. Concatena 2026 + 2025.
  2. Ordena por Fecha ascendente y quita duplicados por FolioWish (gana el
     registro mas antiguo).
  3. NumeroMes, Trimestre (Date.QuarterOfYear), Year.
  4. First Characters = primeros 5 digitos de NumeroCelular.
  5. Cruza con pnn por NIRSERIE = NIR + primeros 3 de SERIE (5 digitos).
  6. Cruza con Regiones por Estado -> REGIONLADA.
  7. Region = RegionTelcel; si viene vacio / 0 usa REGIONLADA.
  8. Quita duplicados por (FolioWish, EstatusWish, Fecha, NumeroCelular).
  9. TrimestreMes y Trimestre.1 (ojo: Trimestre.1 compara meses con mayuscula).
 10. Excluye Region 1, 2 y 3.
 11. LADAS = primeros 3 digitos de NumeroCelular.
 12. Upsert por (_archivo, _fila_origen).

Uso:
    python WISH_PORTABILIDAD_SQL.py
    python WISH_PORTABILIDAD_SQL.py --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from datetime import date, datetime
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
        "    python -m pip install psycopg2-binary openpyxl pandas"
    ) from exc

if sys.version_info < (3, 8):
    raise SystemExit(
        f"Se requiere Python 3.8 o superior (tienes {sys.version.split()[0]})."
    )


# ----------------------------------------------------------------------------
# Localizacion dinamica de rutas
# ----------------------------------------------------------------------------

CARPETA_NOMBRE = ("HISTORICO - Documentos", "CC2")
CATALOGOS_NOMBRE = ("HISTORICO - Documentos", "CATALOGOS")


def _carpetas_candidatas(partes):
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
    requeridos=("Portabilidad.csv",),
    patron="Portabilidad*.csv",
)
CATALOGOS = resolver_carpeta(
    CATALOGOS_NOMBRE,
    "WISH_CATALOGOS_DIR",
    requeridos=("Regiones.csv",),
)

ORIGEN_2026 = CARPETA / "Portabilidad.csv"
ORIGEN_2025 = CARPETA / "Portabilidad2025.csv"
PNN = CATALOGOS / "pnn_Publico_08_12_2024.csv"
REGIONES = CATALOGOS / "Regiones.csv"

ARCHIVO_ENV = resolver_env()

TABLA = sql.SQL("wish.wish_portabilidad")
COLUMNAS_META = ["_archivo", "_hoja", "_fila_origen", "_layout"]

LOTE = 1000
TIMEOUT_MS = 300_000       # timeout por consulta (milisegundos): 5 min, el servidor a veces responde lento

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12,
}

COLUMNAS_FECHA = {"fecha", "fecha_activacion"}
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
    if valor is None:
        return None
    try:
        if not isinstance(valor, str) and pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(valor, (pd.Timestamp, datetime)):
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(valor, date):
        return valor.strftime("%Y-%m-%d")
    if isinstance(valor, bool):
        return "SI" if valor else "NO"

    s = str(valor)
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    s = "".join(ch for ch in s if ch >= " ").strip()
    if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
        return None
    # 5517066025.0 -> 5517066025
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _parse_fecha(valor):
    if valor is None:
        return None
    try:
        if not isinstance(valor, str) and pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(valor, (pd.Timestamp, datetime)):
        fecha = valor.date()
    elif isinstance(valor, date):
        fecha = valor
    else:
        s = str(valor).strip()
        if s == "" or s.upper() in {"NAN", "NONE", "NULL", "<NA>", "NAT"}:
            return None
        s = s.replace("a. m.", "").replace("p. m.", "").replace("T", " ").strip()
        try:
            if re.match(r"^\d{4}-\d{1,2}-\d{1,2}", s):
                p = s[:10].split("-")
                fecha = date(int(p[0]), int(p[1]), int(p[2]))
            elif re.match(r"^\d{1,2}[/-]\d{1,2}[/-]\d{4}", s):
                p = re.split(r"[/-]", s[:10])
                fecha = date(int(p[2]), int(p[1]), int(p[0]))
            else:
                return None
        except (ValueError, IndexError):
            return None

    texto = fecha.strftime("%Y-%m-%d")
    return None if texto in FECHAS_RELLENO else texto


def preparar_valor(columna, valor):
    if columna in COLUMNAS_FECHA:
        return _parse_fecha(valor)
    return limpiar_texto(valor)


def _nirserie(nir, serie):
    """Replica la formula M: NIR & primeros 3 de SERIE, recortado a 5 digitos."""
    def entero(valor):
        texto = limpiar_texto(valor)
        if texto is None:
            return ""
        try:
            return str(int(float(texto)))
        except ValueError:
            return texto

    clave = (entero(nir) + entero(serie)[:3])[:5]
    return int(clave) if clave.isdigit() else None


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
        application_name="WISH_PORTABILIDAD_SQL",
        options=f"-c statement_timeout={TIMEOUT_MS}",
    )


def cargar_diccionario(cur):
    cur.execute(
        "SELECT orden, columna_bd, encabezado_original "
        "FROM wish.wish_portabilidad_columnas ORDER BY orden"
    )
    filas = cur.fetchall()
    mapa, orden = {}, []
    for _orden, columna, encabezado in filas:
        orden.append(columna)
        if encabezado and encabezado.strip():
            mapa[_norm(encabezado)] = columna
    if not orden:
        raise RuntimeError("wish.wish_portabilidad_columnas esta vacia.")
    return mapa, orden


# ----------------------------------------------------------------------------
# Lectura de CSV
# ----------------------------------------------------------------------------

def leer_csv(ruta: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, [c for c in df.columns if c != ""]]
    df["_fila"] = range(2, len(df) + 2)
    df["_archivo"] = ruta.name
    df["_hoja"] = "csv"
    return df


def cargar_catalogos():
    """Devuelve (pnn: dict NIRSERIE->ESTADO, regiones: dict Estado->REGION)."""
    pnn = pd.read_csv(PNN, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    pnn.columns = pnn.columns.str.strip()

    lookup_pnn = {}
    if {"NIR", "SERIE", "ESTADO"}.issubset(pnn.columns):
        for nir, serie, estado in zip(pnn["NIR"], pnn["SERIE"], pnn["ESTADO"]):
            clave = _nirserie(nir, serie)
            estado = limpiar_texto(estado)
            # Power Query conserva la ULTIMA coincidencia cuando hay varias
            # filas con el mismo NIRSERIE (mismo prefijo en varios estados).
            if clave is not None and estado:
                lookup_pnn[clave] = estado

    reg = pd.read_csv(REGIONES, dtype=str, keep_default_na=False, encoding="latin1")
    reg.columns = reg.columns.str.strip()
    lookup_reg = {}
    if {"Estado", "REGION"}.issubset(reg.columns):
        for estado, region in zip(reg["Estado"], reg["REGION"]):
            estado = limpiar_texto(estado)
            region = limpiar_texto(region)
            if estado and region and estado not in lookup_reg:
                lookup_reg[estado] = region

    return lookup_pnn, lookup_reg


# ----------------------------------------------------------------------------
# Proceso M
# ----------------------------------------------------------------------------

def transformar(df_2026: pd.DataFrame, df_2025: pd.DataFrame, lookup_pnn, lookup_reg):
    columnas = list(dict.fromkeys(list(df_2026.columns) + list(df_2025.columns)))
    df = pd.concat(
        [df_2026.reindex(columns=columnas), df_2025.reindex(columns=columnas)],
        ignore_index=True,
    )

    # Fecha -> date, orden ascendente y primer registro por folio
    df["_fecha_dt"] = pd.to_datetime(df["Fecha"].map(_parse_fecha), errors="coerce")
    df = df.sort_values("_fecha_dt", ascending=True, na_position="first", kind="mergesort")
    # Power Query conserva la ULTIMA ocurrencia (el registro mas reciente)
    df = df.drop_duplicates(subset="FolioWish", keep="last").copy()

    # NumeroMes / Trimestre / Year
    mes_lower = df["Mes"].map(lambda v: (limpiar_texto(v) or "").lower())
    df["NumeroMes"] = mes_lower.map(MESES)
    df["Trimestre"] = df["_fecha_dt"].dt.quarter
    df["Year"] = df["_fecha_dt"].dt.year

    # First Characters = primeros 5 digitos del celular
    celular = df["NumeroCelular"].map(limpiar_texto).fillna("")
    df["First Characters"] = celular.str.slice(0, 5)

    # Cruce pnn
    claves = df["First Characters"].map(lambda v: int(v) if v.isdigit() else None)
    df[" ESTADO"] = claves.map(lookup_pnn)

    # Cruce regiones
    df["REGIONLADA"] = df[" ESTADO"].map(lambda v: lookup_reg.get(v) if v else None)

    # Region = RegionTelcel, salvo vacio / 0 -> REGIONLADA
    def _region(region_telcel, region_lada):
        rt = limpiar_texto(region_telcel)
        if rt is None or rt in {"", "0"}:
            return region_lada
        return rt

    df["Region"] = [
        _region(rt, rl) for rt, rl in zip(df["RegionTelcel"], df["REGIONLADA"])
    ]

    # Deduplicado por folio + estatus + fecha + celular
    df["NumeroCelular"] = df["NumeroCelular"].map(limpiar_texto)
    df["Fecha"] = df["_fecha_dt"].map(lambda v: v.strftime("%Y-%m-%d") if pd.notna(v) else None)
    df = df.drop_duplicates(
        subset=["FolioWish", "EstatusWish", "Fecha", "NumeroCelular"], keep="first"
    ).copy()

    # TrimestreMes (mes en minusculas)
    df["TrimestreMes"] = mes_lower.reindex(df.index).map(
        lambda m: "T1" if m in {"enero", "febrero", "marzo"}
        else "T2" if m in {"abril", "mayo", "junio"}
        else "T3" if m in {"julio", "agosto", "septiembre"}
        else "T4" if m in {"octubre", "noviembre", "diciembre"}
        else None
    )

    # Trimestre.1 (ojo: compara con mayuscula inicial, igual que en el query)
    df["Trimestre.1"] = df["Mes"].map(
        lambda v: "T1" if v in {"Enero", "Febrero", "Marzo"}
        else "T2" if v in {"Abril", "Mayo", "Junio"}
        else "T3" if v in {"Julio", "Agosto", "Septiembre"}
        else "T4" if v in {"Octubre", "Noviembre", "Diciembre"}
        else None
    )

    # LADAS = primeros 3 digitos
    df["LADAS"] = celular.reindex(df.index).str.slice(0, 3)

    # ICCID sin apostrofo inicial
    df["ICCID"] = df["ICCID"].map(
        lambda v: (limpiar_texto(v) or "").lstrip("'") or None
    )

    # Excluir regiones 1, 2 y 3
    df = df[~df["Region"].isin(["1", "2", "3"])]

    return df.reset_index(drop=True)


def construir_registros(df: pd.DataFrame, mapa, orden):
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
    """Define el _fila_origen definitivo y congela la fecha de ingreso.

    La tabla tiene el indice unico (_archivo, _fila_origen) y los CSV se
    regeneran a diario cambiando el orden de las filas. Por eso la llave real
    es (archivo, folio_wish): si el folio ya existe se reutiliza su
    _fila_origen (UPDATE en su lugar); si es nuevo se le asigna un numero
    libre.

    Ademas, para los folios ya cargados se conserva la 'fecha' original
    (la del dia en que se ingreso), de modo que la fecha no se recorra si el
    origen la cambia despues.

    Devuelve (registros, folios_nuevos, filas_reutilizadas).
    """
    if not registros:
        return registros, 0, 0

    cur.execute(
        "SELECT _archivo, folio_wish, _fila_origen, fecha FROM wish.wish_portabilidad"
    )
    existentes = {}
    usadas = {}
    for archivo, folio, fila, fecha in cur.fetchall():
        usadas.setdefault(archivo, set()).add(fila)
        if folio is not None and (archivo, folio) not in existentes:
            existentes[(archivo, folio)] = (fila, fecha)

    indice_folio = columnas.index("folio_wish")
    indice_fecha = columnas.index("fecha")

    nuevos = reutilizadas = fechas_fijadas = 0
    resultado = []
    for reg in registros:
        archivo, fila_origen = reg[-4], reg[-2]
        folio = reg[indice_folio]
        clave = (archivo, folio)

        if clave in existentes:
            fila_final, fecha_original = existentes[clave]
            reutilizadas += 1
            datos = list(reg)
            if fecha_original is not None and datos[indice_fecha] != fecha_original:
                datos[indice_fecha] = fecha_original
                fechas_fijadas += 1
            reg = tuple(datos)
        else:
            ocupadas = usadas.setdefault(archivo, set())
            fila_final = fila_origen
            if fila_final in ocupadas:
                fila_final = (max(ocupadas) if ocupadas else 0) + 1
                while fila_final in ocupadas:
                    fila_final += 1
            ocupadas.add(fila_final)
            existentes[clave] = (fila_final, reg[indice_fecha])
            nuevos += 1

        resultado.append(reg[:-2] + (fila_final,) + reg[-1:])

    return resultado, nuevos, reutilizadas, fechas_fijadas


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
        description="Carga wish.wish_portabilidad desde los CSV de CC2."
    )
    parser.add_argument("--dry-run", action="store_true", help="Lee y valida, no escribe.")
    args = parser.parse_args(argv)

    print("=" * 78)
    print("PORTABILIDAD -> wish.wish_portabilidad")
    print("=" * 78)

    for ruta in (ORIGEN_2026, ORIGEN_2025, PNN, REGIONES):
        if not ruta.exists():
            raise FileNotFoundError(f"No existe: {ruta}")
        print(f"  {ruta.name:<34} {ruta.stat().st_size / 1024 / 1024:>7.2f} MB")

    url = leer_url(ARCHIVO_ENV)
    conn = conectar(url)
    cur = conn.cursor()

    try:
        mapa, orden = cargar_diccionario(cur)
        print(f"\nDiccionario: {len(orden)} columnas.\n")

        print("Cargando catalogos...")
        lookup_pnn, lookup_reg = cargar_catalogos()
        print(f"  pnn NIRSERIE: {len(lookup_pnn):,} claves | Regiones: {len(lookup_reg)}")

        print("Leyendo CSV...")
        df_2026 = leer_csv(ORIGEN_2026)
        df_2025 = leer_csv(ORIGEN_2025)
        print(f"  Portabilidad.csv      {len(df_2026):>8,}")
        print(f"  Portabilidad2025.csv  {len(df_2025):>8,}")

        print("Aplicando proceso M...")
        df = transformar(df_2026, df_2025, lookup_pnn, lookup_reg)
        print(f"  filas finales: {len(df):,}")
        for nombre, total in df["_archivo"].value_counts().items():
            print(f"    {nombre:<24} {total:>8,}")
        print(f"  con ESTADO:      {df[' ESTADO'].notna().sum():,}")
        print(f"  con REGIONLADA:  {df['REGIONLADA'].notna().sum():,}")
        print(f"  por Region:      {df['Region'].value_counts().head(8).to_dict()}")

        columnas, registros, desconocidos = construir_registros(df, mapa, orden)
        print(f"  columnas enviadas: {len(columnas)}")
        if desconocidos:
            print(f"  AVISO columnas sin mapeo: {desconocidos}")

        # La llave real es (archivo, folio_wish): se conserva el _fila_origen
        # y la fecha de ingreso de los folios ya cargados.
        registros, folios_nuevos, filas_reutilizadas, fechas_fijadas = reasignar_filas(
            cur, columnas, registros
        )
        print(f"  folios nuevos: {folios_nuevos:,} | "
              f"filas reutilizadas: {filas_reutilizadas:,} | "
              f"fechas conservadas: {fechas_fijadas:,}")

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
            "SELECT _archivo, count(*) FROM wish.wish_portabilidad GROUP BY 1 ORDER BY 1"
        )
        print("\nTotales en wish.wish_portabilidad:")
        for archivo, total in cur.fetchall():
            print(f"  {archivo:<24} {total:>8,}")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
