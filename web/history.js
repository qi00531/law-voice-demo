const searchInput = document.getElementById("searchInput");
const domainFilter = document.getElementById("domainFilter");
const typeFilter = document.getElementById("typeFilter");
const refreshBtn = document.getElementById("refreshBtn");
const statsText = document.getElementById("statsText");
const docList = document.getElementById("docList");

const dirtyDot = document.getElementById("dirtyDot");
const editorStatus = document.getElementById("editorStatus");
const editTitle = document.getElementById("editTitle");
const editContent = document.getElementById("editContent");
const metaType = document.getElementById("metaType");
const metaDomain = document.getElementById("metaDomain");
const metaCategory = document.getElementById("metaCategory");
const metaCreatedAt = document.getElementById("metaCreatedAt");
const metaUpdatedAt = document.getElementById("metaUpdatedAt");
const metaRelation = document.getElementById("metaRelation");
const metaPath = document.getElementById("metaPath");
const domainSuggestions = document.getElementById("domainSuggestions");
const openDocLink = document.getElementById("openDocLink");

const saveDocBtn = document.getElementById("saveDocBtn");
const discardBtn = document.getElementById("discardBtn");
const deleteDocBtn = document.getElementById("deleteDocBtn");

const voiceReviewBtn = document.getElementById("voiceReviewBtn");
const speakCurrentBtn = document.getElementById("speakCurrentBtn");
const stopSpeakBtn = document.getElementById("stopSpeakBtn");
const autoSpeakToggle = document.getElementById("autoSpeakToggle");
const voiceReviewStatus = document.getElementById("voiceReviewStatus");

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const canSpeakOut = Boolean(window.speechSynthesis) && typeof window.SpeechSynthesisUtterance !== "undefined";
const BASE_TYPES = ["输入知识", "查询知识"];

const state = {
  items: [],
  filters: { domains: [], content_types: [] },
  stats: { total: 0, root_count: 0, child_count: 0, missing_count: 0 },
  selectedId: "",
  snapshot: null,
  dirty: false,
};

let searchTimer = null;
let reviewRecognition = null;
let isVoiceReviewing = false;
let stoppedByUser = false;
let finalVoiceTranscript = "";

function findItemById(docId) {
  return state.items.find((item) => item.doc_id === docId) || null;
}

function relationLabel(item) {
  if (item?.parent_title) {
    return `子文档（父：${item.parent_title}）`;
  }
  return "根文档";
}

function setEditorStatus(message, type = "") {
  editorStatus.textContent = message;
  editorStatus.className = type ? `status-${type}` : "";
}

function setVoiceStatus(message, type = "") {
  voiceReviewStatus.textContent = message;
  voiceReviewStatus.className = `voice-status ${type}`.trim();
}

function setDirty(isDirty) {
  state.dirty = Boolean(isDirty);
  dirtyDot.classList.toggle("dirty", state.dirty);
  saveDocBtn.disabled = !state.selectedId;
  discardBtn.disabled = !state.selectedId || !state.dirty;
  deleteDocBtn.disabled = !state.selectedId;
}

function setEditorEnabled(enabled) {
  editTitle.disabled = !enabled;
  editContent.disabled = !enabled;
  metaType.disabled = !enabled;
  metaDomain.disabled = !enabled;
  metaCategory.disabled = !enabled;
  saveDocBtn.disabled = !enabled;
  discardBtn.disabled = !enabled;
  deleteDocBtn.disabled = !enabled;
}

function setOpenLink(item) {
  if (item?.exists && item?.archive_url) {
    openDocLink.href = item.archive_url;
    openDocLink.classList.remove("is-disabled");
    return;
  }
  openDocLink.href = "#";
  openDocLink.classList.add("is-disabled");
}

function updateStatsText() {
  const stats = state.stats || {};
  const total = Number(stats.total || 0);
  const root = Number(stats.root_count || 0);
  const child = Number(stats.child_count || 0);
  const missing = Number(stats.missing_count || 0);
  statsText.textContent = `显示 ${state.items.length} / ${total}，根文档 ${root}，子文档 ${child}，丢失 ${missing}`;
}

function fillSelectOptions(selectEl, values, defaultLabel) {
  const previous = selectEl.value;
  selectEl.innerHTML = "";
  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = defaultLabel;
  selectEl.appendChild(defaultOption);
  for (const value of values) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = value;
    selectEl.appendChild(opt);
  }
  if ([...selectEl.options].some((opt) => opt.value === previous)) {
    selectEl.value = previous;
  }
}

