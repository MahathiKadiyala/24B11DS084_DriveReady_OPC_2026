# Day 7 – Hand-offs and Owner Approval
**Date: 1 December 2026**

## Overview
Day 7 focused on implementing human approval workflows using LangGraph and moving the VoltCare AI project from Google Colab into a structured Python project in VS Code.

I learned how to divide responsibilities between specialized roles, pass structured information through shared workflow state, and pause workflow execution until a human provides approval.

As part of the VoltCare AI project, I implemented a two-role service management workflow with Sales & Support and Operations. The owner reviews each prepared service request before Operations is allowed to save it.

## Concepts Learned

1. **Colab to VS Code:** Understood the transition from notebook-based development to a structured Python project.
2. **Project Setup:** Created a project folder with separate Python files, a virtual environment, `.env`, `.gitignore` and `requirements.txt`.
3. **Virtual Environments:** Learned to create and activate `.venv` and install project dependencies.
4. **Splitting Agent Responsibilities:** Understood when to separate responsibilities based on different tools, permissions and business rules.
5. **Hand-off Through State:** Used LangGraph shared state to pass structured service request information between workflow nodes.
6. **Pydantic Validation:** Defined a `ServiceRequest` model to structure customer and vehicle information.
7. **Checkpoints:** Used `InMemorySaver` and `thread_id` to maintain workflow state during execution.
8. **Human-in-the-Loop:** Learned how to introduce owner approval before performing important business actions.
9. **Interrupt and Resume:** Used `interrupt()` to pause execution and `Command(resume=...)` to continue after approval.
10. **Conditional Routing:** Used conditional edges to route approved requests to Operations and rejected requests to the Decline handler.

## Practical Implementation

### 1. VoltCare AI VS Code Setup
Moved the Day 7 implementation into a standalone Python project using VS Code.

Created the following project files:

- `app.py` – Application entry point and customer interaction.
- `graph.py` – LangGraph state, nodes, edges and approval workflow.
- `tools.py` – Service catalogue and CSV storage functionality.
- `requirements.txt` – Project dependencies.
- `.env` – Groq API key configuration.
- `.gitignore` – Excludes secrets, virtual environment and generated data.

Created and activated a Python virtual environment and installed the required dependencies.

### 2. Sales & Support and Operations Roles
Separated the workflow into two specialized responsibilities:

- **Sales & Support:** Understands customer enquiries, extracts customer and vehicle details, identifies the requested service and prepares a structured service request.
- **Operations:** Receives owner-approved requests and records them in the service request CSV file.

Defined a Pydantic `ServiceRequest` model containing:

- Customer name
- Contact number
- Vehicle model
- Service type
- Preferred date
- Issue description

Used LangGraph shared state to pass the prepared request between workflow nodes.

### 3. Service Catalogue and Cost Estimation
Integrated a sample VoltCare service catalogue:

- General servicing – ₹1,500
- Battery check – ₹800
- Tyre check – ₹300

Implemented service lookup and estimated cost assignment based on the requested service type.

*These are illustrative demo prices, not actual service-centre quotations.*

### 4. Human Approval Workflow
Implemented a four-node LangGraph workflow:

- `sales_support` – Prepares the service request.
- `owner_approval` – Pauses execution and asks for the owner's decision.
- `operations` – Saves the request after approval.
- `decline` – Handles rejected requests without saving them.

Used `interrupt()` to pause the graph and `Command(resume=...)` to continue execution after receiving the owner's decision.

Integrated `InMemorySaver` as the checkpointer and used a unique `thread_id` for each service request.

### 5. CSV Storage and Testing
Implemented CSV-based storage for approved service requests using `tools.py`.

Saved approved requests in:

`data/service_requests.csv`

Tested both approval and rejection scenarios:

**Approval Test:**

- Customer: Rahul Kumar
- Vehicle: Tata Nexon EV
- Service: Battery check
- Estimated cost: ₹800
- Preferred date: 5 December 2026
- Owner decision: Yes
- Result: Request successfully saved with `OWNER_APPROVED` status.

**Rejection Test:**

- Customer: Priya Sharma
- Vehicle: Hyundai Creta
- Service: General servicing
- Estimated cost: ₹1,500
- Preferred date: 8 December 2026
- Owner decision: No
- Result: Request declined and not saved.

Verified that the CSV contained only the approved request.

## Files
**app.py** – Handles customer input, displays approval details and resumes the workflow.

**graph.py** – Contains the Pydantic model, workflow state, Sales & Support, Owner Approval, Operations and Decline nodes, conditional routing and checkpointer.

**tools.py** – Contains the sample service catalogue and CSV storage function.

**requirements.txt** – Lists the Python dependencies required to run the project.

## Technologies Used
Python, VS Code, Groq API, LangChain, LangGraph, Pydantic, TypedDict, Python-dotenv, CSV and Git.

## Key Learnings

- Transitioned from Google Colab to a structured VS Code project.
- Learned project dependency and virtual environment management.
- Understood how to divide responsibilities between specialized roles.
- Implemented structured data hand-offs using Pydantic and LangGraph state.
- Learned how checkpointers and `thread_id` maintain workflow execution state.
- Implemented human approval using `interrupt()` and `Command(resume=...)`.
- Built conditional routing for approval and rejection.
- Ensured that service requests are saved only after owner approval.
- Tested both approval and rejection paths successfully.

## Outcome
Extended VoltCare AI with a human-in-the-loop service request management workflow using LangGraph. Sales & Support prepares structured customer service requests, and Operations records them only after the owner's approval. Rejected requests are not saved.

This establishes a foundation for coordinating additional specialized agents under a supervisor in the upcoming sessions.
