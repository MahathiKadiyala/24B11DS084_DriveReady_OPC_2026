# Day 6 – Workflows with LangGraph
**Date: 28 November 2026**

## Overview

Day 6 focused on building structured AI workflows using LangGraph. I learned how workflows differ from agents, how to classify customer messages, and how to route them through different processing steps.

As part of the VoltCare AI project, I built a LangGraph workflow that classifies EV customer messages and routes them to dedicated FAQ, Service, Complaint and Other handlers.

## Concepts Learned

1. **Workflows vs Agents:** Understanding fixed execution paths and autonomous agent decisions.
2. **Planning Techniques:** Explored Chain-of-Thought, ReAct and Plan-and-Execute.
3. **Intent Classification:** Used Pydantic, `Literal` and structured LLM output to identify customer intent.
4. **LangGraph State:** Used `TypedDict` to maintain information across workflow steps.
5. **Nodes and Edges:** Learned how to define processing steps and connect them using START and END.
6. **Conditional Routing:** Used routing functions and `add_conditional_edges()` to select the appropriate path.
7. **Workflow Execution:** Explored `graph.invoke()` and `graph.stream()` to execute and monitor workflows.
8. **Graph Visualization:** Used Mermaid diagrams to visualize workflow structure and connections.
9. **Agents Inside Workflows:** Integrated focused FAQ and Service Enquiry Agents into the workflow.

## Practical Implementation

### 1. VoltCare AI Workflow

Created an independent Day 6 implementation using Groq, LangChain and LangGraph.

Recreated the EV service catalogue with illustrative prices:
- General servicing – ₹1,500
- Battery check – ₹800
- Tyre check – ₹300

Implemented tools for service price lookup, service support checking and basic business knowledge search.

### 2. Initial Three-Intent Workflow

Created a workflow with three customer intents:

- `faq` – Answers EV service and business-related questions.
- `service` – Handles customer service enquiries.
- `other` – Handles greetings and unrelated messages.

Implemented state management, classification, processing nodes and conditional routing.

### 3. Four-Intent Workflow Extension

Extended the workflow as part of the 50% practical task by adding:

- `complaint` – Handles customer complaints and collects relevant details.

Created a separate Complaint Agent, updated the intent classifier and added a complaint-handling node and routing branch.

### 4. Visualization and Testing

- Visualized the LangGraph workflow using Mermaid.
- Tested workflow execution using `graph.invoke()`.
- Used `graph.stream()` to inspect individual node updates.
- Tested all four intent branches with customer messages.
- Included final verification checks.

## Files

**Agentic_AI_Day_6.ipynb** – Contains Day 6 concepts, VoltCare service tools, intent classification, LangGraph state, FAQ and Service Enquiry Agents, conditional routing, complaint handling, graph visualization and testing.

## Technologies Used

Python, Google Colab, Groq API, LangChain, LangGraph, Pydantic, TypedDict and IPython.

## Key Learnings

- Understood workflows, agents and planning techniques.
- Learned state management using `TypedDict`.
- Built nodes, edges and conditional routing in LangGraph.
- Implemented structured intent classification.
- Integrated focused agents into a workflow.
- Visualized and monitored graph execution.
- Extended a three-branch workflow into four branches.

## Outcome

Extended VoltCare AI into a structured EV customer and service assistant using LangGraph. It classifies customer messages and routes them to the appropriate FAQ, Service, Complaint or General Response handler, establishing a foundation for multi-agent coordination and human approval in the upcoming sessions.
