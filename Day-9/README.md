# Day 9 – Capstone: Integrate the VoltCare AI Team with Real-World Services
**Date: 3 December 2026**

## Overview

Day 9 connects the VoltCare AI multi-agent automotive and EV service-management workflow from Day 8 to real-world external services:

1. **Telegram** (`bot.py`) – Customer messaging interface and owner approval controls using `python-telegram-bot` v22.
2. **Google Sheets** (`integrations.py` & `tools.py`) – Persistent storage of owner-approved service requests via `gspread` and service-account authentication, with automatic local CSV fallback.
3. **Gmail** (`integrations.py`) – Automated approval notifications sent over `smtplib.SMTP_SSL` (`smtp.gmail.com:465`) using a Gmail App Password.
4. **Owner Approval** (`bot.py` & `team.py`) – Telegram inline keyboard (`Approve` / `Decline`) bound to `OWNER_CHAT_ID` and resumed through LangGraph `interrupt()` / `Command(resume=...)`.

The existing VoltCare AI supervisor team (Marketing, Sales & Support, Owner Approval, Operations, Decline, and Supervisor) is reused directly—no separate AI workflow is created.

---

## Day 9 Objectives

- Expose VoltCare AI to customers asynchronously through a Telegram bot (`/start`, `/myid`, and natural-language messages).
- Run the synchronous LangGraph `team_graph` safely with `asyncio.to_thread()` so the Telegram event loop stays responsive.
- Enforce owner authorization using the numeric Telegram user ID (`OWNER_CHAT_ID`) rather than message text.
- Persist owner-approved VoltCare service requests to Google Sheets using only the existing state schema fields, with a logged CSV fallback (`data/service_requests.csv`).
- Send owner email notifications via Gmail `SMTP_SSL` only after approval and saving succeed, without losing approved records if email delivery fails.
- Validate the end-to-end logic with mocked automated tests before connecting live credentials.

---

## Architecture and Workflow

```
Customer (Telegram)
   │
   ▼
bot.py (async handlers + asyncio.to_thread)
   │
   ▼
team.py (Supervisor LangGraph + InMemorySaver)
   ├── FAQ / Service Price / Incomplete Request ──► Sales & Support ──► Reply to Customer
   ├── Authorized Owner ("Owner: ...") ───────────► Marketing ────────► Draft Post to Owner
   └── Complete Service Request ──────────────────► Owner Approval (interrupt)
                                                        │
                                                        ▼
                                            Telegram Inline Buttons
                                            (Sent ONLY to OWNER_CHAT_ID)
                                              ├── Approve ──► Command(resume="yes")
                                              │                 └─► Operations
                                              │                       ├─► Google Sheets (or CSV fallback)
                                              │                       └─► Gmail Notification (to OWNER_EMAIL)
                                              └── Decline ──► Command(resume="no")
                                                                └─► Decline (no save, no email)
```

### Key Files

- `bot.py` – Async Telegram bot (`/start`, `/myid`, message handler, inline approval callback handler).
- `integrations.py` – Google Sheets (`gspread`) writer and Gmail (`SMTP_SSL`) notification adapter.
- `tools.py` – Service catalogue, EV FAQs, Google Sheets save with CSV fallback (`data/service_requests.csv`).
- `agents.py` – VoltCare specialized agents (`AgentServiceRequest`, `sales_support_agent`, `owner_approval_agent`, `operations_agent`, `decline_agent`, `marketing_agent`).
- `team.py` – `TeamState`, lazy Groq LLM supervisor fallback, deterministic routing, and `team_graph`.
- `graph.py` – Preserved Day 7 approval workflow with lazy Groq LLM initialization.
- `app.py` – Preserved terminal CLI entry point.
- `test_day9.py` – Automated `pytest` suite using mocks (no external accounts or real secrets needed).
- `.env.example` – Template of required environment variables.
- `.gitignore` – Excludes `.env`, `credentials.json`, logs, CSV files, caches, and virtual environments.
- `requirements.txt` – Python dependencies including `python-telegram-bot` v22 and `gspread`.

---

## Setup Guide

### 1. Telegram Bot Setup

1. Open Telegram and search for **@BotFather**.
2. Send `/newbot`, choose a display name (e.g., `VoltCare AI Assistant`) and a username ending in `bot`.
3. Copy the bot token into `TELEGRAM_BOT_TOKEN` in your local `Day-9/.env` file.
4. Start a chat with your new bot in Telegram (click **Start** or send `/start`) and send `/myid`.
5. Copy the numeric ID returned by `/myid` into `OWNER_CHAT_ID` in `Day-9/.env`.

> **Important:** The owner must send `/start` to the bot at least once; otherwise Telegram will not allow the bot to send private approval messages to `OWNER_CHAT_ID`.

### 2. Google Cloud Project and API Setup

