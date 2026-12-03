"""Automated tests for VoltCare AI Day 9 using mocks (no real credentials required)."""

import asyncio
import csv
import logging
import smtplib
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langgraph.types import Command

DAY9_DIR = Path(__file__).resolve().parent
if str(DAY9_DIR) not in sys.path:
    sys.path.insert(0, str(DAY9_DIR))

import agents  # noqa: E402
import bot  # noqa: E402
import integrations  # noqa: E402
import team  # noqa: E402
import tools  # noqa: E402


SAMPLE_CUSTOMER_REQUEST_TEXT = (
    "My name is Rahul Kumar, contact number 9876543210, "
    "vehicle Tata Nexon EV, I need battery check on 10 December 2026 "
    "because range dropped suddenly."
)


def _make_approved_request():
    return {
        "customer_name": "Rahul Kumar",
        "contact_number": "9876543210",
        "vehicle_model": "Tata Nexon EV",
        "service_type": "battery check",
        "preferred_date": "10 December 2026",
        "issue_description": "range dropped suddenly",
        "estimated_cost": 800,
        "status": "OWNER_APPROVED",
        "approved": True,
    }


def _make_message_update(text: str, chat_id: int = 1001, user_id: int = 1001):
    message = SimpleNamespace(text=text, reply_text=AsyncMock())
    return SimpleNamespace(
        message=message,
        effective_chat=SimpleNamespace(id=chat_id),
        effective_user=SimpleNamespace(id=user_id),
    )


def _make_callback_update(data: str, user_id: int):
    query = SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=user_id),
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    return SimpleNamespace(
        callback_query=query,
        effective_user=SimpleNamespace(id=user_id),
    )


def _make_context():
    return SimpleNamespace(bot=SimpleNamespace(send_message=AsyncMock()))


@pytest.fixture(autouse=True)
def reset_state(tmp_path, monkeypatch):
    """Isolate environment variables, pending approvals, chat threads, and CSV output per test."""
    bot.PENDING_APPROVALS.clear()
    bot.ACTIVE_CHAT_THREADS.clear()
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path / "data")
    for env_key in (
        "GROQ_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "OWNER_CHAT_ID",
        "SHEET_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GMAIL_ADDRESS",
        "GMAIL_APP_PASSWORD",
        "OWNER_EMAIL",
    ):
        monkeypatch.delenv(env_key, raising=False)


# ---------------------------------------------------------------------------
# 1. Telegram /start and /myid handlers
# ---------------------------------------------------------------------------


def test_start_and_myid_handlers():
    update_start = _make_message_update("/start", chat_id=222, user_id=222)
    update_myid = _make_message_update("/myid", chat_id=555123, user_id=555123)
    context = _make_context()

    asyncio.run(bot.start_command(update_start, context))
    asyncio.run(bot.myid_command(update_myid, context))

    start_reply = update_start.message.reply_text.call_args.args[0]
    myid_reply = update_myid.message.reply_text.call_args.args[0]

    assert "VoltCare AI" in start_reply
    assert "/myid" in start_reply
    assert "555123" in myid_reply


# ---------------------------------------------------------------------------
# 2. Customer FAQ and message handling via Telegram
# ---------------------------------------------------------------------------


