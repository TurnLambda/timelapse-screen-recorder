// 延时截图 · Aurora
const $ = (id) => document.getElementById(id);
const State = {
  config: {},
  screens: [],
  selected: new Set(),
  booted: false,
  status: null,
  sessions: [],
  selectedSession: null,
  bgData: "",
  saveTimer: null,
  diskFree: null,
  lastError: "",
  renderKey: "",
};

function backend(method, ...args) {
  if (window.pywebview && window.pywebview.api && window.pywebview.api[method]) {
    return window.pywebview.api[method](...args);
  }
  return Promise.resolve(null);
}

function toast(text, ms = 2200) {
  const el = $("toast");
  el.textContent = text;
  el.classList.add("show");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove("show"), ms);
}

function fmtGB(bytes) {
  if (!bytes && bytes !== 0) return "未知";
  const gb = bytes / 1024 / 1024 / 1024;
  return gb >= 1024 ? (gb / 1024).toFixed(2) + " TB" : gb.toFixed(1) + " GB";
}

function fmtTime(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}` : `${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}`;
}

function modeGradient(mode) {
  const map = {
    aurora: "linear-gradient(135deg,#171c49,#3651a8 42%,#a252ad 75%,#181120)",
    sakura: "linear-gradient(135deg,#fff7fb,#ffd8e7 38%,#ffc2da 65%,#f8e9f0)",
    ocean: "linear-gradient(135deg,#062635,#14718b 44%,#7ee0d3 78%,#07161c)",
    workspace: "linear-gradient(135deg,#15171c,#414851 45%,#78808d 72%,#17191e)",
    citrus: "linear-gradient(135deg,#fffdf8,#fff1db 42%,#ffe0bd 72%,#fff8ef)",
    asiimov: "linear-gradient(118deg,#f6f7f9 0 38%,#ffffff 38% 51%,#ff8500 51% 57%,#23262b 57% 61%,#f8f9fb 61% 100%)",
    gundam: "linear-gradient(145deg,#f7f8fb,#ffffff 48%,#edf4ff 74%,#fff8e7)",
    cinematic: "linear-gradient(145deg,#031b23,#064650 52%,#061e27)",
    blackgold: "linear-gradient(145deg,#0b0d10,#171410 52%,#090a0c)",
    custom: "linear-gradient(135deg,#111729,#263052 55%,#151321)",
  };
  return map[mode] || map.aurora;
}

function setPerformanceFilters(backgroundBlur, glassBlur) {
  const root = document.documentElement.style;
  const bg = Number(backgroundBlur) || 0;
  const glass = Number(glassBlur) || 0;
  root.setProperty("--bg-filter", bg > 0 ? `blur(${bg}px) saturate(1.12)` : "none");
  root.setProperty("--bg-scale", bg > 0 ? "scale(1.04)" : "none");
  root.setProperty("--glass-filter", glass > 0 ? `blur(${glass}px) saturate(1.25)` : "none");
}

function applyBackground(cfg, data) {
  const theme = cfg.theme_mode || ((cfg.background_mode && cfg.background_mode !== "custom") ? cfg.background_mode : "aurora");
  const hasCustom = cfg.background_mode === "custom" && !!data;
  document.body.dataset.mode = theme;
  document.querySelectorAll(".bg-card").forEach((x) => x.classList.toggle("active", x.dataset.mode === theme));
  document.documentElement.style.setProperty("--bg-image", hasCustom ? `url("${data}")` : modeGradient(theme));
  document.documentElement.style.setProperty("--bg-blur", String(cfg.background_blur ?? 22));
  document.documentElement.style.setProperty("--glass-blur", String(cfg.glass_blur ?? 10));
  document.documentElement.style.setProperty("--bg-dim", String((cfg.background_dim ?? 5) / 100));
  setPerformanceFilters(cfg.background_blur ?? 22, cfg.glass_blur ?? 10);
  $("blurRange").value = cfg.background_blur ?? 22;
  $("blurValue").textContent = cfg.background_blur ?? 22;
  $("glassBlurRange").value = cfg.glass_blur ?? 10;
  $("glassBlurValue").textContent = cfg.glass_blur ?? 10;
  $("dimRange").value = cfg.background_dim ?? 5;
  $("dimValue").textContent = cfg.background_dim ?? 5;
  $("removeBgBtn").disabled = !hasCustom;
  $("bgPathHint").textContent = hasCustom && cfg.background_path ? `当前：${cfg.background_path}` : `当前：${theme}主题渐变`;
}

function fillControls(cfg, cleanStart = false) {
  $("intervalInput").value = cfg.interval ?? 2;
  $("qualityInput").value = cfg.quality ?? 85;
  $("resolutionSelect").value = cfg.resolution ?? "1080p";
  $("formatSelect").value = cfg.save_format ?? "jpg";
  $("captureSelect").value = cfg.capture ?? "dxgi";
  $("cursorToggle").checked = cfg.record_cursor !== false;
  $("outputDir").value = cleanStart ? "" : (cfg.output_dir ?? "");
  $("rootDir").value = cleanStart ? "" : (cfg.session_root || cfg.output_dir || "");
  updateCaptureHint();
}

function updateCaptureHint() {
  const mode = $("captureSelect").value;
  const text = mode === "dxgi"
    ? "DXGI 失败只会重试 DXGI，不会自动切换到 CPU 抓屏。"
    : mode === "bitblt"
      ? "已手动选择 BitBlt；拖动窗口时可能短暂卡顿。"
      : "已手动选择 Pillow；兼容性最好，但速度最慢。";
  $("captureHint").textContent = text;
}

function collectConfig() {
  return {
    interval: Number($("intervalInput").value) || 2,
    quality: Number($("qualityInput").value) || 85,
    resolution: $("resolutionSelect").value,
    save_format: $("formatSelect").value,
    capture: $("captureSelect").value,
    output_dir: $("outputDir").value.trim(),
    session_root: $("rootDir").value.trim(),
    record_cursor: $("cursorToggle").checked,
    screens: [...State.selected].map(i => i + 1),
    theme: State.config.theme || "aurora",
    theme_mode: State.config.theme_mode || "aurora",
    background_mode: State.config.background_mode || "theme",
    background_path: State.config.background_path || "",
    background_blur: Number($("blurRange").value),
    glass_blur: Number($("glassBlurRange").value),
    background_dim: Number($("dimRange").value),
  };
}

function persistConfig() {
  clearTimeout(State.saveTimer);
  State.saveTimer = setTimeout(async () => {
    State.config = Object.assign(State.config, collectConfig());
    await backend("save_config", State.config);
    await refreshDisk();
  }, 260);
}

function renderScreens() {
  const list = $("screenList");
  list.innerHTML = "";
  State.screens.forEach((m, i) => {
    const el = document.createElement("div");
    el.className = "screen-item" + (State.selected.has(i) ? " selected" : "");
    const meta = [m.name || ""];
    const scale = Number(m.scale || 1);
    if (scale && Math.abs(scale - 1) > 0.001) meta.push(`${Math.round(scale * 100)}%`);
    if (Number(m.rotation)) meta.push(`\u65cb\u8f6c ${m.rotation}\u00b0`);
    el.innerHTML = `<span class="check"></span><div class="screen-info"><b>\u663e\u793a\u5668 ${i + 1} \u00b7 ${m.w}\u00d7${m.h} ${m.primary ? '<span class="primary-tag">\u4e3b\u5c4f</span>' : ''}</b><small>\u4f4d\u7f6e (${m.x}, ${m.y}) \u00b7 ${meta.filter(Boolean).join(" \u00b7 ")}</small></div>`;
    el.onclick = () => {
      State.selected.has(i) ? State.selected.delete(i) : State.selected.add(i);
      renderScreens(); renderLayout(); persistConfig();
    };
    list.appendChild(el);
  });
}

function renderLayout() {
  const stage = $("layoutStage");
  stage.innerHTML = "";
  if (!State.screens.length) return;
  const minX = Math.min(...State.screens.map(m => m.x));
  const maxX = Math.max(...State.screens.map(m => m.x + m.w));
  const minY = Math.min(...State.screens.map(m => m.y));
  const maxY = Math.max(...State.screens.map(m => m.y + m.h));
  const W = maxX - minX, H = maxY - minY;
  const sw = stage.clientWidth - 42, sh = stage.clientHeight - 34;
  const k = Math.min(sw / W, sh / H);
  const ox = (stage.clientWidth - W * k) / 2, oy = (stage.clientHeight - H * k) / 2;
  State.screens.forEach((m, i) => {
    const el = document.createElement("div");
    el.className = "monitor " + (m.primary ? "primary " : "") + (State.selected.has(i) ? "selected" : "off");
    el.style.left = `${ox + (m.x - minX) * k}px`;
    el.style.top = `${oy + (m.y - minY) * k}px`;
    el.style.width = `${Math.max(34, m.w * k)}px`;
    el.style.height = `${Math.max(26, m.h * k)}px`;
    el.innerHTML = `<div><div class="screen-no">${i + 1}</div><div class="screen-size">${m.w}×${m.h}</div></div>`;
    stage.appendChild(el);
  });
}

function switchView(name) {
  document.querySelectorAll(".nav button").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === `view-${name}`));
  setTimeout(renderLayout, 50);
}

function renderStatus(s) {
  if (!s) return;
  State.status = s;
  const active = !!s.recording, paused = !!s.paused;
  const renderKey = [active ? 1 : 0, paused ? 1 : 0, s.frame || 0, s.elapsed || 0, s.session_dir || "", s.error || ""].join("|");
  if (renderKey === State.renderKey) return;
  State.renderKey = renderKey;
  const stateName = s.error ? "error" : (active ? (paused ? "paused" : "recording") : (s.frame ? "done" : "ready"));
  $("globalStatus").dataset.state = stateName;
  const orb = document.querySelector(".orb");
  if (orb) orb.dataset.state = stateName;
  $("statusText").textContent = active ? (paused ? "已暂停" : "录制中") : (s.frame ? "已完成" : "就绪");
  $("startBtn").disabled = active;
  $("pauseBtn").disabled = !active;
  $("stopBtn").disabled = !active;
  $("pauseBtn").textContent = paused ? "继续" : "暂停";
  $("metricFrames").textContent = `${s.frame || 0} 帧`;
  $("metricElapsed").textContent = fmtTime(s.elapsed);
  if (State.diskFree != null) $("metricDisk").textContent = fmtGB(State.diskFree) + " 可用";
  $("orbState").textContent = active ? (paused ? "PAUSED" : "LIVE") : (s.frame ? "DONE" : "READY");
  $("orbHint").textContent = active ? (s.session_dir || "录制中") : (s.session_dir ? "本次会话已完成" : "等待开始");
  const miniWindow = $("miniWindow"), miniTime = $("miniTime");
  const miniPrimary = $("miniPrimaryBtn"), miniPrimaryLabel = $("miniPrimaryLabel"), miniPause = $("miniPauseBtn");
  if (miniTime) miniTime.textContent = fmtTime(s.elapsed || 0);
  if (miniWindow) miniWindow.dataset.state = stateName;
  if (miniPrimary && miniPrimaryLabel) {
    const primaryText = active ? "停止" : "开始";
    const primaryTitle = active ? "停止录制" : "开始录制";
    miniPrimaryLabel.textContent = primaryText;
    miniPrimary.title = primaryTitle;
    miniPrimary.setAttribute("aria-label", primaryTitle);
    miniPrimary.classList.toggle("is-stop", active);
    miniPrimary.disabled = false;
  }
  if (miniPause) {
    const pauseTitle = paused ? "继续录制" : "暂停录制";
    miniPause.disabled = !active;
    miniPause.title = pauseTitle;
    miniPause.setAttribute("aria-label", pauseTitle);
    miniPause.classList.toggle("is-paused", paused);
  }
  if (s.error && s.error !== State.lastError) { State.lastError = s.error; toast("抓取提示：" + s.error, 3600); }
  if (!s.error) State.lastError = "";
}

async function refreshDisk() {
  const info = await backend("disk_info", $("outputDir").value);
  if (info && info.free != null) { State.diskFree = info.free; $("metricDisk").textContent = fmtGB(info.free) + " 可用"; }
}

async function chooseFolder(inputId) {
  const input = $(inputId);
  const path = await backend("pick_folder", input.value || "");
  if (!path) {
    toast("未选择文件夹");
    return;
  }
  input.value = path;
  if (inputId === "outputDir") $("rootDir").value = path;
  clearTimeout(State.saveTimer);
  State.config = Object.assign(State.config, collectConfig());
  const saved = await backend("save_config", State.config);
  if (!saved) {
    toast("路径保存失败", 3600);
    return;
  }
  if (inputId === "outputDir") await refreshDisk();
  if (inputId === "rootDir") await loadSessions();
  toast(inputId === "outputDir" ? "输出目录已保存" : "录制目录已保存");
}

async function startRecording() {
  const cfg = collectConfig();
  if (!State.selected.size) return toast("请至少选择一块屏幕");
  if (!cfg.output_dir) return toast("请先设置输出目录");
  $("startBtn").disabled = true;
  $("statusText").textContent = "启动中…";
  const res = await backend("start_recording", Object.assign(cfg, { screens: [...State.selected] }));
  if (!res || !res.ok) {
    renderStatus({ recording: false, paused: false, frame: 0, elapsed: 0, bytes: 0, error: "" });
    toast(res && res.error ? res.error : "启动失败", 4200);
    return;
  }
  toast("录制已开始");
}

async function togglePause() {
  await backend("pause_recording");
  setTimeout(pollStatus, 150);
}

async function stopRecording() {
  await backend("stop_recording");
  toast("正在收尾，请稍等…");
  setTimeout(pollStatus, 300);
}

async function miniPrimaryControl() {
  const s = State.status || {};
  if (s.recording) await stopRecording();
  else await startRecording();
}

async function pollStatus() {
  const s = await backend("get_status");
  if (s) renderStatus(s);
}

async function refreshScreens() {
  const data = await backend("get_screens");
  if (Array.isArray(data) && data.length) {
    State.screens = data;
    const saved = new Set((State.config.screens || [1,2,3]).map(x => Number(x) - 1));
    State.selected = new Set(data.map((_, i) => i).filter(i => saved.has(i)));
    if (!State.selected.size) data.forEach((_, i) => State.selected.add(i));
    renderScreens(); renderLayout();
  }
}

async function chooseBackground() {
  const res = await backend("choose_background");
  if (res && res.cancelled) return;
  if (!res || !res.ok || !res.data) return toast(res && res.error ? res.error : "没有读取到图片");
  State.bgData = res.data;
  State.config.background_mode = "custom";
  State.config.background_path = res.path || "";
  applyBackground(State.config, State.bgData);
  persistConfig();
  toast("背景已更新");
}

async function removeBackground() {
  State.bgData = "";
  State.config.background_mode = "theme";
  State.config.background_path = "";
  applyBackground(State.config, "");
  persistConfig();
  toast("已移除背景图");
}

async function loadSessions() {
  const root = $("rootDir").value.trim();
  const list = await backend("list_sessions", root);
  State.sessions = Array.isArray(list) ? list : [];
  State.selectedSession = State.sessions[0] || null;
  renderSessions();
}

function renderSessions() {
  const box = $("sessionList");
  box.innerHTML = "";
  $("sessionCount").textContent = State.sessions.length ? `找到 ${State.sessions.length} 个会话` : "没有找到录制会话";
  if (!State.sessions.length) { box.innerHTML = '<div class="empty">还没有录制会话</div>'; return; }
  State.sessions.forEach((s, i) => {
    const el = document.createElement("div");
    el.className = "session" + (State.selectedSession && State.selectedSession.path === s.path ? " active" : "");
    const t = new Date(s.mtime * 1000).toLocaleString();
    el.innerHTML = `<b>${s.name}</b><small>${t} · ${s.screens.length} 屏 · ${s.frames} 帧<br>${s.path}</small>`;
    el.onclick = () => { State.selectedSession = s; renderSessions(); renderScreenOptions(); };
    box.appendChild(el);
  });
  renderScreenOptions();
}

function renderScreenOptions() {
  const sel = $("screenSelect");
  sel.innerHTML = '<option value="0">全部屏幕</option>';
  (State.selectedSession?.screens || []).forEach((s, i) => {
    const o = document.createElement("option"); o.value = i + 1; o.textContent = `显示器 ${i + 1}`; sel.appendChild(o);
  });
}

async function startCompose() {
  if (!State.selectedSession) return toast("请先选择一个录制会话");
  const res = await backend("start_compose", {
    session: State.selectedSession.path,
    fps: Number($("fpsInput").value) || 30,
    crf: Number($("crfInput").value) || 20,
    screen: Number($("screenSelect").value) || 0,
  });
  if (!res || !res.ok) return toast(res && res.error ? res.error : "启动失败");
  toast("开始合成视频");
  pollCompose();
}

async function pollCompose() {
  const s = await backend("get_compose_status");
  if (!s) return;
  $("composeLog").textContent = (s.logs || []).join("\n") || "等待开始…";
  $("composeLog").scrollTop = $("composeLog").scrollHeight;
  $("composeStatus").textContent = s.running ? "正在合成…" : (s.logs && s.logs.length ? s.logs[s.logs.length - 1] : "等待开始…");
  $("composeBtn").disabled = !!s.running;
  if (s.running) setTimeout(pollCompose, 700);
}

async function openLastOutput() {
  const s = await backend("get_compose_status");
  if (s && s.output_dir) await backend("open_folder", s.output_dir);
  else toast("还没有合成输出");
}

function bindEvents() {
  document.querySelectorAll(".nav button").forEach(b => b.onclick = () => switchView(b.dataset.view));
  $("startBtn").onclick = startRecording;
  $("pauseBtn").onclick = togglePause;
  $("stopBtn").onclick = stopRecording;
  $("refreshScreens").onclick = refreshScreens;
  $("browseOutput").onclick = () => chooseFolder("outputDir");
  $("openOutput").onclick = () => backend("open_folder", $("outputDir").value);
  $("browseRoot").onclick = () => chooseFolder("rootDir");
  $("refreshSessions").onclick = loadSessions;
  $("rootDir").addEventListener("change", () => {
    persistConfig();
    if ($("rootDir").value.trim()) loadSessions();
    else renderSessions();
  });
  $("composeBtn").onclick = startCompose;
  const fpsPresets = [12, 15, 24, 30, 60];
  const stepFps = (direction) => {
    const input = $("fpsInput");
    const current = Math.max(1, Math.round(Number(input.value) || 30));
    let next;
    if (direction > 0) next = fpsPresets.find(value => value > current) ?? fpsPresets[fpsPresets.length - 1];
    else next = [...fpsPresets].reverse().find(value => value < current) ?? fpsPresets[0];
    input.value = String(next);
  };
  $("fpsUp").onclick = () => stepFps(1);
  $("fpsDown").onclick = () => stepFps(-1);
  $("openVideoDir").onclick = openLastOutput;
  $("miniModeBtn").onclick = () => {
    const rect = $("miniModeBtn").getBoundingClientRect();
    const anchorX = rect.left + rect.width / 2;
    const anchorY = rect.top + rect.height / 2;
    backend("enter_compact", anchorX, anchorY);
  };
  $("miniRestoreBtn").onclick = () => backend("exit_compact");
  $("miniPrimaryBtn").onclick = miniPrimaryControl;
  $("miniPauseBtn").onclick = togglePause;
  const compactWindow = $("miniWindow");
  if (compactWindow) {
    let dragState = null;
    const finishCompactDrag = (event) => {
      if (!dragState || (event && event.pointerId !== dragState.pointerId)) return;
      const finalDx = event ? event.screenX - dragState.startX : dragState.lastDx;
      const finalDy = event ? event.screenY - dragState.startY : dragState.lastDy;
      const moveFinal = () => backend("move_window_drag", finalDx, finalDy);
      if (dragState.frame) cancelAnimationFrame(dragState.frame);
      try { compactWindow.releasePointerCapture(dragState.pointerId); } catch (_) {}
      const current = dragState;
      dragState = null;
      compactWindow.classList.remove("is-dragging");
      if (current.pending) moveFinal().finally(() => backend("end_window_drag"));
      else { moveFinal(); backend("end_window_drag"); }
    };
    compactWindow.addEventListener("pointerdown", (event) => {
      if (!document.body.classList.contains("compact") || event.button !== 0 || event.isPrimary === false) return;
      const target = event.target;
      if (target && target.closest && target.closest("button,input,select,textarea,a,[data-no-drag]")) return;
      dragState = {pointerId: event.pointerId, startX: event.screenX, startY: event.screenY, lastDx: 0, lastDy: 0, pending: false, frame: 0};
      compactWindow.classList.add("is-dragging");
      try { compactWindow.setPointerCapture(event.pointerId); } catch (_) {}
      backend("begin_window_drag");
      event.preventDefault();
    });
    compactWindow.addEventListener("pointermove", (event) => {
      if (!dragState || event.pointerId !== dragState.pointerId) return;
      dragState.lastDx = event.screenX - dragState.startX;
      dragState.lastDy = event.screenY - dragState.startY;
      dragState.pending = true;
      if (!dragState.frame) {
        dragState.frame = requestAnimationFrame(() => {
          if (!dragState) return;
          const dx = dragState.lastDx, dy = dragState.lastDy;
          dragState.pending = false;
          dragState.frame = 0;
          backend("move_window_drag", dx, dy);
        });
      }
    });
    compactWindow.addEventListener("pointerup", finishCompactDrag);
    compactWindow.addEventListener("pointercancel", finishCompactDrag);
    window.addEventListener("blur", () => finishCompactDrag());
  }
  $("settingsBtn").onclick = () => $("appearanceDrawer").classList.add("open");
  $("closeDrawer").onclick = () => $("appearanceDrawer").classList.remove("open");
  $("chooseBgBtn").onclick = chooseBackground;
  $("removeBgBtn").onclick = removeBackground;

  ["intervalInput","qualityInput","resolutionSelect","formatSelect","captureSelect","cursorToggle","outputDir"].forEach(id => {
    $(id).addEventListener("change", persistConfig);
  });
  $("captureSelect").addEventListener("change", updateCaptureHint);

  document.querySelectorAll(".bg-card").forEach(card => card.onclick = () => {
    State.config.theme_mode = card.dataset.mode;
    applyBackground(State.config, State.bgData);
    persistConfig();
  });
  $("blurRange").oninput = () => {
    State.config.background_blur = Number($("blurRange").value);
    $("blurValue").textContent = State.config.background_blur;
    document.documentElement.style.setProperty("--bg-blur", String(State.config.background_blur));
    setPerformanceFilters(State.config.background_blur, State.config.glass_blur);
    persistConfig();
  };
  $("glassBlurRange").oninput = () => {
    State.config.glass_blur = Number($("glassBlurRange").value);
    $("glassBlurValue").textContent = State.config.glass_blur;
    document.documentElement.style.setProperty("--glass-blur", String(State.config.glass_blur));
    setPerformanceFilters(State.config.background_blur, State.config.glass_blur);
    persistConfig();
  };
  $("dimRange").oninput = () => {
    State.config.background_dim = Number($("dimRange").value);
    $("dimValue").textContent = State.config.background_dim;
    document.documentElement.style.setProperty("--bg-dim", String(State.config.background_dim / 100));
    persistConfig();
  };
  window.addEventListener("resize", renderLayout);
}

async function boot() {
  if (State.booted) return;
  State.booted = true;
  bindEvents();
  let data = await backend("bootstrap");
  if (!data) {
    data = {
      config: { interval: 2, quality: 85, resolution: "1080p", save_format: "jpg", capture: "dxgi", output_dir: "", background_mode: "aurora", background_blur: 0, background_dim: 5 },
      screens: [
        {name:"DISPLAY3",x:-1080,y:0,w:1080,h:1920,primary:false},
        {name:"DISPLAY1",x:0,y:0,w:3840,h:2160,primary:true},
        {name:"DISPLAY2",x:3840,y:0,w:1920,h:1080,primary:false},
      ],
      disk: {free: 188 * 1024 * 1024 * 1024},
      ffmpeg: "预览模式",
    };
  }
  State.config = data.config || {};
  if (!State.config.theme_mode) State.config.theme_mode = (State.config.background_mode && State.config.background_mode !== "custom") ? State.config.background_mode : "aurora";
  if (!State.config.background_mode || !["custom", "theme"].includes(State.config.background_mode)) State.config.background_mode = "theme";
  if (State.config.glass_blur == null) State.config.glass_blur = 10;
  State.bgData = data.background_data || "";
  State.screens = data.clean_start ? [] : (data.screens || []);
  const saved = new Set((State.config.screens || []).map(x => Number(x) - 1));
  State.selected = data.clean_start ? new Set() : new Set(State.screens.map((_, i) => i).filter(i => saved.has(i)));
  fillControls(State.config, !!data.clean_start);
  applyBackground(State.config, State.bgData);
  renderScreens(); renderLayout();
  if (data.disk && data.disk.free != null) { State.diskFree = data.disk.free; $("metricDisk").textContent = fmtGB(data.disk.free) + " 可用"; }
  else { State.diskFree = null; $("metricDisk").textContent = "未选择"; }
  $("composeStatus").textContent = data.ffmpeg ? "ffmpeg 已就绪" : "未找到 ffmpeg";
  if ($("rootDir").value.trim()) loadSessions();
  else renderSessions();
  renderScreenOptions();
  pollStatus();
  pollCompose();
  setInterval(pollStatus, 800);
  setInterval(refreshDisk, 30000);
}

window.addEventListener("pywebviewready", boot);
window.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
