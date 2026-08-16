import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, scrolledtext, ttk

import pandas as pd

try:
    import swisseph as swe
except Exception:
    try:
        import pyswisseph as swe
    except Exception:
        swe = None

SIGNS = [
    ("Aries", 0),
    ("Tauro", 30),
    ("Géminis", 60),
    ("Cáncer", 90),
    ("Leo", 120),
    ("Virgo", 150),
    ("Libra", 180),
    ("Escorpio", 210),
    ("Sagitario", 240),
    ("Capricornio", 270),
    ("Acuario", 300),
    ("Piscis", 330),
]

HOUSE_SYSTEMS = {
    "P": "Placidus",
    "E": "Igual",
    "W": "Whole Sign",
    "K": "Koch",
    "X": "Porphyry",
}

NUMEROS_ROMANOS_CASA = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def numero_romano_casa(casa):
    return NUMEROS_ROMANOS_CASA[casa - 1]




def normalize_angle(value):
    value = value % 360.0
    if value < 0:
        value += 360.0
    return value



def sign_from_longitude(longitude):
    longitude = normalize_angle(longitude)
    for index, (name, start) in enumerate(SIGNS):
        end = start + 30
        if start <= longitude < end:
            return index, name, longitude - start
    return 11, "Piscis", longitude - 330



def local_sidereal_time(jd_ut, longitude_deg):
    jd0 = jd_ut - 2451545.0
    gst_deg = (280.46061837 + 360.98564736629 * jd0) % 360.0
    lst_deg = (gst_deg + longitude_deg) % 360.0
    return lst_deg


def get_house_from_cusps(longitude, cusps):
    longitude = normalize_angle(longitude)
    for house_index in range(12):
        cusp = normalize_angle(cusps[house_index])
        next_cusp = normalize_angle(cusps[(house_index + 1) % 12])
        if cusp <= next_cusp:
            if cusp <= longitude <= next_cusp:
                return house_index + 1, cusp, next_cusp
        else:
            if longitude >= cusp or longitude <= next_cusp:
                return house_index + 1, cusp, next_cusp
    return 1, cusps[0], cusps[1]


def calcular_astrologia(fecha_texto, hora_texto, utc_offset, latitud, longitud, house_system):
    if swe is None:
        raise RuntimeError("Swiss Ephemeris no está instalado. Instálalo con: pip install pyswisseph")

    texto_combinado = f"{fecha_texto} {hora_texto}"
    fecha_hora = None
    for formato in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            fecha_hora = datetime.strptime(texto_combinado, formato)
            break
        except ValueError:
            continue
    if fecha_hora is None:
        raise ValueError("Formato de fecha u hora incorrecto. Usa YYYY-MM-DD y HH:MM")

    utc_dt = fecha_hora - timedelta(hours=float(utc_offset))
    jd_ut = swe.julday(
        utc_dt.year,
        utc_dt.month,
        utc_dt.day,
        utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0,
    )

    result = swe.calc_ut(jd_ut, swe.MOON)
    if isinstance(result, tuple):
        moon_data = result[0]
    else:
        moon_data = result

    moon_longitude = moon_data[0]
    moon_latitude = moon_data[1]

    sign_index, sign_name, degree_in_sign = sign_from_longitude(moon_longitude)

    cusps, ascmc = swe.houses_ex(jd_ut, float(latitud), float(longitud), house_system.encode("ascii"))
    house_number, cusp_deg, next_cusp_deg = get_house_from_cusps(moon_longitude, cusps)
    house_degree = normalize_angle(moon_longitude - cusp_deg)
    asc_degree = normalize_angle(ascmc[0])
    mc_degree = normalize_angle(ascmc[1])
    lst_deg = local_sidereal_time(jd_ut, float(longitud))

    return {
        "fecha_hora_local": fecha_hora,
        "fecha_hora_utc": utc_dt,
        "jd_ut": jd_ut,
        "luna_grado": moon_longitude,
        "luna_latitud": moon_latitude,
        "signo": sign_name,
        "signo_index": sign_index,
        "grado_en_signo": degree_in_sign,
        "casa": house_number,
        "cusp_casa": cusp_deg,
        "siguiente_cusp": next_cusp_deg,
        "grado_en_casa": house_degree,
        "ascendente": asc_degree,
        "mc": mc_degree,
        "lst": lst_deg,
    }



