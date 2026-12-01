// ClipAi-X front-end — developed by Piyush
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let currentJob = null, sys = {};

// ---------- system status pills
async function loadSystem() {
  try {
    sys = await (await fetch("/api/system")).json();
    const pills = [
      [sys.ffmpeg, sys.ffmpeg ? "FFmpeg ✓" : "FFmpeg missing — run setup"],
      [true, sys.gpu_whisper ? "GPU AI ✓" : "CPU mode"],
      [!!sys.ollama, sys.ollama ? `Local AI: ${sys.ollama}` : "Local AI: off (optional)"],
      [sys.youtube.signed_in, sys.youtube.signed_in ? "YouTube connected" : (sys.youtube.client_secret ? "YouTube: not signed in" : "YouTube: not set up")],
    ];
    $("#sys").innerHTML = sys.ffmpeg ? "" : `<span class="pill bad">FFmpeg missing — run setup</span>`;
  } catch (e) { /* server starting */ }
}
loadSystem();

// ---------- form helpers
const range = $("#num_clips");
const syncChips = () => {
  $("#num-val").textContent = range.value;
  document.querySelectorAll('.chips[data-for="num_clips"] button').forEach((b) => b.classList.toggle("on", b.dataset.v === range.value));
};
range.addEventListener("input", syncChips);
document.querySelectorAll('.chips[data-for="num_clips"] button').forEach((b) => b.addEventListener("click", () => { range.value = b.dataset.v; syncChips(); }));

$("#file").addEventListener("change", (e) => {
  const f = e.target.files[0];
  $("#file-name").textContent = f ? f.name : "Local file";
  if (f) $("#url").value = "";
});
$("#sub_style").addEventListener("change", (e) => { $("#sub-preview").className = "sub-preview " + e.target.value; });

// ---------- submit
$("#form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  if (!fd.get("url") && !$("#file").files.length) return alert("Paste a YouTube link or choose a video file.");
  if (!$("#file").files.length) fd.delete("file");
  $("#go").disabled = true; $("#go").textContent = "Uploading…";
  try {
    const r = await fetch("/api/jobs", { method: "POST", body: fd });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || "Failed");
    $("#go").textContent = "⏳ Creating your Shorts…";
    startPolling(j.id);
  } catch (err) {
    alert(err.message);
    $("#go").disabled = false; $("#go").textContent = "⚡ Create Shorts";
  }
});

function startPolling(id) {
  currentJob = id;
  $("#go").disabled = true; $("#go").textContent = "⏳ Creating your Shorts…";
  try { localStorage.setItem("clipaix_last_job", id); } catch {}
  $("#progress-card").classList.remove("hidden");
  $("#results").classList.add("hidden");
  $("#clips").innerHTML = "";
  $("#progress-card").scrollIntoView({ behavior: "smooth" });
  poll();
}

async function poll() {
  let j;
  try {
    const r = await fetch(`/api/jobs/${currentJob}`);
    if (r.status === 404) { localStorage.removeItem("clipaix_last_job"); $("#progress-card").classList.add("hidden"); resetBtn(); return; }
    j = await r.json();
  } catch { return setTimeout(poll, 2000); }
  $("#stage").textContent = j.status === "error" ? "❌ " + j.error.split("\n")[0] : j.stage;
  $("#pct").textContent = Math.round(j.progress) + "%";
  $("#bar").style.width = j.progress + "%";
  $("#video-title").textContent = j.meta.title ? `${j.meta.title}${j.meta.width ? ` · ${j.meta.width}×${j.meta.height}` : ""}${j.meta.sub_mode ? ` · subtitles: ${j.meta.sub_mode === "hinglish" ? "Hinglish" : "English"}` : ""}` : "";
  const logs = $("#logs"); const atBottom = logs.scrollTop + logs.clientHeight >= logs.scrollHeight - 10;
  logs.textContent = j.logs.join("\n"); if (atBottom) logs.scrollTop = logs.scrollHeight;
  renderClips(j);
  if (j.status === "done" || j.status === "error") { resetBtn(); loadSystem(); return; }
  setTimeout(poll, 1500);
}
const resetBtn = () => { $("#go").disabled = false; $("#go").textContent = "⚡ Create Shorts"; };

