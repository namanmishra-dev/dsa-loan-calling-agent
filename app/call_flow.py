from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlencode

from twilio.twiml.voice_response import Gather, VoiceResponse

from app.loan_config import load_loan_config, rates_speech
from app.results import log_result
from app.settings import get_settings
from app.sms import send_document_request, send_admin_alert

YES_WORDS = frozenset(
    {
        "yes",
        "yeah",
        "yep",
        "sure",
        "ok",
        "okay",
        "interested",
        "haan",
        "ha",
        "haan ji",
        "ji",
        "हाँ",
        "हां",
        "हाँ जी",
        "हां जी",
        "जी",
        "जी हाँ",
        "जी हां",
    }
)

NO_WORDS = frozenset(
    {
        "no",
        "nope",
        "not",
        "nah",
        "nahi",
        "na",
        "nahi ji",
        "nahin",
        "nahin ji",
        "ना",
        "नहीं",
        "नहीं जी",
        "मत",
    }
)


def _webhook(path: str, base_url: str | None = None, **params: str) -> str:
    base = (base_url or get_settings().public_base_url or "").rstrip("/")
    qs = urlencode({k: v for k, v in params.items() if v})
    if not base:
        return f"{path}?{qs}" if qs else path
    return f"{base}{path}?{qs}" if qs else f"{base}{path}"


