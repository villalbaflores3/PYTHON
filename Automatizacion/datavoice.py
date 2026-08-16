# -*- coding: utf-8 -*-
import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from playwright.async_api import async_playwright
import tkinter as tk
from tkinter import simpledialog

BASE_URL     = "https://app61.datavoice.com.mx/GestorDatos_78/"
URL_REPORTE  = "https://app61.datavoice.com.mx/GestorDatos_78/Reports/ReportsManagement"
USUARIO      = "FVILLALBAF"
PASSWORD     = "FVILLALBF4*"
EMPRESA_VAL  = "62"
GRUPO        = "OUT-RENO-PRED"
REPORTE_VAL  = "5131"
URL_SKILLS   = "https://app61.datavoice.com.mx/GestorDatos_78/Skill/SkillAgentes"
URL_WA       = "https://app61.datavoice.com.mx/GestorDatos_78/Reports/Reporteador"
GRUPO_WA     = "G5052"
REPORTE_WA   = "2795"
def _resolver_base_reporte() -> Path:
    """Resuelve la carpeta base de reportes usando OneDrive o el perfil actual."""
    candidatos = []
    for env_name in ("OneDriveCommercial", "OneDrive"):
        value = os.getenv(env_name)
        if value:
            candidatos.append(Path(value))
    home = Path.home()
    candidatos.extend([
        home / "OneDrive - CELULAR EXPRESS SA DE CV",
        home / "CELULAR EXPRESS SA DE CV",
    ])

    for candidate in candidatos:
        if candidate.exists():
            return candidate

    return candidatos[0] if candidatos else home / "OneDrive - CELULAR EXPRESS SA DE CV"

BASE_REPORTE = _resolver_base_reporte()
DOWNLOAD_DIR = BASE_REPORTE / "REPORTE" / "DATAVOICE"
DIR_ASISTENCIA = BASE_REPORTE / "REPORTE" / "ASISTENCIA"
DIR_HIST_AGENTE = BASE_REPORTE / "REPORTE" / "HISTORICO POR AGENTE"
DIR_HIST_WA = BASE_REPORTE / "REPORTE" / "historicoWA" / "historico"

MESES_ES = {1:"enero",2:"febrero",3:"marzo",4:"abril",5:"mayo",6:"junio",
            7:"julio",8:"agosto",9:"septiembre",10:"octubre",11:"noviembre",12:"diciembre"}


def _lunes_n(año: int, mes: int, n: int) -> date:
    """N-esimo lunes del mes (1-based)."""
    d = date(año, mes, 1)
    primer_lunes = d + timedelta(days=(0 - d.weekday()) % 7)
    return primer_lunes + timedelta(weeks=n - 1)


def festivos_mexico(año: int) -> set:
    """Dias festivos oficiales Mexico - Ley Federal del Trabajo Art. 74."""
    return {
        date(año,  1,  1),       # Año Nuevo
        _lunes_n(año,  2, 1),    # Dia de la Constitucion  (1er lunes feb)
        _lunes_n(año,  3, 3),    # Natalicio Benito Juarez (3er lunes mar)
        date(año,  5,  1),       # Dia del Trabajo
        date(año,  9, 16),       # Dia de la Independencia
        _lunes_n(año, 11, 3),    # Dia de la Revolucion    (3er lunes nov)
        date(año, 12, 25),       # Navidad
    }


def dias_habiles_atras(hoy: date, n: int) -> date:
    """Retrocede n dias habiles (lun-sab) excluyendo domingos y festivos MX."""
    festivos = festivos_mexico(hoy.year) | festivos_mexico(hoy.year - 1)
    fecha = hoy
    contados = 0
    while contados < n:
        fecha -= timedelta(days=1)
        if fecha.weekday() != 6 and fecha not in festivos:
            contados += 1
    return fecha


def ultimos_dias_habiles(hoy: date, n: int) -> list[date]:
    """Devuelve los ultimos n dias habiles, del mas antiguo al mas reciente."""
    return [dias_habiles_atras(hoy, i) for i in range(n, 0, -1)]


