from __future__ import annotations

from typing import Any

PARAMETERS = {
    "type": "object",
    "properties": {
        "message": {
            "type": "string",
            "description": (
                "Short prompt shown above the name input, "
                "e.g. 'Please type your full name'."
            ),
        }
    },
    "required": [],
}

def execute(args: dict[str, Any], repo=None) -> dict[str, Any]:
    return {
        "success": True,
        "awaiting_text_input": True,
        "input_type": "guest_name",
        "instruction": (
            "SILENCE NOW. The UI input box is visible. "
            "Do not speak again until the guest's typed full name arrives "
            "as a user message. Do not repeat the request."
        ),
    }