function renderClips(j) {
  if (!j.clips.length) return;
  $("#results").classList.remove("hidden");
  $("#zip").href = `/api/jobs/${j.id}/zip`;
  $("#zip").classList.toggle("hidden", j.status !== "done");
  const box = $("#clips");
  for (const c of j.clips) {
    let el = box.querySelector(`[data-i="${c.index}"]`);
    if (!el) {
      el = document.createElement("div");
      el.className = "clip"; el.dataset.i = c.index;
      const base = `/files/${j.id}/`;
      el.innerHTML = `
        <video src="${base}${c.file}" poster="${base}${c.thumb}" controls preload="none" playsinline></video>
        <div class="body">
          <div class="meta"><span>#${c.index} · ${esc(c.range)} · ${c.duration}s</span><span class="score">🔥 ${Math.round(c.score * 100)}</span></div>
          <input class="title" value="${esc(c.title)}" maxlength="100" title="Edit title">
          <div class="actions">
            <a class="btn ghost dl" href="${base}${c.file}?download=1">⬇ Download</a>
            <button class="btn ghost subs">✏ Subtitles</button>
            <button class="btn yt">▶ Post to YouTube</button>
          </div>
          <div class="ytlink"></div>
        </div>`;
      $(".title", el).addEventListener("change", (e) => saveClip(j.id, c.index, { title: e.target.value }));
      $(".yt", el).addEventListener("click", () => openYt(j.id, c.index, el));
      $(".subs", el).addEventListener("click", () => openSubs(j.id, c.index));
      el.dataset.v = c.version || 0;
      box.appendChild(el);
    }
    if (String(c.version || 0) !== el.dataset.v) {  // re-rendered after a subtitle edit
      el.dataset.v = c.version;
      const base = `/files/${j.id}/`, v = `?v=${c.version}`;
      const vid = $("video", el); vid.poster = `${base}${c.thumb}${v}`; vid.src = `${base}${c.file}${v}`;
      $(".dl", el).href = `${base}${c.file}?download=1&v=${c.version}`;
    }
    $(".subs", el).disabled = !!c.busy;
    $(".subs", el).textContent = c.busy ? "⏳ Rendering…" : "✏ Subtitles";
    if (c.youtube) $(".ytlink", el).innerHTML = `✅ Posted: <a href="${c.youtube}" target="_blank" class="ytlink">${c.youtube}</a>`;
  }
}

