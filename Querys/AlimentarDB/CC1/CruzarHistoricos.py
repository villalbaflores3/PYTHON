from pathlib import Path
import re
import sys
import difflib
import os
import pandas as pd


_UP = Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE    = Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                   str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"


WISH_DIR  = ONEDRIVE / "REPORTE" / "WISH" / "WISHPOS"
CC1_DIR   = ONEDRIVE / "CC1"
HIST_DIR  = LOCAL_CELEX / "HISTORICO - Documentos" / "CC1" / "Archivos"
HIST_DIR  = LOCAL_CELEX / "HISTORICO - Documentos" / "CC1" / "Archivos"

OUT_FINAL = str(ONEDRIVE / "REPORTE" / "WISHPOS_CONCENTRADO_CRUCES.xlsx")
OUT_FILE = WISH_DIR / "WISHPOS_CONCENTRADO_CRUCES.xlsx"





def normalizar_telefono(valor):
    if pd.isna(valor):
        return ""

    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]

    digitos = re.sub(r"\D+", "", texto)
    if len(digitos) > 10:
        digitos = digitos[-10:]

    return digitos


def tiene_dato(valor):
    if pd.isna(valor):
        return False

    texto = str(valor).strip()
    return texto != "" and texto.lower() not in {"nan", "none", "nat"}


def unir_unicos(serie):
    valores = []
    vistos = set()

    for valor in serie:
        if not tiene_dato(valor):
            continue

        texto = str(valor).strip()
        if texto.endswith(".0"):
            texto = texto[:-2]

        if texto not in vistos:
            vistos.add(texto)
            valores.append(texto)

    return "; ".join(valores)


def _buscar_fila_encabezado(vista, columnas_esperadas):
    """Recorre las primeras filas de `vista` (sin encabezado) y devuelve el
    indice de la que mas coincide con `columnas_esperadas`. None si ninguna coincide."""

    def limpiar(valor):
        return re.sub(r"[^a-z0-9]+", "", str(valor).casefold())

    esperadas_norm = {limpiar(c) for c in columnas_esperadas}

    mejor_fila = None
    mejor_coincidencias = 0
    for i in range(len(vista)):
        celdas_norm = {limpiar(v) for v in vista.iloc[i] if pd.notna(v)}
        coincidencias = len(esperadas_norm & celdas_norm)
        if coincidencias > mejor_coincidencias:
            mejor_coincidencias = coincidencias
            mejor_fila = i

    if mejor_coincidencias == 0:
        return None
    return mejor_fila


def _detectar_fila_encabezado_excel(ruta, columnas_esperadas, max_filas=10):
    vista = pd.read_excel(ruta, dtype=str, header=None, nrows=max_filas)
    return _buscar_fila_encabezado(vista, columnas_esperadas)


def _detectar_fila_encabezado_csv(ruta, columnas_esperadas, max_filas=10):
    try:
        vista = pd.read_csv(
            ruta, dtype=str, header=None, nrows=max_filas,
            encoding="utf-8-sig", low_memory=False,
        )
    except UnicodeDecodeError:
        vista = pd.read_csv(
            ruta, dtype=str, header=None, nrows=max_filas,
            encoding="latin1", low_memory=False,
        )
    return _buscar_fila_encabezado(vista, columnas_esperadas)


def leer_tabla(ruta, usecols=None, columnas_esperadas=None):
    extension = ruta.suffix.lower()

    if extension in {".xlsx", ".xlsm", ".xls"}:
        header = 0
        if columnas_esperadas:
            fila_detectada = _detectar_fila_encabezado_excel(ruta, columnas_esperadas)
            if fila_detectada is not None:
                header = fila_detectada
        if header != 0:
            print(f"Aviso: {ruta.name} tiene el encabezado real en la fila {header + 1}, se ajusta la lectura")
        return pd.read_excel(ruta, dtype=str, usecols=usecols, header=header)

    if extension == ".csv":
        header = 0
        if columnas_esperadas:
            fila_detectada = _detectar_fila_encabezado_csv(ruta, columnas_esperadas)
            if fila_detectada is not None:
                header = fila_detectada
        if header != 0:
            print(f"Aviso: {ruta.name} tiene el encabezado real en la fila {header + 1}, se ajusta la lectura")

        try:
            return pd.read_csv(
                ruta,
                dtype=str,
                encoding="utf-8-sig",
                usecols=usecols,
                low_memory=False,
                header=header,
            )
        except UnicodeDecodeError:
            return pd.read_csv(
                ruta,
                dtype=str,
                encoding="latin1",
                usecols=usecols,
                low_memory=False,
                header=header,
            )

    raise ValueError(f"Formato no soportado: {ruta}")


