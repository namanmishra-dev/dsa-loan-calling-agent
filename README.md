# DSA Loan Calling Agent

Automated outbound calling agent for loan DSAs. It calls everyone in your contact list, pitches loan products with **interest rates**, and when a customer is ready to apply it collects their mobile number and **automatically sends an SMS/WhatsApp** with the document checklist.

## What happens on each call

1. **Greeting** — Introduces your company and asks if they want to hear loan offers.
2. **Interest rates** — Reads rates from `config/loan_products.yaml` (personal, home, business).
3. **Ready to apply?** — If yes, asks for a 10-digit mobile (or uses the number being called).
4. **Auto message** — Sends SMS/WhatsApp with required documents (Aadhaar, PAN, salary slips, etc.).
5. **Logging** — Saves outcomes to `data/call_results.csv`.

## Prerequisites

- [Python 3.10+](https://www.python.org/downloads/)
- [Twilio account](https://www.twilio.com/try-twilio) with:
  - A voice-enabled phone number (for outbound calls)
  - SMS enabled on the same account (or WhatsApp sandbox)
- [ngrok](https://ngrok.com/) (or any public HTTPS URL) so Twilio can reach your local server

> **India note:** Twilio supports Indian numbers with proper regulatory registration. For production at scale, many DSAs also use **Exotel** or **Knowlarity** — this project uses Twilio for a straightforward setup; the call script and rates live in config files you can reuse with other providers.

## Setup

```powershell
cd "c:\Users\NAMAN\OneDrive\Desktop\New folder (5)\dsa calling agent"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
copy data\contacts.sample.csv data\contacts.csv
```

Edit `.env` with your Twilio credentials and `PUBLIC_BASE_URL`.

Edit `data\contacts.csv` with real leads (`name`, `phone` columns).

Edit `config\loan_products.yaml` to match your actual interest rates and document list.

## Run

**Terminal 1 — start webhook server**

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Terminal 2 — expose with ngrok**

```powershell
ngrok http 8000
```

Copy the `https://....ngrok-free.app` URL into `.env` as `PUBLIC_BASE_URL`, then restart uvicorn.

**Terminal 3 — start calling campaign**

```powershell
# Preview numbers without calling
python scripts\run_campaign.py --dry-run

# Call everyone in contacts.csv (30s gap between calls by default)
python scripts\run_campaign.py

# Call only first 2 leads
python scripts\run_campaign.py --limit 2
```

## Configuration

| Variable | Purpose |
|----------|---------|
| `TWILIO_*` | Account and phone number for calls + SMS |
| `PUBLIC_BASE_URL` | Public HTTPS base for Twilio webhooks |
| `AGENT_NAME` / `COMPANY_NAME` | Spoken on calls and in messages |
| `CALL_DELAY_SECONDS` | Pause between outbound dials |
| `MESSAGE_CHANNEL` | `sms` or `whatsapp` |

## Outputs

- **`data/call_results.csv`** — Per-call status: not interested, heard rates, ready to apply, SMS sent, etc.

## Project layout

```
app/
  main.py         # FastAPI webhooks for Twilio
  call_flow.py    # Conversation script (TwiML)
  campaign.py     # Dials all contacts
  sms.py          # Document checklist message
config/
  loan_products.yaml
data/
  contacts.csv    # Your lead list (create from sample)
scripts/
  run_campaign.py
```

## Compliance reminder

Only call numbers where you have **consent** (opt-in leads). Follow TRAI telemarketing rules and DND registry requirements in India. Record keeping in `call_results.csv` helps with audit trails.