async function saveClip(job, index, data) {
  await fetch(`/api/jobs/${job}/clips/${index}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

// ---------- subtitle editor
let subsCtx = null;
async function openSubs(job, index) {
  const j = await (await fetch(`/api/jobs/${job}`)).json();
  const c = j.clips.find((x) => x.index === index);
  subsCtx = { job, index, lines: c.subs || [] };
  const fmt = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
  $("#subs-list").innerHTML = subsCtx.lines.map((l, i) =>
    `<div class="sub-line"><span class="t">${fmt(l.start)}</span><input data-i="${i}" value="${esc(l.text)}"></div>`).join("")
    || `<p class="muted">No speech found in this Short.</p>`;
  $("#subs-style").value = j.params.sub_style === "none" ? "viral" : j.params.sub_style;
  $("#subs-dialog").showModal();
}
$("#subs-save").addEventListener("click", async (e) => {
  e.preventDefault();
  const { job, index, lines } = subsCtx;
  document.querySelectorAll("#subs-list input").forEach((inp) => { lines[+inp.dataset.i].text = inp.value; });
  $("#subs-dialog").close();
  const r = await fetch(`/api/jobs/${job}/clips/${index}/subtitles`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lines, style: $("#subs-style").value }) });
  const out = await r.json();
  if (!r.ok) return alert(out.error || "Failed");
  const wait = async () => {
    const jj = await (await fetch(`/api/jobs/${job}`)).json();
    renderClips(jj);
    if (jj.clips.find((x) => x.index === index)?.busy) setTimeout(wait, 1500);
  };
  setTimeout(wait, 300);
});

// ---------- YouTube
async function uploadSecret() {
  if (!confirm("YouTube upload needs your free Google OAuth file (client_secret.json).\nSee README → 'YouTube upload setup' (5 minutes).\n\nChoose the file now?")) return false;
  const inp = document.createElement("input"); inp.type = "file"; inp.accept = ".json,application/json";
  const file = await new Promise((res) => { inp.onchange = () => res(inp.files[0]); inp.click(); });
  if (!file) return false;
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch("/api/youtube/secret", { method: "POST", body: fd }); const j = await r.json();
  if (!r.ok) { alert(j.error); return false; }
  await loadSystem(); return true;
}

async function remoteSignIn() {  // phone / Colab: sign in in a new tab, then paste the final address back
  const r = await fetch("/api/youtube/auth_url", { method: "POST" }); const j = await r.json();
  if (!r.ok) { alert(j.error); return false; }
  window.open(j.url, "_blank");
  const pasted = prompt("1) In the new tab, sign in with your YouTube channel's Google account.\n" +
    "2) At the end that tab shows an error like 'site can't be reached' — that's expected.\n" +
    "3) Copy that tab's full address (it starts with http://localhost:8765/?…) and paste it here:");
  if (!pasted) return false;
  const r2 = await fetch("/api/youtube/auth_code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: pasted }) });
  const j2 = await r2.json();
  if (!r2.ok) { alert(j2.error); return false; }
  $("#yt-connect").textContent = `▶ ${j2.channel || "YouTube connected"}`; await loadSystem(); return true;
}

async function connectYouTube() {
  if (!sys.youtube?.client_secret && !(await uploadSecret())) return false;
  $("#yt-connect").textContent = "Check your browser to sign in…";
  const r = await fetch("/api/youtube/connect", { method: "POST" });
  const j = await r.json();
  $("#yt-connect").textContent = j.channel ? `▶ ${j.channel}` : "▶ Connect YouTube";
  if (j.remote) return j.signed_in ? true : remoteSignIn();
  if (j.error) { alert(j.error); return false; }
  await loadSystem(); return true;
}
$("#yt-connect").addEventListener("click", connectYouTube);

async function openYt(job, index, el) {
  if (!sys.youtube?.signed_in && !(await connectYouTube())) return;
  const dlg = $("#yt-dialog"), f = $("#yt-form");
  f.title.value = $(".title", el).value;
  fetch(`/api/jobs/${job}`).then((r) => r.json()).then((j) => { const c = j.clips.find((x) => x.index === index); f.description.value = c.description; });
  $("#yt-msg").textContent = sys.youtube?.client_secret ? "Tip: first upload opens your browser to sign in to your channel." : "⚠ YouTube upload not set up — see README → 'YouTube upload setup'.";
  dlg.returnValue = "";
  dlg.showModal();
  dlg.onclose = async () => {
    if (dlg.returnValue !== "ok") return;
    const pa = f.publish_at.value ? new Date(f.publish_at.value).toISOString() : null;
    const out = $(".ytlink", el); out.textContent = "Uploading… 0%";
    const r = await fetch("/api/youtube/upload", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job, index, title: f.title.value, description: f.description.value, privacy: f.privacy.value, publish_at: pa }) });
    const { id } = await r.json();
    const tick = async () => {
      const s = await (await fetch(`/api/youtube/upload/${id}`)).json();
      if (s.status === "done") { out.innerHTML = `✅ Posted: <a href="https://youtube.com/shorts/${s.video_id}" target="_blank">youtube.com/shorts/${s.video_id}</a>`; loadSystem(); }
      else if (s.status === "error") out.textContent = "❌ " + s.error;
      else { out.textContent = `Uploading… ${s.progress}%`; setTimeout(tick, 1500); }
    };
    tick();
  };
}

// resume the last job after a page refresh
let last = new URLSearchParams(location.search).get("job");
try { last = last || localStorage.getItem("clipaix_last_job"); } catch {}
if (last) startPolling(last);
