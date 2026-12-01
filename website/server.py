from __future__ import annotations
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Awaitable, Callable
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from settings import settings
from tools.tool_runtime import (
    ToolProcessor,
    build_gemini_tools,
    load_system_prompt,
)

WEB_DIR = Path(__file__).resolve().parent
app = FastAPI(title="Hotel Voice Desk")
EventCallback = Callable[[dict[str, Any]], Awaitable[None]]

def _to_plain(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain(v) for v in value]
    return str(value)

class LiveBridge:
    def __init__(self, emit: EventCallback):
        self.emit = emit
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"api_version": "v1beta"},
        )
        self.tools = ToolProcessor()
        self.session = None
        self._cm = None
        self._receive_task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._mic_paused = False
        self._awaiting_name_input = False
        self._user_final_buf = ""

    def _config(self) -> dict:
        return {
            "response_modalities": ["AUDIO"],
            "system_instruction": load_system_prompt(),
            "tools": build_gemini_tools(),
            "speech_config": {
                "voice_config": {
                    "prebuilt_voice_config": {
                        "voice_name": settings.voice_name,
                    }
                }
            },
            "input_audio_transcription": {},
            "output_audio_transcription": {},
        }

    async def start(self) -> None:
        self._stop.clear()
        self._mic_paused = False
        self._awaiting_name_input = False
        self._user_final_buf = ""
        self._cm = self.client.aio.live.connect(
            model=settings.gemini_model,
            config=self._config(),
        )
        self.session = await self._cm.__aenter__()
        self._receive_task = asyncio.create_task(self._receive_loop())
        await self.session.send_client_content(
            turns={
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "System cue: Start the call now. "
                            "Say a brief greeting as the hotel virtual front desk, "
                            "then ask 'How can I help you today?'. "
                            "Do NOT ask for the guest name. "
                            "Do NOT ask for date of birth. "
                            "Do NOT call any tools yet."
                        )
                    }
                ],
            },
            turn_complete=True,
        )
        await self.emit({"type": "status", "message": "connected"})

    async def stop(self) -> None:
        self._stop.set()
        self._mic_paused = True
        if self._receive_task and not self._receive_task.done():
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        if self._cm is not None:
            await self._cm.__aexit__(None, None, None)
            self._cm = None
            self.session = None
        await self.emit({"type": "status", "message": "disconnected"})

    async def send_audio(self, pcm16le: bytes) -> None:
        if self._stop.is_set() or self._mic_paused or not self.session or not pcm16le:
            return
        await self.session.send_realtime_input(
            audio={"data": pcm16le, "mime_type": "audio/pcm;rate=16000"}
        )

    async def submit_guest_name(self, name: str) -> None:
        name = name.strip()
        if not name or not self.session:
            return
        await self.emit(
            {
                "type": "transcript_final",
                "role": "user",
                "text": name,
                "source": "typed",
            }
        )
        self._awaiting_name_input = False
        self._mic_paused = False
        await self.emit({"type": "name_input_closed"})
        await self.session.send_client_content(
            turns={
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"My full name typed in the secure form is: {name}. "
                            "Please continue identity verification by asking "
                            "for my date of birth next."
                        )
                    }
                ],
            },
            turn_complete=True,
        )

    async def _receive_loop(self) -> None:
        while not self._stop.is_set():
            awaiting_follow_up = False
            turn = self.session.receive()
            async for response in turn:
                if self._stop.is_set():
                    break

                if response.tool_call:
                    awaiting_follow_up = True
                    await self.emit({"type": "tools_busy", "busy": True})
                    await self._handle_tools(response.tool_call)
                    await self.emit({"type": "tools_busy", "busy": False})
                    continue

                if response.data and not self._awaiting_name_input:
                    await self.emit({"type": "audio_pcm", "pcm": response.data})

                sc = response.server_content
                if sc is None:
                    continue

                interim = getattr(sc, "interim_input_transcription", None)
                if (
                    interim is not None
                    and getattr(interim, "text", None)
                    and not self._awaiting_name_input
                ):
                    awaiting_follow_up = False
                    self._user_final_buf = ""
                    await self.emit(
                        {
                            "type": "transcript_snapshot",
                            "role": "user",
                            "text": interim.text,
                        }
                    )

                in_t = getattr(sc, "input_transcription", None)
                if (
                    in_t is not None
                    and getattr(in_t, "text", None)
                    and not self._awaiting_name_input
                ):
                    awaiting_follow_up = False
                    self._user_final_buf += in_t.text
                    await self.emit(
                        {
                            "type": "transcript_snapshot",
                            "role": "user",
                            "text": self._user_final_buf,
                        }
                    )

                out_t = getattr(sc, "output_transcription", None)
                if (
                    out_t is not None
                    and getattr(out_t, "text", None)
                    and not self._awaiting_name_input
                ):
                    awaiting_follow_up = False
                    await self.emit(
                        {
                            "type": "transcript_delta",
                            "role": "assistant",
                            "text": out_t.text,
                        }
                    )

                if getattr(sc, "interrupted", False):
                    await self.emit({"type": "interrupted"})
                if getattr(sc, "turn_complete", False):
                    self._user_final_buf = ""
                    await self.emit({"type": "transcript_end", "role": "user"})
                    await self.emit(
                        {"type": "transcript_end", "role": "assistant"}
                    )

            self._user_final_buf = ""
            await self.emit({"type": "transcript_end", "role": "user"})
            await self.emit({"type": "transcript_end", "role": "assistant"})
            if awaiting_follow_up:
                continue

    async def _handle_tools(self, tool_call) -> None:
        function_responses = []
        for fc in tool_call.function_calls:
            name = fc.name
            args = _to_plain(fc.args or {})
            print(f"[tool] {name}({args})", flush=True)
            await self.emit({"type": "tool_call", "name": name, "args": args})
            await asyncio.sleep(0.45)

            result = _to_plain(self.tools.execute(name, args))
            print(f"[tool result] {result}", flush=True)
            await self.emit(
                {"type": "tool_result", "name": name, "result": result}
            )

            if (
                result.get("awaiting_text_input")
                and result.get("input_type") == "guest_name"
            ):
                self._awaiting_name_input = True
                self._mic_paused = True
                await self.emit({"type": "interrupted"})
                await self.emit({"type": "name_input_required"})

            function_responses.append(
                types.FunctionResponse(id=fc.id, name=name, response=result)
            )

        await self.session.send_tool_response(
            function_responses=function_responses
        )

