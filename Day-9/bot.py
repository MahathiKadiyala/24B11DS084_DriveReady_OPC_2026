"""Telegram interface and owner-approval workflow for VoltCare AI (Day 9).

Note on persistence:
    Both ``PENDING_APPROVALS`` and LangGraph's ``InMemorySaver`` checkpointer
    live in process memory. Any pending owner approvals will not survive a bot
    restart unless persistent checkpointer and approval storage are added.
"""

import asyncio
import logging
import os
import re
import uuid
from pathlib import Path
from weakref import WeakKeyDictionary

from dotenv import load_dotenv
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from team import team_graph

load_dotenv()

LOG_FILE = Path(__file__).resolve().parent / "team.log"
logger = logging.getLogger(__name__)

# In-memory registry mapping short callback IDs to interrupted LangGraph threads.
# Limitation: in-memory state is lost if the bot restarts before approval.
PENDING_APPROVALS: dict[str, dict] = {}
# Active LangGraph thread ID per Telegram chat_id for multi-turn conversation state.
ACTIVE_CHAT_THREADS: dict[int, str] = {}
_APPROVAL_LOCKS: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()


def get_chat_thread_id(chat_id: int) -> str:
    """Return the active stable LangGraph thread ID for a Telegram chat."""
    return ACTIVE_CHAT_THREADS.setdefault(chat_id, f"tg-{chat_id}-{uuid.uuid4().hex[:8]}")


def rotate_chat_thread_id(chat_id: int) -> str:
    """Assign a fresh thread ID after an active request enters owner approval."""
    new_thread_id = f"tg-{chat_id}-{uuid.uuid4().hex[:8]}"
    ACTIVE_CHAT_THREADS[chat_id] = new_thread_id
    return new_thread_id


def _get_approval_lock() -> asyncio.Lock:
    """Return an asyncio.Lock bound to the currently running event loop."""
    loop = asyncio.get_running_loop()
    lock = _APPROVAL_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _APPROVAL_LOCKS[loop] = lock
    return lock

TEXT_APPROVAL_PATTERN = re.compile(r"^(?:approve|decline|reject)(?:\s+.*)?$", re.IGNORECASE)