function fillTypeEditorOptions(currentType = "") {
  const mergedTypes = [...new Set([...BASE_TYPES, ...(state.filters.content_types || []), currentType].filter(Boolean))];
  const previous = metaType.value;
  metaType.innerHTML = "";
  for (const type of mergedTypes) {
    const option = document.createElement("option");
    option.value = type;
    option.textContent = type;
    metaType.appendChild(option);
  }
  if (currentType && mergedTypes.includes(currentType)) {
    metaType.value = currentType;
    return;
  }
  if (previous && mergedTypes.includes(previous)) {
    metaType.value = previous;
  }
}

function fillDomainSuggestions(domains) {
  domainSuggestions.innerHTML = "";
  for (const domain of domains || []) {
    const option = document.createElement("option");
    option.value = domain;
    domainSuggestions.appendChild(option);
  }
}

function readCurrentForm() {
  return {
    title: editTitle.value.trim(),
    content: editContent.value,
    content_type: metaType.value.trim(),
    domain: metaDomain.value.trim(),
    category: metaCategory.value.trim(),
  };
}

function applyFormData(data) {
  editTitle.value = data.title || "";
  editContent.value = data.content || "";
  fillTypeEditorOptions(data.content_type || "");
  metaType.value = data.content_type || BASE_TYPES[0];
  metaDomain.value = data.domain || "";
  metaCategory.value = data.category || "";
}

function normalizeFormData(data) {
  return {
    title: String(data.title || "").trim(),
    content: String(data.content || ""),
    content_type: String(data.content_type || "").trim(),
    domain: String(data.domain || "").trim(),
    category: String(data.category || "").trim(),
  };
}

function isFormDirty() {
  if (!state.snapshot) {
    return false;
  }
  const current = normalizeFormData(readCurrentForm());
  const base = normalizeFormData(state.snapshot);
  return (
    current.title !== base.title ||
    current.content !== base.content ||
    current.content_type !== base.content_type ||
    current.domain !== base.domain ||
    current.category !== base.category
  );
}

function updateDirtyByForm() {
  const dirty = isFormDirty();
  setDirty(dirty);
  if (dirty) {
    setEditorStatus("有未保存修改", "warn");
  }
}

function clearEditor(message = "请选择左侧文档开始编辑") {
  state.selectedId = "";
  state.snapshot = null;
  setEditorEnabled(false);
  setDirty(false);
  editTitle.value = "";
  editContent.value = "";
  metaType.value = BASE_TYPES[0];
  metaDomain.value = "";
  metaCategory.value = "";
  metaCreatedAt.textContent = "-";
  metaUpdatedAt.textContent = "-";
  metaRelation.textContent = "-";
  metaPath.textContent = "-";
  setOpenLink(null);
  setEditorStatus(message);
}
function renderList() {
  docList.innerHTML = "";
  if (!state.items.length) {
    const empty = document.createElement("div");
    empty.className = "doc-empty";
    empty.textContent = "暂无匹配文档。";
    docList.appendChild(empty);
    return;
  }

  for (const item of state.items) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = `doc-item${item.doc_id === state.selectedId ? " active" : ""}${item.exists ? "" : " missing"}`;
    row.style.paddingLeft = `${10 + Math.min(Number(item.depth || 0), 6) * 14}px`;

    const title = document.createElement("div");
    title.className = "doc-title";
    title.textContent = item.title || "未命名文档";

    const meta = document.createElement("div");
    meta.className = "doc-meta";
    meta.textContent = `${item.created_at || "-"} · ${item.content_type || "-"} · ${item.domain || "-"}${item.exists ? "" : " · 文件丢失"}`;

    const tag = document.createElement("div");
    tag.className = "doc-tagline";
    tag.textContent = relationLabel(item);

    row.appendChild(title);
    row.appendChild(meta);
    row.appendChild(tag);
    row.addEventListener("click", () => {
      selectDocument(item.doc_id);
    });
    docList.appendChild(row);
  }
}

async function fetchDocContent(item) {
  if (!item.exists || !item.archive_url) {
    throw new Error("文档文件不存在");
  }
  const response = await fetch(item.archive_url);
  if (!response.ok) {
    throw new Error(`读取失败（${response.status}）`);
  }
  return response.text();
}

function updateMetaPanel(item) {
  metaCreatedAt.textContent = item?.created_at || "-";
  metaUpdatedAt.textContent = item?.updated_at || "-";
  metaRelation.textContent = relationLabel(item);
  metaPath.textContent = item?.file_path || "-";
  setOpenLink(item);
}