def formatear_grado(valor):
    if valor is None:
        return ""
    try:
        # Mostrar con un decimal seguido del símbolo grado, p.ej. 8.2°
        return f"{round(float(valor), 1)}°"
    except Exception:
        return str(valor)


def mostrar_resultados(resultado, texto_resultado):
    texto_resultado.delete("1.0", tk.END)
    texto_resultado.insert(
        tk.END,
        "Resumen astral básico\n"
        "=====================\n"
        f"Fecha/Hora local: {resultado['fecha_hora_local'].strftime('%Y-%m-%d %H:%M')}\n"
        f"UTC calculado: {resultado['fecha_hora_utc'].strftime('%Y-%m-%d %H:%M')}\n"
        f"Tiempo sidéreo local: {formatear_grado(resultado['lst'])}\n\n"
        f"Luna: {formatear_grado(resultado['luna_grado'])}\n"
        f"Signo lunar: {resultado['signo']} ({formatear_grado(resultado['grado_en_signo'])} del signo)\n"
        f"Luna en casa: {numero_romano_casa(resultado['casa'])}\n"
        f"Grado lunar en la casa: {formatear_grado(resultado['grado_en_casa'])}\n"
        f"Ascendente: {formatear_grado(resultado['ascendente'])}\n"
        f"MC: {formatear_grado(resultado['mc'])}\n"
        f"Latitud lunar: {formatear_grado(resultado['luna_latitud'])}\n",
    )