@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")

@app.get("/app.css")
async def app_css():
    return FileResponse(WEB_DIR / "app.css", media_type="text/css")

@app.get("/app.js")
async def app_js():
    return FileResponse(WEB_DIR / "app.js", media_type="application/javascript")

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(event: dict) -> None:
        if event.get("type") == "audio_pcm":
            pcm = event.get("pcm") or b""
            if pcm:
                await queue.put(("bytes", pcm))
            return
        await queue.put(("json", event))

    bridge = LiveBridge(emit=emit)

    async def pump_events():
        while True:
            kind, payload = await queue.get()
            if kind == "bytes":
                await ws.send_bytes(payload)
            else:
                await ws.send_text(json.dumps(payload, default=str))

    sender_task = asyncio.create_task(pump_events())
    try:
        await bridge.start()
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if "bytes" in message and message["bytes"] is not None:
                await bridge.send_audio(message["bytes"])
                continue
            text = message.get("text")
            if not text:
                continue
            data = json.loads(text)
            if data.get("type") == "name_submit":
                await bridge.submit_guest_name(data.get("name", ""))
            elif data.get("type") == "stop":
                break
    except WebSocketDisconnect:
        pass
    finally:
        await bridge.stop()
        sender_task.cancel()
        try:
            await sender_task
        except asyncio.CancelledError:
            pass

def main() -> None:
    import uvicorn

    uvicorn.run("website.server:app", host="127.0.0.1", port=7860, reload=False)

if __name__ == "__main__":
    main()
