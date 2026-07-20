from __future__ import annotations

import asyncio
import shutil
import time
from pathlib import Path
import logging
from urllib.parse import urlencode

import pandas as pd
from twilio.rest import Client

from app.settings import get_settings

logger = logging.getLogger(__name__)


def load_contacts(path: Path | None = None) -> pd.DataFrame:
    settings = get_settings()
    csv_path = path or settings.contacts_path
    sample_path = settings.data_dir / "contacts.sample.csv"

    # Auto-copy sample file if contacts.csv is missing
    if not csv_path.exists():
        if sample_path.exists():
            logger.info("Contacts file missing, copying sample to: %s", csv_path)
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(sample_path, csv_path)
        else:
            raise FileNotFoundError(
                f"Contacts file not found: {csv_path}\n"
                "Copy data/contacts.sample.csv to data/contacts.csv and add your leads."
            )

    # Detect extension and read accordingly
    ext = csv_path.suffix.lower()
    if ext in {".xlsx", ".xls"}:
        df = pd.read_excel(csv_path)
    else:
        df = pd.read_csv(csv_path)

    # Flexible column matching
    cols_map = {}
    for col in df.columns:
        c_lower = str(col).lower().strip()
        if "name" in c_lower:
            cols_map["name"] = col
        elif "phone" in c_lower or "mobile" in c_lower or "contact" in c_lower:
            cols_map["phone"] = col

    if "name" not in cols_map or "phone" not in cols_map:
        raise ValueError(f"Contacts file must include columns for Name and Phone. Found columns: {list(df.columns)}")
    else:
        df = df.rename(columns={cols_map["name"]: "name", cols_map["phone"]: "phone"})

    # Clean data
    df = df.dropna(subset=["name", "phone"])
    df.columns = [c.lower().strip() for c in df.columns]
    return df


def _normalize_phone(raw: str) -> str:
    """Normalise a phone number string to E.164 format in a single pass."""
    s = str(raw)
    has_plus = s.startswith("+")
    # Collect only digit characters in one pass
    digits_only = "".join(c for c in s if c.isdigit())
    if has_plus:
        return f"+{digits_only}"
    if len(digits_only) == 10:
        return f"+91{digits_only}"
    if len(digits_only) == 12 and digits_only.startswith("91"):
        return f"+{digits_only}"
    return f"+{digits_only}" if digits_only else raw


def _filter_contacts(
    df: "pd.DataFrame", already_called: set[str], limit: int | None = None
) -> list[tuple[str, str]]:
    """Filter the contacts dataframe to only uncalled contacts, applying an optional limit.
    
    Returns a list of (name, phone) tuples ready for dialling.
    """
    contacts: list[tuple[str, str]] = []
    for _, row in df.iterrows():
        name = str(row["name"]).strip()
        phone = str(row["phone"]).strip()
        if _normalize_phone(phone) in already_called:
            continue
        contacts.append((name, phone))
    if limit:
        contacts = contacts[:limit]
    return contacts


def dial_contact(client: Client, name: str, phone: str) -> str:
    settings = get_settings()
    if not settings.public_base_url:
        raise RuntimeError("PUBLIC_BASE_URL is required so Twilio can reach your webhooks.")

    to = _normalize_phone(phone)

    params = urlencode({"name": name, "phone": to})
    webhook = f"{settings.public_base_url.rstrip('/')}/voice/start?{params}"

    call = client.calls.create(
        to=to,
        from_=settings.twilio_phone_number,
        url=webhook,
        method="GET",
        status_callback=f"{settings.public_base_url.rstrip('/')}/voice/status",
        status_callback_event=["completed", "busy", "no-answer", "failed"],
        status_callback_method="POST",
    )
    return call.sid


