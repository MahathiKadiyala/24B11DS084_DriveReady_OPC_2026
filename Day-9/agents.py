import logging
import os
import re
from typing import Optional

from langchain_groq import ChatGroq
from langgraph.types import interrupt
from pydantic import BaseModel, Field, ValidationError, field_validator

from integrations import send_owner_approval_email
from tools import (
    SERVICE_CATALOGUE,
    get_service_price,
    get_services,
    save_service_request,
    search_faq,
)

logger = logging.getLogger(__name__)

REQUIRED_REQUEST_FIELDS = (
    "customer_name",
    "contact_number",
    "vehicle_model",
    "service_type",
    "preferred_date",
    "issue_description",
)

SERVICE_ALIASES = {
    "general service": "general servicing",
    "regular servicing": "general servicing",
    "regular service": "general servicing",
    "full servicing": "general servicing",
    "full service": "general servicing",
    "periodic servicing": "general servicing",
    "periodic service": "general servicing",
    "tire check": "tyre check",
    "tyre inspection": "tyre check",
    "tire inspection": "tyre check",
    "battery inspection": "battery check",
    "battery test": "battery check",
    "battery diagnosis": "battery check",
    "battery health check": "battery check",
}

GREETING_WORDS = {
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank you",
    "ok",
    "okay",
    "yes",
    "no",
    "help",
}

_MONTH_NAMES = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)


class AgentServiceRequest(BaseModel):
    customer_name: str = Field(min_length=2)
    contact_number: str = Field(min_length=10, max_length=10)
    vehicle_model: str = Field(min_length=2)
    service_type: str = Field(min_length=2)
    preferred_date: str = Field(min_length=2)
    issue_description: str = Field(min_length=2)

    @field_validator("contact_number")
    @classmethod
    def validate_contact_number(cls, value):
        if not re.fullmatch(r"\d{10}", value):
            raise ValueError("contact number must contain exactly 10 digits")
        return value

    @field_validator(
        "customer_name",
        "vehicle_model",
        "service_type",
        "preferred_date",
        "issue_description",
    )
    @classmethod
    def validate_required_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("field is required")
        return value


class _PartialServiceExtraction(BaseModel):
    customer_name: Optional[str] = ""
    contact_number: Optional[str] = ""
    vehicle_model: Optional[str] = ""
    service_type: Optional[str] = ""
    preferred_date: Optional[str] = ""
    issue_description: Optional[str] = ""


_extractor_llm = None


def _get_extractor_llm():
    """Lazily initialize optional Groq structured extractor when GROQ_API_KEY is available."""
    global _extractor_llm
    if _extractor_llm is None:
        llm = ChatGroq(
            model="openai/gpt-oss-20b",
            temperature=0.0,
            max_retries=1,
        )
        _extractor_llm = llm.with_structured_output(
            _PartialServiceExtraction,
            method="json_mode",
        )
    return _extractor_llm


def _normalize_phone(raw_phone: str) -> str:
    digits = re.sub(r"\D", "", raw_phone)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        return digits
    return ""


def _normalize_service_type(text: str) -> str:
    lowered = text.lower()
    for known_service in SERVICE_CATALOGUE:
        if known_service in lowered:
            return known_service
    for alias, canonical in SERVICE_ALIASES.items():
        if alias in lowered:
            return canonical
    return ""


def _consume_span(spans: list[tuple[int, int]], match: re.Match | None) -> None:
    if match is not None:
        spans.append(match.span())


def _remaining_unconsumed_text(message: str, spans: list[tuple[int, int]]) -> str:
    if not spans:
        return message.strip()
    merged_spans: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if not merged_spans or start > merged_spans[-1][1]:
            merged_spans.append((start, end))
        else:
            prev_start, prev_end = merged_spans[-1]
            merged_spans[-1] = (prev_start, max(prev_end, end))

    parts = []
    cursor = 0
    for start, end in merged_spans:
        if cursor < start:
            parts.append(message[cursor:start])
        cursor = end
    if cursor < len(message):
        parts.append(message[cursor:])
    leftover = " ".join(parts)
    leftover = re.sub(
        r"\b(?:hi|hello|hey|please|i\s+need|need|for|and|with|a|an|the)\b",
        " ",
        leftover,
        flags=re.I,
    )
    leftover = re.sub(r"^[\s,.;:()-]+|[\s,.;:()-]+$", "", leftover)
    leftover = re.sub(r"\s{2,}", " ", leftover).strip()
    return leftover


