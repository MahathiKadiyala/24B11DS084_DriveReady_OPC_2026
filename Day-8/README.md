# Day 8 – AI Workforce with a Supervisor
**Date: 1 December 2026**

## Overview
Day 8 extends the VoltCare AI Day 7 workflow with a supervised team of specialized agents.

VoltCare AI is a terminal-based EV service and customer-support demonstration for a service centre or EV dealership. It answers customer EV questions, prepares service requests and routes owner decisions through a human approval workflow. It does not provide real appointment booking or automatic marketing publication.

## Day 8 Objectives

- Use role cards for specialized workforce agents.
- Share a simple, consistent state contract.
- Give each important state key one clear writer.
- Route work through a supervisor with deterministic rules before LLM judgement.
- Preserve human approval for complete service requests.
- Catch recursion limits and log workflow activity.
- Protect CSV writes from missing or false approval.

The workforce includes:

- Marketing Agent
- Sales & Support Agent
- Owner Approval Agent
- Operations Agent
- Decline Agent
- Supervisor

### Marketing Agent
Drafts promotional posts and service reminders. It does not publish content and never invents prices or offers.

### Sales & Support Agent
Answers EV FAQs, retrieves service prices and collects customer and vehicle details. It now uses Pydantic to validate complete requests, rejects invalid contact numbers and asks for missing fields such as the issue description.

### Owner Approval Agent
Presents a complete service request to the owner and pauses with LangGraph `interrupt()`. The app resumes the same workflow with `Command(resume=...)`.

### Operations Agent
Runs only after approval. It verifies `approved is True`, saves approved requests and describes the result as submitted for service-centre confirmation rather than confirmed booking.

### Decline Agent
Handles owner rejection without saving a request or creating an invoice.

### Supervisor
Routes one task at a time: owner marketing requests go to Marketing, customer EV questions go to Sales & Support, and complete service requests pass through Owner Approval before Operations.

## Shared-State Contract

| State key | Writer |
|---|---|
| `message` | App |
| `reply` | Agents |
| `service_request` | Sales & Support |
| `approved` | Owner Approval |
| `invoice` | Operations |
| `post` | Marketing |
| `done` | Agents |
| `next` | Supervisor |

## LangGraph Workflow

The workflow starts at the Supervisor. Marketing and Sales & Support return to the Supervisor after completion. Complete requests route to Owner Approval, then conditionally to Operations or Decline. Operations and Decline return to the Supervisor, which finishes the task.

The app uses a unique `thread_id`, `InMemorySaver`, `recursion_limit: 15` and `GraphRecursionError` handling. Runtime events are written to `team.log`; the log and environment secrets are not included in this repository folder.

## Implemented Concepts

- Role cards and a simple shared-state contract
- One clear writer for important state keys
- Deterministic supervisor routing before LLM judgement
- Conditional LangGraph routing
- Human approval with `interrupt()` and `Command(resume=...)`
- Recursion limits and `GraphRecursionError` handling
- Runtime logging in `team.log`
- CSV records saved only after owner approval

## Workflow

The supervisor routes owner marketing requests to Marketing and customer EV or service enquiries to Sales & Support. A complete service request is routed through Owner Approval; approved requests continue to Operations, while rejected requests continue to Decline.

Every service save is performed only by Operations after approval. The system does not confirm a real appointment slot.

## Files

- `app.py` – Terminal interface and workflow interruption/resumption
- `team.py` – Team state, Pydantic supervisor decision and LangGraph routing
- `agents.py` – Marketing, Sales & Support, Owner Approval, Operations and Decline agents
- `graph.py` – Preserved Day 7 approval workflow
- `tools.py` – Existing service catalogue, EV tools and approved-request CSV saver
- `requirements.txt` – Python dependencies

## Testing

The implementation was checked with:

- EV FAQ and battery-life questions
- Battery-check service-price questions
- Owner marketing requests
- Approved and rejected service requests
- Direct Operations calls with false or missing approval
- Direct CSV calls without approval
- Missing issue descriptions
- Valid and invalid Pydantic requests
- Both original Day 7 approval and rejection workflows

Temporary regression records were removed after testing. The CSV is not included in this folder.

## Current Limitations

- Service prices are sample estimates, not live quotations.
- The service centre must confirm appointment availability.
- Marketing posts are drafts and are never published automatically.
- The in-memory checkpointer is not persistent across application restarts.
- The terminal interface does not use a web or mobile UI.