def test_customer_faq_and_price_handling(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    context = _make_context()

    faq_update = _make_message_update("Tell me about battery life", chat_id=101, user_id=101)
    price_update = _make_message_update("What is the price of battery check?", chat_id=101, user_id=101)

    asyncio.run(bot.handle_message(faq_update, context))
    asyncio.run(bot.handle_message(price_update, context))

    faq_reply = faq_update.message.reply_text.call_args.args[0]
    price_reply = price_update.message.reply_text.call_args.args[0]

    assert "EV batteries generally last" in faq_reply
    assert "Rs. 800" in price_reply
    context.bot.send_message.assert_not_called()


# ---------------------------------------------------------------------------
# 3 & 4. Customer service request & owner approval notification
# ---------------------------------------------------------------------------


def test_customer_service_request_notifies_owner_with_buttons(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    context = _make_context()
    update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)

    asyncio.run(bot.handle_message(update, context))

    assert len(bot.PENDING_APPROVALS) == 1
    approval_id, entry = next(iter(bot.PENDING_APPROVALS.items()))
    assert entry["customer_chat_id"] == 4242
    assert entry["status"] == "PENDING"
    assert entry["request"]["customer_name"] == "Rahul Kumar"

    customer_reply = update.message.reply_text.call_args.args[0]
    assert "owner approval" in customer_reply.lower()

    context.bot.send_message.assert_awaited_once()
    send_kwargs = context.bot.send_message.call_args.kwargs
    assert send_kwargs["chat_id"] == 999999
    assert "Rahul Kumar" in send_kwargs["text"]
    assert "Tata Nexon EV" in send_kwargs["text"]
    buttons = send_kwargs["reply_markup"].inline_keyboard[0]
    assert buttons[0].text == "Approve"
    assert buttons[0].callback_data == f"approve:{approval_id}"
    assert buttons[1].text == "Decline"
    assert buttons[1].callback_data == f"decline:{approval_id}"


def test_missing_or_invalid_owner_chat_id_handled_clearly(monkeypatch):
    context = _make_context()
    update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)

    # Missing OWNER_CHAT_ID
    asyncio.run(bot.handle_message(update, context))
    assert len(bot.PENDING_APPROVALS) == 0
    assert "OWNER_CHAT_ID" in update.message.reply_text.call_args.args[0]

    # Invalid non-numeric OWNER_CHAT_ID on callback
    monkeypatch.setenv("OWNER_CHAT_ID", "not-a-number")
    cb_update = _make_callback_update("approve:abc", user_id=4242)
    asyncio.run(bot.handle_approval_callback(cb_update, context))
    cb_update.callback_query.answer.assert_awaited()
    assert "missing or invalid" in cb_update.callback_query.answer.call_args.kwargs["text"].lower()


# ---------------------------------------------------------------------------
# 5, 6, 7, 8. Owner approval, rejection, unauthorized & duplicate clicks
# ---------------------------------------------------------------------------


def test_authorized_owner_approval_flow(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    monkeypatch.setenv("GMAIL_ADDRESS", "bot@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd1234efgh5678")
    monkeypatch.setenv("OWNER_EMAIL", "owner@example.com")

    mock_sheets = MagicMock(return_value=True)
    mock_smtp_cls = MagicMock()
    monkeypatch.setattr(tools, "save_request_to_sheets", mock_sheets)
    monkeypatch.setattr(integrations.smtplib, "SMTP_SSL", mock_smtp_cls)

    context = _make_context()
    cust_update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(cust_update, context))
    approval_id = next(iter(bot.PENDING_APPROVALS))

    context.bot.send_message.reset_mock()
    cb_update = _make_callback_update(f"approve:{approval_id}", user_id=999999)
    asyncio.run(bot.handle_approval_callback(cb_update, context))

    cb_update.callback_query.answer.assert_awaited()
    cb_update.callback_query.edit_message_text.assert_awaited_once()
    assert "Approved" in cb_update.callback_query.edit_message_text.call_args.args[0]

    assert bot.PENDING_APPROVALS[approval_id]["status"] == "APPROVED"
    mock_sheets.assert_called_once()
    mock_smtp_cls.assert_called_once_with("smtp.gmail.com", 465, timeout=15)

    # Customer notified with approval reply and invoice summary
    context.bot.send_message.assert_awaited_once()
    cust_msg = context.bot.send_message.call_args.kwargs["text"]
    assert context.bot.send_message.call_args.kwargs["chat_id"] == 4242
    assert "Approved" in cust_msg
    assert "Rahul Kumar" in cust_msg