def _extract_request_fields(
    message: str,
    existing: dict | None = None,
    missing_before: list[str] | None = None,
) -> dict[str, str]:
    """Extract VoltCare service request fields from a single message, with context."""
    existing = existing or {}
    missing_before = missing_before or []
    lowered = message.lower()
    spans: list[tuple[int, int]] = []

    extracted = {field: "" for field in REQUIRED_REQUEST_FIELDS}

    # 1. Contact number (labeled or standalone 10-digit / +91)
    phone_patterns = (
        r"\b(?:contact(?:\s+number)?|phone(?:\s+number)?|mobile(?:\s+number)?|ph)\s*[:=-]?\s*(?:\+?91[\s-]?)?(\d[\d\s-]{8,12}\d)\b",
        r"(?<!\d)(?:\+?91[\s-]?)?(\d{10}|\d{5}[\s-]\d{5})(?!\d)",
    )
    for pattern in phone_patterns:
        match = re.search(pattern, message, re.I)
        if match:
            normalized = _normalize_phone(match.group(1))
            if normalized:
                extracted["contact_number"] = normalized
                _consume_span(spans, match)
                break

    # 2. Service type (exact catalogue match or alias)
    service_label_match = re.search(
        r"\bservice(?:\s+type)?\s*[:=-]\s*([^\n,.;]+)",
        message,
        re.I,
    )
    if service_label_match:
        normalized_service = _normalize_service_type(service_label_match.group(1))
        if normalized_service:
            extracted["service_type"] = normalized_service
            _consume_span(spans, service_label_match)
    if not extracted["service_type"]:
        extracted["service_type"] = _normalize_service_type(message)
        if extracted["service_type"]:
            for term in (extracted["service_type"], *SERVICE_ALIASES.keys()):
                if term == extracted["service_type"] or SERVICE_ALIASES.get(term) == extracted["service_type"]:
                    m = re.search(re.escape(term), message, re.I)
                    if m:
                        _consume_span(spans, m)
                        break

    # 3. Preferred date
    date_patterns = (
        rf"\b(?:preferred\s+date|date)\s*[:=-]\s*(\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH_NAMES}\s+\d{{4}}|{_MONTH_NAMES}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{2,4}}|day\s+after\s+tomorrow|tomorrow|today|next\s+\w+)",
        rf"\b(?:on\s+)?(\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH_NAMES}\s+\d{{4}})\b",
        rf"\b(?:on\s+)?({_MONTH_NAMES}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}})\b",
        r"\b(?:on\s+)?(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b",
        r"\b(?:on\s+)?(day\s+after\s+tomorrow|tomorrow|today|next\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week))\b",
    )
    for pattern in date_patterns:
        match = re.search(pattern, message, re.I)
        if match:
            extracted["preferred_date"] = match.group(1).strip().rstrip(".,;")
            _consume_span(spans, match)
            break

    # 4. Customer name
    name_patterns = (
        r"\b(?:customer\s+name|full\s+name|name)\s*[:=-]\s*([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)(?=[,(\n;.]|\b(?:and|contact|phone|mobile|number|vehicle|car|bike|scooter|ev|model|service|preferred|date|on|issue|problem|because|reason|i\s+need|need|for)\b|$)",
        r"\b(?:my\s+name\s+is|name\s+is|i\s+am|i'm|this\s+is)\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)(?=[,(\n;.]|\b(?:and|my|contact|phone|mobile|number|vehicle|car|bike|scooter|ev|model|service|preferred|date|on|issue|problem|because|reason|i\s+need|need|with)\b|$)",
    )
    for pattern in name_patterns:
        match = re.search(pattern, message, re.I)
        if match:
            candidate = match.group(1).strip()
            if candidate and candidate.lower() not in GREETING_WORDS:
                extracted["customer_name"] = candidate
                _consume_span(spans, match)
                break

    # 5. Vehicle model
    vehicle_patterns = (
        r"\b(?:vehicle\s+model|car\s+model|bike\s+model|ev\s+model|vehicle|car|bike|scooter|model)\s*[:=-]\s*([A-Za-z0-9]+(?:\s+[A-Za-z0-9-]+){0,3}?)(?=[,(\n;.]|\b(?:contact|phone|mobile|number|service|preferred|date|on|issue|problem|because|reason|i\s+need|need|for|with)\b|$)",
        r"\b(?:vehicle|car|bike|scooter|ev)\s+(?:model\s+)?(?:is\s+)?([A-Za-z0-9]+(?:\s+[A-Za-z0-9-]+){0,3}?)(?=[,(\n;.]|\b(?:and|contact|phone|mobile|number|service|preferred|date|on|issue|problem|because|reason|i\s+need|need|for|with)\b|$)",
        r"\b(?:my|our|for\s+my)\s+([A-Z][A-Za-z0-9-]+(?:\s+[A-Za-z0-9-]+){0,3}?)\s+(?:needs?|requires?|is\s+having|has)\b",
    )
    for pattern in vehicle_patterns:
        match = re.search(pattern, message, re.I)
        if match:
            candidate = match.group(1).strip()
            if candidate and candidate.lower() not in {"name", "contact", "service", "date", "issue", "problem"}:
                extracted["vehicle_model"] = candidate
                _consume_span(spans, match)
                break

    # 6. Issue description
    issue_patterns = (
        r"\b(?:issue\s+description|issue|problem|complaint|reason)\s*[:=-]\s*(.+?)(?=[,\n;.]\s*(?:customer|name|contact|phone|mobile|vehicle|car|bike|model|service|preferred|date)\b|\n|$)",
        r"\b(?:because|issue\s+is|problem\s+is|complaint\s+is|facing|experiencing)\s+(.+?)(?=[,\n;.]\s*(?:customer|name|contact|phone|mobile|vehicle|car|bike|model|service|preferred|date)\b|\.|$)",
    )
    for pattern in issue_patterns:
        match = re.search(pattern, message, re.I)
        if match:
            candidate = match.group(1).strip().rstrip(".,;")
            if candidate:
                extracted["issue_description"] = candidate
                _consume_span(spans, match)
                break

    # 7. Context-aware fallbacks for multi-turn replies and comma-separated messages
    has_active_request = any(str(v).strip() for v in existing.values())
    leftover = _remaining_unconsumed_text(message, spans)

    if leftover and leftover.lower() not in GREETING_WORDS:
        # Check if leftover directly answers a missing field from the previous prompt
        if (
            not extracted["customer_name"]
            and not existing.get("customer_name")
            and missing_before
            and missing_before[0] == "customer_name"
            and re.fullmatch(r"[A-Za-z]+(?:\s+[A-Za-z]+){0,2}", leftover)
            and not _normalize_service_type(leftover)
        ):
            extracted["customer_name"] = leftover
            leftover = ""
        elif (
            not extracted["vehicle_model"]
            and not existing.get("vehicle_model")
            and "vehicle_model" in missing_before
            and len(leftover.split()) <= 4
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\s-]{1,40}", leftover)
            and not _normalize_service_type(leftover)
            and not any(w in leftover.lower() for w in ("issue", "problem", "noise", "drain", "drop", "slow", "broken", "not working"))
        ):
            extracted["vehicle_model"] = leftover
            leftover = ""

    # If issue_description is still missing and either we are actively waiting on it
    # or all other 5 fields are already present, capture remaining descriptive text.
    other_fields_filled = all(
        bool(extracted.get(f) or existing.get(f))
        for f in REQUIRED_REQUEST_FIELDS
        if f != "issue_description"
    )
    if (
        leftover
        and not extracted["issue_description"]
        and not existing.get("issue_description")
        and (
            (has_active_request and "issue_description" in missing_before)
            or other_fields_filled
        )
        and len(leftover.split()) >= 2
        and leftover.lower() not in GREETING_WORDS
    ):
        extracted["issue_description"] = leftover

    return extracted


