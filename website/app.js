(() => {
  const transcript = document.getElementById("transcript");
  const startBtn = document.getElementById("startBtn");
  const stopBtn = document.getElementById("stopBtn");
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const nameComposer = document.getElementById("nameComposer");
  const nameInput = document.getElementById("nameInput");
  const nameSend = document.getElementById("nameSend");
  const talkHint = document.getElementById("talkHint");

  let ws = null;
  let audioCtx = null;
  let mediaStream = null;
  let processor = null;
  let sourceNode = null;
  let silentGain = null;
  let nextPlayTime = 0;
  let talkHintTimer = null;
  let userIsSpeaking = false;
  let toolsBusy = false;
  let awaitingAssistantAfterTools = false;
  const PLAYBACK_RATE = 24000;
  const CAPTURE_RATE = 16000;
  const liveBubbles = { user: null, assistant: null };

  function hideTalkHint() {
    if (talkHintTimer) {
      clearTimeout(talkHintTimer);
      talkHintTimer = null;
    }
    if (talkHint) talkHint.hidden = true;
  }

  function showTalkHint() {
    if (!talkHint) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    if (!nameComposer.hidden) return;
    if (userIsSpeaking) return;
    if (toolsBusy || awaitingAssistantAfterTools) return;
    talkHint.hidden = false;
  }

  function scheduleTalkHint() {
    hideTalkHint();
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    if (!nameComposer.hidden) return;
    if (toolsBusy || awaitingAssistantAfterTools) return;
    const audioLeftMs =
      audioCtx && nextPlayTime > audioCtx.currentTime
        ? (nextPlayTime - audioCtx.currentTime) * 1000
        : 0;
    talkHintTimer = setTimeout(showTalkHint, Math.max(180, audioLeftMs + 120));
  }

  function setStatus(kind, text) {
    if (statusDot) statusDot.className = "dot " + (kind || "");
    if (statusText) statusText.textContent = text;
  }

  function isHiddenTool(name) {
    const n = (name || "").toLowerCase();
    return n.includes("requestguestnameinput");
  }

  function scrollDown() {
    requestAnimationFrame(() => {
      transcript.scrollTop = transcript.scrollHeight;
    });
  }

  function ensureLiveBubble(role) {
    if (liveBubbles[role]) return liveBubbles[role];
    const other = role === "user" ? "assistant" : "user";
    endLiveBubble(other);

    const wrap = document.createElement("article");
    wrap.className = `msg ${role} live`;
    wrap.innerHTML = `<div class="bubble"></div>`;
    transcript.appendChild(wrap);
    liveBubbles[role] = wrap;
    scrollDown();
    return wrap;
  }

  function appendLive(role, piece) {
    if (!piece) return;
    const wrap = ensureLiveBubble(role);
    const bubble = wrap.querySelector(".bubble");
    bubble.textContent += piece;
    scrollDown();
  }

  function setLive(role, text) {
    if (text == null) return;
    const wrap = ensureLiveBubble(role);
    wrap.querySelector(".bubble").textContent = text;
    scrollDown();
  }

  function endLiveBubble(role) {
    const wrap = liveBubbles[role];
    if (!wrap) return;
    wrap.classList.remove("live");
    const text = (wrap.querySelector(".bubble").textContent || "").trim();
    if (!text) wrap.remove();
    liveBubbles[role] = null;
  }

  function addMessage(role, text) {
    if (!text || !String(text).trim()) return;
    endLiveBubble(role);
    const wrap = document.createElement("article");
    wrap.className = `msg ${role}`;
    wrap.innerHTML = `<div class="bubble"></div>`;
    wrap.querySelector(".bubble").textContent = text;
    transcript.appendChild(wrap);
    scrollDown();
  }

  function addSystem(text) {
    const wrap = document.createElement("article");
    wrap.className = "msg system";
    wrap.innerHTML = `<div class="bubble"></div>`;
    wrap.querySelector(".bubble").textContent = text;
    transcript.appendChild(wrap);
    scrollDown();
  }

  function escapeHtml(s) {
    return String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function formatKvValue(v) {
    if (Array.isArray(v)) return v.join(", ");
    if (v !== null && typeof v === "object") return JSON.stringify(v);
    return String(v);
  }

  function kvHtml(entries) {
    const rows = entries
      .filter(([, v]) => v !== undefined && v !== null && v !== "")
      .map(
        ([k, v]) =>
          `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(formatKvValue(v))}</dd>`
      )
      .join("");
    return `<dl class="kv">${rows}</dl>`;
  }

  function objectToKv(obj, skip = new Set(["message"])) {
    if (!obj || typeof obj !== "object") return "";
    return kvHtml(
      Object.entries(obj)
        .filter(([k]) => !skip.has(k))
        .map(([k, v]) => [
          k.replace(/([A-Z])/g, " $1").replace(/^./, (c) => c.toUpperCase()),
          v,
        ])
    );
  }

  function renderGuest(result) {
    if (result.verified === false) {
      return kvHtml([
        ["Status", "Verification failed"],
        ["Name", result.guestName],
      ]);
    }
    if (result.found === false) {
      return kvHtml([["Status", "Guest not found"]]);
    }
    return (
      kvHtml([
        ["Name", result.guestName],
        ["Date of birth", result.dob],
        ["Loyalty", result.loyaltyTier],
        ["Phone", result.phoneNumber],
        ["Email", result.email],
        ["Bed", result.preferredBedType],
        ["View", result.preferredView],
        ["VIP", result.vipFlag ? "Yes" : "No"],
      ]) +
      (result.verified
        ? `<div class="chips"><span class="chip">Identity verified</span></div>`
        : "")
    );
  }

  function renderReservationBlock(r, title) {
    if (!r) return kvHtml([["Status", `No ${title.toLowerCase()}`]]);
    const chips = (r.specialRequests || [])
      .map((x) => `<span class="chip">${escapeHtml(x)}</span>`)
      .join("");
    return `
      <p class="note" style="margin-bottom:10px;font-weight:600">${escapeHtml(
        title
      )}</p>
      ${kvHtml([
        ["Reservation", r.reservationId],
        ["Room", `${r.roomNumber || "—"} · ${r.roomType || ""}`],
        ["Stay", `${r.checkInDate || "—"} → ${r.checkOutDate || "—"}`],
        ["Status", r.status],
        ["Payment", r.paymentStatus],
        ["Balance due", r.balanceDue],
      ])}
      ${chips ? `<div class="chips">${chips}</div>` : ""}
    `;
  }

  function renderReservationResult(result) {
    if (result.found === false) {
      return kvHtml([["Status", "No reservations found"]]);
    }
    let html = renderReservationBlock(
      result.upcomingReservation,
      "Upcoming stay"
    );
    if (Array.isArray(result.pastStays) && result.pastStays.length) {
      html += result.pastStays
        .map((r, i) => renderReservationBlock(r, `Past stay ${i + 1}`))
        .join("");
    }
    return html;
  }

  function renderUpdate(result) {
    if (result.error) {
      return kvHtml([["Status", result.error]]);
    }
    if (result.updatedReservation) {
      return renderReservationBlock(
        result.updatedReservation,
        "Updated reservation"
      );
    }
    return objectToKv(result);
  }

  function renderGeneric(result) {
    return objectToKv(result);
  }

  function resultBody(name, result) {
    const n = (name || "").toLowerCase();
    if (n.includes("checkguestprofile")) return renderGuest(result);
    if (n.includes("checkreservation")) return renderReservationResult(result);
    if (n.includes("updatereservation")) return renderUpdate(result);
    if (n.includes("requestguestname")) {
      return kvHtml([["Status", "Waiting for typed name"]]);
    }
    if (result.error) {
      return kvHtml([
        [
          "Status",
          typeof result.error === "string"
            ? result.error
            : JSON.stringify(result.error),
        ],
        ["Ask user", result.ask_user],
      ]);
    }
    return renderGeneric(result);
  }

  function addToolCallingLine(name) {
    const block = document.createElement("div");
    block.className = "tool-block";
    block.dataset.tool = name;
    block.innerHTML = `
      <div class="tool-calling-line">
        <span class="tool-call-label">${escapeHtml(
          name
        )}<span class="ellipsis">...</span></span>
      </div>
      <article class="tool-card" hidden>
        <div class="tool-head">
          <div class="tool-name">${escapeHtml(name)}</div>
          <span class="badge">calling</span>
        </div>
        <div class="tool-body"></div>
      </article>
    `;
    transcript.appendChild(block);
    scrollDown();
    return block;
  }

  function addToolResultCard(name, result) {
    let block = [...transcript.querySelectorAll(".tool-block")]
      .reverse()
      .find((el) => el.dataset.tool === name && !el.dataset.done);
    if (!block) block = addToolCallingLine(name);

    block.dataset.done = "1";
    const line = block.querySelector(".tool-calling-line");
    const card = block.querySelector(".tool-card");
    const badge = card.querySelector(".badge");
    const body = card.querySelector(".tool-body");
    const dots = line.querySelector(".ellipsis");

    if (dots) dots.remove();
    line.classList.add("done");

    const ok =
      result &&
      result.error == null &&
      result.verified !== false &&
      !(result.found === false);

    badge.textContent = ok ? "result" : "attention";
    badge.className = "badge " + (ok ? "ok" : "fail");
    body.innerHTML = resultBody(name, result || {});
    card.hidden = false;
    card.classList.add("done");
    scrollDown();
    return block;
  }

  function showNameInput(_message) {
    nameComposer.hidden = false;
    nameInput.value = "";
    nameInput.focus();
    setStatus("wait", "Type your name");
  }

  function hideNameInput() {
    nameComposer.hidden = true;
  }

  function playPcm16(int16) {
    if (!audioCtx) {
      audioCtx = new AudioContext({ sampleRate: PLAYBACK_RATE });
    }
    const floats = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) floats[i] = int16[i] / 32768;
    const buffer = audioCtx.createBuffer(1, floats.length, PLAYBACK_RATE);
    buffer.copyToChannel(floats, 0);
    const src = audioCtx.createBufferSource();
    src.buffer = buffer;
    src.connect(audioCtx.destination);
    const now = audioCtx.currentTime;
    if (nextPlayTime < now) nextPlayTime = now + 0.02;
    src.start(nextPlayTime);
    nextPlayTime += buffer.duration;
  }

  function downsampleTo16k(float32, inputRate) {
    if (inputRate === CAPTURE_RATE) return float32;
    const ratio = inputRate / CAPTURE_RATE;
    const newLen = Math.floor(float32.length / ratio);
    const result = new Float32Array(newLen);
    for (let i = 0; i < newLen; i++) {
      result[i] = float32[Math.floor(i * ratio)];
    }
    return result;
  }

  function floatTo16BitPCM(float32) {
    const out = new Int16Array(float32.length);
    for (let i = 0; i < float32.length; i++) {
      const s = Math.max(-1, Math.min(1, float32[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }

  async function startMic() {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
      video: false,
    });
    if (!audioCtx) audioCtx = new AudioContext();
    if (audioCtx.state === "suspended") await audioCtx.resume();

    sourceNode = audioCtx.createMediaStreamSource(mediaStream);
    processor = audioCtx.createScriptProcessor(4096, 1, 1);
    silentGain = audioCtx.createGain();
    silentGain.gain.value = 0;

    processor.onaudioprocess = (e) => {
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      if (!nameComposer.hidden) return;
      const input = e.inputBuffer.getChannelData(0);
      const down = downsampleTo16k(input, audioCtx.sampleRate);
      const pcm = floatTo16BitPCM(down);
      ws.send(pcm.buffer);
    };

    sourceNode.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(audioCtx.destination);
  }

  async function stopMic() {
    if (processor) {
      processor.disconnect();
      processor.onaudioprocess = null;
      processor = null;
    }
    if (sourceNode) {
      sourceNode.disconnect();
      sourceNode = null;
    }
    if (silentGain) {
      silentGain.disconnect();
      silentGain = null;
    }
    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }
  }

  async function startSession() {
    if (ws) return;
    transcript.innerHTML = "";
    addSystem("Connecting to the agent...");
    setStatus("wait", "Connecting");
    startBtn.disabled = true;

    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.binaryType = "arraybuffer";

    ws.onopen = async () => {
      try {
        await startMic();
        stopBtn.disabled = false;
        setStatus("live", "Listening");
      } catch (err) {
        setStatus("err", "Mic error");
        addSystem("Microphone permission is required.");
        console.error(err);
      }
    };

    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") {
        handleEvent(JSON.parse(ev.data));
        return;
      }
      playPcm16(new Int16Array(ev.data));
    };

    ws.onclose = async () => {
      await stopMic();
      ws = null;
      liveBubbles.user = null;
      liveBubbles.assistant = null;
      startBtn.disabled = false;
      stopBtn.disabled = true;
      hideNameInput();
      setStatus("", "Ready");
    };

    ws.onerror = () => setStatus("err", "Connection error");
  }

  async function stopSession() {
    hideNameInput();
    hideTalkHint();
    userIsSpeaking = false;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "stop" }));
      ws.close();
    }
    await stopMic();
    ws = null;
    liveBubbles.user = null;
    liveBubbles.assistant = null;
    startBtn.disabled = false;
    stopBtn.disabled = true;
    setStatus("", "Ready");
  }

  function handleEvent(msg) {
    switch (msg.type) {
      case "transcript_snapshot":
        if (msg.role === "user") {
          userIsSpeaking = true;
          hideTalkHint();
        } else {
          hideTalkHint();
          awaitingAssistantAfterTools = false;
        }
        setLive(msg.role === "user" ? "user" : "assistant", msg.text || "");
        break;
      case "transcript_delta":
        if (msg.role === "user") {
          userIsSpeaking = true;
          hideTalkHint();
        } else {
          hideTalkHint();
          awaitingAssistantAfterTools = false;
        }
        appendLive(msg.role === "user" ? "user" : "assistant", msg.text);
        break;
      case "transcript_end":
        endLiveBubble(msg.role === "user" ? "user" : "assistant");
        if (msg.role === "user") {
          userIsSpeaking = false;
          hideTalkHint();
        } else if (msg.role === "assistant") {
          awaitingAssistantAfterTools = false;
          scheduleTalkHint();
        }
        break;
      case "transcript_final":
        endLiveBubble(msg.role === "user" ? "user" : "assistant");
        addMessage(msg.role === "user" ? "user" : "assistant", msg.text);
        if (msg.role === "user") {
          userIsSpeaking = false;
          hideTalkHint();
        }
        break;
      case "user_message":
        endLiveBubble("user");
        addMessage("user", msg.text);
        userIsSpeaking = false;
        hideTalkHint();
        break;
      case "assistant_message":
        endLiveBubble("assistant");
        addMessage("assistant", msg.text);
        hideTalkHint();
        scheduleTalkHint();
        break;
      case "tools_busy":
        toolsBusy = !!msg.busy;
        hideTalkHint();
        if (msg.busy) {
          awaitingAssistantAfterTools = true;
        }
        break;
      case "tool_call":
        endLiveBubble("user");
        endLiveBubble("assistant");
        toolsBusy = true;
        awaitingAssistantAfterTools = true;
        hideTalkHint();
        if (isHiddenTool(msg.name)) break;
        addToolCallingLine(msg.name || "tool");
        break;
      case "tool_result":
        if (isHiddenTool(msg.name)) break;
        addToolResultCard(msg.name || "tool", msg.result || {});
        hideTalkHint();
        break;
      case "name_input_required":
        nextPlayTime = audioCtx ? audioCtx.currentTime : 0;
        endLiveBubble("assistant");
        hideTalkHint();
        showNameInput(msg.message);
        break;
      case "name_input_closed":
        hideNameInput();
        setStatus("live", "Listening");
        scheduleTalkHint();
        break;
      case "status":
        if (msg.message === "connected") setStatus("live", "Listening");
        break;
      case "error":
        addSystem("Error: " + (msg.message || "unknown"));
        setStatus("err", "Error");
        break;
      case "interrupted":
        nextPlayTime = audioCtx ? audioCtx.currentTime : 0;
        endLiveBubble("assistant");
        hideTalkHint();
        break;
      default:
        break;
    }
  }

  function submitName() {
    const name = nameInput.value.trim();
    if (!name || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ type: "name_submit", name }));
    hideNameInput();
    setStatus("live", "Listening");
  }

  startBtn.addEventListener("click", startSession);
  stopBtn.addEventListener("click", stopSession);
  nameSend.addEventListener("click", submitName);
  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submitName();
    }
  });
})();
