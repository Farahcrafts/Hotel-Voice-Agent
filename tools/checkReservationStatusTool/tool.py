from __future__ import annotations

from typing import Any

from dynamodb import HotelRepository

PARAMETERS = {
    "type": "object",
    "properties": {
        "guestName": {
            "type": "string",
            "description": "Full name of the hotel guest.",
        },
        "includePastStays": {
            "type": "boolean",
            "description": "If true, also return past stays. Default false.",
            "default": False,
        },
    },
    "required": ["guestName"],
}

def execute(args: dict[str, Any], repo: HotelRepository | None = None) -> dict[str, Any]:
    guest_name = (args.get("guestName") or "").strip()
    include_past = bool(args.get("includePastStays", False))

    if not guest_name:
        return {
            "error": "missing_param",
            "param": "guestName",
            "ask_user": "Please ask the guest for their full name.",
        }

    repository = repo or HotelRepository()
    items = repository.list_reservations_for_guest(guest_name)
    if not items:
        return {"found": False}

    upcoming, past = repository.split_upcoming_and_past(items)
    return {
        "found": True,
        "upcomingReservation": upcoming[0] if upcoming else None,
        "pastStays": past if include_past else [],
    }
