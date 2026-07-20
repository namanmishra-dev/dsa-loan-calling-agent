from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional
import uuid
import tempfile
import yaml

from fastapi import FastAPI, Form, Query, Request, UploadFile, File
from fastapi.responses import PlainTextResponse, HTMLResponse, FileResponse
from starlette.middleware.base import BaseHTTPMiddleware
import pandas as pd
from twilio.twiml.voice_response import VoiceResponse

from app.call_flow import (
    twiml_confirm_number,
    twiml_interest,
    twiml_ready,
    twiml_start,
)
from app.campaign import campaign_manager, load_contacts, _normalize_phone
from app.results import log_result, get_results, get_campaign_summary, export_results_excel
from app.settings import get_settings, ROOT

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="DSA Loan Calling Agent", version="2.0.0")


def _fallback_voice_twiml(message: str) -> str:
    response = VoiceResponse()
    response.say(message, voice="Polly.Aditi", language="hi-IN")
    response.hangup()
    return str(response)


class VoiceFallbackMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith("/voice/"):
            return await call_next(request)

        try:
            return await call_next(request)
        except Exception as exc:
            logger.exception("Voice webhook failed for %s: %s", request.url.path, exc)
            return PlainTextResponse(
                _fallback_voice_twiml(
                    "माफ़ कीजिए, वर्तमान में सेवा में समस्या आ रही है। कृपया थोड़ी देर बाद फिर से कोशिश करें।"
                ),
                media_type="application/xml",
            )


app.add_middleware(VoiceFallbackMiddleware)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Serve static audio cache files
@app.get("/audio/{text_hash}.mp3")
def serve_audio(text_hash: str) -> FileResponse:
    settings = get_settings()
    file_path = settings.audio_cache_dir / f"{text_hash}.mp3"
    if not file_path.exists():
        return PlainTextResponse("Audio file not found", status_code=404)
    return FileResponse(file_path, media_type="audio/mpeg")


# Dashboard Home Endpoint
@app.get("/", response_class=HTMLResponse)
def serve_dashboard() -> HTMLResponse:
    settings = get_settings()
    template_path = Path(__file__).parent / "templates" / "dashboard.html"
    if not template_path.exists():
        # Fallback inline minimal HTML if template is missing
        return HTMLResponse("<h1>Dashboard Template Missing</h1>", status_code=404)
    
    with template_path.open("r", encoding="utf-8") as f:
        html_content = f.read()
    return HTMLResponse(content=html_content)


# --- API Endpoints for Dashboard ---

@app.get("/api/contacts")
def api_get_contacts() -> list[dict]:
    try:
        df = load_contacts()
        # Return index for front-end spreadsheet editing
        df["id"] = range(len(df))
        return df.to_dict(orient="records")
    except Exception as e:
        logger.error("Error loading contacts: %s", e)
        return []


@app.post("/api/contacts")
async def api_save_contacts(request: Request) -> dict:
    """Saves all contacts from the client spreadsheet grid."""
    settings = get_settings()
    contacts = await request.json()  # expects a list of {name, phone}
    
    # Save back to CSV
    df = pd.DataFrame(contacts)
    if not df.empty:
        # Keep only name and phone, clean them
        if "name" in df.columns and "phone" in df.columns:
            df = df[["name", "phone"]]
        df.to_csv(settings.contacts_path, index=False)
    else:
        # Save header only
        pd.DataFrame(columns=["name", "phone"]).to_csv(settings.contacts_path, index=False)
        
    return {"status": "success", "count": len(contacts)}


@app.post("/api/contacts/upload")
async def api_upload_contacts(file: UploadFile = File(...)) -> dict:
    settings = get_settings()
    filename = file.filename or "contacts.csv"
    ext = Path(filename).suffix.lower()
    
    try:
        # Save uploaded file to temp file to read
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(await file.read())
            tmp_path = Path(tmp.name)
            
        # Parse based on extension
        if ext in {".xlsx", ".xls"}:
            df = pd.read_excel(tmp_path)
        else:
            df = pd.read_csv(tmp_path)
            
        # Clean up temp file
        tmp_path.unlink()
        
        # Check standard headers
        cols_map = {}
        for col in df.columns:
            c_lower = str(col).lower().strip()
            if "name" in c_lower:
                cols_map["name"] = col
            elif "phone" in c_lower or "mobile" in c_lower or "contact" in c_lower:
                cols_map["phone"] = col
                
        if "name" in cols_map and "phone" in cols_map:
            df = df.rename(columns={cols_map["name"]: "name", cols_map["phone"]: "phone"})
            df = df[["name", "phone"]]
        else:
            # Overwrite/raise headers error
            return {"status": "error", "message": "Missing 'name' and 'phone' columns in file."}
            
        df = df.dropna(subset=["name", "phone"])
        df.to_csv(settings.contacts_path, index=False)
        return {"status": "success", "count": len(df)}
        
    except Exception as e:
        logger.exception("Upload failed: %s", e)
        return {"status": "error", "message": str(e)}