function pickVoice() {
  if (!canSpeakOut) {
    return null;
  }
  const voices = window.speechSynthesis.getVoices() || [];
  return voices.find((voice) => String(voice.lang || "").toLowerCase().startsWith("zh")) || voices[0] || null;
}

function stopSpeechOutput() {
  if (canSpeakOut) {
    window.speechSynthesis.cancel();
  }
}

function buildSpeechText(item, content) {
  const title = item?.title || "未命名文档";
  const category = item?.category || "未分类";
  const cleaned = String(content || "").replace(/\s+/g, " ").trim();
  const maxLen = 2200;
  const body = cleaned.slice(0, maxLen);
  const suffix = cleaned.length > maxLen ? "。内容较长，已朗读前半部分。" : "";
  return `开始复盘文档。标题：${title}。分类：${category}。正文：${body}${suffix}`;
}

function speakText(text, { silentStatus = false } = {}) {
  if (!canSpeakOut || !text.trim()) {
    return;
  }
  stopSpeechOutput();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "zh-CN";
  utterance.rate = 1.0;
  utterance.pitch = 1.0;
  const voice = pickVoice();
  if (voice) {
    utterance.voice = voice;
  }
  if (!silentStatus) {
    utterance.onstart = () => setVoiceStatus("正在语音播报...", "ok");
    utterance.onend = () => setVoiceStatus("语音播报完成。", "ok");
    utterance.onerror = (event) => setVoiceStatus(`语音播报失败：${event.error || "unknown"}`, "error");
  }
  window.speechSynthesis.speak(utterance);
}

async function selectDocument(docId, options = {}) {
  const { skipDirtyCheck = false, speak = false } = options;
  const item = findItemById(docId);
  if (!item) {
    return false;
  }

  if (!skipDirtyCheck && state.dirty) {
    const confirmLeave = window.confirm("当前有未保存修改，切换文档将丢失修改，是否继续？");
    if (!confirmLeave) {
      return false;
    }
  }

  state.selectedId = docId;
  renderList();
  setEditorEnabled(true);
  setEditorStatus("正在加载文档...");
  updateMetaPanel(item);

  try {
    const content = await fetchDocContent(item);
    const formData = {
      title: item.title || "",
      content,
      content_type: item.content_type || BASE_TYPES[0],
      domain: item.domain || "",
      category: item.category || "",
    };
    applyFormData(formData);
    state.snapshot = formData;
    setDirty(false);
    setEditorStatus("文档已加载");
    if (speak && autoSpeakToggle.checked) {
      speakText(buildSpeechText(item, content));
    }
    return true;
  } catch (error) {
    applyFormData({
      title: item.title || "",
      content: "",
      content_type: item.content_type || BASE_TYPES[0],
      domain: item.domain || "",
      category: item.category || "",
    });
    state.snapshot = readCurrentForm();
    setDirty(false);
    setEditorStatus(`文档读取失败：${error.message}`, "error");
    return false;
  }
}

