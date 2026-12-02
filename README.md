# DriveReady OPC 2026 | Agentic AI Workshop
Welcome to my **12-day journey into Agentic AI!**

This repository documents the concepts I explore, hands-on tasks I complete, and AI-powered applications I build throughout the workshop.

## 🌟 What's This Journey About?
From understanding how Large Language Models work to building intelligent AI agents, this journey focuses on learning by doing.

## 🤖 Featured Project – VoltCare AI
**VoltCare AI – Multi-Agent Automotive and EV Service Management System**

### 🚩 Problem Statement
Vehicle owners, including electric vehicle (EV) owners, often face difficulties finding the right service information, understanding maintenance costs, booking appointments and getting updates about their service requests.

EV owners may also need specialized information about battery maintenance, charging systems and EV diagnostics.

At the same time, vehicle service centres, EV service centres and garages spend considerable time handling repetitive customer enquiries, checking service availability, collecting customer and vehicle details, coordinating appointments and managing complaints manually.

Many small and medium-sized automotive service businesses lack an intelligent, centralized system to manage these customer interactions efficiently.

### 💡 Proposed Solution
VoltCare AI is an AI-powered multi-agent automotive and electric vehicle service management system designed to simplify customer interactions and service operations.

It uses specialized AI agents to understand customer requirements, provide service information, check estimated prices, collect customer details, coordinate appointments and handle complaints.

Using LangGraph, the system coordinates multiple specialized agents and routes customer requests to the appropriate agent based on their intent.

It supports conventional vehicle garages, EV service centres, dealerships and vehicle maintenance businesses.

### ⚙️ Key Features

- **Customer Assistance:** Answers frequently asked questions about vehicle services, maintenance and business policies.
- **Service Verification:** Checks available services and identifies whether the requested service is supported.
- **Price Estimation:** Retrieves estimated prices for available automotive and EV maintenance services.
- **Customer Information Collection:** Collects customer contact details, vehicle type, brand, model and service requirements.
- **Appointment Management:** Checks available appointment slots, collects preferred dates and confirms bookings after successful scheduling.
- **Complaint Management:** Collects customer complaints, records reported issues and escalates unresolved cases to the service manager.
- **Knowledge Retrieval:** Uses a business knowledge base and RAG to retrieve relevant service information.
- **Data Validation:** Uses Pydantic to validate customer, vehicle and booking information.
- **Enquiry and Booking Management:** Uses connected tools and business data to manage customer enquiries and appointment records.
- **Multi-Agent Coordination:** Uses LangGraph to route requests between five specialized agents based on customer intent.

### 🤖 Specialized AI Agents

| **AI Agent** | **Responsibility** |
| ------------ | ------------------- |
| **FAQ Agent** | Answers common questions and retrieves relevant business information. |
| **Service Agent** | Checks available services and estimated maintenance prices. |
| **Enquiry Agent** | Collects and validates customer and vehicle details. |
| **Booking Agent** | Checks appointment slots and handles service bookings. |
| **Complaint Agent** | Collects complaints and escalates unresolved issues. |

### 🔄 How It Works

1. **Customer Request:** The customer submits a question, service request or complaint.
2. **Intent Understanding:** The LLM understands and classifies the customer's requirement.
3. **LangGraph Workflow:** Routes the request to the appropriate specialized agent.
4. **Agent Execution:** The selected agent uses relevant tools and business data to process the request.
5. **Response or Service Action:** The system provides the required information or performs the requested business action.

### 🛠️ Technologies Used

- **Python** – Core application logic.
- **Groq API** – Large Language Model integration.
- **LangChain** – Building AI agents and connecting tools.
- **LangGraph** – Multi-agent coordination and workflow management.
- **Pydantic** – Structured data validation.
- **Google Sheets** – Customer enquiry and booking data storage.
- **ChromaDB** – RAG-based business knowledge retrieval.

### 🎯 Project Goal
To build a practical multi-agent automotive and EV service management system that reduces repetitive manual work, simplifies customer interactions and helps service businesses manage enquiries, service requests, appointments and complaints efficiently.

## 🧭 Explore the Learning Journey

| **Day** | **Learning Focus** |
| ------- | ------------------ |
| Day 1 | Introduction to LLMs |
| Day 2 | Prompt Engineering, JSON and Python |
| Day 3 | Building Your First AI Agent |
| Day 4 | Tools, Pydantic and Google Sheets |
| Day 5 | Memory and RAG |
| Day 6 | Workflows with LangGraph |
| Day 7 | Hand-offs and Owner Approval |
| Day 8 | AI Workforce with a Supervisor |
| Day 9 | Building the Capstone Application |
| Day 10 | Reliable, Safe and Affordable Agents |
| Day 11 | Testing and Demonstration |
| Day 12 | Demo Day |

## 💡 What You'll Find Here

- 📚 Daily learning and exercises
- 🤖 AI assistants and multi-agent applications
- 🔧 Tool integrations and workflow development
- 📈 Progress throughout the workshop