@app.post("/api/contacts/clear")
def api_clear_contacts() -> dict:
    settings = get_settings()
    pd.DataFrame(columns=["name", "phone"]).to_csv(settings.contacts_path, index=False)
    return {"status": "success"}


@app.get("/api/results")
def api_get_results() -> list[dict]:
    return get_results()


@app.get("/api/results/hot")
def api_get_hot_leads() -> list[dict]:
    results = get_results()
    # Filter for ready_to_apply
    return [r for r in results if r.get("interest_level") == "ready_to_apply"]


@app.get("/api/results/export")
def api_export_results() -> FileResponse:
    # Generate temporary Excel file
    temp_dir = Path(tempfile.gettempdir())
    file_id = uuid.uuid4().hex
    output_path = temp_dir / f"dsa_call_results_{file_id}.xlsx"
    export_results_excel(output_path)
    return FileResponse(
        output_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="dsa_call_results.xlsx"
    )


@app.get("/api/summary")
def api_get_summary() -> dict:
    summary = get_campaign_summary()
    # Add contacts breakdown
    try:
        contacts_count = len(load_contacts())
    except Exception:
        contacts_count = 0
    summary["contacts_total"] = contacts_count
    return summary


@app.get("/api/settings")
def api_get_settings() -> dict:
    settings = get_settings()
    return {
        "twilio_account_sid": settings.twilio_account_sid,
        "twilio_auth_token": settings.twilio_auth_token,
        "twilio_phone_number": settings.twilio_phone_number,
        "public_base_url": settings.public_base_url,
        "agent_name": settings.agent_name,
        "company_name": settings.company_name,
        "call_delay_seconds": settings.call_delay_seconds,
        "message_channel": settings.message_channel,
        "twilio_whatsapp_from": settings.twilio_whatsapp_from,
        "elevenlabs_api_key": settings.elevenlabs_api_key,
        "elevenlabs_voice_id": settings.elevenlabs_voice_id,
        "admin_notification_phone": settings.admin_notification_phone,
    }


@app.post("/api/settings")
async def api_save_settings(request: Request) -> dict:
    updates = await request.json()
    settings = get_settings()
    env_path = ROOT / ".env"
    
    existing = {}
    if env_path.exists():
        with env_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    parts = line.split("=", 1)
                    if len(parts) == 2:
                        existing[parts[0].strip().upper()] = parts[1].strip()
                        
    for k, v in updates.items():
        existing[k.strip().upper()] = str(v).strip()
        
    with env_path.open("w", encoding="utf-8") as f:
        f.write("# Environment settings saved by DSA web dashboard\n")
        for k, v in existing.items():
            f.write(f"{k}={v}\n")
            
    get_settings.cache_clear()
    return {"status": "success"}


@app.get("/api/products")
def api_get_products() -> dict:
    settings = get_settings()
    if not settings.loan_config_path.exists():
        return {}
    with settings.loan_config_path.open("r", encoding="utf-8") as f:
        # Return yaml as raw text and parsed dict
        content = f.read()
        try:
            parsed = yaml.safe_load(content)
        except Exception:
            parsed = {}
        return {"raw": content, "parsed": parsed}


@app.post("/api/products")
async def api_save_products(request: Request) -> dict:
    data = await request.json()
    settings = get_settings()
    raw_yaml = data.get("raw", "")

    # Try parsing first to check validity
    try:
        yaml.safe_load(raw_yaml)
    except Exception as e:
        return {"status": "error", "message": f"Invalid YAML: {e}"}

    settings.loan_config_path.parent.mkdir(parents=True, exist_ok=True)
    with settings.loan_config_path.open("w", encoding="utf-8") as f:
        f.write(raw_yaml)

    # Bust the in-process loan config cache so live calls pick up the new rates immediately
    from app.loan_config import invalidate_loan_config_cache
    invalidate_loan_config_cache()

    return {"status": "success"}


