"""
Script de consolidación de datos de WhatsApp - VERSIÓN MEJORADA

Proceso:
1. Leer múltiples archivos Excel de historicoWA y consolidar
2. Extraer 10 dígitos derechos de columna ANI → crear columna "telefono"
3. Leer múltiples archivos de layoutWA y consolidar en df_bases
4. Cruzar historico con df_bases usando columna "Datos"
5. Extraer columnas: Agente, Asunto, FechaenBandeja (más reciente)
6. Cruzar con ACTIVACIONES.XLSX usando NumeroCelular
7. Guardar resultado en CSV
"""

import pandas as pd
import glob
import os
import sys
from datetime import datetime
import traceback

def main():
    try:
        print("="*80)
        print("CONSOLIDACIÓN DE HISTÓRICOS DE WHATSAPP")
        print("="*80)
        print(f"Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        # ================================================================
        # PASO 1: CARGAR Y CONSOLIDAR HISTÓRICOS DE WHATSAPP
        # ================================================================
        
        hist_path = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\historicoWA"
        hist_files = glob.glob(os.path.join(hist_path, "*.xlsx"))
        
        print(f"[PASO 1] CARGANDO HISTORICOWARNINGS")
        print(f"  Ruta: {hist_path}")
        print(f"  Encontrados: {len(hist_files)} archivos .xlsx\n")
        
        if not hist_files:
            print(f"  [ADVERTENCIA] No se encontraron archivos .xlsx en historicoWA")
            print(f"  Buscando .xls...")
            hist_files = glob.glob(os.path.join(hist_path, "*.xls"))
            print(f"  Encontrados: {len(hist_files)} archivos .xls\n")
        
        historico_list = []
        for file in hist_files:
            try:
                print(f"  ✓ Leyendo: {os.path.basename(file)}")
                if file.endswith('.xlsx'):
                    df = pd.read_excel(file, engine='openpyxl')
                else:
                    df = pd.read_excel(file)
                print(f"    Registros: {len(df)}, Columnas: {len(df.columns)}")
                print(f"    Columnas: {list(df.columns)[:5]}...")
                historico_list.append(df)
            except Exception as e:
                print(f"  ✗ ERROR al leer {os.path.basename(file)}: {e}")
                traceback.print_exc()
        
        if historico_list:
            historico = pd.concat(historico_list, ignore_index=True)
            print(f"\n  [OK] Consolidados {len(historico)} registros de historicoWA")
            print(f"       Columnas finales: {list(historico.columns)}\n")
        else:
            print("  [ERROR] No se pudieron cargar archivos de historicoWA")
            return False
        
        # ================================================================
        # CREAR COLUMNA "TELEFONO" A PARTIR DE "ANI" (10 DÍGITOS DERECHOS)
        # ================================================================
        
        print(f"[PASO 1.5] CREANDO COLUMNA TELEFONO")
        if 'ANI' in historico.columns:
            historico['telefono'] = historico['ANI'].astype(str).str[-10:]
            print(f"  [OK] Columna 'telefono' creada")
            print(f"       Ejemplos de ANI: {historico['ANI'].head(3).tolist()}")
            print(f"       Ejemplos de telefono: {historico['telefono'].head(3).tolist()}\n")
        else:
            print(f"  [ERROR] Columna 'ANI' no encontrada")
            print(f"  Columnas disponibles: {list(historico.columns)}")
            return False
        
        # ================================================================
        # PASO 2: CARGAR Y CONSOLIDAR BASES PARA SUBIR (layoutWA)
        # ================================================================
        
        layout_path = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\BASES PARA SUBIR\layoutWA"
        layout_files = glob.glob(os.path.join(layout_path, "*.xlsx"))
        
        print(f"[PASO 2] CARGANDO LAYOUTWA")
        print(f"  Ruta: {layout_path}")
        print(f"  Encontrados: {len(layout_files)} archivos .xlsx\n")
        
        if not layout_files:
            print(f"  [ADVERTENCIA] No se encontraron archivos .xlsx en layoutWA")
            print(f"  Buscando .xls...")
            layout_files = glob.glob(os.path.join(layout_path, "*.xls"))
            print(f"  Encontrados: {len(layout_files)} archivos .xls\n")
        
        layout_list = []
        for file in layout_files:
            try:
                print(f"  ✓ Leyendo: {os.path.basename(file)}")
                if file.endswith('.xlsx'):
                    df = pd.read_excel(file, engine='openpyxl')
                else:
                    df = pd.read_excel(file)
                print(f"    Registros: {len(df)}, Columnas: {len(df.columns)}")
                print(f"    Columnas: {list(df.columns)[:5]}...")
                layout_list.append(df)
            except Exception as e:
                print(f"  ✗ ERROR al leer {os.path.basename(file)}: {e}")
                traceback.print_exc()
        
        if layout_list:
            df_bases = pd.concat(layout_list, ignore_index=True)
            print(f"\n  [OK] Consolidados {len(df_bases)} registros de layoutWA")
            print(f"       Columnas finales: {list(df_bases.columns)}\n")
        else:
            print("  [ERROR] No se pudieron cargar archivos de layoutWA")
            return False
        
        # ================================================================
        # PASO 3: PRIMER CRUCE - HISTÓRICO ↔ BASES PARA SUBIR
        # ================================================================
        
        print(f"[PASO 3] PRIMER CRUCE (HISTÓRICO ↔ BASES)")
        print(f"  Claves: telefono (historico) ↔ Datos (df_bases)")
        
        if 'Datos' not in df_bases.columns:
            print(f"  [ERROR] Columna 'Datos' no encontrada en layoutWA")
            print(f"  Columnas disponibles: {list(df_bases.columns)}")
            return False
        
        # Agrupar historico por telefono para tomar la fecha más reciente
        if 'FechaenBandeja' in historico.columns:
            print(f"  Agrupando por 'telefono' para obtener FechaenBandeja más reciente...")
            historico_grouped = historico.groupby('telefono').agg({
                'Agente': 'first',
                'Asunto': 'first',
                'FechaenBandeja': 'max'
            }).reset_index()
            print(f"  [OK] {len(historico_grouped)} registros únicos después de agrupar\n")
        else:
            print(f"  [ERROR] Columna 'FechaenBandeja' no encontrada en historicoWA")
            print(f"  Columnas disponibles: {list(historico.columns)}")
            return False
        
        # Cruzar con df_bases (left join)
        merged = df_bases.merge(
            historico_grouped,
            left_on='Datos',
            right_on='telefono',
            how='left'
        )
        print(f"  [OK] Cruce completado: {len(merged)} registros")
        print(f"       Columnas resultantes: {list(merged.columns)}\n")
        
        # ================================================================
        # PASO 4: SEGUNDO CRUCE - RESULTADO ↔ ACTIVACIONES.XLSX
        # ================================================================
        
        activaciones_path = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\DRIVE\ACTIVACIONES.XLSX"
        
        print(f"[PASO 4] SEGUNDO CRUCE (RESULTADO ↔ ACTIVACIONES)")
        print(f"  Ruta: {activaciones_path}")
        
        try:
            if not os.path.exists(activaciones_path):
                print(f"  [ERROR] Archivo no encontrado: {activaciones_path}")
                print(f"  Continuando sin este cruce...\n")
                final = merged
            else:
                print(f"  Leyendo hoja 'WISH'...")
                activaciones = pd.read_excel(activaciones_path, sheet_name='WISH', engine='openpyxl')
                print(f"  [OK] Cargados {len(activaciones)} registros de ACTIVACIONES")
                print(f"       Columnas: {list(activaciones.columns)}\n")
                
                if 'NumeroCelular' not in activaciones.columns:
                    print(f"  [ERROR] Columna 'NumeroCelular' no encontrada en ACTIVACIONES")
                    print(f"  Columnas disponibles: {list(activaciones.columns)}")
                    final = merged
                else:
                    print(f"  Realizando cruce...")
                    print(f"  Claves: telefono (resultado) ↔ NumeroCelular (activaciones)")
                    
                    final = merged.merge(
                        activaciones[['NumeroCelular', 'Fecha']],
                        left_on='telefono',
                        right_on='NumeroCelular',
                        how='left'
                    )
                    print(f"  [OK] Segundo cruce completado: {len(final)} registros\n")
                
        except Exception as e:
            print(f"  [ERROR] Al procesar ACTIVACIONES: {e}")
            traceback.print_exc()
            final = merged
        
        # ================================================================
        # PASO 5: GUARDAR RESULTADO EN CSV
        # ================================================================
        
        output_path = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\historicoWA\resultado_consolidado.csv"
        output_dir = os.path.dirname(output_path)
        
        print(f"[PASO 5] GUARDANDO RESULTADO")
        print(f"  Ruta: {output_path}")
        
        try:
            os.makedirs(output_dir, exist_ok=True)
            final.to_csv(output_path, index=False, encoding='utf-8')
            print(f"  [OK] Archivo guardado exitosamente")
            print(f"       Registros: {len(final)}")
            print(f"       Columnas: {len(final.columns)}\n")
            
            print(f"[COLUMNAS FINALES]")
            for i, col in enumerate(final.columns, 1):
                print(f"  {i}. {col}")
            
            print(f"\n[PRIMEROS 3 REGISTROS]")
            print(final.head(3).to_string())
            
            return True
            
        except Exception as e:
            print(f"  [ERROR] Al guardar CSV: {e}")
            traceback.print_exc()
            return False

    except Exception as e:
        print(f"\n[ERROR CRÍTICO] {e}")
        traceback.print_exc()
        return False
    finally:
        print("\n" + "="*80)
        print(f"Fin: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*80)

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
