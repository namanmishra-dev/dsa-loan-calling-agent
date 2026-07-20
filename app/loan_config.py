from __future__ import annotations

import yaml

from app.settings import get_settings


# Simple in-process cache keyed by the config file path string.
# The cache is invalidated whenever the path changes (e.g. settings reload).
_loan_config_cache: dict[str, dict] = {}


def load_loan_config() -> dict:
    path = get_settings().loan_config_path
    key = str(path)
    if key not in _loan_config_cache:
        if not path.exists():
            _loan_config_cache[key] = {}
        else:
            with path.open("r", encoding="utf-8") as f:
                _loan_config_cache[key] = yaml.safe_load(f) or {}
    return _loan_config_cache[key]


def invalidate_loan_config_cache() -> None:
    """Call this after the YAML is saved via the API so the cache is refreshed."""
    _loan_config_cache.clear()


def rates_speech() -> str:
    cfg = load_loan_config()
    parts: list[str] = []
    for p in cfg.get("products", []):
        parts.append(
            f"{p['name']}: ब्याज दर {p['interest_rate']} से शुरू, "
            f"अवधि {p['tenure']}, अधिकतम राशि {p['max_amount']}।"
        )
    return " ".join(parts)


def documents_list_text() -> str:
    cfg = load_loan_config()
    lines = cfg.get("documents_required", [])
    return "\n".join(f"• {doc}" for doc in lines)
