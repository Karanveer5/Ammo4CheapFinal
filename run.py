#!/usr/bin/env python3
"""One-command launcher for the Canadian Ammo Price Compare app.

    python run.py

On first run, if dependencies are missing it creates a local .venv, installs
requirements.txt into it, and re-executes itself with that interpreter. After
that it just starts the FastAPI server (which in turn starts the scheduler and
kicks off an immediate scrape so the UI has data on first load).

Flags:
    --no-install   don't auto-create the venv / install deps (fail if missing)
    --reset-db     delete the SQLite database before starting (fresh scrape)
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_DIR = os.path.join(ROOT, ".venv")
REQUIREMENTS = os.path.join(ROOT, "requirements.txt")

REQUIRED_MODULES = ["fastapi", "uvicorn", "requests", "bs4", "lxml", "apscheduler", "yaml"]


def _venv_python() -> str:
    if os.name == "nt":
        return os.path.join(VENV_DIR, "Scripts", "python.exe")
    return os.path.join(VENV_DIR, "bin", "python")


def _have_deps() -> bool:
    import importlib.util
    return all(importlib.util.find_spec(m) is not None for m in REQUIRED_MODULES)


def _bootstrap_and_reexec() -> None:
    """Create .venv, install deps, then re-run this script with the venv python."""
    if "--no-install" in sys.argv:
        print("Missing dependencies and --no-install set. Run: pip install -r requirements.txt")
        sys.exit(1)

    if not os.path.isdir(VENV_DIR):
        print(">> Creating virtual environment in .venv ...")
        subprocess.check_call([sys.executable, "-m", "venv", VENV_DIR])

    py = _venv_python()
    print(">> Installing dependencies (first run only) ...")
    subprocess.check_call([py, "-m", "pip", "install", "--upgrade", "pip", "-q"])
    subprocess.check_call([py, "-m", "pip", "install", "-q", "-r", REQUIREMENTS])

    print(">> Restarting with the virtual environment ...")
    os.execv(py, [py, os.path.abspath(__file__), *[a for a in sys.argv[1:] if a != "--no-install"]])


def main() -> None:
    os.chdir(ROOT)

    if not _have_deps():
        _bootstrap_and_reexec()
        return  # _bootstrap_and_reexec execs, never returns

    if "--reset-db" in sys.argv:
        from app.config import settings
        if os.path.exists(settings.db_path):
            os.remove(settings.db_path)
            print(f">> Removed {settings.db_path}")

    import uvicorn
    from app.config import settings

    # Hosting platforms (Render, Railway, Fly.io, Heroku, etc.) inject the port
    # to bind via $PORT and expect the process to listen on 0.0.0.0. When $PORT
    # is set we honour it and bind all interfaces; otherwise fall back to the
    # values in config/settings.yaml (the local ::1 loopback setup). $HOST can
    # override the bind address explicitly if needed.
    env_port = os.environ.get("PORT")
    host = os.environ.get("HOST") or ("0.0.0.0" if env_port else settings.host)
    port = int(env_port) if env_port else settings.port

    print("=" * 64)
    print(" Canadian Ammo Price Compare")
    _shown_host = "localhost" if host in ("::1", "::", "0.0.0.0") else host
    print(f" Open http://{_shown_host}:{port} in your browser")
    if settings.continuous:
        print(f" CONTINUOUS scraping: rolling one site at a time, "
              f"{settings.continuous_gap_seconds}s between sites")
    else:
        print(f" Re-scraping every {settings.interval_minutes} min (see config/settings.yaml)")
    print("=" * 64)

    uvicorn.run("app.api:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
