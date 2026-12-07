const $ = (id) => document.getElementById(id);

function toast(text) {
  const node = $("toast");
  node.hidden = false;
  node.textContent = text;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    node.hidden = true;
  }, 2400);
}

async function refreshReady() {
  try {
    const health = await (await fetch("/api/health")).json();
    for (const key of ["speech", "ocr", "chat"]) {
      const chip = document.querySelector(`.chip[data-key="${key}"]`);
      chip.classList.toggle("on", Boolean(health[key]));
    }
    if (health.speech && health.ocr && health.chat) return;
  } catch (error) {
    toast("The page server is not answering.");
  }
  setTimeout(refreshReady, 1500);
}
refreshReady();

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => showPanel(tab.dataset.panel));
});

function showPanel(name) {
  document.querySelectorAll(".tab").forEach((item) => {
    item.classList.toggle("on", item.dataset.panel === name);
  });
  document.querySelectorAll(".panel").forEach((item) => {
    item.classList.toggle("on", item.id === name);
  });
}

let speechLanguage = sessionStorage.getItem("guide-lang") || "bn";

document.querySelectorAll("#langs button").forEach((button) => {
  button.classList.toggle("on", button.dataset.lang === speechLanguage);
  button.addEventListener("click", () => {
    speechLanguage = button.dataset.lang;
    sessionStorage.setItem("guide-lang", speechLanguage);
    document.querySelectorAll("#langs button").forEach((item) => {
      item.classList.toggle("on", item === button);
    });
    $("record-state").textContent = speechLanguage === "bn"
      ? "বাংলায় পুরো বাক্য বলুন, তারপর Stop চাপুন।"
      : "Click once, talk in a full sentence, then click again.";
  });
});

let recorder = null;
let chunks = [];
let recording = false;
let recordStarted = 0;
let recordTimer = 0;

function setClock(seconds) {
  const mins = Math.floor(seconds / 60);
  const secs = String(seconds % 60).padStart(2, "0");
  $("record-time").textContent = `${mins}:${secs}`;
}

$("record").addEventListener("click", async () => {
  if (!recording) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        clearInterval(recordTimer);
        document.querySelector(".meter").classList.remove("live");
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        await sendAudio(blob);
      };
      recorder.start();
      recording = true;
      recordStarted = Date.now();
      $("record").setAttribute("aria-pressed", "true");
      $("record").querySelector(".record-label").textContent = "Stop";
      $("record-state").textContent = "Listening. Speak a full sentence.";
      document.querySelector(".meter").classList.add("live");
      recordTimer = setInterval(() => {
        setClock(Math.floor((Date.now() - recordStarted) / 1000));
      }, 250);
    } catch (error) {
      toast("The microphone is blocked.");
      $("record-state").textContent = "Allow the microphone, then try again.";
    }
    return;
  }
  recording = false;
  $("record").setAttribute("aria-pressed", "false");
  $("record").querySelector(".record-label").textContent = "Start";
  $("record-state").textContent = "Turning speech into text…";
  recorder.stop();
});

$("audio-file").addEventListener("change", () => {
  const file = $("audio-file").files[0];
  if (file) sendAudio(file);
});

function currentTranscript() {
  const node = $("transcript");
  if (node.classList.contains("empty")) return "";
  return node.textContent.trim();
}

$("copy").addEventListener("click", async () => {
  const text = currentTranscript();
  if (!text) return;
  await navigator.clipboard.writeText(text);
  toast("Copied.");
});

$("clear-speech").addEventListener("click", () => {
  const node = $("transcript");
  node.textContent = "Your words will land here.";
  node.classList.add("empty");
  $("player").hidden = true;
  setClock(0);
  $("record-state").textContent = "Click once, talk in a full sentence, then click again.";
});

$("ask-speech").addEventListener("click", () => {
  const text = currentTranscript();
  if (!text) return;
  askInChat(`I said: "${text}". What should I know about that?`);
});