def _normalize_speech(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = normalized.casefold()
    normalized = normalized.replace("।", " ").replace("?", " ").replace("!", " ")
    normalized = normalized.replace(",", " ").replace(":", " ").replace(";", " ")
    normalized = re.sub(r"[^\w\s]", " ", normalized, flags=re.UNICODE)
    return re.sub(r"\s+", " ", normalized).strip()


def _matches_any(text: str, phrases: set[str]) -> bool:
    norm = _normalize_speech(text)
    if not norm:
        return False

    tokens = set(norm.split())
    for phrase in phrases:
        normalized_phrase = _normalize_speech(phrase)
        if not normalized_phrase:
            continue
        if " " in normalized_phrase:
            if normalized_phrase in norm:
                return True
        elif normalized_phrase in tokens:
            return True
    return False


def _is_yes(text: str) -> bool:
    return _matches_any(text, YES_WORDS)


def _is_no(text: str) -> bool:
    return _matches_any(text, NO_WORDS)


def _say(response_or_gather: VoiceResponse | Gather, text: str) -> None:
    """Use Twilio's built-in Polly TTS directly to keep the voice flow stable.

    This is the simpler Plan B path for live calls and avoids dependency on the
    external audio cache and ElevenLabs setup.
    """
    response_or_gather.say(text, voice="Polly.Aditi", language="hi-IN")


def _gather(
    response: VoiceResponse,
    action_url: str,
    prompt: str,
    num_digits: int | None = None,
    finish_on_key: str | None = "#",
) -> None:
    # Build Gather kwargs conditionally so we can use different
    # behaviors for yes/no prompts (single-digit DTMF) vs phone entry.
    gather_kwargs: dict = {
        "input": "speech dtmf",
        "action": action_url,
        "method": "POST",
        "timeout": 8,
        "speech_timeout": "auto",
        "language": "hi-IN",
    }
    if num_digits is not None:
        gather_kwargs["num_digits"] = num_digits
    if finish_on_key is not None:
        gather_kwargs["finish_on_key"] = finish_on_key

    gather = Gather(**gather_kwargs)
    _say(gather, prompt)
    response.append(gather)
    _say(response, "मुझे कोई जवाब नहीं मिला। अलविदा।")
    response.hangup()


def twiml_start(name: str, phone: str, call_sid: str, base_url: str | None = None) -> str:
    settings = get_settings()
    greeting = (
        f"नमस्ते {name}. मैं {settings.company_name} से {settings.agent_name} बोल रही हूँ। "
        f"हम ग्राहकों को पार्टनर बैंकों से जल्दी लोन अप्रूवल दिलाने में मदद करते हैं। "
        f"क्या आप हमारे मौजूदा लोन ऑफर्स और ब्याज दरों के बारे में सुनना चाहेंगे? "
        f"कृपया हाँ या ना कहें।"
    )
    action = _webhook("/voice/interest", base_url=base_url, name=name, phone=phone)
    # Ask and also allow single-key DTMF fallback: 1=yes, 2=no
    prompt = greeting + " या हाँ के लिए 1 दबाएँ और ना के लिए 2 दबाएँ।"
    response = VoiceResponse()
    _gather(response, action, prompt, num_digits=1, finish_on_key=None)
    return str(response)


def twiml_interest(
    name: str,
    phone: str,
    call_sid: str,
    speech_result: str | None,
    digits: str | None,
    base_url: str | None = None,
) -> str:
    response = VoiceResponse()
    answer = speech_result or digits or ""

    if _is_no(answer):
        _say(response, f"धन्यवाद {name}. आपका दिन शुभ हो। अलविदा।")
        response.hangup()
        log_result(
            call_sid=call_sid,
            contact_name=name,
            phone=phone,
            status="completed",
            interest_level="not_interested",
        )
        return str(response)

    # If speech not recognized, allow DTMF single-digit fallback: 1=yes,2=no
    if not _is_yes(answer):
        # If the user pressed 1/2, interpret it
        if digits:
            d = digits.strip()
            if d == "1":
                # treat as yes
                pass
            elif d == "2":
                _say(response, f"धन्यवाद {name}. आपका दिन शुभ हो। अलविदा।")
                response.hangup()
                log_result(
                    call_sid=call_sid,
                    contact_name=name,
                    phone=phone,
                    status="completed",
                    interest_level="not_interested",
                )
                return str(response)
        retry = _webhook("/voice/start", base_url=base_url, name=name, phone=phone)
        _say(response, "माफ़ कीजिए, मुझे समझ नहीं आया।")
        response.redirect(retry, method="GET")
        return str(response)

    rates = rates_speech()
    pitch = (load_loan_config().get("company_pitch") or "").replace("\n", " ")
    prompt = (
        f"बहुत बढ़िया। {pitch} "
        f"हमारी ब्याज दरें इस प्रकार हैं: {rates} "
        f"क्या आप आज लोन के लिए आवेदन करना चाहेंगे? कृपया हाँ या ना कहें।"
    )
    action = _webhook("/voice/ready", base_url=base_url, name=name, phone=phone)
    _gather(response, action, prompt)
    return str(response)


def twiml_ready(
    name: str,
    phone: str,
    call_sid: str,
    speech_result: str | None,
    digits: str | None,
    base_url: str | None = None,
) -> str:
    response = VoiceResponse()
    answer = speech_result or digits or ""

    if _is_no(answer):
        _say(response, "कोई बात नहीं। अगर आप अपना मन बदलते हैं तो कभी भी हमसे संपर्क कर सकते हैं। अलविदा।")
        response.hangup()
        log_result(
            call_sid=call_sid,
            contact_name=name,
            phone=phone,
            status="completed",
            interest_level="heard_rates_declined",
        )
        return str(response)

    if not _is_yes(answer):
        retry = _webhook("/voice/interest", base_url=base_url, name=name, phone=phone)
        _say(response, "माफ़ कीजिए, मुझे समझ नहीं आया।")
        response.redirect(retry)
        return str(response)

    prompt = (
        f"बहुत अच्छे {name}. हम आपको आवश्यक दस्तावेज़ों की सूची के साथ एक संदेश भेजेंगे। "
        f"कृपया कीपैड पर अपना 10 अंकों का मोबाइल नंबर दर्ज करें, उसके बाद हैश कुंजी दबाएं। "
        f"या जिस नंबर पर हम अभी कॉल कर रहे हैं उसी का उपयोग करने के लिए केवल हैश दबाएं।"
    )
    action = _webhook("/voice/confirm-number", base_url=base_url, name=name, phone=phone, call_sid=call_sid)
    gather = Gather(
        input="dtmf",
        action=action,
        method="POST",
        timeout=8,
        finish_on_key="#",
        num_digits=10,
    )
    _say(gather, prompt)
    response.append(gather)
    # If they only press # with no digits, Twilio may post empty — handle in confirm
    response.redirect(_webhook("/voice/confirm-number", base_url=base_url, name=name, phone=phone, use_called="1"))
    return str(response)


def _format_india_phone(digits: str, fallback: str) -> str:
    raw = re.sub(r"\D", "", digits or "")
    if len(raw) == 10:
        return f"+91{raw}"
    if len(raw) == 12 and raw.startswith("91"):
        return f"+{raw}"
    if len(raw) >= 10:
        return f"+{raw}" if not fallback.startswith("+") else fallback
    return fallback


def twiml_confirm_number(
    name: str,
    phone: str,
    call_sid: str,
    digits: str | None,
    use_called: str | None,
) -> str:
    response = VoiceResponse()
    settings = get_settings()

    if use_called == "1" or not digits:
        sms_to = phone
    else:
        sms_to = _format_india_phone(digits, phone)

    try:
        sid = send_document_request(sms_to, name)
        note = f"message_sid={sid}"
        sms_sent = True
        
        # Admin Notification alert
        send_admin_alert(name, phone, sms_to)
    except Exception as exc:  # noqa: BLE001 — log and still end call politely
        note = f"sms_failed={exc}"
        sms_sent = False

    if sms_sent:
        _say(
            response,
            f"धन्यवाद {name}. हमने आपके मोबाइल नंबर पर व्हाट्सएप के माध्यम से दस्तावेज़ सूची भेज दी है। "
            f"{settings.company_name} की हमारी टीम आवेदन पूरा करने के लिए जल्द ही आपसे संपर्क करेगी। अलविदा।"
        )
    else:
        _say(
            response,
            f"धन्यवाद {name}. हम अभी संदेश नहीं भेज सके, लेकिन हमारी टीम जल्द ही आपको वापस कॉल करेगी। अलविदा।"
        )

    response.hangup()
    log_result(
        call_sid=call_sid,
        contact_name=name,
        phone=phone,
        status="completed",
        interest_level="ready_to_apply",
        document_sms_sent=sms_sent,
        notes=f"sms_to={sms_to}; {note}",
    )
    return str(response)