def resolver_columna(df, columna_buscada):
    def limpiar(nombre):
        return re.sub(r"[^a-z0-9]+", "", str(nombre).casefold())

    columnas_limpias = {limpiar(col): col for col in df.columns}
    llave = limpiar(columna_buscada)

    if llave in columnas_limpias:
        return columnas_limpias[llave]

    # Fallback para encabezados con problemas de acentos, por ejemplo NUMERO/NÚMERO.
    if llave in {"numero", "nmero"}:
        for col in df.columns:
            col_limpia = limpiar(col)
            if col_limpia in {"numero", "nmero"} or (
                col_limpia.startswith("n") and "mero" in col_limpia
            ):
                return col

    raise KeyError(
        f"No se encontro la columna {columna_buscada!r}. "
        f"Columnas disponibles: {list(df.columns)}"
    )


def crear_lookup(ruta, columna_telefono, columnas_valor, prefijo):
    tabla = leer_tabla(ruta)
    telefono_real = resolver_columna(tabla, columna_telefono)

    # Incluir cualquier columna cuyo encabezado contenga 'movimiento' (insensible a mayúsculas)
    mov_cols = [c for c in tabla.columns if "movimiento" in str(c).lower()]

    columnas_seleccionadas = [telefono_real]
    columnas_reales_valor = []

    # Construir la lista de columnas buscadas: las solicitadas + las encontradas que contienen 'movimiento'
    columnas_a_buscar = list(columnas_valor) + mov_cols

    for columna in columnas_a_buscar:
        columna_real = resolver_columna(tabla, columna)
        columnas_reales_valor.append((columna, columna_real))
        columnas_seleccionadas.append(columna_real)

    df = tabla[columnas_seleccionadas].copy()
    df["_phone_key"] = df[telefono_real].map(normalizar_telefono)
    df = df[df["_phone_key"] != ""]

    renombrar = {
        columna_real: f"{prefijo}_{columna_solicitada}"
        for columna_solicitada, columna_real in columnas_reales_valor
    }
    df = df.rename(columns=renombrar)

    columnas_salida = list(renombrar.values())
    lookup = df.groupby("_phone_key", as_index=False)[columnas_salida].agg(unir_unicos)

    return lookup, columnas_salida


def normalizar_texto(valor):
    import unicodedata

    if pd.isna(valor):
        return ""

    texto = str(valor).strip()
    # remove trailing .0 from Excel floats
    if texto.endswith(".0"):
        texto = texto[:-2]

    # normalize unicode (remove accents)
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))

    # keep letters and numbers and spaces only
    texto = re.sub(r"[^\w\s]+", " ", texto, flags=re.U)
    texto = re.sub(r"\s+", " ", texto)
    return texto.casefold().strip()


def crear_lookup_vendedor(ruta, columna_vendedor, columna_area, prefijo):
    # Intentar leer la tabla; algunos archivos tienen encabezados desplazados.
    extension = ruta.suffix.lower()
    tabla = None
    if extension in {".xlsx", ".xlsm", ".xls"}:
        # probar distintos encabezados posibles en la hoja 'EJECUTIVOS'
        for header in [0, 1, 2, 3]:
            try:
                tabla = pd.read_excel(ruta, sheet_name="EJECUTIVOS", dtype=str, header=header)
                if len(tabla.columns) > 0:
                    break
            except ValueError:
                # hoja no encontrada o problema con sheet_name
                tabla = None
            except Exception:
                tabla = None
        if tabla is None:
            # fallback: leer cualquier hoja disponible
            tabla = leer_tabla(ruta)
    else:
        tabla = leer_tabla(ruta)

    # intentar resolver columnas; si no existen, buscar por substring (ej. 'wish' / 'area')
    try:
        vendedor_real = resolver_columna(tabla, columna_vendedor)
    except KeyError:
        candidatos = [c for c in tabla.columns if "wish" in str(c).casefold()]
        if candidatos:
            vendedor_real = candidatos[0]
        else:
            raise

    try:
        area_real = resolver_columna(tabla, columna_area)
    except KeyError:
        candidatos = [c for c in tabla.columns if "area" in str(c).casefold()]
        if candidatos:
            area_real = candidatos[0]
        else:
            raise

    df = tabla[[vendedor_real, area_real]].copy()
    df["_vendor_key"] = df[vendedor_real].map(normalizar_texto)
    df = df[df["_vendor_key"] != ""]

    renombrar = {area_real: f"{prefijo}_Area"}
    df = df.rename(columns=renombrar)

    salida_col = list(renombrar.values())[0]
    lookup = df.groupby("_vendor_key", as_index=False)[salida_col].agg(unir_unicos)

    return lookup, [salida_col]