$("aloud").addEventListener("click", async () => {
  const text = currentTranscript();
  if (!text) return;
  $("aloud").disabled = true;
  $("record-state").textContent = "Making audio…";
  try {
    const response = await fetch("/api/speak", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.text || "Could not speak.");
    }
    const blob = await response.blob();
    const player = $("player");
    player.hidden = false;
    player.src = URL.createObjectURL(blob);
    player.play();
    $("record-state").textContent = "Playing.";
  } catch (error) {
    toast(error.message);
    $("record-state").textContent = "Speech did not play.";
  } finally {
    $("aloud").disabled = false;
  }
});

async function sendAudio(blob) {
  $("record").disabled = true;
  const node = $("transcript");
  node.classList.remove("empty");
  node.textContent = "Listening back…";
  const started = Date.now();
  try {
    const wav = await toWav(blob);
    const response = await fetch("/api/transcribe", {
      method: "POST",
      headers: {
        "content-type": "audio/wav",
        "x-language": speechLanguage,
      },
      body: wav,
    });
    const payload = await response.json();
    if (!payload.ok) throw new Error(payload.text || "No words heard.");
    node.textContent = payload.text || "No words heard.";
    const seconds = ((Date.now() - started) / 1000).toFixed(1);
    $("record-state").textContent = `Done in ${seconds}s.`;
  } catch (error) {
    node.textContent = "Your words will land here.";
    node.classList.add("empty");
    toast(error.message);
    $("record-state").textContent = "Try a longer sentence.";
  } finally {
    $("record").disabled = false;
  }
}

async function toWav(blob) {
  const audio = await blob.arrayBuffer();
  const context = new AudioContext();
  const decoded = await context.decodeAudioData(audio.slice(0));
  const rate = 16000;
  const length = Math.max(1, Math.ceil(decoded.duration * rate));
  const offline = new OfflineAudioContext(1, length, rate);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const rendered = await offline.startRendering();
  await context.close();
  return encodeWav(rendered.getChannelData(0), rate);
}

function encodeWav(samples, rate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const write = (offset, text) => {
    for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
  };
  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVE");
  write(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, value < 0 ? value * 0x8000 : value * 0x7fff, true);
    offset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

const thread = $("thread");
const suggestions = $("suggestions");
let conversationId = sessionStorage.getItem("guide-chat") || "";
let chatBusy = false;

function stamp() {
  return new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function addBubble(kind, text, when) {
  const node = document.createElement("div");
  node.className = `bubble ${kind}`;
  node.textContent = text;
  const time = document.createElement("small");
  time.textContent = when || stamp();
  node.appendChild(time);
  thread.appendChild(node);
  thread.scrollTop = thread.scrollHeight;
  suggestions.hidden = thread.querySelector(".bubble") !== null;
  return node;
}

async function loadHistory() {
  if (!conversationId) return;
  const response = await fetch("/api/history?id=" + encodeURIComponent(conversationId));
  const payload = await response.json();
  for (const item of payload.messages || []) {
    addBubble(item.role === "user" ? "user" : "guide", item.content);
  }
  $("chat-meta").textContent = payload.messages?.length
    ? `${payload.messages.length} messages in this chat`
    : "";
}

$("new-chat").addEventListener("click", () => {
  conversationId = "";
  sessionStorage.removeItem("guide-chat");
  thread.querySelectorAll(".bubble").forEach((node) => node.remove());
  suggestions.hidden = false;
  $("chat-meta").textContent = "New chat";
});

loadHistory();

suggestions.addEventListener("click", (event) => {
  const prompt = event.target.dataset?.prompt;
  if (!prompt || chatBusy) return;
  $("chat-input").value = prompt;
  $("chat-form").requestSubmit();
});

$("chat-input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    $("chat-form").requestSubmit();
  }
});

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (chatBusy) return;
  const input = $("chat-input");
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  await sendChat(message);
});

