from playwright.sync_api import TimeoutError as PlaywrightTimeoutError


PRIMEFACES_OVERLAYS = (
    ".ui-widget-overlay",
    ".ui-dialog-mask",
    ".ui-blockui",
    ".ui-blockui-document",
    "[id$='_modal']",
)


def wait_primefaces_ready(page, timeout=15000):
    """Espera a que terminen overlays/AJAX comunes de PrimeFaces."""
    page.wait_for_load_state("domcontentloaded")

    try:
        page.wait_for_function(
            """
            () => {
              const ajaxReady =
                !window.PrimeFaces ||
                !PrimeFaces.ajax ||
                !PrimeFaces.ajax.Queue ||
                PrimeFaces.ajax.Queue.isEmpty();

              const visibleOverlay = Array.from(document.querySelectorAll(
                ".ui-widget-overlay, .ui-dialog-mask, .ui-blockui, .ui-blockui-document, [id$='_modal']"
              )).some(el => {
                const style = window.getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                return style.display !== "none" &&
                       style.visibility !== "hidden" &&
                       Number(style.opacity || "1") !== 0 &&
                       rect.width > 0 &&
                       rect.height > 0;
              });

              return ajaxReady && !visibleOverlay;
            }
            """,
            timeout=timeout,
        )
    except PlaywrightTimeoutError:
        # Si el overlay se queda pegado, intentamos cerrar dialogos con ESC.
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)


def click_primefaces(page, selector, timeout=30000):
    """Click robusto para botones PrimeFaces tapados por overlays."""
    wait_primefaces_ready(page)
    locator = page.locator(selector)
    locator.wait_for(state="visible", timeout=timeout)
    locator.scroll_into_view_if_needed(timeout=timeout)

    try:
        locator.click(timeout=timeout)
    except PlaywrightTimeoutError:
        wait_primefaces_ready(page, timeout=5000)
        try:
            locator.click(timeout=5000, force=True)
        except PlaywrightTimeoutError:
            locator.evaluate("el => el.click()")

    wait_primefaces_ready(page)