def pedir_dias_habiles() -> int:
    """Devuelve dias habiles atras: del argumento --dias N, o ventana tkinter."""
    args = sys.argv[1:]
    if "--auto" in args:
        return 1
    for i, a in enumerate(args):
        if a == "--dias" and i + 1 < len(args):
            try:
                return max(1, int(args[i + 1]))
            except ValueError:
                pass

    # Modo interactivo: ventana tkinter
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    n = simpledialog.askinteger(
        "Dias habiles atras",
        "¿Cuantos dias habiles atras descargar?\n\n"
        "  1 = ayer habil  (default)\n"
        "  2 = anteayer habil\n"
        "  3 = hace 3 dias habiles  ...",
        initialvalue=1,
        minvalue=1,
        maxvalue=62,
        parent=root,
    )
    root.destroy()
    return n if n is not None else 1


def pedir_opciones_descarga():
    """Retorna (do_asistencia, do_agentes, do_wa, do_reporte) segun flags CLI.
    Sin flags → todo True.  --skills es retrocompatible: activa asistencia+agentes."""
    args = sys.argv[1:]
    has_skills = "--skills" in args
    new_flags  = {"--asistencia", "--agentes", "--wa", "--reporte"}
    has_any    = bool(new_flags.intersection(args)) or has_skills
    if not has_any:
        return True, True, True, True
    return (
        "--asistencia" in args or has_skills,
        "--agentes"    in args or has_skills,
        "--wa"         in args,
        "--reporte"    in args,
    )


async def login(page):
    """Un solo intento de login. Lanza excepcion si falla."""
    print("[1] Cargando sitio...")
    await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)

    # Esperar que el campo CAPTCHA exista y tenga valor (puede tardar en renderizarse)
    captcha = ""
    for _ in range(20):
        await page.wait_for_timeout(400)
        captcha = (await page.evaluate(
            "() => { const el = document.getElementById('mainCaptcha'); return el ? el.value : ''; }"
        )).replace(" ", "")
        if captcha:
            break

    if not captcha:
        raise Exception("CAPTCHA vacio - la pagina no cargo correctamente")

    await page.fill("#Username", USUARIO)
    await page.fill("#Password", PASSWORD)
    await page.fill("#txtInput", captcha)
    print(f"[1] CAPTCHA: '{captcha}'")

    await page.click("#BtnLogin")
    print("[1] Esperando selector de empresa...")

    try:
        await page.wait_for_selector("#Empresas", timeout=20000)
    except Exception:
        raise Exception(f"#Empresas no aparecio (CAPTCHA incorrecto?). URL: {page.url}")

    await page.select_option("#Empresas", value=EMPRESA_VAL)
    print(f"[1] Empresa seleccionada: {EMPRESA_VAL}")

    # Esperar que la URL salga de /Login/ (el form auto-envia y hace redirect 302)
    try:
        await page.wait_for_url(lambda url: "/Login/" not in url, timeout=30000)
    except Exception:
        raise Exception(f"Login fallido - URL no cambio tras empresa. URL: {page.url}")

    await page.wait_for_load_state("networkidle", timeout=20000)
    print(f"[1] Login OK -> {page.url}")


async def set_daterange(page, fecha_inicio: str, fecha_fin: str = None):
    fin   = fecha_fin if fecha_fin else fecha_inicio
    rango = f"{fecha_inicio}|{fin}"

    ok = await page.evaluate(f"""
    () => {{
        const inp = document.querySelector('input[name="daterange"]');
        if (!inp || !window.jQuery) return false;
        try {{
            const dp = jQuery(inp).data('daterangepicker');
            if (!dp || !dp.startDate || !dp.endDate) return false;

            const [sy,sm,sd] = '{fecha_inicio}'.split('-').map(Number);
            const [ey,em,ed] = '{fin}'.split('-').map(Number);

            // Mutar los objetos moment existentes
            dp.startDate.year(sy).month(sm-1).date(sd)
                        .hour(0).minute(0).second(0).millisecond(0);
            dp.endDate.year(ey).month(em-1).date(ed)
                      .hour(23).minute(59).second(59).millisecond(999);

            // Actualizar el texto del input
            dp.updateElement();

            // 1. Llamar el callback del picker → setea la variable 'fecha' de la pagina
            //    (es distinto al evento jQuery; es la funcion pasada al inicializar el picker)
            if (typeof dp.callback === 'function') {{
                dp.callback(dp.startDate, dp.endDate, '');
            }}
            // 2. Disparar el evento jQuery por si hay listeners adicionales
            jQuery(inp).trigger('apply.daterangepicker', dp);
            return true;
        }} catch(e) {{ return false; }}
    }}
    """)

    if not ok:
        # Fallback: setter nativo + abrir picker + Guardar
        await page.evaluate(f"""
        () => {{
            const inp = document.querySelector('input[name="daterange"]');
            if (!inp) return;
            const s = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value').set;
            s.call(inp, '{rango}');
            inp.dispatchEvent(new Event('input',  {{bubbles: true}}));
            inp.dispatchEvent(new Event('change', {{bubbles: true}}));
        }}
        """)
        await page.wait_for_timeout(400)
        await page.click("input[name='daterange']")
        await page.wait_for_timeout(800)
        try:
            await page.click("button:has-text('Guardar')", timeout=5000)
        except Exception:
            await page.keyboard.press("Escape")

    await page.wait_for_timeout(400)
    print(f"    [daterange] {rango}")


