"""External service adapters for VoltCare AI Day 9 (Google Sheets and Gmail)."""

import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

try:
    import gspread
except ImportError:  # pragma: no cover - handled gracefully when gspread is absent
    gspread = None

logger = logging.getLogger(__name__)

SERVICE_REQUEST_FIELDS = (
    "customer_name",
    "contact_number",
    "vehicle_model",
    "service_type",
    "preferred_date",
    "issue_description",
    "estimated_cost",
    "status",
)


def _resolve_credentials_path(raw_path: str) -> Path:
    """Resolve a credentials file path relative to CWD or the Day-9 directory."""
    candidate = Path(raw_path)
    if candidate.is_file():
        return candidate
    module_relative = Path(__file__).resolve().parent / raw_path
    if module_relative.is_file():
        return module_relative
    return candidate


def save_request_to_sheets(request: dict) -> bool:
    """Append an approved VoltCare service request to Google Sheets.

    Returns True when the row is written to Google Sheets, or False when
    credentials/configuration are missing or an API error occurs so the caller
    can fall back to local CSV storage.
    """
    if gspread is None:
        logger.warning("Google Sheets unavailable: gspread package is not installed.")
        return False

    creds_env = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    sheet_id = os.getenv("SHEET_ID", "").strip()

    if not creds_env or not sheet_id:
        logger.warning(
            "Google Sheets configuration incomplete (GOOGLE_APPLICATION_CREDENTIALS or SHEET_ID missing). "
            "Falling back to CSV."
        )
        return False

    creds_path = _resolve_credentials_path(creds_env)
    if not creds_path.is_file():
        logger.warning(
            "Google service-account file not found at '%s'. Falling back to CSV.",
            creds_env,
        )
        return False

    try:
        client = gspread.service_account(filename=str(creds_path))
        spreadsheet = client.open_by_key(sheet_id)
        worksheet = spreadsheet.sheet1

        existing_header = worksheet.row_values(1)
        if not existing_header:
            worksheet.append_row(
                list(SERVICE_REQUEST_FIELDS),
                value_input_option="USER_ENTERED",
            )

        row = [request.get(field, "") for field in SERVICE_REQUEST_FIELDS]
        worksheet.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Approved VoltCare service request saved to Google Sheets.")
        return True
    except Exception as exc:
        logger.error("Google Sheets save failed (%s). Falling back to CSV.", exc)
        return False


def send_owner_approval_email(request: dict) -> bool:
    """Send a Gmail notification for an owner-approved VoltCare service request.

    Uses Gmail SMTP_SSL (smtp.gmail.com:465) with an App Password from the
    environment. Failures are logged and never raise to callers so already
    approved and saved requests are preserved.
    """
    approved_flag = request.get("approved")
    is_approved = (approved_flag is True) or (
        approved_flag is None
        and str(request.get("status", "")).strip() == "OWNER_APPROVED"
    )
    if not is_approved:
        logger.warning("Gmail notification skipped: request has not been approved by the owner.")
        return False

    gmail_address = os.getenv("GMAIL_ADDRESS", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    owner_email = os.getenv("OWNER_EMAIL", "").strip()

    if not gmail_address or not app_password or not owner_email:
        logger.warning(
            "Gmail notification skipped: GMAIL_ADDRESS, GMAIL_APP_PASSWORD, or OWNER_EMAIL is not configured."
        )
        return False

    customer_name = request.get("customer_name", "Customer")
    vehicle_model = request.get("vehicle_model", "Vehicle")
    service_type = request.get("service_type", "")
    preferred_date = request.get("preferred_date", "")
    contact_number = request.get("contact_number", "")
    issue_description = request.get("issue_description", "")
    estimated_cost = request.get("estimated_cost", "")
    status = request.get("status", "OWNER_APPROVED")

    msg = EmailMessage()
    msg["Subject"] = f"VoltCare AI: Approved Service Request - {customer_name} ({vehicle_model})"
    msg["From"] = gmail_address
    msg["To"] = owner_email
    msg.set_content(
        "\n".join(
            [
                "VoltCare AI - Owner-Approved Service Request",
                "",
                f"Customer Name: {customer_name}",
                f"Contact Number: {contact_number}",
                f"Vehicle Model: {vehicle_model}",
                f"Service Type: {service_type}",
                f"Preferred Date: {preferred_date}",
                f"Issue Description: {issue_description}",
                f"Estimated Cost: Rs. {estimated_cost}",
                f"Status: {status}",
                "",
                "Note: The service centre must still verify an available appointment slot.",
            ]
        )
    )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
            server.login(gmail_address, app_password)
            server.send_message(msg)
        logger.info("Approval notification email sent to OWNER_EMAIL.")
        return True
    except Exception as exc:
        logger.error("Failed to send Gmail notification: %s", exc)
        return False
