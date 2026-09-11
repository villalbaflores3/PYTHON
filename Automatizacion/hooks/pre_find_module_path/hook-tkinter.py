"""Conservar tkinter aunque la deteccion automatica de PyInstaller falle."""


def pre_find_module_path(hook_api):
    # La instalacion contiene tkinter y Tcl/Tk; su prueba automatica falla por
    # la configuracion local, por lo que no debemos vaciar search_dirs.
    return
