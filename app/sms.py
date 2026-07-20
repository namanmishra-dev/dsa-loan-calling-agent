from __future__ import annotations

import logging
from twilio.rest import Client

from app.campaign import _normalize_phone
from app.loan_config import documents_list_text
from app.settings import get_settings

logger = logging.getLogger(__name__)


def build_document_message(customer_name: str, contact_phone: str) -> str:
    settings = get_settings()
    docs = documents_list_text()
    return (
        f"नमस्ते {customer_name},\n\n"
        f"{settings.company_name} के साथ लोन में आपकी रुचि के लिए धन्यवाद। "
        f"कृपया निम्नलिखित दस्तावेज़ व्हाट्सएप पर साझा करें या इस नंबर पर उत्तर दें:\n\n"
        f"{docs}\n\n"
        f"हमारे एजेंट {settings.agent_name} आवेदन पूरा करने के लिए जल्द ही आपको कॉल करेंगे।\n"
        f"संदर्भ: {contact_phone}"
    )


def send_document_request(to_phone: str, customer_name: str) -> str:
    """Send SMS or WhatsApp with document checklist. Returns Twilio message SID."""
    settings = get_settings()
    if not settings.twilio_account_sid:
        raise RuntimeError("Twilio credentials missing. Copy .env.example to .env and fill values.")

    clean_phone = _normalize_phone(to_phone)

    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    body = build_document_message(customer_name, clean_phone)

    if settings.message_channel.lower() == "whatsapp":
        to = f"whatsapp:{clean_phone}"
        from_ = settings.twilio_whatsapp_from or ""
        if not from_.startswith("whatsapp:"):
            from_ = f"whatsapp:{from_}"
        msg = client.messages.create(body=body, from_=from_, to=to)
    else:
        msg = client.messages.create(
            body=body,
            from_=settings.twilio_phone_number,
            to=clean_phone,
        )
    return msg.sid


def build_call_initiated_message(customer_name: str) -> str:
    """Build the immediate post-call WhatsApp message with full loan details."""
    from app.loan_config import load_loan_config
    settings = get_settings()
    cfg = load_loan_config()
    pitch = (cfg.get("company_pitch") or "").replace("\n", " ").strip()
    products = cfg.get("products", [])

    # Build product detail lines
    product_lines = ""
    for p in products:
        product_lines += (
            f"\n🏦 *{p['name']}*\n"
            f"   • Interest Rate: {p['interest_rate']}\n"
            f"   • Tenure: {p['tenure']}\n"
            f"   • Max Amount: {p['max_amount']}\n"
        )

    docs = documents_list_text()

    return (
        f"🙏 *नमस्ते {customer_name}!*\n\n"
        f"हमारी {settings.company_name} की तरफ से आपका हार्दिक स्वागत है। "
        f"हमारे एजेंट *{settings.agent_name}* द्वारा आपसे कॉल पर बात करने के लिए "
        f"*धन्यवाद!* 😊\n\n"
        f"📋 *{settings.company_name} — Loan Offers for You*\n"
        f"{'─' * 30}\n"
        f"{pitch}\n"
        f"\n💰 *Our Loan Products:*{product_lines}\n"
        f"{'─' * 30}\n"
        f"📄 *Documents Required:*\n{docs}\n\n"
        f"{'─' * 30}\n"
        f"✅ *Next Steps:*\n"
        f"Share the above documents on this WhatsApp number and our team will process "
        f"your application within *24–48 hours*.\n\n"
        f"📞 *Our agent {settings.agent_name} will call you back shortly* to guide you through "
        f"the application process.\n\n"
        f"_Thank you for your time! — Team {settings.company_name}_"
    )


def send_call_initiated_whatsapp(to_phone: str, customer_name: str) -> str | None:
    """Send an immediate WhatsApp message to the contact as soon as the call is placed.

    This fires right after dial_contact() succeeds so the lead receives loan
    details and a warm thank-you on WhatsApp even before the call connects.
    Returns the Twilio message SID or None on failure.
    """
    settings = get_settings()
    if not settings.twilio_account_sid:
        logger.warning("Twilio credentials missing; skipping post-call WhatsApp.")
        return None

    try:
        clean_phone = _normalize_phone(to_phone)
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        body = build_call_initiated_message(customer_name)

        from_ = settings.twilio_whatsapp_from or ""
        if not from_.startswith("whatsapp:"):
            from_ = f"whatsapp:{from_}"
        to = f"whatsapp:{clean_phone}"

        logger.info("Sending post-call WhatsApp to %s (%s)", customer_name, clean_phone)
        msg = client.messages.create(body=body, from_=from_, to=to)
        logger.info("Post-call WhatsApp sent. SID: %s", msg.sid)
        return msg.sid

    except Exception as e:
        logger.exception("Failed to send post-call WhatsApp to %s: %s", customer_name, e)
        return None


def send_admin_alert(lead_name: str, lead_phone: str, chosen_phone: str) -> str | None:
    """Send SMS or WhatsApp to the Admin notifying them of a hot lead ready to apply."""
    settings = get_settings()
    if not settings.admin_notification_phone:
        logger.info("Admin notification phone not configured, skipping alert.")
        return None

    if not settings.twilio_account_sid:
        logger.warning("Twilio credentials missing; cannot send admin alert.")
        return None

    try:
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        body = (
            f"🔥 New Hot Lead Alert! 🔥\n\n"
            f"Customer: {lead_name}\n"
            f"Called Number: {lead_phone}\n"
            f"Checklist Sent To: {chosen_phone}\n\n"
            f"Branding: {settings.company_name}\n"
            f"Status: Ready to Apply (Document checklist dispatched)"
        )

        admin_phone = settings.admin_notification_phone
        is_whatsapp = admin_phone.startswith("whatsapp:") or settings.message_channel.lower() == "whatsapp"

        # Normalize the admin's phone number digits
        raw_number = admin_phone
        if raw_number.startswith("whatsapp:"):
            raw_number = raw_number.split("whatsapp:")[1]
        
        norm_phone = _normalize_phone(raw_number)

        if is_whatsapp:
            to = f"whatsapp:{norm_phone}"
            from_ = settings.twilio_whatsapp_from or ""
            if not from_.startswith("whatsapp:"):
                from_ = f"whatsapp:{from_}"
            logger.info("Sending admin WhatsApp alert to %s", to)
            msg = client.messages.create(body=body, from_=from_, to=to)
        else:
            to = norm_phone
            logger.info("Sending admin SMS alert to %s", to)
            msg = client.messages.create(
                body=body,
                from_=settings.twilio_phone_number,
                to=to,
            )
        return msg.sid
    except Exception as e:
        logger.exception("Failed to send admin alert notification: %s", e)
        return None