1. Go to the [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Open **APIs & Services → Library**.
3. Enable both:
   - **Google Sheets API**
   - **Google Drive API**

### 3. Service Account and Spreadsheet Sharing

1. Go to **APIs & Services → Credentials → Create Credentials → Service Account**.
2. Create a service account, open its **Keys** tab, click **Add Key → Create new key → JSON**, and download the JSON key file.
3. Save that file as `Day-9/credentials.json` (never commit this file; it is ignored by `.gitignore`).
4. Create a new Google Sheet and copy its spreadsheet ID from the URL:
   `https://docs.google.com/spreadsheets/d/<SHEET_ID>/edit`
5. Click **Share** on the Google Sheet and share it with the service account's `client_email` (found inside `credentials.json`) as **Editor**.
6. Set `SHEET_ID` and `GOOGLE_APPLICATION_CREDENTIALS=credentials.json` in `Day-9/.env`.

### 4. Gmail App Password Setup

1. Enable **2-Step Verification** on the Google account used for `GMAIL_ADDRESS`.
2. Visit **Google Account → Security → App passwords**.
3. Generate a new 16-character App Password (for example, named `VoltCare AI`).
4. Set `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` (the 16-character App Password, **never** your regular Gmail password), and `OWNER_EMAIL` in `Day-9/.env`.

### 5. Environment Variable Configuration

Copy `.env.example` to `.env` inside `Day-9/` and fill in your real values:

| Variable | Description |
|---|---|
| `GROQ_API_KEY` | Groq API key for LLM fallback routing |
| `TELEGRAM_BOT_TOKEN` | Bot token from `@BotFather` |
| `OWNER_CHAT_ID` | Numeric Telegram chat/user ID of the authorized owner |
| `SHEET_ID` | Target Google Spreadsheet ID |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to service-account JSON (e.g., `credentials.json`) |
| `GMAIL_ADDRESS` | Sender Gmail address |
| `GMAIL_APP_PASSWORD` | 16-character Gmail App Password |
| `OWNER_EMAIL` | Destination email for owner approval notifications |

---

## Windows Installation and Execution (PowerShell)

Open PowerShell inside the `Day-9` directory:

```powershell
cd Day-9
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `Day-9\.env` with your real credentials and place `credentials.json` in `Day-9\`, then start the Telegram bot:

```powershell
python bot.py
```

To run the legacy terminal CLI instead:

```powershell
python app.py
```

---

## How Customer Requests and Owner Approval Work

1. **Customer Enquiries (FAQs & Prices):**
   - Messages such as `"Tell me about battery life"` or `"What is the price of battery check?"` are routed through `team_graph` to `sales_support_agent` and answered immediately.
2. **Complete Service Requests:**
   - Example message format supported by the Day 8 parser:
     `My name is Rahul Kumar, contact number 9876543210, vehicle Tata Nexon EV, I need battery check on 10 December 2026 because range dropped suddenly.`
   - `sales_support_agent` validates all 6 fields with Pydantic (`AgentServiceRequest`) and sets `status = "PENDING_APPROVAL"`.
   - `owner_approval_agent` pauses execution via LangGraph `interrupt()`.
   - `bot.py` stores the interrupted `thread_id` in `PENDING_APPROVALS`, notifies the customer that the request is awaiting owner review, and sends a message with **Approve** and **Decline** inline buttons to `OWNER_CHAT_ID`.
3. **Authorization & Anti-Impersonation:**
   - Callback queries verify `query.from_user.id == OWNER_CHAT_ID`. Any other Telegram user receives an `Unauthorized` alert and cannot trigger approval.
   - Customers typing `Owner: ...` are blocked unless their actual Telegram user ID matches `OWNER_CHAT_ID` (enforced in both `bot.py` and `team.py`).
   - Text messages such as `Approve` or `Decline` never trigger approval; decisions must come from inline buttons clicked by `OWNER_CHAT_ID`.
   - `await query.answer()` is always called, and an `asyncio.Lock` guards duplicate clicks so double-clicking **Approve** will not save or email twice.
4. **Resuming the Workflow:**
   - **Approve** resumes `team_graph` with `Command(resume="yes")`, running `operations_agent` (save + email notification + invoice note) and messaging the customer.
   - **Decline** resumes `team_graph` with `Command(resume="no")`, running `decline_agent` (no save, no email) and notifying the customer.

---

## Google Sheets Storage and CSV Fallback

- Only requests with explicit owner approval (`approved=True` / `OWNER_APPROVED`) can be saved.
- Saved rows use strictly the 8 fields present in the VoltCare state schema:
  `customer_name`, `contact_number`, `vehicle_model`, `service_type`, `preferred_date`, `issue_description`, `estimated_cost`, `status`.
- On approval, `tools.save_service_request()` calls `integrations.save_request_to_sheets()`:
  - If `SHEET_ID` and `GOOGLE_APPLICATION_CREDENTIALS` are valid and the Sheets API succeeds, the row is appended to `sheet1` (adding the header row automatically if empty).
  - If credentials are missing, `credentials.json` is not found, `SHEET_ID` is unset, or Google Sheets raises an error, the failure is logged clearly and the record is saved to `Day-9/data/service_requests.csv` without crashing the bot.

---

## Gmail Notifications

- `integrations.send_owner_approval_email()` connects via `smtplib.SMTP_SSL("smtp.gmail.com", 465)` using `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and `OWNER_EMAIL`.
- Email notifications are triggered inside `operations_agent` **only after** owner approval and successful request persistence.
- Rejected or pending requests never trigger approval emails.
- If Gmail credentials are absent or SMTP fails, the error is logged without rolling back or losing the already-saved customer request.

---

## Testing

Run the automated syntax checks and mocked test suite from `Day-9`:

```powershell
python -m py_compile agents.py app.py bot.py graph.py integrations.py team.py tools.py test_day9.py
python -m pytest test_day9.py -v
```

### What the Mocked Test Suite Covers

- `/start` and `/myid` Telegram commands
- Customer FAQ and service price queries
- Complete service request interrupt and owner inline-keyboard notification
- Missing or invalid `OWNER_CHAT_ID` handling
- Authorized owner approval and rejection flows
- Unauthorized callback rejection and duplicate button-click protection
- Customer owner-impersonation prevention (`Owner:` and `Approve` text attempts)
- Google Sheets record saving (mocked `gspread`) and logged CSV fallback when Sheets is unavailable
- Unapproved record blocking (`approved=False`)
- Gmail `SMTP_SSL` notification after approval and graceful failure handling without data loss
- Existing Day 8 `team_graph` compatibility

---

## Troubleshooting

- **`TELEGRAM_BOT_TOKEN is missing`:** Create `Day-9/.env` from `.env.example` and add the token from `@BotFather`.
- **`OWNER_CHAT_ID is missing or invalid`:** Send `/myid` to your bot in Telegram and set the numeric ID in `Day-9/.env`.
- **Owner does not receive approval buttons:** Ensure the owner has opened a chat with the bot in Telegram and pressed **Start** (`/start`).
- **Requests go to `data/service_requests.csv` instead of Google Sheets:** Verify `GOOGLE_APPLICATION_CREDENTIALS` points to a valid JSON key file, both Google Sheets and Google Drive APIs are enabled, `SHEET_ID` is correct, and the sheet is shared with the service account `client_email` as Editor.
- **Gmail `SMTPAuthenticationError`:** Confirm 2-Step Verification is enabled and `GMAIL_APP_PASSWORD` is a 16-character App Password (not your regular Gmail login password).
- **PowerShell script execution blocked for `.venv`:** Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` before `.\.venv\Scripts\Activate.ps1`.

---

## Security Precautions

- Never commit `.env`, `credentials.json`, service-account JSON keys, or `team.log` to Git.
- Never hardcode API keys, Telegram tokens, or Gmail passwords in source code.
- Always use a Gmail App Password instead of your primary Google account password.
- Owner authorization relies strictly on numeric Telegram user IDs (`OWNER_CHAT_ID`), never message text.

---

## Known Limitations

- **In-memory approvals & checkpointer:** `PENDING_APPROVALS` in `bot.py` and LangGraph's `InMemorySaver` in `team.py` are stored in memory only. Pending approvals do not survive bot restarts unless persistent storage (e.g., SQLite/Postgres checkpointer + persistent pending-approval table) is implemented.
- **Illustrative pricing & slot confirmation:** Service costs are sample estimates, and approved requests must still have an appointment slot confirmed by the service centre.
- **Draft-only marketing:** `marketing_agent` generates promotional drafts only and never publishes automatically.
- **Structured request parsing:** As in Day 8, `sales_support_agent` uses regex field extraction (name, 10-digit phone, `vehicle ...`, known service name, `on <DD Month YYYY>`, `because <issue>`).

---

## Implementation Status Summary

- **Implemented & Verified with Mocked Tests:** Telegram bot handlers (`/start`, `/myid`, async graph calls, inline approval buttons), owner ID authorization, anti-impersonation and duplicate-click protection, Google Sheets adapter with logged CSV fallback, Gmail `SMTP_SSL` notifications with failure isolation, `.env.example`, `.gitignore`, `requirements.txt`, and `test_day9.py`.
- **Requires Manual User Configuration (Live Services Not Yet Tested Without Credentials):** Creating `.env` with real `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `OWNER_CHAT_ID`, `SHEET_ID`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `OWNER_EMAIL`, placing `credentials.json`, sharing the Google Sheet with the service account, and testing live end-to-end messages in Telegram, Sheets, and Gmail.