def test_authorized_owner_rejection_flow(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    mock_sheets = MagicMock(return_value=True)
    mock_smtp_cls = MagicMock()
    monkeypatch.setattr(tools, "save_request_to_sheets", mock_sheets)
    monkeypatch.setattr(integrations.smtplib, "SMTP_SSL", mock_smtp_cls)

    context = _make_context()
    cust_update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(cust_update, context))
    approval_id = next(iter(bot.PENDING_APPROVALS))

    context.bot.send_message.reset_mock()
    cb_update = _make_callback_update(f"decline:{approval_id}", user_id=999999)
    asyncio.run(bot.handle_approval_callback(cb_update, context))

    cb_update.callback_query.answer.assert_awaited()
    cb_update.callback_query.edit_message_text.assert_awaited_once()
    assert "Declined" in cb_update.callback_query.edit_message_text.call_args.args[0]
    assert bot.PENDING_APPROVALS[approval_id]["status"] == "DECLINED"

    # Neither Sheets/CSV nor Gmail should be called on rejection
    mock_sheets.assert_not_called()
    assert not (tools.DATA_DIR / "service_requests.csv").exists()
    mock_smtp_cls.assert_not_called()

    cust_msg = context.bot.send_message.call_args.kwargs["text"]
    assert "declined" in cust_msg.lower()


def test_unauthorized_approval_attempt_blocked(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    mock_sheets = MagicMock(return_value=True)
    monkeypatch.setattr(tools, "save_request_to_sheets", mock_sheets)

    context = _make_context()
    cust_update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(cust_update, context))
    approval_id = next(iter(bot.PENDING_APPROVALS))

    context.bot.send_message.reset_mock()
    intruder_cb = _make_callback_update(f"approve:{approval_id}", user_id=4242)
    asyncio.run(bot.handle_approval_callback(intruder_cb, context))

    intruder_cb.callback_query.answer.assert_awaited()
    assert "unauthorized" in intruder_cb.callback_query.answer.call_args.kwargs["text"].lower()
    assert intruder_cb.callback_query.answer.call_args.kwargs["show_alert"] is True
    assert bot.PENDING_APPROVALS[approval_id]["status"] == "PENDING"
    mock_sheets.assert_not_called()
    context.bot.send_message.assert_not_called()


