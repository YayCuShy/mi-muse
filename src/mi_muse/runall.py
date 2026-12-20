"""Siempre encendido: bot, scheduler y vigilante en un solo comando.

`mi-muse todo` levanta los tres procesos (Telegram solo si hay
token) y reinicia el que se caiga, con espera creciente. Ctrl+C los
para todos. Es lo que ejecuta el contenedor Docker y la unidad
systemd de ejemplo, pero funciona igual sin Docker.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time


def services_to_run() -> list[str]:
    """Servicios según configuración: vigilar y scheduler siempre;
    Telegram solo si hay token."""
    services = ["vigilar", "scheduler"]
    if os.getenv("TELEGRAM_BOT_TOKEN"):
        services.insert(0, "telegram")
    return services


def service_command(service: str) -> list[str]:
    return [sys.executable, "-m", "mi_muse.cli", service]


def run_all(
    services: list[str] | None = None,
    popen=subprocess.Popen,
    sleep=time.sleep,
    max_restarts: int | None = None,
) -> None:
    """Supervisor simple: arranca, vigila y reinicia lo que caiga."""
    from dotenv import load_dotenv

    load_dotenv()
    services = services if services is not None else services_to_run()
    if not services:
        print("Nada que arrancar.")
        return
    print(
        "Mi Muse siempre encendido: " + ", ".join(services)
        + ". Ctrl+C para parar todo.",
        flush=True,
    )
    processes: dict[str, object] = {}
    restarts: dict[str, int] = {service: 0 for service in services}
    try:
        while True:
            for service in services:
                process = processes.get(service)
                if process is None or process.poll() is not None:
                    if process is not None:
                        restarts[service] += 1
                        if (
                            max_restarts is not None
                            and restarts[service] > max_restarts
                        ):
                            print(
                                f"{service} se cayó demasiadas veces; "
                                "lo dejo parado.",
                                flush=True,
                            )
                            processes.pop(service, None)
                            services = [s for s in services if s != service]
                            continue
                        wait = min(60, 5 * restarts[service])
                        print(
                            f"{service} terminó (código "
                            f"{process.returncode}); reinicio en {wait} s.",
                            flush=True,
                        )
                        sleep(wait)
                    processes[service] = popen(service_command(service))
            if not services:
                return
            sleep(2)
    except KeyboardInterrupt:
        print("\nParando todo…", flush=True)
    finally:
        for process in processes.values():
            try:
                process.terminate()
            except Exception:
                pass
        for process in processes.values():
            try:
                process.wait(timeout=10)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