def _llm_extract_missing_fields(message: str, merged: dict[str, str]) -> dict[str, str]:
    """Optional Groq fallback for free-form text when GROQ_API_KEY is configured."""
    if not os.getenv("GROQ_API_KEY", "").strip():
        return {}
    try:
        raw = _get_extractor_llm().invoke(
            "Extract any VoltCare EV service request fields present in this customer message.\n"
            "Do NOT invent values; return empty string for any field not mentioned.\n"
            f"Already collected fields (do not repeat unless updated): {merged}\n"
            f"Available service_type values: {list(SERVICE_CATALOGUE.keys())}\n"
            f"Customer message: {message}"
        )
        data = raw.model_dump()
        updates: dict[str, str] = {}
        for field in REQUIRED_REQUEST_FIELDS:
            if merged.get(field):
                continue
            val = str(data.get(field) or "").strip()
            if not val:
                continue
            if field == "contact_number":
                val = _normalize_phone(val)
            elif field == "service_type":
                val = _normalize_service_type(val)
            if val:
                updates[field] = val
        return updates
    except Exception as exc:
        logger.debug("Optional LLM field extraction skipped: %s", exc)
        return {}


def marketing_agent(state):
    message = state["message"]
    print("[Agent] Marketing Agent is drafting the post...")
    post = (
        "Keep your EV ready for every journey. "
        "VoltCare AI provides EV service support and battery-check "
        "booking assistance. Contact the service centre for current "
        "availability and an exact quote. "
        "Draft only - this post has not been published."
    )
    return {
        "post": post,
        "reply": post,
        "done": True,
        "turn_processed": True,
    }


