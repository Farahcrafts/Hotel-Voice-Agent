from __future__ import annotations
import importlib.util
from pathlib import Path
from typing import Any
from dynamodb import HotelRepository
from settings import ROOT_DIR

TOOLS_DIR = Path(__file__).resolve().parent
SYSTEM_PROMPT = ROOT_DIR / "system_prompt.txt"

TOOL_NAMES = (
    "requestGuestNameInputTool",
    "checkGuestProfileTool",
    "checkReservationStatusTool",
    "updateReservationTool",
)

def _load_module(tool_name: str):
    path = TOOLS_DIR / tool_name / "tool.py"
    spec = importlib.util.spec_from_file_location(f"hotel_tool_{tool_name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def build_function_declarations() -> list[dict]:
    declarations = []
    for name in TOOL_NAMES:
        module = _load_module(name)
        declarations.append(
            {
                "name": name,
                "description": (
                    TOOLS_DIR / name / "description.txt"
                ).read_text(encoding="utf-8").strip(),
                "parameters": module.PARAMETERS,
            }
        )
    return declarations

def build_gemini_tools() -> list[dict]:
    return [{"function_declarations": build_function_declarations()}]

def load_system_prompt() -> str:
    return SYSTEM_PROMPT.read_text(encoding="utf-8").strip()

class ToolProcessor:
    def __init__(self):
        self.repo = HotelRepository()
        self._handlers = {
            name.lower(): _load_module(name).execute for name in TOOL_NAMES
        }

    def execute(self, tool_name: str, raw_args: Any) -> dict[str, Any]:
        args = raw_args if isinstance(raw_args, dict) else {}
        return self._handlers[tool_name.strip().lower()](args, self.repo)
