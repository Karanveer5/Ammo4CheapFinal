"""FastAPI app: serves the SPA and the JSON API the frontend consumes."""
from __future__ import annotations

import logging
import os
import threading

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db, scheduler
from .config import PROJECT_ROOT, load_retailers, settings
from .parsing import CALIBERS, CALIBER_KEYS

log = logging.getLogger("api")

STATIC_DIR = os.path.join(PROJECT_ROOT, "static")

app = FastAPI(title="Canadian Ammo Price Compare", version="1.0")


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    # Seed status rows so the UI shows every configured retailer immediately.
    for cfg in load_retailers():
        existing = {s["retailer_key"] for s in db.get_status()}
        if cfg.key not in existing:
            db.update_status(cfg.key, cfg.name, cfg.enabled,
                             "stub" if not cfg.enabled else "pending",
                             "waiting for first scrape" if cfg.enabled else "stub", 0)
    scheduler.start()


@app.on_event("shutdown")
def _shutdown() -> None:
    scheduler.shutdown()


@app.get("/api/calibers")
def api_calibers():
    counts = db.caliber_counts()
    return [
        {"key": c["key"], "label": c["label"], "count": counts.get(c["key"], 0)}
        for c in CALIBERS
    ]


@app.get("/api/listings/{caliber_key}")
def api_listings(caliber_key: str):
    if caliber_key not in CALIBER_KEYS:
        raise HTTPException(status_code=404, detail="unknown caliber")
    return db.get_listings(caliber_key)


@app.get("/api/status")
def api_status():
    return {
        "retailers": db.get_status(),
        "interval_minutes": settings.interval_minutes,
        "respect_robots": settings.respect_robots,
    }


@app.post("/api/refresh")
def api_refresh():
    """Trigger an immediate scrape of all retailers (runs in background)."""
    threading.Thread(target=scheduler.scrape_all_now, name="manual-refresh", daemon=True).start()
    return JSONResponse({"started": True})


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


# Static assets (app.js, style.css) served under /static.
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