async function sendChat(message) {
  chatBusy = true;
  $("send").disabled = true;
  addBubble("user", message);
  const pending = addBubble("guide", "Thinking");
  const started = Date.now();
  const clock = setInterval(() => {
    const small = pending.querySelector("small");
    const seconds = Math.floor((Date.now() - started) / 1000);
    if (small) small.textContent = `${seconds}s`;
  }, 500);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ message, conversationId }),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.text || "The chat did not answer.");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const step = await reader.read();
      if (step.done) break;
      buffer += decoder.decode(step.value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const eventName = (part.match(/^event: (.+)$/m) || [])[1];
        const dataLine = (part.match(/^data: (.+)$/m) || [])[1];
        if (!dataLine) continue;
        const data = JSON.parse(dataLine);
        if (eventName === "status") {
          pending.firstChild.textContent = data;
        }
        if (eventName === "reply") {
          pending.firstChild.textContent = data.text || "No answer.";
          if (data.conversationId) {
            conversationId = data.conversationId;
            sessionStorage.setItem("guide-chat", conversationId);
          }
        }
        if (eventName === "error") throw new Error(data.text || "The chat failed.");
      }
    }
  } catch (error) {
    pending.firstChild.textContent = error.message;
    toast(error.message);
  } finally {
    clearInterval(clock);
    chatBusy = false;
    $("send").disabled = false;
    const count = thread.querySelectorAll(".bubble").length;
    $("chat-meta").textContent = `${count} messages in this chat`;
  }
}

function askInChat(message) {
  showPanel("chat");
  $("chat-input").value = message;
  $("chat-input").focus();
}

const drop = $("drop");
drop.addEventListener("dragover", (event) => {
  event.preventDefault();
  drop.classList.add("over");
});
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (event) => {
  event.preventDefault();
  drop.classList.remove("over");
  const file = event.dataTransfer.files[0];
  if (file) readImage(file);
});

$("image-file").addEventListener("change", () => {
  const file = $("image-file").files[0];
  if (file) readImage(file);
});

async function shrink(file) {
  const bitmap = await createImageBitmap(file);
  const maxEdge = 1024;
  const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
  const width = Math.max(1, Math.round(bitmap.width * scale));
  const height = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, width, height);
  context.drawImage(bitmap, 0, 0, width, height);
  const pixels = context.getImageData(0, 0, width, height);
  const data = pixels.data;
  for (let i = 0; i < data.length; i += 4) {
    const gray = (data[i] * 0.3 + data[i + 1] * 0.59 + data[i + 2] * 0.11) | 0;
    const stretched = gray < 140 ? 0 : 255;
    data[i] = data[i + 1] = data[i + 2] = stretched;
  }
  context.putImageData(pixels, 0, 0);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  return blob || file;
}

async function readImage(file) {
  const preview = $("preview");
  preview.hidden = false;
  preview.src = URL.createObjectURL(file);
  $("drop-label").textContent = file.name;
  const node = $("image-text");
  node.classList.remove("empty");
  node.textContent = "Reading the image…";
  const started = Date.now();
  try {
    const smaller = await shrink(file);
    const response = await fetch("/api/ocr", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: smaller,
    });
    const payload = await response.json();
    if (!payload.ok) throw new Error(payload.text || "No text found.");
    node.textContent = payload.text || "No text found.";
    const seconds = ((Date.now() - started) / 1000).toFixed(1);
    $("drop-label").textContent = `${file.name} · ${seconds}s`;
  } catch (error) {
    node.textContent = "The words in the picture will show here.";
    node.classList.add("empty");
    toast(error.message);
  }
}

$("copy-image").addEventListener("click", async () => {
  const node = $("image-text");
  if (node.classList.contains("empty")) return;
  await navigator.clipboard.writeText(node.textContent.trim());
  toast("Copied.");
});

$("ask-image").addEventListener("click", () => {
  const node = $("image-text");
  if (node.classList.contains("empty")) return;
  askInChat(`The image text is:\n${node.textContent.trim()}\n\nWhat does it say, in plain words?`);
});