def fuzzy_fill_area(principal, lookup, vendor_key_col, area_col, threshold=0.8):
    from difflib import SequenceMatcher

    if vendor_key_col not in principal.columns:
        return 0

    if "_vendor_key" not in lookup.columns:
        return 0

    keys_lookup = list(lookup["_vendor_key"])
    mapa = dict(zip(lookup["_vendor_key"], lookup[area_col]))

    filled = 0
    faltantes_idx = principal[principal[area_col].isna()].index
    for idx in faltantes_idx:
        vkey = principal.at[idx, vendor_key_col]
        if not vkey:
            continue
        best = None
        best_score = 0.0
        for k in keys_lookup:
            # quick length check to skip unlikely matches
            if abs(len(k) - len(vkey)) > max(8, len(vkey) * 0.5):
                continue
            score = SequenceMatcher(None, vkey, k).ratio()
            if score > best_score:
                best_score = score
                best = k
        if best_score >= threshold and best in mapa:
            principal.at[idx, area_col] = mapa[best]
            filled += 1

    return filled


COLUMNAS_WISHPOS_ESPERADAS = ["FolioWish", "NumeroCelular", "EstatusWish", "DivisionWish", "Fecha"]


def concentrar_wishpos():
    archivos = sorted(
        ruta
        for ruta in WISH_DIR.iterdir()
        if ruta.is_file()
        and ruta.suffix.lower() in {".csv", ".xlsx", ".xlsm", ".xls"}
        and not ruta.name.startswith("~$")
        and ruta.name != OUT_FILE.name
    )

    if not archivos:
        raise FileNotFoundError(f"No encontre CSV/XLSX en {WISH_DIR}")

    partes = []
    errores = []

    for ruta in archivos:
        try:
            df = leer_tabla(ruta, columnas_esperadas=COLUMNAS_WISHPOS_ESPERADAS)
            df["Archivo_Origen_WISHPOS"] = ruta.name
            partes.append(df)
            print(f"OK principal: {ruta.name} filas={len(df):,}")
        except Exception as exc:
            errores.append((ruta.name, repr(exc)))
            print(f"ERROR principal: {ruta.name}: {exc}", file=sys.stderr)

    if not partes:
        raise RuntimeError("No se pudo leer ningun archivo principal WISHPOS.")

    return pd.concat(partes, ignore_index=True, sort=False), errores


