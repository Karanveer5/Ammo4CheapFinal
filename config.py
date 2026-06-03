"""Loads YAML configuration once and exposes it as simple objects."""
from __future__ import annotations

import os
from typing import Any, Dict, List

import yaml

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(_ROOT, "config")
PROJECT_ROOT = _ROOT


def _load_yaml(name: str) -> Dict[str, Any]:
    with open(os.path.join(CONFIG_DIR, name), "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class Settings:
    def __init__(self) -> None:
        data = _load_yaml("settings.yaml")
        self.raw = data
        srv = data.get("server", {})
        self.host: str = srv.get("host", "127.0.0.1")
        self.port: int = int(srv.get("port", 8000))

        db = data.get("database", {})
        db_path = db.get("path", "ammo.db")
        self.db_path: str = db_path if os.path.isabs(db_path) else os.path.join(_ROOT, db_path)

        sch = data.get("scheduler", {})
        self.continuous: bool = bool(sch.get("continuous", False))
        self.continuous_gap_seconds: float = float(sch.get("continuous_gap_seconds", 8))
        self.interval_minutes: float = float(sch.get("interval_minutes", 20))
        self.run_on_startup: bool = bool(sch.get("run_on_startup", True))
        self.startup_stagger_seconds: float = float(sch.get("startup_stagger_seconds", 5))

        http = data.get("http", {})
        self.user_agent: str = http.get("user_agent", "AmmoPriceCompare/1.0")
        self.respect_robots: bool = bool(http.get("respect_robots", True))
        self.min_delay_seconds: float = float(http.get("min_delay_seconds", 3.0))
        self.timeout_seconds: float = float(http.get("timeout_seconds", 25))
        self.max_retries: int = int(http.get("max_retries", 3))
        self.backoff_base_seconds: float = float(http.get("backoff_base_seconds", 2.0))
        self.max_pages_per_category: int = int(http.get("max_pages_per_category", 5))


class RetailerConfig:
    def __init__(self, d: Dict[str, Any]) -> None:
        self.key: str = d["key"]
        self.name: str = d["name"]
        self.module: str = d["module"]
        self.enabled: bool = bool(d.get("enabled", True))
        self.base_url: str = d.get("base_url", "")
        self.categories: List[str] = list(d.get("categories", []))
        # Free-form per-retailer options consumed by generic scrapers
        # (e.g. the WooCommerce scraper reads `category_ids` / `category_match`).
        self.options: Dict[str, Any] = dict(d.get("options", {}))


def load_retailers() -> List[RetailerConfig]:
    data = _load_yaml("retailers.yaml")
    return [RetailerConfig(d) for d in data.get("retailers", [])]


settings = Settings()