def procesar_excel(ruta_entrada, ruta_salida):
    df = pd.read_excel(ruta_entrada)
    columnas_requeridas = ["FECHA", "HORA", "LATITUD", "LONGITUD"]
    faltantes = [c for c in columnas_requeridas if c not in df.columns]
    if faltantes:
        raise ValueError(f"Faltan columnas: {', '.join(faltantes)}")

    # UTC es opcional; si no existe asumimos -6 (ejemplo México)
    tiene_utc = "UTC" in df.columns

    tiene_ciudad = "CIUDAD" in df.columns
    tiene_pais = "PAIS" in df.columns

    resultados = []
    for _, row in df.iterrows():
        fecha_raw = row["FECHA"]
        hora_raw = row["HORA"]
        latitud = float(row["LATITUD"])
        longitud = float(row["LONGITUD"])
        if tiene_utc and not pd.isna(row["UTC"]):
            try:
                utc_offset = float(row["UTC"])
            except Exception:
                utc_offset = -6
        else:
            utc_offset = -6

        # Normalizar fecha a YYYY-MM-DD string
        if isinstance(fecha_raw, pd.Timestamp) or isinstance(fecha_raw, datetime):
            fecha_texto = pd.to_datetime(fecha_raw).strftime("%Y-%m-%d")
        else:
            s = str(fecha_raw).strip()
            # intentar varios formatos comunes
            parsed = None
            for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
                try:
                    parsed = datetime.strptime(s, fmt)
                    break
                except Exception:
                    continue
            if parsed is None:
                # dejar que calcular_astrologia falle más adelante si es inválido
                fecha_texto = s
            else:
                fecha_texto = parsed.strftime("%Y-%m-%d")

        # Normalizar hora a HH:MM
        if isinstance(hora_raw, pd.Timestamp) or isinstance(hora_raw, datetime):
            hora_texto = pd.to_datetime(hora_raw).strftime("%H:%M")
        else:
            s2 = str(hora_raw).strip()
            # Excel a veces almacena fracción de día como float
            try:
                if s2 == '' or s2.lower() == 'nan':
                    hora_texto = "00:00"
                else:
                    # intentar float
                    hf = float(s2)
                    if 0.0 <= hf < 1.0:
                        total_seconds = hf * 24 * 3600
                        hh = int(total_seconds // 3600)
                        mm = int((total_seconds % 3600) // 60)
                        hora_texto = f"{hh:02d}:{mm:02d}"
                    else:
                        # intentar parsear string HH:MM
                        try:
                            hora_texto = datetime.strptime(s2, "%H:%M").strftime("%H:%M")
                        except Exception:
                            hora_texto = s2
            except Exception:
                hora_texto = s2

        resultado = calcular_astrologia(fecha_texto, hora_texto, utc_offset, latitud, longitud, "P")
        _, asc_signo, asc_grado_en_signo = sign_from_longitude(resultado["ascendente"])
        _, mc_signo, mc_grado_en_signo = sign_from_longitude(resultado["mc"])

        fila_resultado = {
            "FECHA": fecha_texto,
            "HORA": hora_texto,
            "LATITUD": latitud,
            "LONGITUD": longitud,
            "UTC": utc_offset,
        }
        if tiene_ciudad:
            fila_resultado["CIUDAD"] = str(row["CIUDAD"]).strip()
        if tiene_pais:
            fila_resultado["PAIS"] = str(row["PAIS"]).strip()
        # Formatos solicitados: signo en mayúsculas, grados con 1 decimal + '°', casas como 'CASA N'
        luna_signo = resultado["signo"].upper() if resultado.get("signo") else ""
        grados_signo = f"{round(resultado['grado_en_signo'],1)}°" if resultado.get("grado_en_signo") is not None else ""
        casa_text = f"CASA {resultado['casa']}" if resultado.get("casa") is not None else ""
        grados_casa = f"{round(resultado['grado_en_casa'],1)}°" if resultado.get("grado_en_casa") is not None else ""

        fila_resultado.update({
            "LUNA EN SIGNO": luna_signo,
            "GRADOS LUNA EN SIGNO": grados_signo,
            "LUNA EN CASAS": casa_text,
            "GRADOS LUNA EN CASAS": grados_casa,
            "ASCENDENTE EN SIGNO": asc_signo,
            "GRADOS ASCENDENTE EN SIGNO": formatear_grado(asc_grado_en_signo),
            "MC EN SIGNO": mc_signo,
            "GRADOS MC EN SIGNO": formatear_grado(mc_grado_en_signo),
        })
        resultados.append(fila_resultado)

    salida = pd.DataFrame(resultados)
    # Guardar mediante pandas
    salida.to_excel(ruta_salida, index=False)

    # Aplicar color amarillo a las columnas nuevas (si openpyxl disponible)
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import PatternFill
        from openpyxl.utils import get_column_letter

        wb = load_workbook(ruta_salida)
        ws = wb.active
        yellow = PatternFill(fill_type="solid", start_color="FFFF00", end_color="FFFF00")
        headers = {cell.value: cell.column for cell in next(ws.iter_rows(min_row=1, max_row=1))}
        for h in ("LUNA EN SIGNO", "GRADOS LUNA EN SIGNO", "LUNA EN CASAS", "GRADOS LUNA EN CASAS"):
            if h in headers:
                letra = get_column_letter(headers[h])
                for row in ws[f"{letra}1":f"{letra}{ws.max_row}"]:
                    for cell in row:
                        cell.fill = yellow
        wb.save(ruta_salida)
    except Exception:
        # no hacemos fallar si openpyxl no está presente o hay error de estilo
        pass

    return salida


def on_cargar_excel():
    ruta_entrada = filedialog.askopenfilename(title="Selecciona el archivo Excel", filetypes=[("Excel", "*.xlsx;*.xls")])
    if not ruta_entrada:
        return

    ruta_salida = os.path.splitext(ruta_entrada)[0] + "_resultado.xlsx"
    try:
        salida = procesar_excel(ruta_entrada, ruta_salida)
        messagebox.showinfo("Listo", f"Se generó el archivo:\n{ruta_salida}\n\nFilas procesadas: {len(salida)}")
    except Exception as exc:
        messagebox.showerror("Error", str(exc))


def crear_interfaz():
    ventana = tk.Tk()
    ventana.title("Astrología básica con Swiss Ephemeris")
    ventana.geometry("820x560")
    ventana.resizable(False, False)

    frame = ttk.Frame(ventana, padding=16)
    frame.pack(fill=tk.BOTH, expand=True)

    ttk.Label(frame, text="Fecha (YYYY-MM-DD)", font=("Segoe UI", 10)).grid(row=0, column=0, sticky="w", pady=4)
    fecha_entry = ttk.Entry(frame, width=18)
    fecha_entry.grid(row=0, column=1, sticky="w", pady=4)
    fecha_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))

    ttk.Label(frame, text="Hora (HH:MM)", font=("Segoe UI", 10)).grid(row=1, column=0, sticky="w", pady=4)
    hora_entry = ttk.Entry(frame, width=18)
    hora_entry.grid(row=1, column=1, sticky="w", pady=4)
    hora_entry.insert(0, datetime.now().strftime("%H:%M"))

    ttk.Label(frame, text="UTC / zona horaria (ej. -6)", font=("Segoe UI", 10)).grid(row=2, column=0, sticky="w", pady=4)
    utc_entry = ttk.Entry(frame, width=18)
    utc_entry.grid(row=2, column=1, sticky="w", pady=4)
    utc_entry.insert(0, "-6")

    ttk.Label(frame, text="Latitud", font=("Segoe UI", 10)).grid(row=3, column=0, sticky="w", pady=4)
    lat_entry = ttk.Entry(frame, width=18)
    lat_entry.grid(row=3, column=1, sticky="w", pady=4)
    lat_entry.insert(0, "19.4326")

    ttk.Label(frame, text="Longitud", font=("Segoe UI", 10)).grid(row=4, column=0, sticky="w", pady=4)
    lon_entry = ttk.Entry(frame, width=18)
    lon_entry.grid(row=4, column=1, sticky="w", pady=4)
    lon_entry.insert(0, "-99.1332")

    ttk.Label(frame, text="Sistema de casas", font=("Segoe UI", 10)).grid(row=5, column=0, sticky="w", pady=4)
    house_var = tk.StringVar(value="P")
    house_combo = ttk.Combobox(frame, textvariable=house_var, state="readonly", width=16)
    house_combo.grid(row=5, column=1, sticky="w", pady=4)
    house_combo["values"] = [k for k in HOUSE_SYSTEMS.keys()]

    resultado_box = scrolledtext.ScrolledText(frame, width=110, height=16, wrap=tk.WORD)
    resultado_box.grid(row=8, column=0, columnspan=2, sticky="nsew")

    # variables de alcance
    frame.rowconfigure(8, weight=1)
    frame.columnconfigure(1, weight=1)

    def on_calcular_internal():
        try:
            resultado = calcular_astrologia(
                fecha_entry.get(),
                hora_entry.get(),
                utc_entry.get(),
                lat_entry.get(),
                lon_entry.get(),
                house_var.get(),
            )
            mostrar_resultados(resultado, resultado_box)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    calcular_btn = ttk.Button(frame, text="Calcular", command=on_calcular_internal)
    calcular_btn.grid(row=6, column=0, columnspan=2, pady=8)

    excel_btn = ttk.Button(frame, text="Cargar Excel y generar resultado", command=on_cargar_excel)
    excel_btn.grid(row=7, column=0, columnspan=2, pady=4)

    ventana.mainloop()


if __name__ == "__main__":
    crear_interfaz()
