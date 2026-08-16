#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CONSOLIDADOR DE HISTORICOS DE WHATSAPP
========================================

Proceso:
1. Lee archivos de historicoWA\historico (hoja Datos), ordena por FechaenBandeja desc
2. Extrae últimos 10 dígitos de ANI → columna "telefono"
3. Lee archivos de layoutWA (hoja Hoja1) y consolida
4. Cruce: layoutWA.Telefono ↔ historicoWA.telefono → trae Agente, asunto, FechaenBandeja
5. Cruce ACTIVACIONES: resultado.Telefono ↔ WISH.NumeroCelular → trae Fecha, Nombre_Vendedor
6. Guarda → historicoWA\historicoWhatsapp.csv (sobreescribe siempre)
7. Actualiza historicoWA.xlsx: refresca la tabla "historicoWhatsapp__2" (hoja "datos",
   su Query ya lee de historicoWhatsapp.csv) y refresca todas las tablas dinamicas
   (hoja "tablas")
"""

import pandas as pd
import glob
import os
import sys
import time
from datetime import datetime
from pathlib import Path as _Path
import pythoncom
import win32com.client

# Evita UnicodeEncodeError con los "✓"/"❌" del log si la consola no usa UTF-8
# (p.ej. cp1252 al correr fuera de un venv/terminal ya configurado en UTF-8)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Path helpers (align with other scripts in this repo)
_UP = _Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE = _Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                  str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"

EXCEL_WA_FILE       = str(LOCAL_CELEX / "HISTORICO - Documentos" / "historicoWA" / "historicoWA.xlsx")
HOJA_DATOS          = "datos"
NOMBRE_TABLA_DATOS  = "historicoWhatsapp__2"
HOJA_TABLAS         = "tablas"

def log(msg):
    print(msg)


def _obtener_excel_y_wb(ruta_archivo):
    """Reutiliza Excel si ya esta abierto con ese archivo; si no, crea instancia nueva."""
    excel = None
    wb = None
    nueva_instancia = False
    nombre_archivo = os.path.basename(ruta_archivo)

    try:
        excel = win32com.client.GetActiveObject("Excel.Application")
        for i in range(1, excel.Workbooks.Count + 1):
            w = excel.Workbooks.Item(i)
            if nombre_archivo in w.Name:
                wb = w
                log(f"  Workbook ya abierto: {w.Name}")
                break
    except Exception:
        pass

    if excel is None:
        excel = win32com.client.Dispatch("Excel.Application")
        excel.Visible = False
        nueva_instancia = True
        log("  Nueva instancia de Excel creada.")

    if wb is None:
        wb = excel.Workbooks.Open(ruta_archivo, UpdateLinks=False)
        log(f"  Archivo abierto: {nombre_archivo}")
        # Pequeño respiro: justo tras abrir, COM puede tardar en exponer
        # ListObjects/PivotTables (causa DISP_E_BADINDEX/RPC rechazado si se
        # accede de inmediato).
        time.sleep(2)

    excel.DisplayAlerts = False
    return excel, wb, nueva_instancia


def _refrescar_tabla_datos(wb, nombre_hoja, nombre_tabla):
    """Refresca la Tabla (su Query de Power Query ya apunta a historicoWhatsapp.csv,
    que consolidar.py acaba de sobreescribir en el PASO 5)."""
    ws = wb.Worksheets(nombre_hoja)
    lo = ws.ListObjects(nombre_tabla)
    lo.QueryTable.Refresh(BackgroundQuery=False)
    log(f"  ✓ Tabla '{nombre_tabla}' refrescada ({lo.Range.Rows.Count - 1} filas de datos)")


def _refrescar_pivotes(wb, nombre_hoja):
    """Refresca todas las tablas dinamicas de una hoja."""
    ws = wb.Worksheets(nombre_hoja)
    total = ws.PivotTables().Count
    log(f"  Refrescando {total} tabla(s) dinamica(s) en hoja '{nombre_hoja}'")
    for i in range(1, total + 1):
        pt = ws.PivotTables(i)
        pt.RefreshTable()
        log(f"    ✓ {pt.Name} refrescada")


def actualizar_historicoWA_xlsx():
    """Actualiza historicoWA.xlsx: refresca la tabla NOMBRE_TABLA_DATOS (hoja HOJA_DATOS),
    cuya Query ya lee de historicoWhatsapp.csv (PASO 5), y refresca las tablas
    dinamicas de la hoja HOJA_TABLAS."""
    log(f"\n[PASO 6] Actualizando {os.path.basename(EXCEL_WA_FILE)}")
    log(f"  Ruta: {EXCEL_WA_FILE}")

    if not os.path.exists(EXCEL_WA_FILE):
        log(f"  [ERROR] Archivo no encontrado, se omite este paso")
        return False

    pythoncom.CoInitialize()
    excel, wb, nueva_instancia = _obtener_excel_y_wb(EXCEL_WA_FILE)

    try:
        _refrescar_tabla_datos(wb, HOJA_DATOS, NOMBRE_TABLA_DATOS)
        _refrescar_pivotes(wb, HOJA_TABLAS)
        wb.Save()
        log(f"  ✓ Guardado: {os.path.basename(EXCEL_WA_FILE)}")
        return True
    except Exception as e:
        log(f"  [ERROR] {e}")
        import traceback; traceback.print_exc()
        return False
    finally:
        if nueva_instancia:
            try:
                wb.Close(False)
                excel.Quit()
            except Exception:
                pass

def normalizar_tel(serie):
    """Quita no-dígitos y deja los últimos 10.
    Maneja números leídos como float por Excel (e.g. 5512345678.0)."""
    return (serie.astype(str)
                 .str.replace(r'\.0*$', '', regex=True)   # elimina .0 de floats
                 .str.replace(r'\D', '', regex=True)
                 .str[-10:])

def main():
    log("\n" + "="*80)
    log("CONSOLIDADOR DE HISTÓRICOS DE WHATSAPP")
    log("="*80)
    log(f"Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # ====================================================================
    # PASO 1: CARGAR Y ORDENAR HISTORICOS WA
    # ====================================================================
    hist_path = str(LOCAL_CELEX / "HISTORICO - Documentos" / "historicoWA" / "historico")

    log(f"[PASO 1] Cargando historicoWA")
    log(f"  Ruta: {hist_path}")

    hist_files = glob.glob(os.path.join(hist_path, "*.xlsx")) or \
                 glob.glob(os.path.join(hist_path, "*.xls"))
    log(f"  Encontrados: {len(hist_files)} archivos\n")

    historico_list = []
    for file in hist_files:
        try:
            log(f"  ✓ Leyendo: {os.path.basename(file)}")
            df = pd.read_excel(file, sheet_name='Datos', engine='openpyxl')
            log(f"    Registros: {len(df)}")
            historico_list.append(df)
        except Exception as e:
            log(f"  ✗ Error: {e}")

    if not historico_list:
        log("\n[ERROR] No se cargaron archivos de historicoWA")
        return False

    historico = pd.concat(historico_list, ignore_index=True)
    
    
    log(f"\n  ✓ Total consolidado: {len(historico)} registros")

    # Ordenar por FechaenBandeja (más reciente → más viejo)
    if 'FechaenBandeja' in historico.columns:
        historico['FechaenBandeja'] = pd.to_datetime(
            historico['FechaenBandeja'], dayfirst=True, errors='coerce'
        )
        historico = historico.sort_values(
            'FechaenBandeja', ascending=False, na_position='last'
        ).reset_index(drop=True)
        log(f"  ✓ Ordenado por FechaenBandeja (más reciente primero)")
    else:
        log(f"  [ADVERTENCIA] Columna 'FechaenBandeja' no encontrada, sin ordenar")

    # Crear columna telefono (últimos 10 dígitos de ANI)
    if 'ANI' not in historico.columns:
        log(f"\n[ERROR] Columna 'ANI' no encontrada en historicoWA")
        log(f"  Columnas disponibles: {list(historico.columns)}")
        return False

    historico['telefono'] = normalizar_tel(historico['ANI'])
    log(f"  ✓ Columna 'telefono' creada (últimos 10 dígitos de ANI)")

    # Clasificar Contacto / No Contacto según contenido de 'asunto'
    if 'asunto' in historico.columns:
        # Palabras que indican respuesta del cliente (todas en minúsculas)
        palabras_contacto = [
            'me interesa promocion', 'me interesa promoción',
            'no me interesa',
            'si me interesa promocion', 'si me interesa promoción',
            'no estoy interesada', 'si me interesa tablet', 'cotizar otros equipos',
            'no recibir promociones', 'quiero reprogramar',
            'gracias por atender', 'muchas gracias', 'gracias no', 'no gracias',
        ]
        # Frases que identifican mensajes enviados por el asesor (excluir de Contacto)
        palabras_asesor = [
            'te saluda', 'asesor telcel', 'aprovecha esta oportunidad',
            'reagendamos', 'te esperabamos', 'distribuidor celex',
            'beneficios exclusivos', 'renovacion', 'te podemos brindar atencion',
            'indicanos que dia',
        ]

        texto = historico['asunto'].astype(str).str.strip().str.lower()

        es_asesor  = texto.str.contains('|'.join(palabras_asesor),  na=False, regex=True)
        es_contacto = texto.str.contains('|'.join(palabras_contacto), na=False, regex=True)

        historico['Contacto'] = (
            (es_contacto & ~es_asesor)
            .map({True: 'Contacto', False: 'No Contacto'})
        )
        log(f"  ✓ Columna 'Contacto' creada")
        log(f"    Contacto    : {(historico['Contacto'] == 'Contacto').sum()}")
        log(f"    No Contacto : {(historico['Contacto'] == 'No Contacto').sum()}")

        # Si alguna vez en el histórico ese teléfono tuvo Contacto → siempre Contacto
        telefonos_con_contacto = set(
            historico.loc[historico['Contacto'] == 'Contacto', 'telefono']
        )
        historico.loc[
            historico['telefono'].isin(telefonos_con_contacto), 'Contacto'
        ] = 'Contacto'

        # asunto vacío o nulo → siempre No Contacto, sin importar el histórico
        asunto_vacio = historico['asunto'].isna() | (historico['asunto'].astype(str).str.strip() == '')
        historico.loc[asunto_vacio, 'Contacto'] = 'No Contacto'

        log(f"  ✓ Heredado histórico de Contacto (vacios forzados a No Contacto)")
        log(f"    Contacto    : {(historico['Contacto'] == 'Contacto').sum()}")
        log(f"    No Contacto : {(historico['Contacto'] == 'No Contacto').sum()}")

        # --- Columna Interesado ---
        palabras_no_interesado = [
            'no me interesa', 'no estoy interesada', 'no estoy interesado',
            'no recibir promociones', 'no gracias', 'gracias no',
        ]
        es_no_interesado = texto.str.contains('|'.join(palabras_no_interesado), na=False, regex=True)

        historico['Interesado'] = (
            (~es_no_interesado & ~asunto_vacio & ~es_asesor)
            .map({True: 'Interesado', False: 'No interesado'})
        )
        # asunto vacío o mensaje de asesor → No interesado
        historico.loc[asunto_vacio | es_asesor, 'Interesado'] = 'No interesado'

        log(f"  ✓ Columna 'Interesado' creada")
        log(f"    Interesado    : {(historico['Interesado'] == 'Interesado').sum()}")
        log(f"    No interesado : {(historico['Interesado'] == 'No interesado').sum()}")
    else:
        log(f"  [ADVERTENCIA] Columna 'asunto' no encontrada, no se crea 'Contacto'")

    # ====================================================================
    # PASO 2: CARGAR LAYOUTWA
    # ====================================================================
    layout_path = str(LOCAL_CELEX / "HISTORICO - Documentos" / "BASES PARA SUBIR" / "layoutWA")

    log(f"\n[PASO 2] Cargando layoutWA")
    log(f"  Ruta: {layout_path}")

    layout_files = glob.glob(os.path.join(layout_path, "*.xlsx")) or \
                   glob.glob(os.path.join(layout_path, "*.xls"))
    log(f"  Encontrados: {len(layout_files)} archivos\n")

    layout_list = []
    for file in layout_files:
        try:
            log(f"  ✓ Leyendo: {os.path.basename(file)}")
            df = pd.read_excel(file, sheet_name='Hoja1', engine='openpyxl')
            log(f"    Registros: {len(df)}")
            layout_list.append(df)
        except Exception as e:
            log(f"  ✗ Error: {e}")

    if not layout_list:
        log("\n[ERROR] No se cargaron archivos de layoutWA")
        return False

    df_layout = pd.concat(layout_list, ignore_index=True)
    log(f"\n  ✓ Total consolidado: {len(df_layout)} registros")

    # ====================================================================
    # PASO 3: CRUCE — layoutWA ↔ historicoWA
    #         layoutWA.Telefono  ↔  historicoWA.telefono
    # ====================================================================
    log(f"\n[PASO 3] Cruce: layoutWA ↔ historicoWA")
    log(f"  Clave: Telefono (layoutWA) ↔ telefono (historicoWA)")

    if 'Telefono' not in df_layout.columns:
        col_tel = next((c for c in df_layout.columns if 'telefono' in c.lower()), None)
        if col_tel:
            df_layout = df_layout.rename(columns={col_tel: 'Telefono'})
            log(f"  Renombrada '{col_tel}' → 'Telefono'")
        else:
            log(f"  [ERROR] No se encontró columna de teléfono en layoutWA")
            log(f"  Columnas: {list(df_layout.columns)}")
            return False

    df_layout['_key'] = normalizar_tel(df_layout['Telefono'])
    historico['_key'] = historico['telefono']

    cols_hist = ['_key', 'ANI', 'telefono', 'FechaenBandeja']
    cols_hist += [c for c in ['Agente', 'asunto', 'Contacto', 'Interesado'] if c in historico.columns]
    cols_hist  = [c for c in cols_hist if c in historico.columns]

    hist_dedup = historico[cols_hist].drop_duplicates(subset='_key', keep='first')

    merged = df_layout.merge(hist_dedup, on='_key', how='left')
    matches1 = merged['telefono'].notna().sum() if 'telefono' in merged.columns else 0
    log(f"  ✓ Resultado: {len(merged)} registros | Matches: {matches1}")
    merged.drop(columns=['_key'], inplace=True, errors='ignore')

    # Sin match en histórico → columnas quedan NaN; forzar valores por defecto
    if 'Contacto' in merged.columns:
        merged['Contacto'] = merged['Contacto'].fillna('No Contacto')
    if 'Interesado' in merged.columns:
        merged['Interesado'] = merged['Interesado'].fillna('No interesado')

    # ====================================================================
    # PASO 4: CRUCE ACTIVACIONES — historico.ANI (telefono) ↔ WISH.NumeroCelular
    #         Trae columnas "Fecha" y "Nombre_Vendedor"
    # ====================================================================
    activaciones_path = str(ONEDRIVE / "REPORTE" / "DRIVE" / "ACTIVACIONES.XLSX")

    log(f"\n[PASO 4] Cruce ACTIVACIONES (hoja WISH)")
    log(f"  Ruta  : {activaciones_path}")
    log(f"  Clave : Telefono ↔ NumeroCelular  →  trae columnas Fecha, Nombre_Vendedor")

    final = merged

    if not os.path.exists(activaciones_path):
        log(f"  [ADVERTENCIA] Archivo no encontrado, se omite este cruce")
    else:
        try:
            act = pd.read_excel(activaciones_path, sheet_name='WISH', engine='openpyxl')
            log(f"  Registros en WISH: {len(act)}")

            if 'NumeroCelular' not in act.columns:
                log(f"  [ERROR] Columna 'NumeroCelular' no encontrada")
                log(f"  Columnas disponibles: {list(act.columns)}")
            elif 'Fecha' not in act.columns:
                log(f"  [ERROR] Columna 'Fecha' no encontrada")
                log(f"  Columnas disponibles: {list(act.columns)}")
            else:
                # Columnas a traer de ACTIVACIONES
                cols_act = ['_key', 'Fecha']
                if 'Nombre_Vendedor' in act.columns:
                    cols_act.append('Nombre_Vendedor')
                else:
                    log(f"  [ADVERTENCIA] Columna 'Nombre_Vendedor' no encontrada en WISH, se omite")

                # Verificar que Telefono existe en merged y tiene datos
                if 'Telefono' not in merged.columns:
                    log(f"  [ERROR] Columna 'Telefono' no existe en el resultado intermedio")
                    log(f"  Columnas disponibles: {list(merged.columns)}")
                    raise ValueError("Sin columna Telefono")
                nulos_tel = merged['Telefono'].isna().sum()
                log(f"  [INFO] Telefono en resultado: {len(merged)-nulos_tel}/{len(merged)} con valor")

                # Normalizar ambas claves
                act['_key']    = normalizar_tel(act['NumeroCelular']).astype(str).str.strip()
                merged['_key'] = normalizar_tel(merged['Telefono']).astype(str).str.strip()

                # Diagnóstico cruzado
                set_wish   = set(act['_key'].dropna().unique())
                set_merged = set(merged['_key'].dropna().unique())
                coinciden  = set_wish & set_merged
                log(f"  [DEBUG] Únicos normalizados WISH   (NumeroCelular): {len(set_wish)}")
                log(f"  [DEBUG] Únicos normalizados merged (Telefono)     : {len(set_merged)}")
                log(f"  [DEBUG] Coincidencias                             : {len(coinciden)}")
                log(f"  [DEBUG] Muestra WISH  (5): {sorted(set_wish)[:5]}")
                log(f"  [DEBUG] Muestra merged(5): {sorted(set_merged)[:5]}")
                if coinciden:
                    log(f"  [DEBUG] Ejemplo coincidencia: {list(coinciden)[:3]}")

                # Solo columnas seleccionadas, sin duplicados
                act_dedup = (
                    act[cols_act]
                    .drop_duplicates(subset='_key', keep='first')
                )

                final = merged.merge(act_dedup, on='_key', how='left')
                matches2 = final['Fecha'].notna().sum()
                log(f"  ✓ Resultado: {len(final)} registros | Matches: {matches2}")
                log(f"  Columnas traídas de WISH: {[c for c in cols_act if c != '_key']}")
                final.drop(columns=['_key'], inplace=True, errors='ignore')

        except Exception as e:
            log(f"  [ERROR] {e}")
            import traceback; traceback.print_exc()
            log(f"  Continuando sin este cruce...")

    # ====================================================================
    # PASO 5: GUARDAR → historicoWhatsapp.csv  (sobreescribe siempre)
    # ====================================================================
    output_dir  = str(LOCAL_CELEX / "HISTORICO - Documentos" / "historicoWA")
    output_path = os.path.join(output_dir, "historicoWhatsapp.csv")
    

    log(f"\n[PASO 5] Guardando resultado")
    log(f"  Ruta: {output_path}")

    try:
        os.makedirs(output_dir, exist_ok=True)
        final.to_csv(output_path, index=False, encoding='utf-8-sig')

        log(f"\n  ✓ Guardado correctamente (sobreescrito)")
        log(f"\n[RESULTADO FINAL]")
        log(f"  Registros : {len(final)}")
        log(f"  Columnas  : {len(final.columns)}")
        log(f"\n[COLUMNAS]")
        for i, col in enumerate(final.columns, 1):
            log(f"  {i:2d}. {col}")
        log(f"\n[PRIMEROS 3 REGISTROS]")
        print(final.head(3).to_string())

        actualizar_historicoWA_xlsx()

        return True

    except Exception as e:
        log(f"\n[ERROR] Al guardar: {e}")
        return False

    finally:
        log("\n" + "="*80)
        log(f"Fin: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        log("="*80 + "\n")


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        log(f"\n[ERROR CRÍTICO] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)