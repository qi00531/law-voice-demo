const transcriptInput = document.getElementById("transcriptInput");
const documentOutput = document.getElementById("documentOutput");
const statusText = document.getElementById("statusText");
const charCounter = document.getElementById("charCounter");
const speechBtn = document.getElementById("speechBtn");
const autoArchiveCheckbox = document.getElementById("autoArchiveCheckbox");
const metaTitle = document.getElementById("metaTitle");
const metaContentType = document.getElementById("metaContentType");
const metaDomain = document.getElementById("metaDomain");
const metaCategory = document.getElementById("metaCategory");
const metaArchivePath = document.getElementById("metaArchivePath");
const archiveStatus = document.getElementById("archiveStatus");
const archiveRelation = document.getElementById("archiveRelation");
const archiveParent = document.getElementById("archiveParent");
const archiveChildren = document.getElementById("archiveChildren");
const archivePath = document.getElementById("archivePath");
const archiveOpenLink = document.getElementById("archiveOpenLink");

const generateBtn = document.getElementById("generateBtn");
const clearBtn = document.getElementById("clearBtn");
const sampleBtn = document.getElementById("sampleBtn");
const copyBtn = document.getElementById("copyBtn");
const downloadBtn = document.getElementById("downloadBtn");

const SAMPLE_TEXT =
  "行政机关对某企业拟作出较大数额罚款。企业认为执法人员未充分履行处罚前告知义务，也未保障其陈述申辩权。企业提出听证申请后，机关仍直接作出处罚决定。争议焦点是程序违法是否导致行政处罚决定被撤销。";

let latestTitle = "法律文档";
let recognition = null;
let isRecording = false;
let shouldGenerateAfterSpeech = false;

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

function setStatus(message, type = "") {
  statusText.textContent = message;
  statusText.className = `status ${type}`.trim();
}

function updateCounter() {
  charCounter.textContent = `${transcriptInput.value.length} 字`;
}

function updateMeta(payload = {}) {
  metaTitle.textContent = payload.title || "-";
  metaContentType.textContent = payload.content_type || "-";
  metaDomain.textContent = payload.domain || "-";
  metaCategory.textContent = payload.category || "-";
  metaArchivePath.textContent = payload.archive_path || "未建档";
}

function relationText(relationType) {
  if (relationType === "child_of_existing") {
    return "作为子文档归档";
  }
  if (relationType === "root_document") {
    return "根文档";
  }
  return "-";
}

function updateArchiveResult(payload = {}) {
  const relation = payload.archive_relation || {};
  const archiveSaved = Boolean(payload.archive_saved);
  const path = payload.archive_path || "-";
  const archiveUrl = payload.archive_url || (payload.archive_path ? `/archives/${payload.archive_path}` : "");

  archiveStatus.textContent = archiveSaved ? "已建档" : "未建档";
  archiveRelation.textContent = relationText(relation.relation_type || "");
  archiveParent.textContent = relation.parent_title || "-";
  archiveChildren.textContent = String(Number(relation.included_children_count || 0));
  archivePath.textContent = path;

  if (archiveSaved && archiveUrl) {
    archiveOpenLink.href = archiveUrl;
    archiveOpenLink.textContent = "打开文档";
    archiveOpenLink.classList.remove("is-disabled");
  } else {
    archiveOpenLink.href = "#";
    archiveOpenLink.textContent = "暂无";
    archiveOpenLink.classList.add("is-disabled");
  }
}

function appendTranscript(baseText, chunk) {
  const cleanBase = baseText.trim();
  const cleanChunk = chunk.trim();
  if (!cleanChunk) {
    return cleanBase;
  }
  if (!cleanBase) {
    return cleanChunk;
  }
  return `${cleanBase}\n${cleanChunk}`;
}

function setRecordingState(recording) {
  isRecording = recording;
  if (recording) {
    speechBtn.textContent = "停止语音转写";
    speechBtn.classList.add("is-recording");
    return;
  }
  speechBtn.textContent = "开始语音转写";
  speechBtn.classList.remove("is-recording");
}

function initSpeechRecognition() {
  if (!SpeechRecognition) {
    speechBtn.disabled = true;
    setStatus("当前浏览器不支持语音识别，请使用新版 Chrome/Edge。", "error");
    return;
  }

  recognition = new SpeechRecognition();
  recognition.lang = "zh-CN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    setRecordingState(true);
    setStatus("正在听写，请开始说话...");
  };

  recognition.onresult = (event) => {
    let finalChunk = "";
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const text = event.results[i][0]?.transcript || "";
      if (event.results[i].isFinal) {
        finalChunk += text;
      } else {
        interim += text;
      }
    }

    if (finalChunk.trim()) {
      transcriptInput.value = appendTranscript(transcriptInput.value, finalChunk);
      updateCounter();
    }
    if (interim.trim()) {
      setStatus(`实时转写：${interim.trim()}`);
    }
  };

  recognition.onerror = (event) => {
    setRecordingState(false);
    shouldGenerateAfterSpeech = false;
    setStatus(`语音识别失败：${event.error}`, "error");
  };

  recognition.onend = () => {
    setRecordingState(false);
    if (shouldGenerateAfterSpeech && transcriptInput.value.trim()) {
      shouldGenerateAfterSpeech = false;
      setStatus("转写完成，正在自动生成文档并建档...");
      generateNote();
      return;
    }
    shouldGenerateAfterSpeech = false;
    setStatus("语音转写已结束。");
  };
}

