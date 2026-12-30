"""
Shop Mode — saves staff registrations and today's tasks to a JSON file,
so a restart or redeploy doesn't lose them.

Set SHOP_STATE_FILE to a path on a persistent disk. Unset = no saving;
registrations then come only from SHOP_STAFF_CHAT_IDS.
Assumes a single running bot instance.
"""

import json
import logging
import os
from pathlib import Path

from app.shop_store import (
    SHOP_DAILY_TASKS,
    SHOP_COMPLETED_TASK_NUMBERS,
    SHOP_DISPATCHED_TASK_NUMBERS,
    now_ist,
)
from app.telegram.registry import SHOP_TELEGRAM_REGISTRY, register_shop_staff

logger = logging.getLogger(__name__)

_paused = False


def pause_saving():
    """Stop saving until restart, so /testmode can't overwrite real registrations."""
    global _paused
    _paused = True


def save_state():
    """Write the current shop state to disk."""
    path = os.environ.get("SHOP_STATE_FILE")
    if not path or _paused:
        return

    state = {
        "date": now_ist().date().isoformat(),
        "registry": SHOP_TELEGRAM_REGISTRY,
        "tasks": SHOP_DAILY_TASKS,
        "completed": sorted(SHOP_COMPLETED_TASK_NUMBERS),
        "dispatched": sorted(SHOP_DISPATCHED_TASK_NUMBERS),
    }
    # Write then rename, so a crash mid-write can't corrupt the saved file
    tmp = Path(f"{path}.tmp")
    try:
        tmp.write_text(json.dumps(state))
        tmp.replace(path)
    except OSError as e:
        logger.error(f"Could not save shop state to {path}: {e}")


def load_state():
    """
    Restore registrations, plus today's tasks if the file is from today.

    Hosts without a persistent disk (Render free) can set SHOP_STAFF_CHAT_IDS
    instead, e.g. "haris:111,junaid:222". That restores registrations only.
    """
    for entry in os.environ.get("SHOP_STAFF_CHAT_IDS", "").split(","):
        if not entry.strip():
            continue
        staff_id, _, chat_id = entry.strip().partition(":")
        try:
            known = register_shop_staff(staff_id.strip().lower(), int(chat_id))
        except ValueError:
            known = False
        if not known:
            logger.error(f"Ignoring bad SHOP_STAFF_CHAT_IDS entry: {entry!r}")

    path = os.environ.get("SHOP_STATE_FILE")
    if not path:
        logger.warning(
            f"SHOP_STATE_FILE not set — starting with "
            f"{len(SHOP_TELEGRAM_REGISTRY)} registrations from SHOP_STAFF_CHAT_IDS"
        )
        return
    if not Path(path).exists():
        return

    state = json.loads(Path(path).read_text())
    SHOP_TELEGRAM_REGISTRY.update(state["registry"])
    if state["date"] == now_ist().date().isoformat():
        SHOP_DAILY_TASKS.extend(state["tasks"])
        SHOP_COMPLETED_TASK_NUMBERS.update(state["completed"])
        SHOP_DISPATCHED_TASK_NUMBERS.update(state["dispatched"])
    logger.info(
        f"Restored {len(SHOP_TELEGRAM_REGISTRY)} registrations "
        f"and {len(SHOP_DAILY_TASKS)} tasks"
    )