def sales_support_agent(state):
    message = state["message"].strip()
    lowered = message.lower()
    print("[Agent] Sales & Support Agent is processing the enquiry...")

    existing_raw = state.get("service_request") or {}
    existing = {
        field: str(existing_raw.get(field, "")).strip()
        for field in REQUIRED_REQUEST_FIELDS
        if str(existing_raw.get(field, "")).strip()
    }
    missing_before = list(state.get("missing_fields") or [])
    history = list(state.get("messages") or [])
    if message:
        history.append(message)

    has_active_request = any(existing.values())

    if not has_active_request and ("price" in lowered or "cost" in lowered):
        for service in SERVICE_CATALOGUE:
            if service in lowered:
                return {
                    "reply": "Sample estimate: " + get_service_price(service),
                    "messages": history,
                    "done": True,
                    "turn_processed": True,
                }
        services = ", ".join(SERVICE_CATALOGUE.keys())
        return {
            "reply": (
                "Available sample services are "
                f"{services}. Please specify one for an estimated price."
            ),
            "messages": history,
            "done": True,
            "turn_processed": True,
        }

    looks_like_request = any(
        marker in lowered
        for marker in (
            "my name is",
            "name is",
            "name:",
            "contact number",
            "phone",
            "mobile",
            "i need",
            "vehicle ",
            "vehicle:",
            "service:",
            "issue:",
            "date:",
        )
    )

    if not has_active_request and not looks_like_request and (
        "battery" in lowered
        or "charging" in lowered
        or "range" in lowered
        or "maintenance" in lowered
    ):
        faq = search_faq(lowered)
        if not faq.startswith("Sorry"):
            return {
                "reply": faq,
                "messages": history,
                "done": True,
                "turn_processed": True,
            }

    extracted = _extract_request_fields(
        message,
        existing=existing,
        missing_before=missing_before,
    )

    merged = {
        field: (extracted[field] if extracted.get(field) else existing.get(field, ""))
        for field in REQUIRED_REQUEST_FIELDS
    }

    if (has_active_request or looks_like_request or any(extracted.values())) and any(
        not merged[field] for field in REQUIRED_REQUEST_FIELDS
    ):
        llm_updates = _llm_extract_missing_fields(message, merged)
        for field, val in llm_updates.items():
            if not merged[field] and val:
                merged[field] = val

    if any(merged.values()):
        missing = [
            key
            for key in REQUIRED_REQUEST_FIELDS
            if not merged.get(key)
        ]
        if missing:
            missing_labels = [key.replace("_", " ") for key in missing]
            return {
                "reply": (
                    "Please provide the missing information: "
                    + ", ".join(missing_labels)
                    + "."
                ),
                "service_request": merged,
                "missing_fields": missing,
                "messages": history,
                "done": True,
                "turn_processed": True,
            }

        try:
            validated_request = AgentServiceRequest(**merged)
        except ValidationError as error:
            messages = "; ".join(
                f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
                for item in error.errors()
            )
            return {
                "reply": f"Service request validation failed: {messages}",
                "service_request": merged,
                "missing_fields": [],
                "messages": history,
                "done": True,
                "turn_processed": True,
            }

        if validated_request.service_type not in SERVICE_CATALOGUE:
            return {
                "reply": (
                    "Unsupported service. Available services: "
                    + ", ".join(SERVICE_CATALOGUE.keys())
                    + "."
                ),
                "service_request": merged,
                "missing_fields": [],
                "messages": history,
                "done": True,
                "turn_processed": True,
            }

        request_fields = validated_request.model_dump()
        request_fields["estimated_cost"] = SERVICE_CATALOGUE[validated_request.service_type]
        request_fields["status"] = "PENDING_APPROVAL"
        return {
            "service_request": request_fields,
            "missing_fields": [],
            "messages": history,
            "reply": "Complete service request prepared for owner approval.",
            "done": False,
            "turn_processed": True,
        }

    return {
        "reply": (
            "I can help with EV FAQs, available services, sample estimates, "
            "and complete service requests. Available services: "
            + ", ".join(get_services().keys())
            + "."
        ),
        "messages": history,
        "done": True,
        "turn_processed": True,
    }