def main():
    principal, errores = concentrar_wishpos()
    numero_celular = resolver_columna(principal, "NumeroCelular")
    principal["_phone_key"] = principal[numero_celular].map(normalizar_telefono)

    print(f"Concentrado principal filas={len(principal):,}")

    fuentes = [
        (
            CC1_DIR / "Reporte Gral. Marcaciones Data 2026.xlsx",
            "telefono1",
            ["Folio cita", "login", "motivo1"],
            "Marcaciones",
        ),
        (
            CC1_DIR / "CONCENTRADO_GENERAL.xlsx",
            "TELEFONO 2",
            ["Folio Cita", "Movimiento"],
            "ConcentradoGeneral",
        ),
        (
            HIST_DIR / "Bases Gral. Liver. Recovery 2026.csv",
            "TELEFONO 2",
            ["Folio Cita"],
            "Recovery",
        ),
        (
            HIST_DIR / "Bases Gral. Liver. Reno 2026.csv",
            "NÚMERO",
            ["FOLIO WISH", "Folio Cita"],
            "Reno",
        ),
        (
            HIST_DIR / "Bases Gral. Liver. TD prepago 2026.csv",
            "NÚMERO",
            ["Folio Cita", "FOLIO WISH"],
            "TDPrepago",
        ),
        (
            HIST_DIR / "Bases Gral. Liver. Smart Prepago 2026.csv",
            "NÚMERO",
            ["Folio Cita", "FOLIO WISH"],
            "SmartPrepago",
        ),
    ]

    columnas_venta = []

    for ruta, columna_telefono, columnas_valor, prefijo in fuentes:
        lookup, columnas_salida = crear_lookup(
            ruta, columna_telefono, columnas_valor, prefijo
        )
        principal = principal.merge(lookup, on="_phone_key", how="left")
        columnas_venta.extend(columnas_salida)

        filas_con_dato = principal[columnas_salida].notna().any(axis=1).sum()
        print(
            f"Cruce {prefijo}: telefonos={len(lookup):,}, "
            f"filas con dato={filas_con_dato:,}"
        )

    columnas_folio = [
        col
        for col in columnas_venta
        if "folio cita" in col.casefold() or "folio wish" in col.casefold()
    ]

    principal["Venta"] = principal[columnas_folio].apply(
        lambda fila: int(any(tiene_dato(valor) for valor in fila)),
        axis=1,
    )
    principal = principal.drop(columns=["_phone_key"])

    # Cruce adicional: obtener `Area` desde Call Center CC2 por vendedor
    try:
        cc2_path = LOCAL_CELEX / "CC MASIVO - CC MASIVO" / "Call Center CC2.xlsx"
        lookup_v, cols_v = crear_lookup_vendedor(cc2_path, "WISH", "Area", "CC2")

        # Determinar columnas de vendedor en el principal (puede aparecer en cualquiera)
        col_nv = None
        try:
            col_nv = resolver_columna(principal, "Nombre Vendedor")
        except KeyError:
            col_nv = None

        col_cv = None
        try:
            col_cv = resolver_columna(principal, "CC Visita Asesor")
        except KeyError:
            col_cv = None

        if col_nv is None and col_cv is None:
            print("Aviso: no se encontraron columnas de vendedor en el principal; no se cruza CC2")
        else:
            principal["_vendor_raw"] = ""
            if col_nv:
                principal["_vendor_raw"] = principal[col_nv].fillna("").astype(str)
            if col_cv:
                principal["_vendor_raw"] = principal["_vendor_raw"].where(
                    principal["_vendor_raw"].str.strip() != "", principal[col_cv].fillna("").astype(str)
                )

            principal["_vendor_key"] = principal["_vendor_raw"].map(normalizar_texto)

            principal = principal.merge(lookup_v, left_on="_vendor_key", right_on="_vendor_key", how="left")

            # Rellenar Area faltantes usando mapeo directo y fallback por substring
            if cols_v:
                area_col = cols_v[0]
                # mapping directo
                mapa = dict(zip(lookup_v["_vendor_key"], lookup_v[area_col]))
                principal[area_col] = principal[area_col].fillna(principal["_vendor_key"].map(mapa))

                # fallback: intentar substring matching para claves que siguen vacias
                faltantes = principal[area_col].isna()
                if faltantes.any():
                    keys_lookup = list(mapa.keys())
                    for idx in principal[faltantes].index:
                        vkey = principal.at[idx, "_vendor_key"]
                        if not vkey:
                            continue
                        # buscar primer candidate donde vkey sea substring o viceversa
                        found = None
                        for k in keys_lookup:
                            if vkey in k or k in vkey:
                                found = mapa.get(k)
                                break
                        if found:
                            principal.at[idx, area_col] = found

                # Fuzzy matching fallback para aumentar empates
                faltantes = principal[area_col].isna()
                if faltantes.any():
                    filled = fuzzy_fill_area(principal, lookup_v, "_vendor_key", area_col, threshold=0.82)
                    print(f"Fuzzy fill CC2: filas rellenadas={filled}")

                filas_area = principal[area_col].notna().sum()
            else:
                filas_area = 0

            print(f"Cruce CC2: vendedores en lookup={len(lookup_v):,}, filas con Area={filas_area:,}")
            principal = principal.drop(columns=["_vendor_raw", "_vendor_key"])
    except Exception as exc:
        print(f"ERROR cruzando CC2: {exc}", file=sys.stderr)

    with pd.ExcelWriter(OUT_FINAL, engine="openpyxl") as writer:
        principal.to_excel(writer, sheet_name="Concentrado_Cruces", index=False)

        resumen = pd.DataFrame(
            {
                "Metrica": [
                    "Archivos WISHPOS leidos",
                    "Filas concentradas",
                    "Ventas marcadas",
                    "Errores lectura WISHPOS",
                ],
                "Valor": [
                    len(set(principal["Archivo_Origen_WISHPOS"])),
                    len(principal),
                    int(principal["Venta"].sum()),
                    len(errores),
                ],
            }
        )
        resumen.to_excel(writer, sheet_name="Resumen", index=False)

        if errores:
            pd.DataFrame(errores, columns=["Archivo", "Error"]).to_excel(
                writer, sheet_name="Errores", index=False
            )

    print(f"SALIDA: {OUT_FILE}")
    print(f"Venta=1: {int(principal['Venta'].sum()):,} / {len(principal):,}")

    if errores:
        print("Advertencia: hubo archivos WISHPOS no leidos:")
        for archivo, error in errores:
            print(f" - {archivo}: {error}")


if __name__ == "__main__":
    main()