async def dx_select_primero(page, widget_id: str):
    """Abre DevExtreme selectbox y elige el primer item."""
    await page.click(f"#{widget_id} .dx-dropdowneditor-button")
    await page.wait_for_selector(".dx-list-item", state="visible", timeout=10000)
    items = page.locator(".dx-list-item")
    texto = await items.nth(0).inner_text()
    await items.nth(0).click()
    await page.wait_for_timeout(300)
    print(f"    [dx-select] #{widget_id} -> '{texto.strip()}'")
    return texto.strip()


PATCH_WINOPEN = """
() => {
    window.open = function(url) {
        if (url && url !== 'about:blank') window.location.href = url;
        return window;
    };
}
"""




async def descargar_skills(page, fecha_str: str, fecha_nom: str,
                           do_asistencia: bool = True, do_agentes: bool = True):
    print(f"\n[3] Navegando a Skills...")
    await page.goto(URL_SKILLS, wait_until="networkidle", timeout=30000)
    await page.wait_for_timeout(2000)

    # Parchear window.open para que la descarga quede en la misma pestana
    await page.evaluate(PATCH_WINOPEN)

    # Establecer fecha
    await set_daterange(page, fecha_str)
    await page.wait_for_timeout(1000)

    # Generar datos
    print("[3] Generando...")
    await page.click("#btnGenerar")
    await page.wait_for_timeout(3000)

    # Re-inyectar patch por si la carga AJAX lo reseteo
    await page.evaluate(PATCH_WINOPEN)

    # -- Descargar Asistencia (lbheaderbtn5) --
    if do_asistencia:
        DIR_ASISTENCIA.mkdir(parents=True, exist_ok=True)
        print("[3] Descargando Asistencia...")
        async with page.expect_download(timeout=60000) as dl_info:
            await page.click("#lbheaderbtn5")
        dl = await dl_info.value
        ext  = Path(dl.suggested_filename).suffix or ".xlsx"
        ruta = DIR_ASISTENCIA / f"{fecha_nom}{ext}"
        await dl.save_as(str(ruta))
        print(f"[3] Asistencia: {ruta}  ({ruta.stat().st_size:,} bytes)")
        await page.wait_for_timeout(1000)
        await page.evaluate(PATCH_WINOPEN)

    # -- Descargar Skill Agentes (lbheaderbtn) --
    if do_agentes:
        DIR_HIST_AGENTE.mkdir(parents=True, exist_ok=True)
        print("[3] Descargando Skill Agentes...")
        async with page.expect_download(timeout=60000) as dl_info:
            await page.click("#lbheaderbtn")
        dl = await dl_info.value
        ext  = Path(dl.suggested_filename).suffix or ".xlsx"
        ruta = DIR_HIST_AGENTE / f"{fecha_nom}{ext}"
        await dl.save_as(str(ruta))
        print(f"[3] Skill Agentes: {ruta}  ({ruta.stat().st_size:,} bytes)")