async function loadHistory(options = {}) {
  const { keepSelection = true, selectFirst = false, speakFirst = false, preserveEditor = true } = options;
  docList.innerHTML = '<div class="doc-empty">正在加载文档库...</div>';

  const query = new URLSearchParams();
  if (searchInput.value.trim()) {
    query.set("q", searchInput.value.trim());
  }
  if (domainFilter.value) {
    query.set("domain", domainFilter.value);
  }
  if (typeFilter.value) {
    query.set("content_type", typeFilter.value);
  }

  try {
    const response = await fetch(`/api/history?${query.toString()}`);
    if (!response.ok) {
      throw new Error(`请求失败（${response.status}）`);
    }
    const payload = await response.json();
    state.items = payload.items || [];
    state.stats = payload.stats || {};
    state.filters = payload.filters || { domains: [], content_types: [] };

    fillSelectOptions(domainFilter, state.filters.domains || [], "全部法域");
    fillSelectOptions(typeFilter, state.filters.content_types || [], "全部类型");
    fillDomainSuggestions(state.filters.domains || []);
    fillTypeEditorOptions(metaType.value);
    updateStatsText();
    renderList();

    if (!state.items.length) {
      clearEditor("暂无可用文档");
      return { ok: true, count: 0 };
    }

    const hasSelected = Boolean(state.selectedId && findItemById(state.selectedId));
    if (keepSelection && hasSelected && state.dirty && preserveEditor) {
      updateMetaPanel(findItemById(state.selectedId));
      renderList();
      return { ok: true, count: state.items.length };
    }

    let nextId = "";
    if (keepSelection && hasSelected) {
      nextId = state.selectedId;
    } else if (selectFirst || !state.selectedId || !findItemById(state.selectedId)) {
      nextId = state.items[0].doc_id;
    } else {
      nextId = state.selectedId;
    }
    await selectDocument(nextId, { skipDirtyCheck: true, speak: speakFirst });
    return { ok: true, count: state.items.length };
  } catch (error) {
    statsText.textContent = "加载失败";
    docList.innerHTML = `<div class="doc-empty">加载失败：${error.message}</div>`;
    clearEditor("无法读取历史文档，请确认服务已通过 src/web_app.py 启动。");
    return { ok: false, count: 0, error };
  }
}
async function saveDocument() {
  const selected = findItemById(state.selectedId);
  if (!selected) {
    setEditorStatus("请先选择文档", "error");
    return;
  }

  const form = readCurrentForm();
  if (!form.title.trim()) {
    setEditorStatus("标题不能为空", "error");
    editTitle.focus();
    return;
  }
  if (!form.content.trim()) {
    setEditorStatus("正文不能为空", "error");
    editContent.focus();
    return;
  }
  if (!form.content_type.trim() || !form.domain.trim()) {
    setEditorStatus("内容类型和法域不能为空", "error");
    return;
  }

  saveDocBtn.disabled = true;
  setEditorStatus("正在保存修改...");
  try {
    const response = await fetch("/api/history/doc", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doc_id: selected.doc_id,
        title: form.title.trim(),
        content: form.content,
        content_type: form.content_type.trim(),
        domain: form.domain.trim(),
        category: form.category.trim(),
      }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.error || `保存失败（${response.status}）`);
    }

    setEditorStatus("保存成功", "ok");
    state.dirty = false;
    await loadHistory({ keepSelection: true, preserveEditor: false });
  } catch (error) {
    setEditorStatus(`保存失败：${error.message}`, "error");
  } finally {
    saveDocBtn.disabled = !state.selectedId;
  }
}

function discardChanges() {
  if (!state.snapshot || !state.selectedId) {
    return;
  }
  applyFormData(state.snapshot);
  setDirty(false);
  setEditorStatus("已恢复到上次保存版本");
}

async function deleteDocument() {
  const selected = findItemById(state.selectedId);
  if (!selected) {
    setEditorStatus("请先选择文档", "error");
    return;
  }

  const confirmed = window.confirm(
    `确定删除“${selected.title || "未命名文档"}”吗？\n该操作会同时删除其所有子文档，无法撤销。`
  );
  if (!confirmed) {
    return;
  }

  deleteDocBtn.disabled = true;
  setEditorStatus("正在删除文档...");
  try {
    const response = await fetch(`/api/history/doc?doc_id=${encodeURIComponent(selected.doc_id)}`, {
      method: "DELETE",
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.error || `删除失败（${response.status}）`);
    }
    state.selectedId = "";
    state.snapshot = null;
    setDirty(false);
    setEditorStatus(`已删除 ${Number(payload.deleted_count || 0)} 个文档`, "ok");
    await loadHistory({ keepSelection: false, selectFirst: true, preserveEditor: false });
  } catch (error) {
    setEditorStatus(`删除失败：${error.message}`, "error");
  } finally {
    deleteDocBtn.disabled = !state.selectedId;
  }
}

async function runVoiceReviewQuery(queryText) {
  const cleanText = queryText.trim();
  if (!cleanText) {
    setVoiceStatus("未识别到有效语音，请重试。", "error");
    return;
  }
  if (state.dirty) {
    const confirmLeave = window.confirm("当前文档有未保存修改，语音检索会切换文档，是否继续？");
    if (!confirmLeave) {
      setVoiceStatus("已取消语音检索。");
      return;
    }
  }

  searchInput.value = cleanText;
  state.selectedId = "";
  setVoiceStatus(`已识别：${cleanText}，正在检索...`);
  const result = await loadHistory({
    keepSelection: false,
    selectFirst: true,
    speakFirst: Boolean(autoSpeakToggle.checked),
    preserveEditor: false,
  });
  if (!result.ok) {
    setVoiceStatus("语音检索失败，请稍后重试。", "error");
    return;
  }
  if (!result.count) {
    setVoiceStatus(`未找到与“${cleanText}”相关的文档。`, "error");
    if (canSpeakOut && autoSpeakToggle.checked) {
      speakText(`未找到与${cleanText}相关的历史文档。`, { silentStatus: true });
    }
    return;
  }
  if (!autoSpeakToggle.checked) {
    setVoiceStatus(`已找到 ${result.count} 条文档，并打开首条结果。`, "ok");
  }
}