class CampaignManager:
    def __init__(self) -> None:
        self.is_running = False
        self.current_index = 0
        self.total_contacts = 0
        self.logs: list[str] = []
        self.should_stop = False
        self.active_task: asyncio.Task | None = None

    def start(self, limit: int | None = None) -> bool:
        if self.is_running:
            return False
        self.is_running = True
        self.should_stop = False
        self.current_index = 0
        self.total_contacts = 0
        self.logs = []
        self.active_task = asyncio.create_task(self._run_loop(limit))
        return True

    def stop(self) -> bool:
        if not self.is_running:
            return False
        self.should_stop = True
        if self.active_task:
            self.active_task.cancel()
        self.is_running = False
        self.logs.append("Campaign stopped by administrator.")
        return True

    async def _run_loop(self, limit: int | None = None) -> None:
        try:
            settings = get_settings()
            df = load_contacts()

            from app.results import get_already_called_phones
            already_called = get_already_called_phones()

            valid_contacts = _filter_contacts(df, already_called, limit)

            # Log skipped contacts count for visibility
            skipped = len(df) - len(valid_contacts)
            if skipped:
                self.logs.append(f"Skipping {skipped} already-called contact(s).")
            
            self.total_contacts = len(valid_contacts)
            self.logs.append(f"Campaign started. Found {self.total_contacts} contacts to call.")
            
            if self.total_contacts == 0:
                self.logs.append("No new contacts to dial.")
                return

            if not settings.twilio_account_sid:
                self.logs.append("Error: Twilio Credentials are missing in settings.")
                return

            client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

            for i, (name, phone) in enumerate(valid_contacts):
                if self.should_stop:
                    break
                self.current_index = i + 1
                self.logs.append(f"[{self.current_index}/{self.total_contacts}] Calling {name} at {phone}...")
                
                try:
                    # Execute dial in executor to avoid blocking event loop
                    loop = asyncio.get_running_loop()
                    sid = await loop.run_in_executor(None, dial_contact, client, name, phone)
                    self.logs.append(f"  Call initiated. SID: {sid}")

                    # Immediately send WhatsApp with loan details + thank-you to the contact
                    from app.sms import send_call_initiated_whatsapp
                    normalized = _normalize_phone(phone)
                    whatsapp_sid = await loop.run_in_executor(
                        None, send_call_initiated_whatsapp, normalized, name
                    )
                    if whatsapp_sid:
                        self.logs.append(f"  WhatsApp sent to {name} ({normalized}). SID: {whatsapp_sid}")
                    else:
                        self.logs.append(f"  WhatsApp to {name} skipped or failed (check logs).")
                except Exception as e:
                    self.logs.append(f"  Error calling {name}: {e}")
                    logger.exception("Dial error for contact %s: %s", name, e)

                # Delay between calls
                if i < self.total_contacts - 1 and not self.should_stop:
                    self.logs.append(f"Waiting {settings.call_delay_seconds} seconds before the next dial...")
                    for _ in range(settings.call_delay_seconds):
                        if self.should_stop:
                            break
                        await asyncio.sleep(1)
            
            self.logs.append("Campaign campaign completed.")
        except asyncio.CancelledError:
            self.logs.append("Campaign execution was cancelled.")
        except Exception as e:
            self.logs.append(f"Campaign error: {e}")
            logger.exception("Error running campaign: %s", e)
        finally:
            self.is_running = False


# Global singleton instance
campaign_manager = CampaignManager()


def run_campaign(limit: int | None = None, dry_run: bool = False) -> list[str]:
    """Legacy entry point for script execution."""
    settings = get_settings()
    df = load_contacts()

    from app.results import get_already_called_phones
    already_called = get_already_called_phones()

    filtered_contacts = _filter_contacts(df, already_called, limit)

    if dry_run:
        print("Dry run — would call:")
        for name, phone in filtered_contacts:
            print(f"  {name}: {_normalize_phone(phone)}")
        return []

    if not settings.twilio_account_sid:
        raise RuntimeError("Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in .env")

    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    sids: list[str] = []

    for i, (name, phone) in enumerate(filtered_contacts):
        print(f"Calling {name} at {phone}...")
        try:
            sid = dial_contact(client, name, phone)
            sids.append(sid)
            print(f"  Call SID: {sid}")
        except Exception as e:
            print(f"  Failed to dial {name}: {e}")

        if i < len(filtered_contacts) - 1:
            time.sleep(settings.call_delay_seconds)

    return sids