async def descargar_whatsapp(page, hoy: date):
    mes_inicio = hoy.strftime("%Y-%m-01")  # primer dia del mes actual
    mes_fin    = hoy.strftime("%Y-%m-%d")  # hoy (igual que el grabador)
    mes_nom    = MESES_ES[hoy.month]       # ej. "junio"
    print(f"\n[4] WhatsApp historico: {mes_inicio} -> {mes_fin}")
    await page.goto(URL_WA, wait_until="networkidle", timeout=30000)
    await page.wait_for_timeout(2000)

    # Fecha: primer dia del mes hasta hoy
    await set_daterange(page, mes_inicio, mes_fin)
    await page.wait_for_timeout(1000)

    # Grupo
    print(f"[4] Grupo: {GRUPO_WA}")
    await page.wait_for_selector("#combogrupos", timeout=10000)
    await page.select_option("#combogrupos", value=GRUPO_WA)
    await page.wait_for_timeout(1500)

    # Reporte (espera que se cargue la lista tras seleccionar grupo)
    print(f"[4] Reporte: {REPORTE_WA}")
    await page.wait_for_selector("#comboreportes", timeout=10000)
    await page.select_option("#comboreportes", value=REPORTE_WA)
    await page.wait_for_timeout(500)

    # Descargar (btnGenerar abre window.open -> parchear antes)
    await page.evaluate(PATCH_WINOPEN)
    print("[4] Generando y descargando...")
    DIR_HIST_WA.mkdir(parents=True, exist_ok=True)
    async with page.expect_download(timeout=2400000) as dl_info:
        await page.click("#btnGenerar")
    dl  = await dl_info.value
    ext = Path(dl.suggested_filename).suffix or ".xlsx"
    ruta = DIR_HIST_WA / f"{mes_nom}{ext}"
    await dl.save_as(str(ruta))
    print(f"[4] WhatsApp: {ruta}  ({ruta.stat().st_size:,} bytes)")


async def descargar_reporte(page, fecha_str: str, fecha_nom: str):
    print(f"\n[2] Navegando al reporte...")
    await page.goto(URL_REPORTE, wait_until="networkidle", timeout=30000)
    await page.wait_for_timeout(2000)

    # 1. Seleccionar grupo
    print(f"[2] Grupo: {GRUPO}")
    await page.wait_for_selector("#combogrupos", timeout=10000)
    await page.select_option("#combogrupos", value=GRUPO)
    await page.wait_for_timeout(1500)

    # 2. Establecer fecha (dia habil anterior)
    await set_daterange(page, fecha_str)
    await page.wait_for_timeout(1000)

    # 3. Seleccionar base (primer item disponible en CboBases)
    print("[2] Seleccionando base...")
    await page.wait_for_selector("#CboBases", timeout=10000)
    await dx_select_primero(page, "CboBases")
    await page.wait_for_timeout(500)

    # 4. Generar reporte (carga graficas)
    print("[2] Generando...")
    await page.click("#btnGenerar")
    await page.wait_for_timeout(3000)

    # 5. Activar exportacion: click en el label del switch (no en el input)
    print("[2] Activando switch Todas las Bases...")
    await page.evaluate("() => document.getElementById('myCheck1').click()")
    await page.wait_for_timeout(800)

    print(f"[2] Seleccionando reporte {REPORTE_VAL}...")
    async with page.expect_download(timeout=300000) as dl_info:
        await page.select_option("#comboreportes", value=REPORTE_VAL)

    download = await dl_info.value
    ext  = Path(download.suggested_filename).suffix or ".xlsx"
    ruta = DOWNLOAD_DIR / f"datavoice_{fecha_nom}{ext}"
    await download.save_as(str(ruta))
    print(f"[2] Guardado: {ruta}  ({ruta.stat().st_size:,} bytes)")
    return str(ruta)


def _ya_existe(carpeta: Path, patron: str) -> bool:
    """True si existe el archivo Excel esperado (.xlsx o .xls)."""
    return any((carpeta / f"{patron}{ext}").is_file() for ext in (".xlsx", ".xls"))


async def crear_navegador(playwright, headless: bool):
    """Intenta lanzar Chromium y, si falla, usa Chrome o Edge si estan instalados."""
    try:
        return await playwright.chromium.launch(headless=headless, args=["--start-maximized"])
    except Exception as first_error:
        print(f"[!] Chromium falló al arrancar: {first_error}")

    for channel in ("chrome", "msedge"):
        try:
            return await playwright.chromium.launch(headless=headless, channel=channel, args=["--start-maximized"])
        except Exception as exc:
            print(f"[!] No se pudo abrir {channel}: {exc}")

    raise RuntimeError("No se pudo abrir Chromium, Chrome ni Edge en esta máquina.")


