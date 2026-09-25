"""Conector sencillo para la API de GoHighLevel (HighLevel).

Uso:
    1. Copia .env.example como .env y completa sus valores.
    2. Ejecuta: python ghl_api.py probar
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://services.leadconnectorhq.com"


def cargar_env(ruta: Path = Path(".env")) -> None:
    """Carga un .env básico sin instalar dependencias externas."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip("\"'"))


class ErrorGHL(RuntimeError):
    """Error devuelto por la API de HighLevel."""


class ClienteGHL:
    def __init__(self, token: str, location_id: str) -> None:
        if not token or token == "PEGA_AQUI_TU_TOKEN":
            raise ValueError("Falta GHL_API_TOKEN en el archivo .env")
        if not location_id or location_id == "PEGA_AQUI_TU_LOCATION_ID":
            raise ValueError("Falta GHL_LOCATION_ID en el archivo .env")
        self.token = token
        self.location_id = location_id

    def solicitar(
        self,
        metodo: str,
        ruta: str,
        *,
        datos: dict[str, Any] | None = None,
        version: str = "2021-07-28",
    ) -> dict[str, Any]:
        cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
        solicitud = Request(
            f"{BASE_URL}{ruta}",
            data=cuerpo,
            method=metodo,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Version": version,
            },
        )
        try:
            with urlopen(solicitud, timeout=30) as respuesta:
                contenido = respuesta.read().decode("utf-8")
                return json.loads(contenido) if contenido else {}
        except HTTPError as exc:
            detalle = exc.read().decode("utf-8", errors="replace")
            raise ErrorGHL(f"HighLevel respondió HTTP {exc.code}: {detalle}") from exc
        except URLError as exc:
            raise ErrorGHL(f"No se pudo conectar con HighLevel: {exc.reason}") from exc

    def probar_conexion(self) -> dict[str, Any]:
        """Consulta la subcuenta para validar token, permisos y location ID."""
        return self.solicitar("GET", f"/locations/{self.location_id}")

    def obtener_contacto(self, contact_id: str) -> dict[str, Any]:
        return self.solicitar("GET", f"/contacts/{contact_id}", version="v3")

    def crear_contacto(
        self, nombre: str, apellido: str, email: str, telefono: str = ""
    ) -> dict[str, Any]:
        datos = {
            "firstName": nombre,
            "lastName": apellido,
            "email": email,
            "locationId": self.location_id,
        }
        if telefono:
            datos["phone"] = telefono
        return self.solicitar("POST", "/contacts/", datos=datos, version="v3")


def crear_cliente() -> ClienteGHL:
    cargar_env(Path(__file__).with_name(".env"))
    return ClienteGHL(
        token=os.getenv("GHL_API_TOKEN", ""),
        location_id=os.getenv("GHL_LOCATION_ID", ""),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Conector para la API de HighLevel")
    subcomandos = parser.add_subparsers(dest="comando", required=True)
    subcomandos.add_parser("probar", help="Valida token y location ID")

    obtener = subcomandos.add_parser("contacto", help="Consulta un contacto")
    obtener.add_argument("contact_id")

    crear = subcomandos.add_parser("crear-contacto", help="Crea un contacto")
    crear.add_argument("--nombre", required=True)
    crear.add_argument("--apellido", default="")
    crear.add_argument("--email", required=True)
    crear.add_argument("--telefono", default="")

    args = parser.parse_args()
    try:
        cliente = crear_cliente()
        if args.comando == "probar":
            resultado = cliente.probar_conexion()
        elif args.comando == "contacto":
            resultado = cliente.obtener_contacto(args.contact_id)
        else:
            resultado = cliente.crear_contacto(
                args.nombre, args.apellido, args.email, args.telefono
            )
        print(json.dumps(resultado, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, ErrorGHL) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