# Campaign controls
@app.post("/api/campaign/start")
async def api_start_campaign(limit: Optional[int] = Query(default=None)) -> dict:
    """Start the outbound campaign. Must be async so asyncio.create_task() works on the running event loop."""
    try:
        started = campaign_manager.start(limit)
        return {"status": "started" if started else "already_running"}
    except Exception as e:
        logger.exception("Failed to start campaign: %s", e)
        return {"status": "error", "message": str(e)}


@app.post("/api/campaign/stop")
async def api_stop_campaign() -> dict:
    stopped = campaign_manager.stop()
    return {"status": "stopped" if stopped else "not_running"}


@app.get("/api/campaign/status")
def api_get_campaign_status() -> dict:
    return {
        "is_running": campaign_manager.is_running,
        "current_index": campaign_manager.current_index,
        "total_contacts": campaign_manager.total_contacts,
        "logs": campaign_manager.logs[-100:],  # Return last 100 log lines
    }


# --- Twilio Voice Webhooks ---

@app.get("/voice/start", response_class=PlainTextResponse)
def voice_start(
    request: Request,
    name: str = Query("Customer"),
    phone: str = Query(""),
    CallSid: str = Query(""),
) -> PlainTextResponse:
    return PlainTextResponse(
        content=twiml_start(name=name, phone=phone, call_sid=CallSid, base_url=str(request.base_url)),
        media_type="application/xml",
    )


@app.post("/voice/interest", response_class=PlainTextResponse)
def voice_interest(
    request: Request,
    name: str = Query("Customer"),
    phone: str = Query(""),
    call_sid: str = Query(""),
    CallSid: str = Form(""),
    SpeechResult: Optional[str] = Form(default=None),
    Digits: Optional[str] = Form(default=None),
) -> PlainTextResponse:
    sid = CallSid or call_sid
    return PlainTextResponse(
        content=twiml_interest(name, phone, sid, SpeechResult, Digits, base_url=str(request.base_url)),
        media_type="application/xml",
    )


@app.post("/voice/ready", response_class=PlainTextResponse)
def voice_ready(
    request: Request,
    name: str = Query("Customer"),
    phone: str = Query(""),
    call_sid: str = Query(""),
    CallSid: str = Form(""),
    SpeechResult: Optional[str] = Form(default=None),
    Digits: Optional[str] = Form(default=None),
) -> PlainTextResponse:
    sid = CallSid or call_sid
    return PlainTextResponse(
        content=twiml_ready(name, phone, sid, SpeechResult, Digits, base_url=str(request.base_url)),
        media_type="application/xml",
    )


@app.api_route("/voice/confirm-number", methods=["GET", "POST"], response_class=PlainTextResponse)
def voice_confirm_number(
    request: Request,
    name: str = Query("Customer"),
    phone: str = Query(""),
    call_sid: str = Query(""),
    use_called: Optional[str] = Query(default=None),
    CallSid: str = Form(""),
    Digits: Optional[str] = Form(default=None),
) -> PlainTextResponse:
    # Accept both GET (redirect fallback) and POST (gather result) from Twilio.
    sid = CallSid or call_sid
    return PlainTextResponse(
        content=twiml_confirm_number(name, phone, sid, Digits, use_called),
        media_type="application/xml",
    )


@app.post("/voice/status", response_class=PlainTextResponse)
def voice_status(
    CallStatus: str = Form(default=""),
    CallSid: str = Form(default=""),
    To: str = Form(default=""),
) -> str:
    
    if CallStatus in {"busy", "no-answer", "failed", "canceled"}:
        log_result(
            call_sid=str(CallSid),
            contact_name="",
            phone=str(To),
            status=str(CallStatus),
            notes="outbound_not_reached",
        )
    elif CallStatus == "completed":
        # Check if the call has already logged a complete outcome in our results file.
        # If not, it means they hung up mid-conversation.
        results = get_results()
        exists = any(r.get("call_sid") == CallSid for r in results)
        if not exists:
            log_result(
                call_sid=str(CallSid),
                contact_name="",
                phone=str(To),
                status="completed",
                interest_level="hung_up_mid_call",
                notes="hung_up_during_conversation",
            )
            
    return "OK"