async def ejecutar(headless=False, max_intentos=5):
    hoy    = date.today()
    n_dias = pedir_dias_habiles()
    do_asistencia, do_agentes, do_wa, do_reporte = pedir_opciones_descarga()

    fechas = ultimos_dias_habiles(hoy, n_dias)
    print(
        f"Fechas a revisar: {fechas[0].strftime('%Y-%m-%d')} -> "
        f"{fechas[-1].strftime('%Y-%m-%d')} ({n_dias} dia(s) habil(es))"
    )

    for d in (DOWNLOAD_DIR, DIR_ASISTENCIA, DIR_HIST_AGENTE, DIR_HIST_WA):
        d.mkdir(parents=True, exist_ok=True)

    tareas = []
    for fecha in fechas:
        fecha_nom = fecha.strftime("%d_%m_%Y")
        falta_asistencia = do_asistencia and not _ya_existe(DIR_ASISTENCIA, fecha_nom)
        falta_agentes = do_agentes and not _ya_existe(DIR_HIST_AGENTE, fecha_nom)
        falta_reporte = do_reporte and not _ya_existe(
            DOWNLOAD_DIR, f"datavoice_{fecha_nom}"
        )
        if do_asistencia and not falta_asistencia:
            print(f"[SKIP] Asistencia {fecha_nom} ya existe.")
        if do_agentes and not falta_agentes:
            print(f"[SKIP] Skill Agentes {fecha_nom} ya existe.")
        if do_reporte and not falta_reporte:
            print(f"[SKIP] Reporte datavoice_{fecha_nom}.xlsx/.xls ya existe.")
        if falta_asistencia or falta_agentes or falta_reporte:
            tareas.append(fecha)

    # WhatsApp NO se salta aunque exista {mes}.xlsx: el rango de fechas es
    # "inicio de mes -> hoy", asi que cada dia trae mas datos y el archivo
    # del mes se debe reemplazar con la version mas reciente.

    print(f"Fechas con descargas pendientes: {len(tareas)}; WhatsApp={do_wa}")

    if not tareas and not do_wa:
        print("Todos los archivos ya existen. Nada que descargar.")
        return None

    async with async_playwright() as p:
        for intento in range(1, max_intentos + 1):
            print(f"\n=== Intento {intento}/{max_intentos} ===")
            browser = await crear_navegador(p, headless=headless)
            context = await browser.new_context(accept_downloads=True, viewport=None)
            await context.clear_cookies()
            page    = await context.new_page()
            try:
                await login(page)
                if do_wa:
                    await descargar_whatsapp(page, hoy)
                    do_wa = False
                ruta = None
                for fecha in tareas:
                    fecha_str = fecha.strftime("%Y-%m-%d")
                    fecha_nom = fecha.strftime("%d_%m_%Y")
                    falta_asistencia = do_asistencia and not _ya_existe(
                        DIR_ASISTENCIA, fecha_nom
                    )
                    falta_agentes = do_agentes and not _ya_existe(
                        DIR_HIST_AGENTE, fecha_nom
                    )
                    falta_reporte = do_reporte and not _ya_existe(
                        DOWNLOAD_DIR, f"datavoice_{fecha_nom}"
                    )
                    if falta_asistencia or falta_agentes:
                        await descargar_skills(
                            page, fecha_str, fecha_nom,
                            do_asistencia=falta_asistencia,
                            do_agentes=falta_agentes,
                        )
                    if falta_reporte:
                        ruta = await descargar_reporte(page, fecha_str, fecha_nom)
                await browser.close()
                return ruta
            except Exception as e:
                print(f"[!] Error en intento {intento}: {e}")
                try:
                    await browser.close()
                except Exception:
                    pass
                if intento < max_intentos:
                    print(f"[!] Reiniciando navegador en 3 segundos...")
                    await asyncio.sleep(3)
                else:
                    raise


if __name__ == "__main__":
    ruta = asyncio.run(ejecutar(headless=False))
    print(f"\nListo: {ruta}")
