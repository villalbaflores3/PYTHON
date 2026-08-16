# -*- coding: utf-8 -*-
"""
Copia telefono (col B) y plan (col D) del archivo de origen
hacia BaseCentral.xlsx (col C=telefono, col F=PLAN, col A=consecutivo).
Luego reordena de mayor a menor consecutivo (nuevos primero),
elimina duplicados por telefono y reasigna consecutivo final.
"""
import pandas as pd

ORIGEN  = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\BASES ORIGINALES\CELEX_CAMBIO_EQUIPO_PLAN_20260529 1Q JUN.xlsx"
CENTRAL = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\Bases\BaseCentral.xlsx"

# ── 1. Leer BaseCentral ──────────────────────────────────────────────────────
df_base = pd.read_excel(CENTRAL, dtype=str)
df_base = df_base.fillna("")

col_consec   = df_base.columns[0]   # columna A → consecutivo
col_telefono = df_base.columns[2]   # columna C → telefono
col_plan     = df_base.columns[5]   # columna F → PLAN

print(f"BaseCentral leída: {len(df_base)} registros existentes")
print(f"  Consecutivo : '{col_consec}'")
print(f"  Telefono    : '{col_telefono}'")
print(f"  Plan        : '{col_plan}'")

# ── 2. Leer origen: col B (idx 1) = telefono, col D (idx 3) = plan ───────────
try:
    df_origen = pd.read_excel(ORIGEN, sheet_name="Sheet1", usecols=[1, 3], header=0, dtype=str)
except Exception:
    df_origen = pd.read_excel(ORIGEN, sheet_name="Sheet1", usecols=[1, 3], header=0, dtype=str, engine="xlrd")
df_origen.columns = ["_tel", "_plan"]
df_origen["_tel"]  = df_origen["_tel"].str.strip()
df_origen["_plan"] = df_origen["_plan"].str.strip()
df_origen = df_origen.dropna(subset=["_tel"])
df_origen = df_origen[df_origen["_tel"] != ""]

print(f"\nOrigen leído: {len(df_origen)} registros nuevos")

# ── 3. Construir filas nuevas en el esquema de BaseCentral ───────────────────
df_nuevos = pd.DataFrame("", index=range(len(df_origen)), columns=df_base.columns)
df_nuevos[col_telefono] = df_origen["_tel"].values
df_nuevos[col_plan]     = df_origen["_plan"].values

# ── 4. Concatenar al final ───────────────────────────────────────────────────
df_base[col_telefono] = df_base[col_telefono].str.strip()
df_combined = pd.concat([df_base, df_nuevos], ignore_index=True)

# ── 5. Asignar consecutivo 1..N (nuevos tienen números más altos) ────────────
df_combined[col_consec] = range(1, len(df_combined) + 1)

# ── 6. Ordenar descendente → nuevos registros quedan primero ─────────────────
df_combined[col_consec] = df_combined[col_consec].astype(int)
df_combined = df_combined.sort_values(col_consec, ascending=False).reset_index(drop=True)

# ── 7. Quitar duplicados por telefono (queda el más reciente = primero) ───────
antes = len(df_combined)
df_combined = df_combined.drop_duplicates(subset=col_telefono, keep="first")
eliminados  = antes - len(df_combined)
print(f"\nDuplicados eliminados: {eliminados}")

# ── 8. Reasignar consecutivo final 1..N ──────────────────────────────────────
df_combined[col_consec] = range(1, len(df_combined) + 1)

# ── 9. Guardar ────────────────────────────────────────────────────────────────
df_combined.to_excel(CENTRAL, index=False)
print(f"\n✅ BaseCentral actualizada: {len(df_combined)} registros totales")
print(f"   Archivo: {CENTRAL}")


