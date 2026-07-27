<<<<<<< HEAD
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
=======
# 📞 DSA Loan Calling Agent

> An AI-powered automated outbound calling system for loan DSAs (Direct Selling Agents) — built with Python, FastAPI, and Twilio.

![Python](https://img.shields.io/badge/Python-3.10+-blue?style=flat&logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green?style=flat&logo=fastapi)
![Twilio](https://img.shields.io/badge/Twilio-Voice%20%2B%20SMS-red?style=flat&logo=twilio)
![License](https://img.shields.io/badge/License-MIT-yellow?style=flat)

---

## 🚀 What This Project Does

This system **fully automates** the loan outreach process. It dials every contact in your lead list, delivers a personalized loan pitch, quotes live interest rates, and — when a customer shows interest — automatically sends them an SMS or WhatsApp message with the complete document checklist.

No human agent needed. Just a contact list and a config file.

---

## 🔄 Call Flow

```
📋 Load contacts.csv
        ↓
📞 Dial customer via Twilio
        ↓
👋 Greet & introduce company
        ↓
💰 Pitch loan products with interest rates
        ↓
    ┌───────────────────┐
    │  Interested?      │
    └───────────────────┘
      YES ↓        NO → Log "not_interested" → Next call
        ↓
📱 Collect mobile number
        ↓
📩 Send SMS / WhatsApp with document checklist
        ↓
📊 Log outcome to call_results.csv
```

---

## ✨ Key Features

- 🤖 **Fully automated** voice conversations using TwiML call scripts
- 💬 **Dynamic interest rates** loaded from a YAML config (no hardcoding)
- 📲 **Auto SMS / WhatsApp** with document checklist on customer interest
- 📋 **Bulk campaign runner** with dry-run mode and call limits
- 📊 **CSV call logging** for analytics and TRAI compliance audit trail
- ⚙️ **Configurable** — change company name, agent name, rates, and message channel without touching code

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Backend / API | FastAPI + Uvicorn |
| Voice & Messaging | Twilio Voice API + SMS/WhatsApp |
| Call Script | TwiML (Twilio Markup Language) |
| Tunnel (dev) | ngrok |
| Data Handling | Pandas, OpenPyXL |
| Config | PyYAML, python-dotenv |
| Validation | Pydantic v2 |

---

## 📁 Project Structure

```
dsa-loan-calling-agent/
│
├── app/
│   ├── main.py           # FastAPI app — Twilio webhook endpoints
│   ├── call_flow.py      # Conversation logic (TwiML responses)
│   ├── campaign.py       # Bulk dialer — loops through contacts
│   └── sms.py            # Sends document checklist via SMS/WhatsApp
│
├── config/
│   └── loan_products.yaml   # Interest rates & document list (edit this)
│
├── data/
│   ├── contacts.csv         # Your lead list (name + phone)
│   └── call_results.csv     # Auto-generated call outcome logs
│
├── scripts/
│   └── run_campaign.py      # CLI entry point for campaigns
│
├── .env.example             # Environment variable template
├── requirements.txt
└── README.md
```

---

## ⚡ Quick Start

### 1. Clone the repo
```bash
git clone https://github.com/your-username/dsa-loan-calling-agent.git
cd dsa-loan-calling-agent
```

### 2. Create virtual environment
```bash
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# Mac/Linux
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set up environment variables
```bash
cp .env.example .env
```
Edit `.env` with your Twilio credentials:
```env
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_PHONE_NUMBER=+1xxxxxxxxxx
PUBLIC_BASE_URL=https://your-ngrok-url.ngrok-free.app
AGENT_NAME=Priya
COMPANY_NAME=QuickLoans India
MESSAGE_CHANNEL=whatsapp   # or sms
CALL_DELAY_SECONDS=30
```

### 5. Add your contacts
```bash
cp data/contacts.sample.csv data/contacts.csv
```
Edit `contacts.csv` — needs `name` and `phone` columns.

### 6. Configure loan products
Edit `config/loan_products.yaml` with your actual interest rates and required documents.

---

## ▶️ Running the Project

Open **3 terminals**:

**Terminal 1 — Start the webhook server**
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Terminal 2 — Expose locally with ngrok**
```bash
ngrok http 8000
```
Copy the `https://....ngrok-free.app` URL → paste into `.env` as `PUBLIC_BASE_URL` → restart uvicorn.

**Terminal 3 — Run the campaign**
```bash
# Preview contacts without actually calling
python scripts/run_campaign.py --dry-run

# Call all contacts
python scripts/run_campaign.py

# Call only first N contacts (for testing)
python scripts/run_campaign.py --limit 2
```

---

## 📊 Output

Every call is logged to `data/call_results.csv`:

| name | phone | status | timestamp |
|---|---|---|---|
| Rahul Sharma | +919876543210 | sms_sent | 2025-06-01 10:32 |
| Priya Patel | +919123456789 | not_interested | 2025-06-01 10:33 |
| Amit Joshi | +919988776655 | heard_rates | 2025-06-01 10:35 |

---

## 🔧 Configuration Reference

| Variable | Description |
|---|---|
| `TWILIO_ACCOUNT_SID` | Your Twilio account SID |
| `TWILIO_AUTH_TOKEN` | Your Twilio auth token |
| `TWILIO_PHONE_NUMBER` | Twilio voice-enabled number |
| `PUBLIC_BASE_URL` | Public HTTPS URL for Twilio webhooks |
| `AGENT_NAME` | Name spoken on calls |
| `COMPANY_NAME` | Company name spoken on calls |
| `CALL_DELAY_SECONDS` | Gap between outbound dials (default: 30) |
| `MESSAGE_CHANNEL` | `sms` or `whatsapp` |

---

## 📋 Prerequisites

- Python 3.10+
- [Twilio account](https://www.twilio.com/try-twilio) with a voice-enabled number
- [ngrok](https://ngrok.com/) for local development tunneling

> **India note:** Twilio supports Indian numbers with proper DLT registration. For production scale, you can also integrate **Exotel** or **Knowlarity** — the call logic and config files are provider-agnostic.

---

## ⚖️ Compliance

- Only call numbers with **explicit opt-in consent**
- Follow **TRAI telemarketing regulations** and check the **DND registry**
- `call_results.csv` serves as an audit trail for regulatory compliance

---

## 🔮 Future Improvements

- [ ] Streamlit dashboard for real-time campaign analytics
- [ ] Speech-to-text transcription using OpenAI Whisper
- [ ] Sentiment analysis on customer responses
- [ ] Deploy on Railway / Render (no local ngrok needed)
- [ ] Support for regional Indian languages (Hindi, Marathi)

---

## 👨‍💻 Author

**Naman Mishra**
B.Tech Artificial Intelligence | VPKBIET 

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-blue?style=flat&logo=linkedin)](https://linkedin.com/in/naman-mishra)
[![GitHub](https://img.shields.io/badge/GitHub-Follow-black?style=flat&logo=github)](https://github.com/your-username)

---

## 📄 License

This project is licensed under the MIT License — feel free to use and modify it.
>>>>>>> ab1b3f3f0277396b68c20ad71cdedac83d01d020
