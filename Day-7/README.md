# Day 7 - VoltCare AI Owner Approval Workflow

Day 7 moves the VoltCare AI service-request workflow from Google Colab into a local VS Code project. The implementation uses Python, LangChain, Groq, Pydantic, and LangGraph to prepare service requests and pause for an owner's decision before Operations records an approved request.

## Project setup in VS Code

Open the `Day-07` folder in VS Code and create a virtual environment in the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Set `GROQ_API_KEY` in a local `.env` file, then run the command-line application:

```powershell
python app.py
```

The `.env` file and virtual environment are local-only and must not be committed.

## Roles and request model

- **Sales & Support** receives the customer's enquiry, extracts the service details, and prepares a request.
- **Operations** handles a request only after the owner approves it; it marks the request as `OWNER_APPROVED` and saves it.

The Pydantic `ServiceRequest` model defines the structured customer and vehicle information: customer name, contact number, vehicle model, service type, preferred date, and issue description. The workflow adds an estimated cost and request status to this data.

## LangGraph workflow

LangGraph nodes share a `VoltCareState` containing the customer's message, structured request, approval decision, and response. The workflow runs these nodes:

1. `sales_support` extracts a structured request and checks that the service is in the catalogue.
2. `owner_approval` calls `interrupt()` to pause and present the request for a human decision.
3. Conditional routing sends an approved request to `operations` and a rejected request to `decline`.
4. `operations` saves the approved request; `decline` responds without saving it.

The graph is compiled with `InMemorySaver`. The app creates a unique `thread_id` for each enquiry and reuses the same graph configuration to resume the paused workflow with `Command(resume=answer)`. This lets the checkpointed workflow continue with the owner's decision.

## Service catalogue and CSV storage

The catalogue in `tools.py` contains illustrative numeric estimates:

| Service | Example estimate |
|---|---:|
| General servicing | 1,500 |
| Battery check | 800 |
| Tyre check | 300 |

These are sample values, not confirmed service quotes. Approved requests are appended to `data/service_requests.csv`; the CSV is created on demand. Rejected requests are not written. The `data/` directory is ignored by Git because it may contain customer records.

## Day 7 validation

Both approval and rejection scenarios were tested successfully: approval routes the request to Operations and records it, while rejection returns a decline response without saving the request.
