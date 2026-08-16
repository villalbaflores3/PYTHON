# -*- coding: utf-8 -*-
import asyncio, sys, io, json
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright, Error as PWError

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE_URL  = "https://app61.datavoice.com.mx/GestorDatos_78/"
REPORTE   = Path(__file__).parent / "reporte_datavoice.txt"
USUARIO   = "FVILLALBAF"
PASSWORD  = "FVILLALBF4*"
MAX_RETRY = 3

lineas = []

def log(msg):
    ts    = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    linea = f"[{ts}] {msg}"
    print(linea)
    lineas.append(linea)

def guardar():
    REPORTE.write_text("\n".join(lineas), encoding="utf-8")
    print(f"\n>>> Reporte guardado en: {REPORTE}")

async def esperar_enter(msg="  Presiona ENTER para continuar..."):
    print(msg)
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, sys.stdin.readline)


# ── JS grabador de eventos ─────────────────────────────────────────────────────
GRABADOR_JS = """
() => {
    if (window.__g) return;
    window.__g = true;

    document.querySelectorAll('form').forEach(f => {
        if (f.target === '_blank') f.target = '_self';
    });

    const _orig = HTMLFormElement.prototype.submit;
    HTMLFormElement.prototype.submit = function() {
        if (this.target === '_blank') this.target = '_self';
        const params = {};
        this.querySelectorAll('input[type=hidden]').forEach(i => {
            if (i.name) params[i.name] = (i.value||'').substring(0,120);
        });
        console.log('__SUBMIT__' + JSON.stringify({
            id: this.id||'', action: this.action||'',
            method: this.method||'', target: this.target||'',
            params: JSON.stringify(params).substring(0,500)
        }));
        _orig.call(this);
    };

    const _origOpen = window.open;
    window.open = function(url, target, features) {
        if (url && url !== 'about:blank') {
            console.log('__WINOPEN__ url=' + url);
            window.location.href = url;
            return window;
        }
        return _origOpen.apply(this, arguments);
    };

    document.addEventListener('click', function(e) {
        const t = e.target, up = t.closest('[onclick]'), el = up||t;
        console.log('__CLICK__' + JSON.stringify({
            tag: el.tagName, id: el.id||'',
            name: el.getAttribute ? (el.getAttribute('name')||'') : '',
            onclick: el.getAttribute ? (el.getAttribute('onclick')||'').substring(0,150) : '',
            type: el.type||'',
            txt: (el.innerText||'').trim().substring(0,80),
            url: location.href
        }));
    }, true);

    document.addEventListener('change', function(e) {
        const el = e.target;
        console.log('__CHANGE__' + JSON.stringify({
            tag: el.tagName, id: el.id||'',
            name: el.getAttribute ? (el.getAttribute('name')||'') : '',
            value: (el.value||'').substring(0,80),
            url: location.href
        }));
    }, true);

    document.addEventListener('submit', function(e) {
        if (e.target.target === '_blank') e.target.target = '_self';
    }, true);
}
"""

async def inyectar(page):
    try:
        await page.evaluate(GRABADOR_JS)
    except Exception as ex:
        log(f"[inyectar] {ex}")

def adjuntar_hooks(page):
    def on_req(r):
        if r.resource_type in ("document", "xhr", "fetch"):
            log(f"REQ  {r.resource_type.upper():8s} {r.method} {r.url}")
    def on_res(r):
        if r.request.resource_type in ("document", "xhr", "fetch"):
            log(f"RESP {r.status} {r.url}")
    def on_nav(frame):
        if frame == page.main_frame:
            log(f"NAV  {frame.url}")
    def on_console(msg):
        txt = msg.text
        if txt.startswith("__CLICK__"):
            try:
                d = json.loads(txt[9:])
                log(f"CLICK  tag={d['tag']} id='{d['id']}' name='{d['name']}' "
                    f"onclick='{d['onclick']}' txt='{d['txt']}' url={d['url']}")
            except Exception:
                log(f"CLICK_RAW {txt}")
        elif txt.startswith("__CHANGE__"):
            try:
                d = json.loads(txt[10:])
                log(f"CHANGE tag={d['tag']} id='{d['id']}' "
                    f"name='{d['name']}' value='{d['value']}'")
            except Exception:
                log(f"CHANGE_RAW {txt}")
        elif txt.startswith("__SUBMIT__"):
            try:
                d = json.loads(txt[10:])
                log(f"SUBMIT id='{d['id']}' action='{d['action']}' "
                    f"target='{d['target']}' params={d['params']}")
            except Exception:
                log(f"SUBMIT_RAW {txt}")
        elif txt.startswith("__WINOPEN__"):
            log(f"WINDOW.OPEN {txt[11:]}")
    def on_dialog(dialog):
        log(f"DIALOG {dialog.type}: '{dialog.message}'")
        asyncio.ensure_future(dialog.dismiss())

    page.on("request",        on_req)
    page.on("response",       on_res)
    page.on("framenavigated", on_nav)
    page.on("console",        on_console)
    page.on("dialog",         on_dialog)
    page.on("load",           lambda: asyncio.ensure_future(inyectar(page)))


