"""Servidor MCP privado para ejecutar Automatizacion CELEX."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings


PYTHON_ROOT = Path(__file__).resolve().parents[2]
AUTOMATIZACION = PYTHON_ROOT / "Automatizacion"
QUERYS = PYTHON_ROOT / "Querys"
DIST_EXE = PYTHON_ROOT / "dist_exe"
LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

Option = Literal["datavoice", "wishpos", "cc2", "seguimiento", "actualizar", "cc1"]

SCRIPTS = {
    "datavoice": AUTOMATIZACION / "datavoice.py",
    "wishpos": AUTOMATIZACION / "wishpos_global_division_v2.py",
    "cc2": QUERYS / "AlimentarDB" / "Limpieza" / "CC2.py",
    "seguimiento": AUTOMATIZACION / "SeguimientoFolios.py",
    "actualizar": QUERYS / "CONSULTAS" / "Actualizar.py",
    "cc1": QUERYS / "AlimentarDB" / "CC1" / "CC1.py",
}
EXES = {
    "wishpos": DIST_EXE / "wishpos_global_division.exe",
    "seguimiento": DIST_EXE / "SeguimientoFolios.exe",
    "cc1": DIST_EXE / "CC1.exe",
}
ORDER = ["datavoice", "wishpos", "cc2", "seguimiento", "actualizar", "cc1"]

_lock = threading.Lock()
_job: dict | None = None
_process: subprocess.Popen | None = None


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _available(option: str) -> bool:
    exe = EXES.get(option)
    return SCRIPTS[option].exists() or bool(exe and exe.exists())


def _command(option: str, dias: int, asistencia: bool, agentes: bool,
             whatsapp: bool, reporte: bool) -> tuple[list[str], Path]:
    script = SCRIPTS[option]
    if option == "datavoice":
        cmd = [sys.executable, str(script), "--dias", str(dias)]
        if asistencia:
            cmd.append("--asistencia")
        if agentes:
            cmd.append("--agentes")
        if whatsapp:
            cmd.append("--wa")
        if reporte:
            cmd.append("--reporte")
        return cmd, script.parent

    # CC2 y Actualizar siempre usan el codigo .py vigente. Las demas tareas
    # conservan el comportamiento del lanzador: exe si existe, .py si no.
    if option in ("cc2", "actualizar") or not EXES.get(option, Path()).exists():
        return [sys.executable, str(script)], script.parent
    exe = EXES[option]
    return [str(exe)], exe.parent


def _worker(job: dict, options: list[str], params: dict) -> None:
    global _process
    log_path = Path(job["log_path"])
    try:
        with log_path.open("a", encoding="utf-8") as log:
            for option in options:
                with _lock:
                    if job.get("cancel_requested"):
                        job["status"] = "cancelled"
                        break
                    job["current"] = option
                    job["updated_at"] = _now()
                cmd, cwd = _command(option, **params)
                log.write(f"\n[{_now()}] INICIANDO {option}\n")
                log.flush()
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(cwd),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                with _lock:
                    _process = proc
                code = proc.wait()
                with _lock:
                    _process = None
                log.write(f"[{_now()}] FIN {option}; codigo={code}\n")
                log.flush()
                if code != 0:
                    raise RuntimeError(f"{option} termino con codigo {code}")
        with _lock:
            if job["status"] != "cancelled":
                job["status"] = "completed"
    except Exception as exc:
        with _lock:
            job["status"] = "failed"
            job["error"] = str(exc)
    finally:
        with _lock:
            job["current"] = None
            job["finished_at"] = _now()
            job["updated_at"] = _now()


server = MCPServer(
    name="automatizacion-celex",
    title="Automatizacion CELEX",
    description="Ejecuta tareas permitidas de CELEX en esta computadora.",
    instructions=(
        "Consulta opciones antes de ejecutar. Confirma con el usuario la seleccion "
        "y usa obtener_estado para revisar el resultado."
    ),
)


@server.tool(description="Lista las automatizaciones permitidas y su disponibilidad.")
def listar_opciones() -> dict:
    return {
        "options": [
            {
                "name": name,
                "script": str(SCRIPTS[name]),
                "available": _available(name),
            }
            for name in ORDER
        ],
        "execution_order": ORDER,
    }


@server.tool(description="Inicia una o varias automatizaciones CELEX en el orden seguro predefinido.")
def ejecutar_automatizacion(
    opciones: list[Option],
    dias: int = 1,
    asistencia: bool = True,
    agentes: bool = True,
    whatsapp: bool = True,
    reporte: bool = True,
) -> dict:
    global _job
    if not opciones:
        raise ValueError("Selecciona al menos una opcion")
    if not 1 <= dias <= 31:
        raise ValueError("dias debe estar entre 1 y 31")
    selected = [name for name in ORDER if name in set(opciones)]
    missing = [name for name in selected if not _available(name)]
    if missing:
        raise FileNotFoundError(f"No disponibles: {', '.join(missing)}")

    with _lock:
        if _job and _job["status"] in ("queued", "running"):
            return {"accepted": False, "reason": "Ya hay una tarea activa", "job": dict(_job)}
        job_id = uuid.uuid4().hex[:12]
        _job = {
            "id": job_id,
            "status": "running",
            "options": selected,
            "current": None,
            "created_at": _now(),
            "updated_at": _now(),
            "finished_at": None,
            "error": None,
            "cancel_requested": False,
            "log_path": str(LOG_DIR / f"{job_id}.log"),
        }
        job = _job

    params = dict(dias=dias, asistencia=asistencia, agentes=agentes,
                  whatsapp=whatsapp, reporte=reporte)
    threading.Thread(target=_worker, args=(job, selected, params), daemon=True).start()
    return {"accepted": True, "job": dict(job)}


@server.tool(description="Devuelve el estado y las ultimas lineas del trabajo CELEX.")
def obtener_estado(lineas: int = 80) -> dict:
    with _lock:
        snapshot = dict(_job) if _job else None
    if not snapshot:
        return {"job": None, "message": "No se ha ejecutado ningun trabajo en esta sesion"}
    path = Path(snapshot["log_path"])
    output = ""
    if path.exists():
        output = "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1, min(lineas, 300)):])
    snapshot.pop("log_path", None)
    return {"job": snapshot, "output": output}


@server.tool(description="Detiene el trabajo CELEX activo; no elimina sus archivos ni registros.")
def detener_automatizacion() -> dict:
    with _lock:
        if not _job or _job["status"] not in ("queued", "running"):
            return {"stopped": False, "message": "No hay un trabajo activo"}
        _job["cancel_requested"] = True
        proc = _process
        job_id = _job["id"]
    if proc and proc.poll() is None:
        proc.terminate()
    return {"stopped": True, "job_id": job_id}


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP de Automatizacion CELEX")
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="streamable-http")
    parser.add_argument("--host", default=os.getenv("CELEX_MCP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("CELEX_MCP_PORT", "8876")))
    args = parser.parse_args()
    if args.transport == "stdio":
        server.run(transport="stdio")
    else:
        tailscale_host = os.getenv("CELEX_TAILSCALE_HOST", "telcel.tailc03818.ts.net")
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                f"127.0.0.1:{args.port}",
                f"localhost:{args.port}",
                tailscale_host,
            ],
            allowed_origins=[f"https://{tailscale_host}"],
        )
        server.run(transport="streamable-http", host=args.host, port=args.port,
                   streamable_http_path="/mcp", stateless_http=True,
                   transport_security=security)


if __name__ == "__main__":
    main()