def test_duplicate_approval_click_is_safe(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    mock_sheets = MagicMock(return_value=True)
    monkeypatch.setattr(tools, "save_request_to_sheets", mock_sheets)

    context = _make_context()
    cust_update = _make_message_update(SAMPLE_CUSTOMER_REQUEST_TEXT, chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(cust_update, context))
    approval_id = next(iter(bot.PENDING_APPROVALS))

    first_cb = _make_callback_update(f"approve:{approval_id}", user_id=999999)
    second_cb = _make_callback_update(f"approve:{approval_id}", user_id=999999)

    asyncio.run(bot.handle_approval_callback(first_cb, context))
    asyncio.run(bot.handle_approval_callback(second_cb, context))

    assert mock_sheets.call_count == 1
    second_cb.callback_query.answer.assert_awaited()
    assert "already been approved" in second_cb.callback_query.answer.call_args.kwargs["text"].lower()
    second_cb.callback_query.edit_message_text.assert_not_called()


# ---------------------------------------------------------------------------
# 9. Customer owner-impersonation attempts
# ---------------------------------------------------------------------------


def test_customer_owner_impersonation_blocked(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    context = _make_context()

    # Non-owner sends "Owner: ..."
    impersonate_owner = _make_message_update("Owner: advertise 50% off", chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(impersonate_owner, context))
    assert "unauthorized" in impersonate_owner.message.reply_text.call_args.args[0].lower()

    # Non-owner sends "Approve"
    impersonate_approve = _make_message_update("Approve", chat_id=4242, user_id=4242)
    asyncio.run(bot.handle_message(impersonate_approve, context))
    assert "inline approval buttons" in impersonate_approve.message.reply_text.call_args.args[0].lower()

    # Direct team_graph defense in depth when is_owner=False
    direct_result = team.team_graph.invoke(
        {"message": "Owner: advertise 50% off", "is_owner": False},
        config={"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 15},
    )
    assert "post" not in direct_result

    # Real owner CAN use Owner: marketing command
    real_owner = _make_message_update("Owner: post battery check reminder", chat_id=999999, user_id=999999)
    asyncio.run(bot.handle_message(real_owner, context))
    assert "VoltCare AI provides EV service support" in real_owner.message.reply_text.call_args.args[0]


# ---------------------------------------------------------------------------
# 10 & 11. Google Sheets saving & CSV fallback
# ---------------------------------------------------------------------------


def test_google_sheets_save_logic(tmp_path, monkeypatch):
    creds_file = tmp_path / "creds.json"
    creds_file.write_text('{"type": "service_account"}', encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(creds_file))
    monkeypatch.setenv("SHEET_ID", "sheet_12345")

    worksheet = MagicMock()
    worksheet.row_values.return_value = []
    spreadsheet = MagicMock()
    spreadsheet.sheet1 = worksheet
    client = MagicMock()
    client.open_by_key.return_value = spreadsheet

    mock_service_account = MagicMock(return_value=client)
    monkeypatch.setattr(integrations.gspread, "service_account", mock_service_account)

    request = _make_approved_request()
    saved = tools.save_service_request(request, approved=True)

    assert saved is True
    mock_service_account.assert_called_once_with(filename=str(creds_file))
    client.open_by_key.assert_called_once_with("sheet_12345")
    assert worksheet.append_row.call_count == 2
    header_call = worksheet.append_row.call_args_list[0].args[0]
    row_call = worksheet.append_row.call_args_list[1].args[0]
    assert header_call == list(integrations.SERVICE_REQUEST_FIELDS)
    assert row_call == [
        "Rahul Kumar",
        "9876543210",
        "Tata Nexon EV",
        "battery check",
        "10 December 2026",
        "range dropped suddenly",
        800,
        "OWNER_APPROVED",
    ]
    assert not (tools.DATA_DIR / "service_requests.csv").exists()


def test_csv_fallback_when_sheets_unavailable(tmp_path, monkeypatch, caplog):
    creds_file = tmp_path / "creds.json"
    creds_file.write_text('{"type": "service_account"}', encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(creds_file))
    monkeypatch.setenv("SHEET_ID", "sheet_12345")

    monkeypatch.setattr(
        integrations.gspread,
        "service_account",
        MagicMock(side_effect=RuntimeError("Sheets API unreachable")),
    )

    with caplog.at_level(logging.INFO):
        saved = tools.save_service_request(_make_approved_request(), approved=True)

    assert saved is True
    assert "Falling back to CSV" in caplog.text
    csv_path = tools.DATA_DIR / "service_requests.csv"
    assert csv_path.exists()
    with open(csv_path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["customer_name"] == "Rahul Kumar"
    assert rows[0]["status"] == "OWNER_APPROVED"


def test_unapproved_request_never_saved(monkeypatch):
    mock_sheets = MagicMock(return_value=True)
    monkeypatch.setattr(tools, "save_request_to_sheets", mock_sheets)

    assert tools.save_service_request({"customer_name": "Test", "status": "PENDING_APPROVAL"}, approved=False) is False
    assert tools.save_service_request({"customer_name": "Test", "status": "PENDING_APPROVAL"}) is False
    mock_sheets.assert_not_called()
    assert not (tools.DATA_DIR / "service_requests.csv").exists()


# ---------------------------------------------------------------------------
# 12 & 13. Gmail notification logic & failure handling
# ---------------------------------------------------------------------------


def test_gmail_notification_sent_only_after_approval(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "sender@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "app_password_16ch")
    monkeypatch.setenv("OWNER_EMAIL", "owner@example.com")

    smtp_instance = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = smtp_instance
    smtp_cm.__exit__.return_value = False
    mock_smtp_cls = MagicMock(return_value=smtp_cm)
    monkeypatch.setattr(integrations.smtplib, "SMTP_SSL", mock_smtp_cls)

    # Should NOT send before approval
    pending_req = _make_approved_request()
    pending_req["approved"] = False
    pending_req["status"] = "PENDING_APPROVAL"
    assert integrations.send_owner_approval_email(pending_req) is False
    mock_smtp_cls.assert_not_called()

    # Should send after approval
    assert integrations.send_owner_approval_email(_make_approved_request()) is True
    mock_smtp_cls.assert_called_once_with("smtp.gmail.com", 465, timeout=15)
    smtp_instance.login.assert_called_once_with("sender@example.com", "app_password_16ch")
    smtp_instance.send_message.assert_called_once()
    sent_msg = smtp_instance.send_message.call_args.args[0]
    assert sent_msg["From"] == "sender@example.com"
    assert sent_msg["To"] == "owner@example.com"
    assert "Rahul Kumar" in sent_msg["Subject"]
    assert "Tata Nexon EV" in sent_msg.get_content()


def test_gmail_failure_does_not_lose_approved_request(monkeypatch, caplog):
    monkeypatch.setenv("GMAIL_ADDRESS", "sender@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "app_password_16ch")
    monkeypatch.setenv("OWNER_EMAIL", "owner@example.com")

    monkeypatch.setattr(
        integrations.smtplib,
        "SMTP_SSL",
        MagicMock(side_effect=smtplib.SMTPAuthenticationError(535, b"Auth failed")),
    )

    with caplog.at_level(logging.ERROR):
        outcome = agents.operations_agent(
            {
                "approved": True,
                "service_request": _make_approved_request(),
            }
        )

    assert outcome["done"] is True
    assert "invoice" in outcome
    assert "Approved and submitted" in outcome["reply"]
    assert "Failed to send Gmail notification" in caplog.text
    assert (tools.DATA_DIR / "service_requests.csv").exists()


# ---------------------------------------------------------------------------
# 14. Existing Day-8 workflow compatibility
# ---------------------------------------------------------------------------


def test_day8_workflow_compatibility(monkeypatch):
    # Operations blocked when approved is not True
    blocked = agents.operations_agent({"approved": False, "service_request": _make_approved_request()})
    assert blocked["done"] is False
    assert "not granted" in blocked["reply"]

    # Complete Day-8 interrupt/resume workflow via team_graph
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 15}
    first_result = team.team_graph.invoke({"message": SAMPLE_CUSTOMER_REQUEST_TEXT}, config=config)
    assert "__interrupt__" in first_result

    final_result = team.team_graph.invoke(Command(resume="yes"), config=config)
    assert final_result["done"] is True
    assert "Approved and submitted" in final_result["reply"]
    assert (tools.DATA_DIR / "service_requests.csv").exists()


# ---------------------------------------------------------------------------
# 15. Multi-turn conversation state & field extraction fixes
# ---------------------------------------------------------------------------


def test_single_message_with_all_details_labeled_proceeds_to_owner_approval(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    context = _make_context()
    labeled_message = (
        "Name: Priya Sharma, Contact: +91 91234 56789, "
        "Vehicle: MG ZS EV, Service: general servicing, "
        "Date: 15 Dec 2026, Issue: brake squeaking noise"
    )
    update = _make_message_update(labeled_message, chat_id=5001, user_id=5001)

    asyncio.run(bot.handle_message(update, context))

    assert len(bot.PENDING_APPROVALS) == 1
    entry = next(iter(bot.PENDING_APPROVALS.values()))
    req = entry["request"]
    assert req["customer_name"] == "Priya Sharma"
    assert req["contact_number"] == "9123456789"
    assert req["vehicle_model"] == "MG ZS EV"
    assert req["service_type"] == "general servicing"
    assert req["preferred_date"] == "15 Dec 2026"
    assert req["issue_description"] == "brake squeaking noise"
    assert req["status"] == "PENDING_APPROVAL"
    context.bot.send_message.assert_awaited_once()
    assert "owner approval" in update.message.reply_text.call_args.args[0].lower()


def test_multi_turn_messages_preserve_details_and_reach_approval(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    monkeypatch.setattr(tools, "save_request_to_sheets", MagicMock(return_value=True))
    context = _make_context()

    # Turn 1: name + phone
    u1 = _make_message_update("My name is Kiran Patel, contact 9876501234", chat_id=6001, user_id=6001)
    asyncio.run(bot.handle_message(u1, context))
    r1 = u1.message.reply_text.call_args.args[0].lower()
    assert "customer name" not in r1
    assert "contact number" not in r1
    assert "vehicle model" in r1
    assert "service type" in r1
    assert "preferred date" in r1
    assert "issue description" in r1
    assert len(bot.PENDING_APPROVALS) == 0

    # Turn 2: vehicle model only (bare answer)
    u2 = _make_message_update("Tata Tiago EV", chat_id=6001, user_id=6001)
    asyncio.run(bot.handle_message(u2, context))
    r2 = u2.message.reply_text.call_args.args[0].lower()
    assert "customer name" not in r2
    assert "contact number" not in r2
    assert "vehicle model" not in r2
    assert "service type" in r2
    assert "preferred date" in r2
    assert "issue description" in r2

    # Turn 3: service type + date
    u3 = _make_message_update("battery check on 22 December 2026", chat_id=6001, user_id=6001)
    asyncio.run(bot.handle_message(u3, context))
    r3 = u3.message.reply_text.call_args.args[0].lower()
    assert "customer name" not in r3
    assert "contact number" not in r3
    assert "vehicle model" not in r3
    assert "service type" not in r3
    assert "preferred date" not in r3
    assert "issue description" in r3

    # Turn 4: issue description (contains "charging", must NOT be hijacked by FAQ)
    u4 = _make_message_update("charging is very slow", chat_id=6001, user_id=6001)
    asyncio.run(bot.handle_message(u4, context))
    r4 = u4.message.reply_text.call_args.args[0].lower()
    assert "owner approval" in r4
    assert len(bot.PENDING_APPROVALS) == 1

    approval_id, entry = next(iter(bot.PENDING_APPROVALS.items()))
    req = entry["request"]
    assert req["customer_name"] == "Kiran Patel"
    assert req["contact_number"] == "9876501234"
    assert req["vehicle_model"] == "Tata Tiago EV"
    assert req["service_type"] == "battery check"
    assert req["preferred_date"] == "22 December 2026"
    assert req["issue_description"] == "charging is very slow"

    # Owner approves and completes workflow
    cb = _make_callback_update(f"approve:{approval_id}", user_id=999999)
    asyncio.run(bot.handle_approval_callback(cb, context))
    assert bot.PENDING_APPROVALS[approval_id]["status"] == "APPROVED"


def test_different_telegram_users_have_isolated_conversation_states(monkeypatch):
    monkeypatch.setenv("OWNER_CHAT_ID", "999999")
    context = _make_context()

    # User A sends partial details
    a1 = _make_message_update("My name is Alice Verma, contact 9000011111", chat_id=7001, user_id=7001)
    asyncio.run(bot.handle_message(a1, context))

    # User B sends different partial details
    b1 = _make_message_update("My name is Bob Nair, vehicle Hyundai Kona EV", chat_id=7002, user_id=7002)
    asyncio.run(bot.handle_message(b1, context))

    assert bot.ACTIVE_CHAT_THREADS[7001] != bot.ACTIVE_CHAT_THREADS[7002]

    # User B still needs contact number (did NOT inherit Alice's phone)
    b1_reply = b1.message.reply_text.call_args.args[0].lower()
    assert "contact number" in b1_reply
    assert "customer name" not in b1_reply
    assert "vehicle model" not in b1_reply

    # User A completes their request without inheriting Bob's vehicle
    a2 = _make_message_update(
        "vehicle Ather 450X, tyre check on 25 Dec 2026 because rear tyre pressure drops",
        chat_id=7001,
        user_id=7001,
    )
    asyncio.run(bot.handle_message(a2, context))

    assert len(bot.PENDING_APPROVALS) == 1
    entry_a = next(iter(bot.PENDING_APPROVALS.values()))
    assert entry_a["customer_chat_id"] == 7001
    assert entry_a["request"]["customer_name"] == "Alice Verma"
    assert entry_a["request"]["contact_number"] == "9000011111"
    assert entry_a["request"]["vehicle_model"] == "Ather 450X"

    # User B completes their own request independently
    b2 = _make_message_update(
        "contact 9000022222, general servicing on 28 Dec 2026 because scheduled maintenance is due",
        chat_id=7002,
        user_id=7002,
    )
    asyncio.run(bot.handle_message(b2, context))

    assert len(bot.PENDING_APPROVALS) == 2
    entries = list(bot.PENDING_APPROVALS.values())
    entry_b = entries[1]
    assert entry_b["customer_chat_id"] == 7002
    assert entry_b["request"]["customer_name"] == "Bob Nair"
    assert entry_b["request"]["contact_number"] == "9000022222"
    assert entry_b["request"]["vehicle_model"] == "Hyundai Kona EV"