async function generateNote() {
  const text = transcriptInput.value.trim();
  if (!text) {
    setStatus("请输入语音转写内容。", "error");
    transcriptInput.focus();
    return;
  }

  generateBtn.disabled = true;
  setStatus("文档生成中，请稍候...");

  try {
    // Always archive to guarantee a standalone document file is created.
    const autoArchive = true;
    const response = await fetch("/api/structure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        auto_archive: autoArchive,
      }),
    });

    if (!response.ok) {
      const errorPayload = await response.json().catch(() => ({}));
      throw new Error(errorPayload.error || `请求失败（${response.status}）`);
    }

    const payload = await response.json();
    let finalDocument = payload.document || "";
    if (!finalDocument && payload.archive_url) {
      const fileResp = await fetch(payload.archive_url);
      if (fileResp.ok) {
        finalDocument = await fileResp.text();
      }
    }
    documentOutput.textContent = finalDocument || "文档已生成，但正文读取失败，请点击“打开文档”查看。";
    latestTitle = payload.title || "法律文档";
    updateMeta(payload);
    updateArchiveResult(payload);
    if (payload.archive_saved && payload.archive_path) {
      const relation = payload.archive_relation || {};
      const parentTitle = relation.parent_title || "";
      const includedCount = Number(relation.included_children_count || 0);
      if (parentTitle) {
        setStatus(`已生成并归档到父文档“${parentTitle}”：${payload.archive_path}`, "success");
      } else if (includedCount > 0) {
        setStatus(`已生成并建档：${payload.archive_path}（已收纳 ${includedCount} 个子文档）`, "success");
      } else {
        setStatus(`已生成并建档：${payload.archive_path}`, "success");
      }
    } else {
      setStatus("已生成结构化法律文档。", "success");
    }
  } catch (error) {
    setStatus(`生成失败：${error.message}（请确认通过 src/web_app.py 启动服务）`, "error");
  } finally {
    generateBtn.disabled = false;
  }
}

async function copyDocument() {
  const content = documentOutput.textContent.trim();
  if (!content || content === "点击“生成法律文档”查看结果...") {
    setStatus("暂无可复制内容，请先生成文档。", "error");
    return;
  }

  try {
    await navigator.clipboard.writeText(content);
    setStatus("文档内容已复制到剪贴板。", "success");
  } catch (error) {
    setStatus(`复制失败：${error.message}`, "error");
  }
}

function downloadDocument() {
  const content = documentOutput.textContent.trim();
  if (!content || content === "点击“生成法律文档”查看结果...") {
    setStatus("暂无可下载内容，请先生成文档。", "error");
    return;
  }

  const safeName = (latestTitle || "法律文档")
    .replace(/[\\/:*?"<>|]/g, "_")
    .slice(0, 64);
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${safeName}.txt`;
  anchor.click();
  URL.revokeObjectURL(url);
  setStatus("已下载文本文档。", "success");
}

generateBtn.addEventListener("click", generateNote);
speechBtn.addEventListener("click", () => {
  if (!recognition) {
    return;
  }

  if (isRecording) {
    shouldGenerateAfterSpeech = true;
    recognition.stop();
    return;
  }
  shouldGenerateAfterSpeech = true;
  recognition.start();
});

sampleBtn.addEventListener("click", () => {
  transcriptInput.value = SAMPLE_TEXT;
  updateCounter();
  setStatus("已填充示例文本，可直接生成。");
});

clearBtn.addEventListener("click", () => {
  transcriptInput.value = "";
  documentOutput.textContent = "点击“生成法律文档”查看结果...";
  updateMeta();
  updateArchiveResult();
  updateCounter();
  setStatus("已清空。");
  transcriptInput.focus();
});

copyBtn.addEventListener("click", copyDocument);
downloadBtn.addEventListener("click", downloadDocument);
transcriptInput.addEventListener("input", updateCounter);

window.addEventListener("keydown", (event) => {
  if (event.ctrlKey && event.key === "Enter") {
    generateNote();
  }
});

updateCounter();
updateMeta();
updateArchiveResult();
initSpeechRecognition();