def owner_approval_agent(state):
    request = state["service_request"]
    print("[Agent] Owner Approval Agent is waiting for approval...")
    answer = interrupt(
        {
            "message": "Owner approval is required.",
            "request": request,
        }
    )
    approved = str(answer).strip().lower() in ("yes", "y")
    return {"approved": approved}


def operations_agent(state):
    if state.get("approved") is not True:
        print("[Agent] Operations blocked: owner approval is missing or false.")
        return {
            "reply": "Service request was not processed because owner approval was not granted.",
            "done": False,
        }

    print("[Agent] Operations Agent is processing the approved request...")
    request = dict(state["service_request"])
    request["approved"] = True
    request["status"] = "OWNER_APPROVED"
    saved = save_service_request(request, approved=True)
    if not saved:
        return {
            "reply": "Service request could not be saved: owner approval validation failed.",
            "done": False,
        }

    try:
        email_sent = send_owner_approval_email(request)
        if not email_sent:
            logger.warning(
                "Approved request for %s saved, but Gmail notification was not sent.",
                request.get("customer_name", "customer"),
            )
    except Exception as exc:
        logger.error("Unexpected error sending approval email: %s", exc)

    invoice = (
        f"Service request submitted: {request['customer_name']} - "
        f"{request['vehicle_model']} - {request['service_type']} "
        f"(sample estimate: Rs. {request['estimated_cost']}). "
        "This is not a confirmed appointment."
    )
    return {
        "invoice": invoice,
        "reply": (
            "Approved and submitted for service-centre confirmation. "
            "The service centre must verify an available appointment slot."
        ),
        "done": True,
    }


def decline_agent(state):
    print("[Agent] Decline Agent is handling the rejection...")
    return {
        "reply": (
            "The service request was declined by the owner. "
            "It was not saved, and no invoice was generated."
        ),
        "done": True,
    }
