from __future__ import annotations
import re
from datetime import datetime
from typing import Any
from dynamodb import HotelRepository

_DOB_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

PARAMETERS = {
    "type": "object",
    "properties": {
        "guestName": {
            "type": "string",
            "description": "Full name of the hotel guest, typed via the name input box.",
        },
        "dob": {
            "type": "string",
            "description": (
                "Guest date of birth. MUST be exactly YYYY-MM-DD (ISO). "
                "Convert whatever the guest said into this format before calling. "
                "Examples: guest says 'June 5 1991' → '1991-06-05'; "
                "guest says '12 February 2005' → '2005-02-12'; "
                "guest says '01/21/1985' → '1985-01-21'. "
                "Never pass spoken month names or day/month/year slashes — only YYYY-MM-DD."
            ),
        },
    },
    "required": ["guestName", "dob"],
}

def _is_valid_iso_dob(value: str) -> bool:
    if not _DOB_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False

def execute(args: dict[str, Any], repo: HotelRepository | None = None) -> dict[str, Any]:
    guest_name = (args.get("guestName") or "").strip()
    dob = (args.get("dob") or "").strip()

    if not guest_name:
        return {
            "error": "missing_param",
            "param": "guestName",
            "ask_user": "Collect the guest full name via requestGuestNameInputTool first.",
        }
    if not dob:
        return {
            "error": "missing_param",
            "param": "dob",
            "ask_user": "Ask the guest for their date of birth before calling this tool.",
        }
    if not _is_valid_iso_dob(dob):
        return {
            "error": "invalid_param",
            "param": "dob",
            "ask_user": (
                "dob must be exactly YYYY-MM-DD "
                "(examples: 1991-06-05, 2005-02-12). Convert and retry."
            ),
        }

    guest = (repo or HotelRepository()).get_guest(guest_name)
    if not guest:
        return {"found": False, "verified": False}
    if dob != guest["dob"]:
        return {"found": True, "verified": False}

    return {
        "found": True,
        "verified": True,
        "guestName": guest["guestName"],
        "dob": guest["dob"],
        "loyaltyTier": guest["loyaltyTier"],
        "phoneNumber": guest["phoneNumber"],
        "email": guest["email"],
        "preferredLanguage": guest["preferredLanguage"],
        "preferredBedType": guest["preferredBedType"],
        "preferredView": guest["preferredView"],
        "vipFlag": guest["vipFlag"],
    }