# ── Login Datavoice ────────────────────────────────────────────────────────────
async def hacer_login(page, intento=1):
    log(f"--- Login intento {intento}/{MAX_RETRY} ---")
    try:
        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
    except PWError as ex:
        log(f"goto fallido: {ex}")
        if intento < MAX_RETRY:
            await asyncio.sleep(2)
            return await hacer_login(page, intento + 1)
        raise

    await asyncio.sleep(1.5)
    await inyectar(page)

    try:
        await page.wait_for_selector("#Username", timeout=10000)
        await page.fill("#Username", USUARIO)
        await asyncio.sleep(0.3)
        await page.fill("#Password", PASSWORD)
        await asyncio.sleep(0.3)

        captcha = (await page.evaluate(
            "() => document.getElementById('mainCaptcha').value"
        )).replace(" ", "")
        log(f"CAPTCHA: '{captcha}'")
        await page.fill("#txtInput", captcha)
        await asyncio.sleep(0.3)

        await page.evaluate("() => document.getElementById('form').submit()")
    except Exception as ex:
        log(f"Error llenando form: {ex}")
        if intento < MAX_RETRY:
            await asyncio.sleep(2)
            return await hacer_login(page, intento + 1)
        raise

    try:
        await page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    await asyncio.sleep(2)

    url = page.url
    log(f"Post-login: {url}")

    if "Login" in url:
        log("Login fallido (sigue en pantalla de login), reintentando...")
        if intento < MAX_RETRY:
            await asyncio.sleep(2)
            return await hacer_login(page, intento + 1)
        raise Exception("Login fallido despues de todos los intentos")

    # Abrir menu lateral
    try:
        await page.click("button.btn-toggle-menu")
        await asyncio.sleep(1)
        log("Menu lateral abierto")
    except Exception:
        log("btn-toggle-menu no encontrado (menu ya abierto o selector distinto)")

    await inyectar(page)
    return url


# ── Snapshot DOM ───────────────────────────────────────────────────────────────
async def snapshot_dom(page):
    log(f"=== SNAPSHOT DOM -> {page.url} ===")
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    try:
        items = await page.evaluate("""
        () => Array.from(document.querySelectorAll(
                'a[href],button,input[type=submit],input[type=button],[onclick],.dx-button'))
              .map(el => el.tagName
                  + ' | id=' + el.id
                  + ' | onclick=' + (el.getAttribute('onclick')||'').substring(0,120)
                  + ' | txt=' + (el.innerText||'').trim().substring(0,60))
              .join('\\n')
        """)
        log(f"CLICABLES:\n{items or '(ninguno)'}")
    except Exception as ex:
        log(f"Error snapshot clicables: {ex}")
    try:
        forms = await page.evaluate("""
        () => Array.from(document.querySelectorAll('form'))
              .map(f => 'FORM id=' + f.id
                  + ' | action=' + f.action
                  + ' | target=' + f.target
                  + '\\n  inputs: '
                  + Array.from(f.querySelectorAll('input,select,textarea'))
                      .map(i => (i.type||'?') + '#' + i.name + '#' + i.id)
                      .join(', '))
              .join('\\n')
        """)
        log(f"FORMULARIOS:\n{forms or '(ninguno)'}")
    except Exception as ex:
        log(f"Error snapshot forms: {ex}")
    try:
        dxwidgets = await page.evaluate("""
        () => Array.from(document.querySelectorAll('[id]'))
              .filter(el => el.className && el.className.toString().includes('dx-'))
              .map(el => '#' + el.id + ' | class=' + el.className.toString().substring(0,80))
              .join('\\n')
        """)
        log(f"DX-WIDGETS:\n{dxwidgets or '(ninguno)'}")
    except Exception as ex:
        log(f"Error snapshot dx-widgets: {ex}")


# ── Flujo principal ────────────────────────────────────────────────────────────
async def grabar():
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(
                channel="chrome", headless=False, slow_mo=60,
                args=["--start-maximized"]
            )
            log("Browser: Google Chrome")
        except Exception:
            browser = await p.chromium.launch(
                headless=False, slow_mo=60,
                args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"]
            )
            log("Browser: Chromium")

        context = await browser.new_context(
            accept_downloads=True,
            viewport=None
        )
        page = await context.new_page()
        adjuntar_hooks(page)

        log("=== INICIO GRABACION DATAVOICE ===")

        # Solo llena los campos, el usuario da el clic de login
        log("Abriendo sitio y llenando campos...")
        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(1.5)
        await inyectar(page)

        await page.fill("#Username", USUARIO)
        await page.fill("#Password", PASSWORD)
        captcha = (await page.evaluate(
            "() => document.getElementById('mainCaptcha').value"
        )).replace(" ", "")
        await page.fill("#txtInput", captcha)
        log(f"Campos listos. CAPTCHA: '{captcha}'")

        print("\n" + "="*65)
        print("  Campos llenados. Da clic en 'Iniciar Sesion' y navega.")
        print("  Cada clic y navegacion queda registrado.")
        print("  Cuando termines presiona ENTER aqui.")
        print("="*65)

        print("\n" + "="*65)
        print("  PORTAL LISTO - navega al reporte que quieres automatizar")
        print("  Cada clic, cambio y navegacion queda registrado en el log")
        print("  Cuando termines presiona ENTER")
        print("="*65)
        await esperar_enter()

        try:
            await snapshot_dom(page)
        except Exception as ex:
            log(f"Snapshot final: {ex}")

        guardar()

        try:
            await browser.close()
        except Exception:
            pass


asyncio.run(grabar())