def setup_logging() -> None:
    """Configure file and console logging without exposing secrets."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    # Suppress verbose HTTP request URLs that contain the Telegram bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)


def get_owner_chat_id() -> tuple[int | None, str | None]:
    """Read and validate OWNER_CHAT_ID from environment variables.

    Returns (owner_id, error_reason) where error_reason is None on success,
    'missing' when unset/blank, or 'invalid' when non-numeric.
    """
    raw = os.getenv("OWNER_CHAT_ID", "").strip()
    if not raw:
        return None, "missing"
    try:
        return int(raw), None
    except ValueError:
        return None, "invalid"


def is_authorized_owner(user_id: int | None) -> bool:
    """Verify owner identity strictly via numeric Telegram user ID."""
    if user_id is None:
        return False
    owner_id, error = get_owner_chat_id()
    if error is not None or owner_id is None:
        return False
    return user_id == owner_id


def format_request_summary(request: dict) -> str:
    """Format a VoltCare service request using only schema fields."""
    return "\n".join(
        [
            f"Customer: {request.get('customer_name', '')}",
            f"Contact: {request.get('contact_number', '')}",
            f"Vehicle: {request.get('vehicle_model', '')}",
            f"Service: {request.get('service_type', '')}",
            f"Preferred Date: {request.get('preferred_date', '')}",
            f"Issue: {request.get('issue_description', '')}",
            f"Estimated Cost: Rs. {request.get('estimated_cost', '')}",
            f"Status: {request.get('status', '')}",
        ]
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start with a customer-friendly VoltCare AI introduction."""
    if not update.message:
        return
    if update.effective_chat:
        ACTIVE_CHAT_THREADS.pop(update.effective_chat.id, None)
    welcome = (
        "Welcome to VoltCare AI — Automotive and EV Service Support!\n\n"
        "You can ask me about:\n"
        "- EV FAQs (battery life, charging, range, maintenance)\n"
        "- Sample service prices (general servicing, battery check, tyre check)\n"
        "- Submitting a service request (provide your name, 10-digit contact number, "
        "vehicle model, service type, preferred date, and issue description)\n\n"
        "Use /myid to view your Telegram chat ID."
    )
    await update.message.reply_text(welcome)


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /myid by displaying the user's numeric Telegram chat ID."""
    if not update.message or not update.effective_chat:
        return
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id if update.effective_user else chat_id
    if chat_id == user_id:
        reply = f"Your Telegram numeric chat ID is: {chat_id}"
    else:
        reply = f"Chat ID: {chat_id}\nUser ID: {user_id}"
    await update.message.reply_text(reply)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Process customer messages through the Day-8 VoltCare LangGraph team."""
    if not update.message or not update.message.text or not update.effective_chat:
        return

    text = update.message.text.strip()
    if not text:
        return

    chat_id = update.effective_chat.id
    user_id = update.effective_user.id if update.effective_user else None
    lowered = text.lower()
    sender_is_owner = is_authorized_owner(user_id)

    # Prevent customers from impersonating the owner via message text.
    if lowered.startswith("owner:") and not sender_is_owner:
        logger.warning("Blocked unauthorized Owner: command attempt from user_id=%s", user_id)
        await update.message.reply_text(
            "Unauthorized: only the configured VoltCare owner can use Owner commands."
        )
        return

    if TEXT_APPROVAL_PATTERN.match(text):
        await update.message.reply_text(
            "Approvals and rejections cannot be submitted as text messages. "
            "Only the authorized owner can decide using the inline approval buttons."
        )
        return

    thread_id = get_chat_thread_id(chat_id)
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 15,
    }

    try:
        result = await asyncio.to_thread(
            team_graph.invoke,
            {
                "message": text,
                "is_owner": sender_is_owner,
                "done": False,
                "turn_processed": False,
            },
            config,
        )
    except GraphRecursionError:
        logger.error("Workflow stopped: recursion limit reached for thread_id=%s", thread_id)
        await update.message.reply_text(
            "Sorry, your request could not be completed because the workflow limit was reached."
        )
        return
    except Exception as exc:
        logger.error("Workflow error for thread_id=%s: %s", thread_id, exc)
        await update.message.reply_text(
            "Sorry, something went wrong while processing your request. Please try again later."
        )
        return

    if "__interrupt__" in result:
        owner_id, owner_err = get_owner_chat_id()
        if owner_id is None:
            logger.error(
                "Cannot dispatch owner approval: OWNER_CHAT_ID is %s.",
                owner_err,
            )
            rotate_chat_thread_id(chat_id)
            await update.message.reply_text(
                "Your service request was prepared, but owner approval cannot be sent because "
                "OWNER_CHAT_ID is missing or invalid. Please contact the service centre."
            )
            return

        approval_data = result["__interrupt__"][0].value
        request_data = approval_data.get("request", {})
        approval_id = uuid.uuid4().hex[:12]

        async with _get_approval_lock():
            PENDING_APPROVALS[approval_id] = {
                "thread_id": thread_id,
                "customer_chat_id": chat_id,
                "customer_user_id": user_id,
                "request": request_data,
                "status": "PENDING",
            }

        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("Approve", callback_data=f"approve:{approval_id}"),
                    InlineKeyboardButton("Decline", callback_data=f"decline:{approval_id}"),
                ]
            ]
        )
        owner_text = (
            "VoltCare AI - Owner Approval Required\n\n"
            f"{format_request_summary(request_data)}\n\n"
            "Choose an action below:"
        )

        try:
            await context.bot.send_message(
                chat_id=owner_id,
                text=owner_text,
                reply_markup=keyboard,
            )
        except Exception as exc:
            logger.error("Failed to send approval request to OWNER_CHAT_ID: %s", exc)
            async with _get_approval_lock():
                PENDING_APPROVALS.pop(approval_id, None)
            rotate_chat_thread_id(chat_id)
            await update.message.reply_text(
                "Your service request was prepared, but the owner could not be notified right now. "
                "Please ensure the owner has started the bot and try again."
            )
            return

        logger.info("Sent approval_id=%s for thread_id=%s to owner.", approval_id, thread_id)
        rotate_chat_thread_id(chat_id)
        await update.message.reply_text(
            "Your VoltCare service request has been submitted for owner approval. "
            "You will receive an update here once it is reviewed."
        )
        return

    reply_text = result.get("reply", "Workflow completed.")
    await update.message.reply_text(reply_text)


async def handle_approval_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle owner inline keyboard Approve/Decline callbacks securely."""
    query = update.callback_query
    if query is None:
        return

    answered = False

    async def answer_once(text: str | None = None, show_alert: bool = False) -> None:
        nonlocal answered
        if not answered:
            await query.answer(text=text, show_alert=show_alert)
            answered = True

    try:
        owner_id, owner_err = get_owner_chat_id()
        if owner_id is None:
            logger.error("Approval callback rejected: OWNER_CHAT_ID is %s.", owner_err)
            await answer_once(
                "Owner configuration (OWNER_CHAT_ID) is missing or invalid.",
                show_alert=True,
            )
            return

        caller_id = (
            query.from_user.id
            if query.from_user is not None
            else (update.effective_user.id if update.effective_user is not None else None)
        )
        if caller_id != owner_id:
            logger.warning("Unauthorized approval callback attempt by user_id=%s", caller_id)
            await answer_once(
                "Unauthorized: only the configured owner can approve or decline requests.",
                show_alert=True,
            )
            return

        data = query.data or ""
        if ":" not in data:
            await answer_once("Invalid approval action.", show_alert=True)
            return

        action, approval_id = data.split(":", 1)
        if action not in ("approve", "decline") or not approval_id:
            await answer_once("Unsupported approval action.", show_alert=True)
            return

        async with _get_approval_lock():
            entry = PENDING_APPROVALS.get(approval_id)
            if entry is None:
                await answer_once(
                    "This request is no longer pending (it may have expired after a restart).",
                    show_alert=True,
                )
                return
            if entry["status"] != "PENDING":
                await answer_once(
                    f"This request has already been {entry['status'].lower()}.",
                    show_alert=False,
                )
                return
            entry["status"] = "PROCESSING"

        await answer_once("Processing decision...")

        resume_answer = "yes" if action == "approve" else "no"
        config = {
            "configurable": {"thread_id": entry["thread_id"]},
            "recursion_limit": 15,
        }

        try:
            result = await asyncio.to_thread(
                team_graph.invoke,
                Command(resume=resume_answer),
                config,
            )
        except Exception as exc:
            logger.error("Failed to resume thread_id=%s: %s", entry["thread_id"], exc)
            async with _get_approval_lock():
                entry["status"] = "ERROR"
            await query.edit_message_text(
                f"Failed to process decision for request {approval_id}: {exc}"
            )
            return

        final_status = "APPROVED" if action == "approve" else "DECLINED"
        async with _get_approval_lock():
            entry["status"] = final_status

        decision_label = "Approved" if action == "approve" else "Declined"
        owner_summary = (
            f"VoltCare AI - Request {decision_label}\n\n"
            f"{format_request_summary(entry['request'])}\n\n"
            f"Outcome: {result.get('reply', decision_label)}"
        )
        await query.edit_message_text(owner_summary)

        customer_lines = [result.get("reply", f"Your request was {decision_label.lower()}.")]
        if action == "approve" and result.get("invoice"):
            customer_lines.append("")
            customer_lines.append(result["invoice"])

        try:
            await context.bot.send_message(
                chat_id=entry["customer_chat_id"],
                text="\n".join(customer_lines),
            )
        except Exception as exc:
            logger.error(
                "Failed to notify customer chat_id=%s: %s",
                entry["customer_chat_id"],
                exc,
            )

        logger.info("Owner %s approval_id=%s (thread_id=%s).", final_status, approval_id, entry["thread_id"])
    finally:
        if not answered:
            await query.answer()


def build_application(token: str) -> Application:
    """Create and configure the python-telegram-bot v22 Application."""
    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("myid", myid_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(handle_approval_callback))
    return application


def main() -> None:
    """Start the VoltCare AI Telegram bot using polling."""
    load_dotenv()
    setup_logging()

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN is missing. Set it in Day-9/.env before starting the bot.")
        print("Error: TELEGRAM_BOT_TOKEN is missing. Configure Day-9/.env and try again.")
        raise SystemExit(1)

    owner_id, owner_err = get_owner_chat_id()
    if owner_id is None:
        logger.warning(
            "OWNER_CHAT_ID is %s. Customers can use /myid to inspect their ID, "
            "but owner approvals will remain blocked until OWNER_CHAT_ID is a valid integer.",
            owner_err,
        )
        print(
            f"Warning: OWNER_CHAT_ID is {owner_err}. "
            "Use /myid in Telegram and set OWNER_CHAT_ID in .env for owner approvals."
        )

    logger.info("Starting VoltCare AI Telegram bot...")
    application = build_application(token)
    application.run_polling()


if __name__ == "__main__":
    main()
