from pathlib import Path
import re
import sys

import pandas as pd
import unicodedata


WISH_DIR = Path(
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\WISH\WISHPOS"
)
CC1_DIR = Path(
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\CC1"
)
HIST_DIR = Path(
    r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC1\Archivos"
)
VENTAS_CON_VENDEDOR_FILE = Path(
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\Ventas_Con_Vendedor.xlsx"
)
OUT_FILE = Path(
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\WISHPOS_CONCENTRADO_CRUCES.xlsx"
)

DIVISIONES_PERMITIDAS = {"CONTACT CENTER", "LIVERPOOL"}

COLUMNAS_WISHPOS = [
    "FolioWish",
    "EstatusWish",
    "DivisionWish",
    "Region",
    "SucursalWish",
    "Mes",
    "Marca",
    "Modelo",
    "Estatus Activacion",
    "TipoActivacion",
    "IMEI",
    "Nombre Vendedor",
    "PlanDescr",
    "NumeroCelular",
    "ICCID",
    "Nombre Cliente",
    "Fecha Activacion",
    "Fecha Corte Diario",
    "CC Visita Asesor",
]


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


def leer_tabla(ruta, usecols=None):
    extension = ruta.suffix.lower()

    if extension in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(ruta, dtype=str, usecols=usecols)

    if extension == ".csv":
        try:
            return pd.read_csv(
                ruta,
                dtype=str,
                encoding="utf-8-sig",
                usecols=usecols,
                low_memory=False,
            )
        except UnicodeDecodeError:
            return pd.read_csv(
                ruta,
                dtype=str,
                encoding="latin1",
                usecols=usecols,
                low_memory=False,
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

    columnas_seleccionadas = [telefono_real]
    columnas_reales_valor = []

    for columna in columnas_valor:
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
            df = leer_tabla(ruta)
            df["Archivo_Origen_WISHPOS"] = ruta.name
            partes.append(df)
            print(f"OK principal: {ruta.name} filas={len(df):,}")
        except Exception as exc:
            errores.append((ruta.name, repr(exc)))
            print(f"ERROR principal: {ruta.name}: {exc}", file=sys.stderr)

    if not partes:
        raise RuntimeError("No se pudo leer ningun archivo principal WISHPOS.")

    return pd.concat(partes, ignore_index=True, sort=False), errores, len(partes)


def filtrar_divisiones(principal):
    division_col = resolver_columna(principal, "DivisionWish")
    antes = len(principal)
    mascara = (
        principal[division_col]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
        .isin(DIVISIONES_PERMITIDAS)
    )
    principal = principal[mascara].copy()
    print(f"Filtro DivisionWish: {len(principal):,} / {antes:,} filas")
    return principal, antes - len(principal)


def excluir_ventas_con_vendedor(principal):
    ventas = leer_tabla(VENTAS_CON_VENDEDOR_FILE)
    numero_ventas = resolver_columna(ventas, "NumeroCelular")
    telefonos_ventas = {
        telefono
        for telefono in ventas[numero_ventas].map(normalizar_telefono)
        if telefono
    }

    antes = len(principal)
    principal = principal[~principal["_phone_key"].isin(telefonos_ventas)].copy()
    excluidas = antes - len(principal)
    print(
        f"Exclusion Ventas_Con_Vendedor: {excluidas:,} filas quitadas; "
        f"quedan {len(principal):,}"
    )
    return principal, excluidas


def seleccionar_columnas_salida(principal, columnas_cruzadas):
    columnas_base_reales = []
    for columna in COLUMNAS_WISHPOS:
        columnas_base_reales.append(resolver_columna(principal, columna))

    columnas_finales = columnas_base_reales + columnas_cruzadas + ["Venta"]
    return principal[columnas_finales].copy()


def main():
    principal, errores, archivos_leidos = concentrar_wishpos()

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

    # --- Nuevo cruce: CC Visita Asesor contra lista de EJECUTIVOS (WISH -> Area) ---
    try:
        CC2_EJECUTIVOS = Path(r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\Call Center CC2.xlsx")
        if CC2_EJECUTIVOS.exists():
            # Leer hoja específica 'EJECUTIVOS' (WISH columna está en esta hoja)
            try:
                tabla_ej = pd.read_excel(CC2_EJECUTIVOS, sheet_name="EJECUTIVOS", dtype=str)
            except Exception:
                # Fallback a la función genérica si hay algún problema
                tabla_ej = leer_tabla(CC2_EJECUTIVOS)
            # Resolver columnas (try robust lookup for WISH and Area)
            cols_ej = [c for c in tabla_ej.columns]
            print(f"EJECUTIVOS sheet columns: {cols_ej}")
            # Try resolver_columna, but fallback to fuzzy match
            try:
                wish_col = resolver_columna(tabla_ej, "WISH")
            except Exception:
                wish_candidates = [c for c in tabla_ej.columns if "wish" in str(c).casefold()]
                wish_col = wish_candidates[0] if wish_candidates else None

            try:
                area_col = resolver_columna(tabla_ej, "Area")
            except Exception:
                area_candidates = [c for c in tabla_ej.columns if "area" in str(c).casefold()]
                area_col = area_candidates[0] if area_candidates else None

            if not wish_col:
                print("No se pudo encontrar columna 'WISH' en hoja EJECUTIVOS; omitiendo este cruce.")
            else:
                # Extraer sólo dígitos de WISH y crear versión numérica para cruces
                tabla_ej["WISH_raw"] = tabla_ej[wish_col].astype(str)
                tabla_ej["_wish_key_digits"] = tabla_ej["WISH_raw"].str.replace(r"\D+", "", regex=True)
                tabla_ej["_wish_key_digits"] = tabla_ej["_wish_key_digits"].replace("", pd.NA)
                tabla_ej["_wish_key_num"] = pd.to_numeric(tabla_ej["_wish_key_digits"], errors="coerce")

                if area_col:
                    lookup_ej = (
                        tabla_ej.groupby("_wish_key_digits", as_index=False)[area_col]
                        .agg(unir_unicos)
                        .rename(columns={area_col: "EJECUTIVOS_Area"})
                    )
                    lookup_ej["_wish_key_num"] = pd.to_numeric(lookup_ej["_wish_key_digits"], errors="coerce")
                else:
                    # If no area column, create empty lookup to avoid crashes; we'll still support WISH->Nombre mapping later
                    lookup_ej = tabla_ej[["_wish_key_digits"]].drop_duplicates().copy()
                    lookup_ej["EJECUTIVOS_Area"] = pd.NA
                    lookup_ej["_wish_key_num"] = pd.to_numeric(lookup_ej["_wish_key_digits"], errors="coerce")

                # Crear columna de dígitos y versión numérica en el principal
                try:
                    cc_col = resolver_columna(principal, "CC Visita Asesor")
                except Exception:
                    cc_col = None
                if cc_col:
                    principal["_cc_asesor_digits"] = principal[cc_col].astype(str).str.replace(r"\D+", "", regex=True)
                    principal["_cc_asesor_digits"] = principal["_cc_asesor_digits"].replace("", pd.NA)
                    principal["_cc_asesor_num"] = pd.to_numeric(principal["_cc_asesor_digits"], errors="coerce")

                    # 1) Merge por clave numérica cuando exista
                    principal = principal.merge(
                        lookup_ej[["_wish_key_num", "EJECUTIVOS_Area"]],
                        left_on="_cc_asesor_num",
                        right_on="_wish_key_num",
                        how="left",
                    )

                    # 2) Para filas sin match, fallback a merge por dígitos-string
                    if "EJECUTIVOS_Area" in principal.columns:
                        missing_mask = principal["EJECUTIVOS_Area"].isna()
                    else:
                        missing_mask = pd.Series([True] * len(principal), index=principal.index)
                    if missing_mask.any():
                        temp = principal[missing_mask].merge(
                            lookup_ej[["_wish_key_digits", "EJECUTIVOS_Area"]],
                            left_on="_cc_asesor_digits",
                            right_on="_wish_key_digits",
                            how="left",
                        )
                        if "EJECUTIVOS_Area" in temp.columns:
                            principal.loc[missing_mask, "EJECUTIVOS_Area"] = temp["EJECUTIVOS_Area"].values

            # Registrar el nuevo campo en columnas cruzadas para salida
            columnas_venta.append("EJECUTIVOS_Area")
            ej_count = principal['EJECUTIVOS_Area'].notna().sum() if 'EJECUTIVOS_Area' in principal.columns else 0
            print(f"Cruce EJECUTIVOS: claves={len(lookup_ej):,}, filas con Area={ej_count:,}")
            # --- Adicional: cruzar WISH (vendedor) con `Nombre Vendedor` del principal ---
            try:
                def _norm_name(x):
                    if pd.isna(x):
                        return ""
                    s = str(x).strip().upper()
                    s = unicodedata.normalize("NFKD", s)
                    s = "".join(c for c in s if not unicodedata.combining(c))
                    s = re.sub(r"\s+", " ", s)
                    return s

                # Crear mapeo desde WISH (vendedor) a Area (si existe columna Area)
                tabla_ej["_wish_name_norm"] = tabla_ej[wish_col].map(_norm_name)
                if area_col:
                    mapping_area = (
                        tabla_ej.groupby("_wish_name_norm", as_index=False)[area_col]
                        .agg(unir_unicos)
                        .set_index("_wish_name_norm")[area_col]
                    )
                else:
                    mapping_area = pd.Series(dtype=object)

                # Normalizar columna Nombre Vendedor en principal y mapear
                try:
                    nombre_col = resolver_columna(principal, "Nombre Vendedor")
                except Exception:
                    nombre_col = None
                if nombre_col:
                    principal["_nombre_v_norm"] = principal[nombre_col].map(_norm_name)
                    principal["_area_from_vendedor"] = principal["_nombre_v_norm"].map(mapping_area)
                else:
                    principal["_nombre_v_norm"] = ""
                    principal["_area_from_vendedor"] = pd.NA

                # Rellenar EJECUTIVOS_Area si aún no existe usando el cruce por vendedor
                if "EJECUTIVOS_Area" in principal.columns:
                    principal["EJECUTIVOS_Area"] = principal["EJECUTIVOS_Area"].fillna(principal["_area_from_vendedor"])
                else:
                    principal["EJECUTIVOS_Area"] = principal["_area_from_vendedor"]

                # Si hay match de area por vendedor o por CC Visita Asesor, marcar Venta=1
                principal.loc[principal["EJECUTIVOS_Area"].notna() & (principal["EJECUTIVOS_Area"] != ""), "Venta"] = 1

            except Exception as e:
                print(f"Error al cruzar WISH->Nombre Vendedor: {e}")
        else:
            print(f"Advertencia: no existe archivo EJECUTIVOS: {CC2_EJECUTIVOS}")
    except Exception as exc:
        print(f"Error al procesar cruce EJECUTIVOS: {exc}")

    columnas_folio = [
        col
        for col in columnas_venta
        if "folio cita" in col.casefold() or "folio wish" in col.casefold()
    ]

    principal["Venta"] = principal[columnas_folio].apply(
        lambda fila: int(any(tiene_dato(valor) for valor in fila)),
        axis=1,
    )

    # Si hubo match con EJECUTIVOS (EJECUTIVOS_Area), marcar Venta=1
    if "EJECUTIVOS_Area" in principal.columns:
        principal.loc[principal["EJECUTIVOS_Area"].notna() & (principal["EJECUTIVOS_Area"] != ""), "Venta"] = 1

    # --- Cruce adicional: Comisiones Contact Center 2026.xlsx por teléfono -> extraer FOLIO WISH ---
    try:
        COMIS_CANDIDATES = [
            Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\CC\Comisiones Contact Center 2026.xlsx"),
            Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\CC1\Comisiones Contact Center 2026.xlsx"),
            Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\CC1/Comisiones Contact Center 2026.xlsx"),
        ]

        tablas = []
        for p in COMIS_CANDIDATES:
            if p.exists():
                try:
                    tablas.append(pd.read_excel(p, dtype=str))
                    print(f"Lectura Comisiones OK: {p}")
                except Exception:
                    try:
                        tablas.append(leer_tabla(p))
                        print(f"Lectura Comisiones (fallback) OK: {p}")
                    except Exception as e:
                        print(f"No se pudo leer Comisiones {p}: {e}")

        if tablas:
            tabla_com = pd.concat(tablas, ignore_index=True, sort=False)
            tel_col = resolver_columna(tabla_com, "TELÉFONO")
            folio_col = resolver_columna(tabla_com, "FOLIO WISH")

            # Extraer dígitos y versión numérica en comisiones
            tabla_com["_phone_digits"] = tabla_com[tel_col].astype(str).str.replace(r"\D+", "", regex=True)
            tabla_com["_phone_digits"] = tabla_com["_phone_digits"].replace("", pd.NA)
            tabla_com["_phone_num"] = pd.to_numeric(tabla_com["_phone_digits"], errors="coerce")

            lookup_com = (
                tabla_com.groupby("_phone_digits", as_index=False)[folio_col]
                .agg(unir_unicos)
                .rename(columns={folio_col: "Comisiones_FOLIO_WISH"})
            )
            lookup_com["_phone_num"] = pd.to_numeric(lookup_com["_phone_digits"], errors="coerce")

            # Preparar claves en principal
            num_col = resolver_columna(principal, "NumeroCelular")
            principal["_phone_digits"] = principal[num_col].astype(str).str.replace(r"\D+", "", regex=True)
            principal["_phone_digits"] = principal["_phone_digits"].replace("", pd.NA)
            principal["_phone_num"] = pd.to_numeric(principal["_phone_digits"], errors="coerce")

            # Merge por clave numérica primero
            principal = principal.merge(
                lookup_com[["_phone_num", "Comisiones_FOLIO_WISH"]],
                left_on="_phone_num",
                right_on="_phone_num",
                how="left",
            )

            # Si quedan filas sin folio, intentar emparejar por sufijos (últimos 10,9,8,7 dígitos)
            # Preparar sufijos en lookup_com
            for n in (10, 9, 8, 7):
                suf = f"suf{n}"
                lookup_com[suf] = lookup_com["_phone_digits"].astype(str).str[-n:]

            # Preparar sufijos en principal
            for n in (10, 9, 8, 7):
                suf = f"suf{n}"
                principal[suf] = principal["_phone_digits"].astype(str).str[-n:]

            # Para cada longitud, crear mapping y rellenar donde falte
            missing_mask_c = principal["Comisiones_FOLIO_WISH"].isna()
            for n in (10, 9, 8, 7):
                if not missing_mask_c.any():
                    break
                suf = f"suf{n}"
                temp_lookup = lookup_com[[suf, "Comisiones_FOLIO_WISH"]].dropna(subset=[suf])
                if temp_lookup.empty:
                    continue
                mapping = temp_lookup.drop_duplicates(subset=[suf]).set_index(suf)["Comisiones_FOLIO_WISH"].to_dict()
                indices = principal[missing_mask_c].index
                vals = principal.loc[indices, suf].map(mapping)
                principal.loc[indices, "Comisiones_FOLIO_WISH"] = principal.loc[indices, "Comisiones_FOLIO_WISH"].fillna(vals)
                missing_mask_c = principal["Comisiones_FOLIO_WISH"].isna()

            columnas_venta.append("Comisiones_FOLIO_WISH")

            filas_con_folio = principal["Comisiones_FOLIO_WISH"].notna().sum()
            print(f"Cruce Comisiones: claves={len(lookup_com):,}, filas con folio={filas_con_folio:,}")

            # Marcar Venta=1 si se encontró folio válido
            principal.loc[principal["Comisiones_FOLIO_WISH"].notna() & (principal["Comisiones_FOLIO_WISH"] != ""), "Venta"] = 1
        else:
            print("Advertencia: no se encontró ninguno de los archivos de Comisiones candidatos.")
    except Exception as exc:
        print(f"Error al procesar cruce Comisiones: {exc}")

    # No aplicar exclusiones/filtrados: mantenemos todos los cruces
    principal = principal.drop(columns=["_phone_key"], errors="ignore")
    principal = seleccionar_columnas_salida(principal, columnas_venta)

    # Limpiar columnas auxiliares internas si aún existen
    aux_cols = [
        "_cc_asesor_key",
        "_cc_asesor_digits",
        "_cc_asesor_num",
        "_wish_key",
        "_wish_key_digits",
        "_wish_key_num",
        "WISH_raw",
        "_nombre_v_norm",
        "_area_from_vendedor",
        "_phone_key",
        "_phone_digits",
        "_phone_num",
        "_phone",
        "suf10",
        "suf9",
        "suf8",
        "suf7",
    ]
    for aux_col in aux_cols:
        if aux_col in principal.columns:
            principal.drop(columns=[aux_col], inplace=True, errors='ignore')

    with pd.ExcelWriter(OUT_FILE, engine="openpyxl") as writer:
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
                    archivos_leidos,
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
