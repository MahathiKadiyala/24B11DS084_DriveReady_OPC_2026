"""VoltCare AI service tools, Google Sheets persistence, and CSV fallback."""

import csv
import logging
from pathlib import Path

from integrations import SERVICE_REQUEST_FIELDS, save_request_to_sheets

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"

# VoltCare service catalogue
SERVICE_CATALOGUE = {
    "general servicing": 1500,
    "battery check": 800,
    "tyre check": 300,
}


# EV frequently asked questions
EV_FAQS = {
    "battery life": "EV batteries generally last several years. Battery health depends on usage and maintenance.",
    "charging": "Use a compatible charger and follow the vehicle manufacturer's charging guidelines.",
    "battery range": "Driving conditions, temperature, speed and battery health can affect EV range.",
    "maintenance": "EV maintenance includes battery checks, tyre checks, brake inspections and general servicing.",
}


# Get service price
def get_service_price(service_type):
    service_type = service_type.lower()

    if service_type in SERVICE_CATALOGUE:
        return f"{service_type.title()} costs approximately Rs. {SERVICE_CATALOGUE[service_type]}."

    return "Service price is not available."


# Search EV FAQs
def search_faq(question):
    question = question.lower()

    for keyword, answer in EV_FAQS.items():
        if keyword in question:
            return answer

    return "Sorry, I don't have an answer for that question."


# Get available services
def get_services():
    return SERVICE_CATALOGUE


def save_service_request_csv(request, data_dir=None):
    """Append an approved service request to the local CSV fallback file."""
    target_dir = Path(data_dir) if data_dir is not None else DATA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / "service_requests.csv"

    file_exists = file_path.exists()
    with open(file_path, "a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(SERVICE_REQUEST_FIELDS),
            extrasaction="ignore",
        )
        if not file_exists:
            writer.writeheader()
        writer.writerow(request)

    logger.info("Approved VoltCare service request saved to CSV fallback: %s", file_path)
    return True


# Save approved service requests
def save_service_request(request, approved=None):
    if approved is None:
        approved = request.get("approved")

    if approved is True:
        explicit_approval = True
    elif approved is None and request.get("status") == "OWNER_APPROVED":
        # Legacy Day 7 compatibility: graph.py marks status only after approval.
        explicit_approval = True
    else:
        explicit_approval = False

    if not explicit_approval:
        logger.warning("Service request was not saved: owner approval is required.")
        print("Service request was not saved: owner approval is required.")
        return False

    if save_request_to_sheets(request):
        print("Service request saved to Google Sheets!")
        return True

    logger.info("Google Sheets unavailable; writing approved service request to CSV fallback.")
    save_service_request_csv(request)
    print("Service request saved successfully (CSV fallback)!")
    return True