function setVoiceReviewState(reviewing) {
  isVoiceReviewing = reviewing;
  if (reviewing) {
    voiceReviewBtn.textContent = "停止检索";
    return;
  }
  voiceReviewBtn.textContent = "语音检索";
}

function initVoiceReview() {
  if (!SpeechRecognition) {
    voiceReviewBtn.disabled = true;
    setVoiceStatus("当前浏览器不支持语音检索，请使用新版 Chrome/Edge。", "error");
    return;
  }

  reviewRecognition = new SpeechRecognition();
  reviewRecognition.lang = "zh-CN";
  reviewRecognition.continuous = false;
  reviewRecognition.interimResults = true;
  reviewRecognition.maxAlternatives = 1;

  reviewRecognition.onstart = () => {
    stoppedByUser = false;
    finalVoiceTranscript = "";
    setVoiceReviewState(true);
    setVoiceStatus("正在听取检索关键词，请开始说话...");
  };

  reviewRecognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const text = event.results[i][0]?.transcript || "";
      if (event.results[i].isFinal) {
        finalVoiceTranscript += text;
      } else {
        interim += text;
      }
    }
    if (interim.trim()) {
      setVoiceStatus(`实时识别：${interim.trim()}`);
    }
  };

  reviewRecognition.onerror = (event) => {
    setVoiceReviewState(false);
    stoppedByUser = false;
    finalVoiceTranscript = "";
    setVoiceStatus(`语音检索失败：${event.error}`, "error");
  };

  reviewRecognition.onend = async () => {
    setVoiceReviewState(false);
    const userStopped = stoppedByUser;
    stoppedByUser = false;
    const transcript = finalVoiceTranscript.trim();
    finalVoiceTranscript = "";
    if (!transcript) {
      if (userStopped) {
        setVoiceStatus("已停止语音检索。");
        return;
      }
      setVoiceStatus("未识别到有效语音，请重试。", "error");
      return;
    }
    await runVoiceReviewQuery(transcript);
  };
}

function initSpeechOutput() {
  if (!canSpeakOut) {
    speakCurrentBtn.disabled = true;
    stopSpeakBtn.disabled = true;
    setVoiceStatus("当前浏览器不支持语音播报，请使用新版 Chrome/Edge。", "error");
  }
}

searchInput.addEventListener("input", () => {
  if (searchTimer) {
    clearTimeout(searchTimer);
  }
  searchTimer = setTimeout(() => {
    loadHistory({ keepSelection: true, preserveEditor: true });
  }, 260);
});

domainFilter.addEventListener("change", () => {
  loadHistory({ keepSelection: true, preserveEditor: true });
});

typeFilter.addEventListener("change", () => {
  loadHistory({ keepSelection: true, preserveEditor: true });
});

refreshBtn.addEventListener("click", () => {
  loadHistory({ keepSelection: true, preserveEditor: true });
});

voiceReviewBtn.addEventListener("click", () => {
  if (!reviewRecognition) {
    return;
  }
  if (isVoiceReviewing) {
    stoppedByUser = true;
    reviewRecognition.stop();
    return;
  }
  stoppedByUser = false;
  try {
    reviewRecognition.start();
  } catch (error) {
    setVoiceStatus(`无法开始语音检索：${error.message}`, "error");
  }
});

speakCurrentBtn.addEventListener("click", () => {
  const selected = findItemById(state.selectedId);
  if (!selected) {
    setVoiceStatus("请先选择要朗读的文档。", "error");
    return;
  }
  const content = editContent.value.trim();
  if (!content) {
    setVoiceStatus("当前文档正文为空，无法朗读。", "error");
    return;
  }
  speakText(buildSpeechText(selected, content));
});

stopSpeakBtn.addEventListener("click", () => {
  stopSpeechOutput();
  setVoiceStatus("已停止语音播报。");
});

saveDocBtn.addEventListener("click", saveDocument);
discardBtn.addEventListener("click", discardChanges);
deleteDocBtn.addEventListener("click", deleteDocument);

editTitle.addEventListener("input", updateDirtyByForm);
editContent.addEventListener("input", updateDirtyByForm);
metaType.addEventListener("change", updateDirtyByForm);
metaDomain.addEventListener("input", updateDirtyByForm);
metaCategory.addEventListener("input", updateDirtyByForm);

window.addEventListener("beforeunload", (event) => {
  if (!state.dirty) {
    return;
  }
  event.preventDefault();
  event.returnValue = "";
});

clearEditor();
setVoiceStatus("提示：点击“语音检索”后说出复盘关键词。");
initVoiceReview();
initSpeechOutput();
loadHistory({ keepSelection: false, selectFirst: true, preserveEditor: false });
