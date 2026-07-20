from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from app.settings import get_settings

COLUMNS = [
    "timestamp",
    "call_sid",
    "contact_name",
    "phone",
    "status",
    "interest_level",
    "document_sms_sent",
    "notes",
]


import threading
import pandas as pd

_write_lock = threading.Lock()


def _ensure_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writeheader()


def log_result(
    *,
    call_sid: str,
    contact_name: str,
    phone: str,
    status: str,
    interest_level: str = "",
    document_sms_sent: bool = False,
    notes: str = "",
) -> None:
    path = get_settings().results_path
    with _write_lock:
        _ensure_file(path)
        row = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "call_sid": call_sid,
            "contact_name": contact_name,
            "phone": phone,
            "status": status,
            "interest_level": interest_level,
            "document_sms_sent": str(document_sms_sent),
            "notes": notes,
        }
        with path.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writerow(row)


def get_results() -> list[dict]:
    path = get_settings().results_path
    if not path.exists():
        return []
    with _write_lock:
        with path.open("r", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


# Interest levels that indicate the lead has been fully resolved and should not be re-dialled
_SKIP_INTEREST_LEVELS: frozenset[str] = frozenset({"ready_to_apply", "not_interested", "heard_rates_declined"})


def get_already_called_phones() -> set[str]:
    """Returns a set of normalised phone numbers that reached a definitive outcome."""
    return {
        "".join(c for c in str(row["phone"]) if c.isdigit() or c == "+")
        for row in get_results()
        if row.get("status") == "completed"
        and row.get("interest_level") in _SKIP_INTEREST_LEVELS
        and row.get("phone")
    }


def get_campaign_summary() -> dict:
    results = get_results()
    total = len(results)
    completed = sum(1 for r in results if r.get("status") == "completed")
    busy = sum(1 for r in results if r.get("status") == "busy")
    no_answer = sum(1 for r in results if r.get("status") == "no-answer")
    failed = sum(1 for r in results if r.get("status") in {"failed", "canceled"})
    
    ready_to_apply = sum(1 for r in results if r.get("interest_level") == "ready_to_apply")
    not_interested = sum(1 for r in results if r.get("interest_level") == "not_interested")
    declined_after_rates = sum(1 for r in results if r.get("interest_level") == "heard_rates_declined")
    hung_up = sum(1 for r in results if r.get("interest_level") == "hung_up_mid_call")
    
    sms_sent = sum(1 for r in results if r.get("document_sms_sent") == "True")
    
    return {
        "total_calls_logged": total,
        "completed": completed,
        "busy": busy,
        "no_answer": no_answer,
        "failed": failed,
        "ready_to_apply": ready_to_apply,
        "not_interested": not_interested,
        "declined_after_rates": declined_after_rates,
        "hung_up_mid_call": hung_up,
        "document_sms_sent": sms_sent,
    }


def export_results_excel(output_path: Path) -> None:
    results = get_results()
    if not results:
        # Create empty excel file with columns
        df = pd.DataFrame(columns=COLUMNS)
    else:
        df = pd.DataFrame(results)
    
    # Capitalize column headers and format for excel
    df.columns = [c.replace("_", " ").title() for c in df.columns]
    df.to_excel(output_path, index=False, sheet_name="Call logs")
