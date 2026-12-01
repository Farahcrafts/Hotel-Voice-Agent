from __future__ import annotations

from typing import Any

from dynamodb import HotelRepository

PARAMETERS = {
    "type": "object",
    "properties": {
        "reservationId": {
            "type": "string",
            "description": "Reservation ID to update, e.g. 'RES-1001'.",
        },
        "newRoomType": {
            "type": "string",
            "description": "New room type, e.g. 'King Deluxe'. Optional.",
        },
        "newSpecialRequest": {
            "type": "string",
            "description": (
                "Short note to append to special requests, "
                "e.g. 'Feather-free pillows'. Optional."
            ),
        },
    },
    "required": ["reservationId"],
}

def execute(args: dict[str, Any], repo: HotelRepository | None = None) -> dict[str, Any]:
    reservation_id = (args.get("reservationId") or "").strip()
    new_room_type = (args.get("newRoomType") or "").strip() or None
    new_special_request = (args.get("newSpecialRequest") or "").strip() or None

    if not reservation_id:
        return {
            "error": "missing_param",
            "param": "reservationId",
            "ask_user": (
                "Please identify the reservation ID first "
                "(via checkReservationStatusTool) and confirm with the guest."
            ),
        }
    if not new_room_type and not new_special_request:
        return {
            "error": "missing_param",
            "param": "newRoomType|newSpecialRequest",
            "ask_user": (
                "Ask the guest what they want to change: "
                "room type and/or a special request."
            ),
        }

    return (repo or HotelRepository()).update_reservation(
        reservation_id=reservation_id,
        new_room_type=new_room_type,
        new_special_request=new_special_request,
    )
