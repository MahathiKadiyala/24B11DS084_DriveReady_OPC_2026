import csv
from pathlib import Path


# Sample VoltCare service catalogue
SERVICE_CATALOGUE = {
    "general servicing": 1500,
    "battery check": 800,
    "tyre check": 300
}


# Save approved service requests
def save_service_request(request):

    # Create data folder if it does not exist
    data_folder = Path("data")
    data_folder.mkdir(exist_ok=True)

    file_path = data_folder / "service_requests.csv"

    # CSV columns
    fieldnames = [
        "customer_name",
        "contact_number",
        "vehicle_model",
        "service_type",
        "preferred_date",
        "issue_description",
        "estimated_cost",
        "status"
    ]

    file_exists = file_path.exists()

    # Append request to CSV
    with open(file_path, "a", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore"
        )

        # Write column headings only for a new file
        if not file_exists:
            writer.writeheader()

        writer.writerow(request)

    print("Service request saved successfully!")