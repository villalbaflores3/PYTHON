import os
import re
from pathlib import Path
import pandas as pd

BASE_DIR = Path(r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\BASES ORIGINALES\analisis")
ACTIVACIONES_FILE = Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\DRIVE\ACTIVACIONES.XLSX")
OUTPUT_DIR = Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE")

RE_DIGITS = re.compile(r"\D+")

SOURCE_COLUMNS = [
    "linea",
    "FechaQuincena",
    "descripcion_plan",
    "marca_actual",
    "modelo_actual",
    "SegmentoVENCE",
    "gb_incluidos",
    "SegmentoRepetido",
    "tipo_de_pago",
]
ACTIVACIONES_COLUMNS = ["NumeroCelular", "Plan", "FolioWish", "Fecha", "Estatus_Activacion"]


def normalize_phone(value):
    if pd.isna(value):
        return ""
    text = str(value)
    digits = RE_DIGITS.sub("", text)
    if digits.startswith("52") and len(digits) > 10:
        digits = digits[2:]
    return digits[-10:]


def classify_plan(name: str):
    """Clasifica un nombre de plan en una etiqueta y devuelve un rank numérico para comparar.

    Reglas (heurísticas):
    - Contiene 'VIP' -> 'VIP' (rank 100)
    - Contiene 'LIBRE' -> 'LIBRE n' si aparece número, rank 50+n; si no, rank 60
    - Contiene '1000' -> '1' (rank 1)
    - Contiene '1500' -> '1.5' (rank 1.5)
    - Si se encuentra un número entre 1 y 12 en el texto -> ese número como rank
    - Si no se detecta -> 'OTRO' rank 0
    """
    s = str(name or "").upper()
    if not s.strip():
        return ("", None)
    if "VIP" in s:
        return ("VIP", 100.0)

    # Extraer números del texto (p. ej. '1000', '1.5', '3')
    nums = re.findall(r"(\d+(?:\.\d+)?)", s)
    num_val = None
    if nums:
        # Priorizar números grandes (>=1000) que indican cantidad en pesos
        for t in nums:
            try:
                v = float(t)
            except Exception:
                continue
            if v >= 1000:
                num_val = v / 1000.0
                break
            if 1 <= v <= 100:
                num_val = v
                break

    # Si contiene 'LIBRE' devolver clase 'LIBRE' y usar num_val si existe
    if "LIBRE" in s:
        if num_val is not None:
            return (f"LIBRE {int(num_val) if num_val.is_integer() else num_val}", float(num_val))
        return ("LIBRE", None)

    # Si se detectó número devolverlo como clase
    if num_val is not None:
        # Representar clase como entero si es entero, o con punto si decimal
        label = int(num_val) if float(num_val).is_integer() else float(num_val)
        return (str(label), float(num_val))

    # No se pudo clasificar
    return ("OTRO", None)


def select_columns(df: pd.DataFrame, expected):
    actual = {col.lower(): col for col in df.columns}
    selected = {}
    for col in expected:
        key = col.lower()
        if key not in actual:
            raise ValueError(f"No se encontró la columna esperada: '{col}' en {list(df.columns)}")
        selected[col] = actual[key]
    result = df[[selected[col] for col in expected]].copy()
    result.columns = expected
    return result


def load_source_data(path: Path):
    print(f"Cargando base fuente: {path}")

    try:
        excel_file = pd.ExcelFile(path)
    except Exception as exc:
        raise ValueError(f"No se pudo abrir el libro Excel {path}: {exc}") from exc

    preferred_sheets = ["Sheet1", "Hoja1", "BASE", "Datos", "DatosOUT", "Data", "data", "sheet1"]
    sheet_name = None
    for candidate in preferred_sheets:
        if candidate in excel_file.sheet_names:
            sheet_name = candidate
            break

    if sheet_name is None:
        for candidate in excel_file.sheet_names:
            if any(col.lower() in {c.lower() for c in SOURCE_COLUMNS} for col in pd.read_excel(path, sheet_name=candidate, nrows=5, dtype=str).columns):
                sheet_name = candidate
                break

    if sheet_name is None:
        sheet_name = excel_file.sheet_names[0]

    df = pd.read_excel(path, sheet_name=sheet_name, dtype=str)
    df = df.fillna("")
    df = select_columns(df, SOURCE_COLUMNS)
    df["linea_norm"] = df["linea"].apply(normalize_phone)
    df["FechaQuincena"] = pd.to_datetime(
        df["FechaQuincena"], errors="coerce", dayfirst=True
    ).dt.normalize()
    df["anio_quincena"] = df["FechaQuincena"].dt.year.astype("Int64")
    df["mes_quincena"] = df["FechaQuincena"].dt.month.astype("Int64")
    df["quincena"] = df["FechaQuincena"].dt.day.map({1: "Q1", 16: "Q2"})
    df["periodo_mes"] = df["FechaQuincena"].dt.strftime("%Y-%m")
    df["periodo_quincena"] = df["FechaQuincena"].dt.strftime("%d/%m/%Y")
    df["archivo_origen"] = path.stem
    return df


def load_activaciones(path: Path):
    print(f"Cargando activaciones: {path}")
    df = pd.read_excel(path, sheet_name="WISH", dtype=str)
    df = df.fillna("")

    # Helpers para localizar columnas sin depender de capitalización exacta
    cols_map = {c.lower(): c for c in df.columns}

    def find_col(possible_names):
        for name in possible_names:
            if name.lower() in cols_map:
                return cols_map[name.lower()]
        # fallback: search by substring
        for col in df.columns:
            low = col.lower()
            for name in possible_names:
                if name.lower() in low:
                    return col
        return None

    num_col = find_col(["NumeroCelular", "Numero", "Celular", "Telefono", "TelefonoCelular"])
    plan_col = find_col(["Plan", "plan"])
    folio_col = find_col(["FolioWish", "Folio", "Folio_Wish"])
    fecha_col = find_col(["Fecha", "fecha", "FECHA"])
    estatus_col = find_col(["Estatus_Activacion"])

    if num_col is None or plan_col is None or folio_col is None or estatus_col is None:
        raise ValueError(f"No se encontraron columnas necesarias en activaciones. Columnas disponibles: {list(df.columns)}")

    # Si hay columna fecha, convertir y filtrar últimos 3 meses
    if fecha_col is None:
        raise ValueError("No se encontró la columna Fecha en activaciones")

    # La fecha es indispensable para asignar cada venta a su quincena correcta.
    df[fecha_col] = pd.to_datetime(df[fecha_col], errors="coerce", dayfirst=True)

    # Seleccionar y normalizar
    df = df[[num_col, plan_col, folio_col, fecha_col, estatus_col]].rename(
        columns={
            num_col: "NumeroCelular", plan_col: "Plan", folio_col: "FolioWish",
            fecha_col: "Fecha", estatus_col: "Estatus_Activacion"
        }
    )
    df["Estatus_Activacion"] = df["Estatus_Activacion"].fillna("").astype(str).str.strip()
    df = df[df["Estatus_Activacion"].str.upper() == "ACTIVADO"].copy()
    df["NumeroCelular_norm"] = df["NumeroCelular"].apply(normalize_phone)
    df["anio_venta"] = df["Fecha"].dt.year.astype("Int64")
    df["mes_venta"] = df["Fecha"].dt.month.astype("Int64")
    df["periodo_venta"] = df["Fecha"].dt.strftime("%Y-%m")
    df["venta_id"] = range(len(df))
    return df


def assign_sales_to_quincena(df_base: pd.DataFrame, df_act: pd.DataFrame):
    """Cruza ACTIVACIONES por teléfono y conserva la base más reciente."""
    base = df_base.copy().reset_index(drop=True)
    base["base_id"] = range(len(base))

    valid_base = base[
        (base["linea_norm"] != "") & base["FechaQuincena"].notna()
    ][["base_id", "linea_norm", "FechaQuincena"]]

    candidates = df_act.merge(
        valid_base,
        how="inner",
        left_on="NumeroCelular_norm",
        right_on="linea_norm",
    )
    # La fecha de venta no interviene en el cruce. Si el teléfono aparece en
    # varias bases, se usa su registro quincenal más reciente.
    selected = (
        candidates.sort_values(["venta_id", "FechaQuincena", "base_id"])
        .drop_duplicates("venta_id", keep="last")
        [["venta_id", "base_id"]]
    )

    # ACTIVACIONES es la tabla principal: cada operación permanece una sola vez,
    # tenga o no una base histórica que se le pueda asignar.
    result = df_act.merge(selected, how="left", on="venta_id")
    result = result.merge(base, how="left", on="base_id")
    result["estado_cruce"] = result["base_id"].notna().map(
        {True: "con_match", False: "sin_match"}
    )
    result.loc[result["NumeroCelular_norm"] == "", "estado_cruce"] = "telefono_invalido"
    return result.drop(columns=["base_id"])





def analyze(df_merged: pd.DataFrame):
    df = df_merged.copy()
    # Evitar contar 'nan' como texto: usar fillna("") antes de chequear vacío
    df["Plan_clean"] = df["Plan"].fillna("").astype(str).str.strip()
    df["FolioWish_clean"] = df["FolioWish"].fillna("").astype(str).str.strip()
    df["es_venta"] = (df["Plan_clean"] != "") | (df["FolioWish_clean"] != "")
    df["es_venta"] = df["es_venta"].astype(int)

    # Clasificar planes (antiguo = descripcion_plan, nuevo = Plan)
    df["plan_old_raw"] = df.get("descripcion_plan", "").astype(str)
    df["plan_new_raw"] = df.get("Plan", "").astype(str)

    df[["plan_class_old", "rank_old"]] = df["plan_old_raw"].apply(lambda x: pd.Series(classify_plan(x)))
    df[["plan_class_new", "rank_new"]] = df["plan_new_raw"].apply(lambda x: pd.Series(classify_plan(x)))

    # Direction: subio / bajo / igual / sin_dato
    def compute_change(r):
        # Si no hubo activación, marcar como 'sin_activacion'
        if not bool(r.get("es_venta")):
            return "sin_activacion"
        # Si no existe plan nuevo, no hacer cálculo
        if not str(r.get("plan_new_raw") or "").strip():
            return "sin_plan_nuevo"
        old_rank = r.get("rank_old")
        new_rank = r.get("rank_new")
        if old_rank is None and new_rank is None:
            return "sin_dato"
        if old_rank is None or new_rank is None:
            return "sin_dato"
        try:
            old = float(old_rank)
            new = float(new_rank)
        except Exception:
            return "sin_dato"
        if new > old:
            return "subio"
        if new < old:
            return "bajo"
        return "igual"

    df["cambio"] = df.apply(compute_change, axis=1)
    df["rank_old"] = pd.to_numeric(df["rank_old"], errors="coerce")
    df["rank_new"] = pd.to_numeric(df["rank_new"], errors="coerce")
    df["diferencia_rank"] = df["rank_new"] - df["rank_old"]

    # Resumen de cambios
    cambio_summary = (
        df.groupby("cambio")["linea"]
        .agg(total_lineas="size")
        .reset_index()
        .sort_values("total_lineas", ascending=False)
    )
    print("\nResumen de cambios de plan:")
    print(cambio_summary.to_string(index=False))

    print("\nResumen general")
    total = len(df)
    ventas = int(df["es_venta"].sum())
    print(f"Total líneas: {total}")
    print(f"Líneas con activación (Plan o FolioWish): {ventas}")
    print(f"Tasa de ventas: {ventas / total:.2%}" if total else "Tasa de ventas: N/A")

    summary_frames = []
    for column in [
        "periodo_venta", "periodo_mes", "periodo_quincena", "estado_cruce",
        "tipo_de_pago", "SegmentoVENCE",
        "SegmentoRepetido", "marca_actual", "modelo_actual"
    ]:
        if column not in df.columns:
            continue
        summary = (
            df.groupby(column)["es_venta"]
            .agg(total_lineas="size", ventas="sum")
            .reset_index()
        )
        summary["pct_ventas"] = summary["ventas"] / summary["total_lineas"]
        summary = summary.sort_values(["ventas", "total_lineas"], ascending=False)
        summary_frames.append((column, summary))
        print(f"\nResumen por {column}")
        print(summary.head(10).to_string(index=False))

    return df, summary_frames


def save_results(df_merged: pd.DataFrame, summary_frames, base_name: str):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_file = OUTPUT_DIR / f"Analisis_Ventas_Activaciones_{base_name}.xlsx"
    print(f"Guardando resultados en: {output_file}")
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        df_merged.to_excel(writer, sheet_name="BaseConActivaciones", index=False)
        for sheet_name, summary in summary_frames:
            safe_name = sheet_name[:30]
            summary.to_excel(writer, sheet_name=f"Resumen_{safe_name}", index=False)

    csv_file = OUTPUT_DIR / f"Analisis_Ventas_Activaciones_{base_name}.csv"
    df_merged.to_csv(csv_file, index=False, encoding="utf-8-sig")
    print(f"También guardado CSV: {csv_file}")


def save_consolidated_report(results: list):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    consolidated = []
    conversion_rows = []

    for name, df, _summary_frames in results:
        cambio_counts = df["cambio"].value_counts().to_dict() if "cambio" in df.columns else {}
        consolidated.append({
            "archivo": name,
            "total_lineas": len(df),
            "ventas": int(df["es_venta"].sum()),
            "tasa_ventas": round(df["es_venta"].mean(), 4) if len(df) else None,
            "subio": int(cambio_counts.get("subio", 0)),
            "igual": int(cambio_counts.get("igual", 0)),
            "bajo": int(cambio_counts.get("bajo", 0)),
            "sin_activacion": int(cambio_counts.get("sin_activacion", 0)),
            "sin_plan_nuevo": int(cambio_counts.get("sin_plan_nuevo", 0)),
        })

        for column in [
            "periodo_venta", "periodo_mes", "periodo_quincena", "estado_cruce", "SegmentoVENCE",
            "SegmentoRepetido", "tipo_de_pago", "marca_actual"
        ]:
            if column not in df.columns:
                continue
            summary = (
                df.groupby(column)["es_venta"]
                .agg(total_lineas="size", ventas="sum")
                .reset_index()
            )
            summary["tasa_ventas"] = summary["ventas"] / summary["total_lineas"]
            for _, row in summary.iterrows():
                conversion_rows.append({
                    "archivo": name,
                    "columna": column,
                    "categoria": row[column],
                    "total_lineas": int(row["total_lineas"]),
                    "ventas": int(row["ventas"]),
                    "tasa_ventas": round(float(row["tasa_ventas"]), 4),
                })

    summary_df = pd.DataFrame(consolidated)
    conversion_df = pd.DataFrame(conversion_rows)

    consolidated_file = OUTPUT_DIR / "Comparacion_Archivos_Analisis.xlsx"
    with pd.ExcelWriter(consolidated_file, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="ResumenPorArchivo", index=False)
        if not conversion_df.empty:
            conversion_df.to_excel(writer, sheet_name="ConversionPorColumna", index=False)

    consolidated_csv = OUTPUT_DIR / "Comparacion_Archivos_Analisis.csv"
    conversion_df.to_csv(consolidated_csv, index=False, encoding="utf-8-sig")
    print(f"Reporte consolidado guardado en: {consolidated_file}")
    print(f"CSV consolidado guardado en: {consolidated_csv}")


def main():
    if not ACTIVACIONES_FILE.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {ACTIVACIONES_FILE}")
    if not BASE_DIR.exists():
        raise FileNotFoundError(f"Directorio no encontrado: {BASE_DIR}")

    excel_files = sorted(BASE_DIR.glob("*.xlsx")) + sorted(BASE_DIR.glob("*.xls"))
    if not excel_files:
        raise FileNotFoundError(f"No se encontraron archivos Excel en: {BASE_DIR}")

    df_act = load_activaciones(ACTIVACIONES_FILE)
    bases = []

    for path in excel_files:
        print(f"\nProcesando archivo: {path.name}")
        bases.append(load_source_data(path))

    df_all = pd.concat(bases, ignore_index=True)
    df_assigned = assign_sales_to_quincena(df_all, df_act)
    print(f"Registros base: {len(df_all)}, ventas: {len(df_act)}")
    matched_sales = int((df_assigned["estado_cruce"] == "con_match").sum())
    print(f"Ventas con match por teléfono: {matched_sales}")
    print(f"Ventas sin match por teléfono: {len(df_assigned) - matched_sales}")

    # Tabla maestra para mediciones y tablas dinámicas de todas las quincenas.
    df_master, master_summaries = analyze(df_assigned.copy())
    save_results(df_master, master_summaries, "Todas_las_Quincenas")

    results = []
    for name, df_file in df_assigned.groupby("archivo_origen", sort=False):
        df_aug, summary_frames = analyze(df_file.copy())
        save_results(df_aug, summary_frames, name)
        results.append((name, df_aug, summary_frames))

    save_consolidated_report(results)
    print("Análisis completado.")


if __name__ == "__main__":
    main()
