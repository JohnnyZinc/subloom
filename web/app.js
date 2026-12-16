import {
  DEFAULT_USER_AGENT,
  ExtractError,
  extractFromText,
} from "./core/extractor.js";
import { ConfigError, generateConfig } from "./core/config-builder.js";

const FETCH_TIMEOUT_MS = 35000;
const HEALTH_TIMEOUT_MS = 3500;
const MAX_URLS = 30;
const MAX_RESPONSE_CHARS = 16 * 1024 * 1024;

const state = {
  transport: "detecting",
  generating: false,
  lastYaml: "",
  lastResult: null,
  toastTimer: null,
  transportReady: Promise.resolve(),
};

const dom = {};

class SourceFetchError extends Error {
  constructor(message) {
    super(message);
    this.name = "SourceFetchError";
  }
}

function timeoutController(milliseconds) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), milliseconds);
  return {
    signal: controller.signal,
    cleanup: () => window.clearTimeout(timer),
  };
}

function createElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) {
    element.className = className;
  }
  if (text !== undefined) {
    element.textContent = text;
  }
  return element;
}

function formatBytes(count) {
  if (count < 1024) {
    return `${count} B`;
  }
  if (count < 1024 * 1024) {
    return `${(count / 1024).toFixed(1)} KB`;
  }
  return `${(count / 1024 / 1024).toFixed(2)} MB`;
}

function formatHost(url) {
  return url.host || url.hostname || "未知主机";
}

function countUrlLines() {
  return dom.subscriptionUrls.value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#")).length;
}

function parseUrlEntries(raw) {
  const lines = raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#"));
  const entries = [];
  const seen = new Set();
  let duplicates = 0;

  lines.forEach((line, index) => {
    if (seen.has(line)) {
      duplicates += 1;
      return;
    }
    seen.add(line);

    let url;
    try {
      url = new URL(line);
    } catch {
      entries.push({
        id: `entry-${entries.length}`,
        lineNumber: index + 1,
        valid: false,
        host: `第 ${index + 1} 条链接`,
        error: "不是有效的 URL",
      });
      return;
    }

    if (!["http:", "https:"].includes(url.protocol)) {
      entries.push({
        id: `entry-${entries.length}`,
        lineNumber: index + 1,
        valid: false,
        host: `第 ${index + 1} 条链接`,
        error: "只支持 http 或 https 链接",
      });
      return;
    }
    if (url.username || url.password) {
      entries.push({
        id: `entry-${entries.length}`,
        lineNumber: index + 1,
        valid: false,
        host: formatHost(url),
        error: "不支持在链接中携带用户名和密码",
      });
      return;
    }

    entries.push({
      id: `entry-${entries.length}`,
      lineNumber: index + 1,
      valid: true,
      host: formatHost(url),
      url: url.href,
    });
  });

  return {
    entries,
    duplicates,
    overLimit: entries.length > MAX_URLS,
  };
}

function updateUrlCount() {
  const count = countUrlLines();
  dom.urlCount.textContent = `${count} 条链接`;
  if (state.lastYaml) {
    dom.outputSubtitle.textContent = "输入已变更，请重新生成";
  }
}

function updateUaPreview() {
  dom.uaPreview.textContent =
    dom.userAgent.value.trim() || DEFAULT_USER_AGENT;
}

function renderTransport() {
  const card = dom.transportCard;
  card.classList.remove("is-checking", "is-ready", "is-direct");

  if (state.transport === "relay") {
    card.classList.add("is-ready");
    dom.transportSymbol.textContent = "✓";
    dom.transportTitle.textContent = "同源取订代理已连接";
    dom.transportDescription.textContent =
      "订阅由同源的 /api/fetch 获取，浏览器负责解析与生成；订阅链接不会发送到本机取订服务之外的第三方。";
    return;
  }
  if (state.transport === "direct") {
    card.classList.add("is-direct");
    dom.transportSymbol.textContent = "!";
    dom.transportTitle.textContent = "浏览器直连模式";
    dom.transportDescription.textContent =
      "未检测到同源取订服务。浏览器不能自定义 User-Agent，且很多订阅有 CORS 限制；如果取订失败，请运行 python3 serve.py，再打开 http://127.0.0.1:8787/。";
    return;
  }

  card.classList.add("is-checking");
  dom.transportSymbol.textContent = "…";
  dom.transportTitle.textContent = "正在检测取订通道…";
  dom.transportDescription.textContent = "正在确认页面是否由本地取订服务提供。";
}

async function detectTransport() {
  if (!["http:", "https:"].includes(window.location.protocol)) {
    state.transport = "direct";
    renderTransport();
    return;
  }
  state.transport = "detecting";
  renderTransport();
  const request = timeoutController(HEALTH_TIMEOUT_MS);
  try {
    const response = await fetch("/api/health", {
      cache: "no-store",
      signal: request.signal,
    });
    if (response.ok) {
      const payload = await response.json();
      state.transport =
        payload?.ok && payload?.service === "subloom-fetch-proxy"
          ? "relay"
          : "direct";
    } else {
      state.transport = "direct";
    }
  } catch {
    state.transport = "direct";
  } finally {
    request.cleanup();
  }
  renderTransport();
}

async function fetchViaRelay(url, userAgent) {
  const request = timeoutController(FETCH_TIMEOUT_MS);
  let response;
  try {
    response = await fetch("/api/fetch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, userAgent }),
      cache: "no-store",
      signal: request.signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") {
      throw new SourceFetchError("取订超时");
    }
    throw new SourceFetchError("取订服务不可达，请确认 serve.py 仍在运行");
  } finally {
    request.cleanup();
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok || !payload?.ok) {
    throw new SourceFetchError(
      payload?.error || `取订服务返回 HTTP ${response.status}`,
    );
  }
  if (typeof payload.body !== "string") {
    throw new SourceFetchError("取订服务返回了无法解析的内容");
  }
  if (payload.body.length > MAX_RESPONSE_CHARS) {
    throw new SourceFetchError("订阅响应过大");
  }
  return {
    text: payload.body,
    finalHost: payload.finalHost || "",
  };
}

async function fetchDirect(url) {
  const request = timeoutController(FETCH_TIMEOUT_MS);
  let response;
  try {
    response = await fetch(url, {
      headers: { Accept: "*/*" },
      redirect: "follow",
      cache: "no-store",
      signal: request.signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") {
      throw new SourceFetchError("请求超时");
    }
    throw new SourceFetchError("浏览器直连失败，可能被 CORS 拦截");
  }

  try {
    if (!response.ok) {
      throw new SourceFetchError(`订阅站点返回 HTTP ${response.status}`);
    }
    const text = await response.text();
    if (text.length > MAX_RESPONSE_CHARS) {
      throw new SourceFetchError("订阅响应过大");
    }
    let finalHost = "";
    try {
      finalHost = new URL(response.url).hostname;
    } catch {
      finalHost = "";
    }
    return { text, finalHost };
  } catch (error) {
    if (error instanceof SourceFetchError) {
      throw error;
    }
    throw new SourceFetchError("读取订阅响应失败");
  } finally {
    request.cleanup();
  }
}

async function fetchSource(url, userAgent) {
  return state.transport === "relay"
    ? fetchViaRelay(url, userAgent)
    : fetchDirect(url);
}

function resetOutputState() {
  state.lastYaml = "";
  state.lastResult = null;
  dom.copyBtn.disabled = true;
  dom.downloadBtn.disabled = true;
  dom.outputContent.hidden = true;
  dom.outputLoading.hidden = true;
  dom.outputEmpty.hidden = false;
  dom.outputSubtitle.textContent = "等待生成";
  dom.outputMeta.textContent = "";
  dom.outputFootMeta.textContent = "";
  dom.outputCode.replaceChildren();
}

function setOutputLoading(processed, total) {
  state.lastYaml = "";
  state.lastResult = null;
  dom.copyBtn.disabled = true;
  dom.downloadBtn.disabled = true;
  dom.outputEmpty.hidden = true;
  dom.outputContent.hidden = true;
  dom.outputLoading.hidden = false;
  dom.outputSubtitle.textContent = "正在生成…";
  const percent = total > 0 ? Math.round((processed / total) * 100) : 0;
  dom.loadingBar.style.width = `${percent}%`;
  dom.loadingTitle.textContent =
    total > 0
      ? `正在读取订阅 ${Math.min(processed + 1, total)} / ${total}`
      : "正在读取订阅…";
  dom.loadingText.textContent =
    "先获取原始 YAML，再提取节点与节点域名 DNS 例外。";
}

function setOutputEmptyAfterFailure() {
  dom.outputLoading.hidden = true;
  dom.outputContent.hidden = true;
  dom.outputEmpty.hidden = false;
  dom.outputSubtitle.textContent = "生成未完成";
}

function renderCode(yaml) {
  const lines = yaml.replace(/\n$/, "").split("\n");
  const fragment = document.createDocumentFragment();
  lines.forEach((line, index) => {
    const row = document.createElement("span");
    row.className = "code-line";
    const number = createElement("span", "line-no", String(index + 1));
    number.setAttribute("aria-hidden", "true");
    const content = createElement("span", "line-text", line || " ");
    row.append(number, content);
    fragment.append(row);
  });
  dom.outputCode.replaceChildren(fragment);
}

function setOutputGenerated(result) {
  state.lastYaml = result.yaml;
  state.lastResult = result;
  dom.outputEmpty.hidden = true;
  dom.outputLoading.hidden = true;
  dom.outputContent.hidden = false;
  dom.copyBtn.disabled = false;
  dom.downloadBtn.disabled = false;
  dom.outputSubtitle.textContent = `${result.stats.sourceCount} 个来源已合并`;
  dom.outputMeta.textContent = `${result.stats.nodeCount} 个代理条目 · ${result.stats.dnsPolicyCount} 条 DNS 例外`;
  const lineCount = result.yaml.replace(/\n$/, "").split("\n").length;
  dom.outputFootMeta.textContent = `${lineCount} 行 · ${formatBytes(new Blob([result.yaml]).size)}`;
  renderCode(result.yaml);
  dom.codeView.scrollTop = 0;
  dom.codeView.scrollLeft = 0;
}

function renderSummary(stats) {
  dom.statSources.textContent = String(stats.sourceCount);
  dom.statNodes.textContent = String(stats.nodeCount);
  dom.statDns.textContent = String(stats.dnsPolicyCount);
  dom.summary.hidden = false;
}

function setGenerating(generating) {
  state.generating = generating;
  dom.generateBtn.disabled = generating;
  dom.generateBtn.classList.toggle("is-busy", generating);
  dom.generateBtn.setAttribute("aria-busy", String(generating));
  dom.generateBtnLabel.textContent = generating ? "正在生成…" : "生成配置";
  dom.clearBtn.disabled = generating;
}

function clearResultPanels() {
  dom.summary.hidden = true;
  dom.sourceList.replaceChildren();
  dom.issues.hidden = true;
  dom.issueList.replaceChildren();
  dom.issueCount.textContent = "";
}

function createSourceRow(entry) {
  const row = createElement("li", "source-row is-loading");
  row.dataset.entryId = entry.id;
  const status = createElement("span", "source-status", "");
  status.setAttribute("aria-hidden", "true");
  const body = createElement("div", "source-body");
  const host = createElement("strong", "source-host", entry.host);
  host.title = entry.host;
  const meta = createElement(
    "p",
    "source-meta",
    entry.valid ? "等待读取…" : entry.error,
  );
  body.append(host, meta);
  row.append(status, body);
  if (!entry.valid) {
    row.classList.remove("is-loading");
    row.classList.add("is-error");
    status.textContent = "!";
  }
  dom.sourceList.append(row);
  return { row, status, meta, body };
}

function markSourceLoading(rowRef, message) {
  rowRef.row.classList.remove("is-error", "is-success");
  rowRef.row.classList.add("is-loading");
  rowRef.status.textContent = "";
  rowRef.meta.textContent = message;
}

function markSourceSuccess(rowRef, extraction) {
  rowRef.row.classList.remove("is-loading", "is-error");
  rowRef.row.classList.add("is-success");
  rowRef.status.textContent = "✓";

  const parts = [`${extraction.proxies.length} 条代理`];
  if (extraction.nodeDomains.length === 0) {
    parts.push("全部为 IP 节点，无需节点域名 DNS 策略");
  } else {
    parts.push(`${extraction.nodeDomains.length} 个节点域名`);
    if (Object.keys(extraction.policy).length > 0) {
      parts.push(
        `${Object.keys(extraction.policy).length} 条专用策略，覆盖 ${extraction.coveredProxyCount} 条`,
      );
    } else {
      parts.push("无专用策略，使用默认解析器");
    }
    if (extraction.uncoveredDomains.length > 0) {
      parts.push(`${extraction.uncoveredDomains.length} 个域名走默认`);
    }
  }
  rowRef.meta.textContent = parts.join(" · ");

  const policyKeys = Object.keys(extraction.policy);
  if (policyKeys.length > 0) {
    const policyWrap = createElement("div", "source-policy");
    policyWrap.append(createElement("span", "policy-label", "DNS"));
    policyKeys.slice(0, 4).forEach((key) => {
      policyWrap.append(createElement("span", "policy-tag", key));
    });
    if (policyKeys.length > 4) {
      policyWrap.append(
        createElement("span", "policy-label", `+${policyKeys.length - 4}`),
      );
    }
    rowRef.body.append(policyWrap);
  }
}

function markSourceError(rowRef, message) {
  rowRef.row.classList.remove("is-loading", "is-success");
  rowRef.row.classList.add("is-error");
  rowRef.status.textContent = "!";
  rowRef.meta.textContent = message;
}

function renderIssues(issues) {
  dom.issueList.replaceChildren(
    ...issues.map((issue) => createElement("li", "", issue)),
  );
  dom.issueCount.textContent = `${issues.length} 条`;
  dom.issues.hidden = issues.length === 0;
}

function describeError(error, sourceLabel) {
  let message = "未知错误";
  if (error?.name === "AbortError") {
    message = "请求超时";
  } else if (
    error instanceof ExtractError ||
    error instanceof ConfigError ||
    error instanceof SourceFetchError
  ) {
    message = error.message;
  } else if (
    error instanceof TypeError ||
    /failed to fetch|load failed|networkerror/i.test(String(error?.message))
  ) {
    message = "网络请求失败，可能被 CORS 拦截";
  } else if (error instanceof Error && error.message) {
    message = error.message;
  }

  if (
    state.transport === "direct" &&
    (error instanceof ExtractError ||
      /CORS|网络请求|HTTP|直连/.test(message))
  ) {
    message += "。当前是浏览器直连模式；请运行 python3 serve.py 后重试。";
  }
  return message;
}

function showToast(message, isError = false) {
  window.clearTimeout(state.toastTimer);
  dom.toast.textContent = message;
  dom.toast.classList.toggle("is-error", isError);
  dom.toast.classList.add("is-visible");
  state.toastTimer = window.setTimeout(() => {
    dom.toast.classList.remove("is-visible");
  }, 3200);
}

async function legacyCopy(text) {
  const helper = document.createElement("textarea");
  helper.value = text;
  helper.setAttribute("readonly", "");
  helper.style.position = "fixed";
  helper.style.top = "-1000px";
  helper.style.opacity = "0";
  document.body.appendChild(helper);
  helper.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  helper.remove();
  return copied;
}

async function copyOutput() {
  if (!state.lastYaml) {
    return;
  }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(state.lastYaml);
      showToast("已复制完整配置");
      return;
    }
  } catch {
    // 某些浏览器会在权限被拒时走到 execCommand 兜底。
  }
  const copied = await legacyCopy(state.lastYaml);
  showToast(
    copied ? "已复制完整配置" : "复制失败，请手动选择配置内容",
    !copied,
  );
}

function downloadOutput() {
  if (!state.lastYaml) {
    return;
  }
  const blob = new Blob([state.lastYaml], {
    type: "text/yaml;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "subloom-config.yaml";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  showToast(`已开始下载 ${link.download}`);
}

function clearAll() {
  if (state.generating) {
    return;
  }
  dom.subscriptionUrls.value = "";
  dom.userAgent.value = DEFAULT_USER_AGENT;
  dom.uaPreview.textContent = DEFAULT_USER_AGENT;
  updateUrlCount();
  clearResultPanels();
  resetOutputState();
  dom.subscriptionUrls.focus();
}

async function handleGenerate() {
  if (state.generating) {
    return;
  }
  await state.transportReady;

  const raw = dom.subscriptionUrls.value;
  const { entries, duplicates, overLimit } = parseUrlEntries(raw);
  if (entries.length === 0) {
    showToast("请至少输入一个订阅链接", true);
    dom.subscriptionUrls.focus();
    return;
  }
  if (overLimit) {
    showToast(`一次最多处理 ${MAX_URLS} 条链接，请分批生成`, true);
    return;
  }

  setGenerating(true);
  clearResultPanels();
  resetOutputState();
  setOutputLoading(0, entries.filter((entry) => entry.valid).length);

  const userAgent =
    dom.userAgent.value.trim() || DEFAULT_USER_AGENT;
  const issues = [];
  if (duplicates > 0) {
    issues.push(`已忽略 ${duplicates} 条重复的订阅链接。`);
  }

  const rows = new Map();
  entries.forEach((entry) => {
    rows.set(entry.id, createSourceRow(entry));
  });
  entries
    .filter((entry) => !entry.valid)
    .forEach((entry) => {
      issues.push(`${entry.host}：${entry.error}，已跳过。`);
    });

  const validEntries = entries.filter((entry) => entry.valid);
  const successes = [];
  const total = validEntries.length;
  let processed = 0;

  for (const entry of validEntries) {
    const rowRef = rows.get(entry.id);
    markSourceLoading(rowRef, "正在获取原始订阅…");
    dom.loadingTitle.textContent = `正在读取订阅 ${processed + 1} / ${total}`;
    dom.loadingText.textContent = `正在获取 ${entry.host} 的原始 YAML…`;

    try {
      const fetched = await fetchSource(entry.url, userAgent);
      markSourceLoading(rowRef, "解析节点与 DNS 例外…");
      const extraction = extractFromText(fetched.text);
      markSourceSuccess(rowRef, extraction);
      successes.push({
        label: entry.host,
        extraction,
      });
      extraction.warnings.forEach((warning) => {
        issues.push(`${entry.host}：${warning}`);
      });
    } catch (error) {
      const message = describeError(error, entry.host);
      markSourceError(rowRef, message);
    }
    processed += 1;
    dom.loadingBar.style.width = `${Math.round((processed / total) * 100)}%`;
  }

  if (successes.length === 0) {
    renderIssues(issues);
    setOutputEmptyAfterFailure();
    dom.outputSubtitle.textContent = "没有成功解析的订阅";
    setGenerating(false);
    showToast("没有成功解析的订阅，请查看解析提示", true);
    return;
  }

  let result;
  try {
    result = generateConfig(successes);
  } catch (error) {
    const message = describeError(error, "");
    message.split(/\r?\n/).forEach((line) => {
      if (line.trim()) {
        issues.push(line.trim());
      }
    });
    renderIssues(issues);
    setOutputEmptyAfterFailure();
    dom.outputSubtitle.textContent = "生成未完成";
    setGenerating(false);
    showToast(
      error instanceof ConfigError ? "DNS 策略冲突，生成已中止" : "生成失败",
      true,
    );
    return;
  }

  result.warnings.forEach((warning) => issues.push(warning));
  renderIssues(issues);
  renderSummary(result.stats);
  setOutputGenerated(result);
  setGenerating(false);
  showToast(
    `已生成 ${result.stats.nodeCount} 个代理条目、${result.stats.dnsPolicyCount} 条 DNS 例外`,
  );
}

function init() {
  Object.assign(dom, {
    subscriptionUrls: document.querySelector("#subscriptionUrls"),
    urlCount: document.querySelector("#urlCount"),
    userAgent: document.querySelector("#userAgent"),
    uaPreview: document.querySelector("#uaPreview"),
    transportCard: document.querySelector("#transportCard"),
    transportSymbol: document.querySelector("#transportSymbol"),
    transportTitle: document.querySelector("#transportTitle"),
    transportDescription: document.querySelector("#transportDescription"),
    generateBtn: document.querySelector("#generateBtn"),
    generateBtnLabel: document.querySelector("#generateBtnLabel"),
    clearBtn: document.querySelector("#clearBtn"),
    summary: document.querySelector("#summary"),
    statSources: document.querySelector("#statSources"),
    statNodes: document.querySelector("#statNodes"),
    statDns: document.querySelector("#statDns"),
    sourceList: document.querySelector("#sourceList"),
    issues: document.querySelector("#issues"),
    issueCount: document.querySelector("#issueCount"),
    issueList: document.querySelector("#issueList"),
    outputSubtitle: document.querySelector("#outputSubtitle"),
    outputMeta: document.querySelector("#outputMeta"),
    outputFootMeta: document.querySelector("#outputFootMeta"),
    outputEmpty: document.querySelector("#outputEmpty"),
    outputLoading: document.querySelector("#outputLoading"),
    outputContent: document.querySelector("#outputContent"),
    loadingTitle: document.querySelector("#loadingTitle"),
    loadingText: document.querySelector("#loadingText"),
    loadingBar: document.querySelector("#loadingBar"),
    outputCode: document.querySelector("#outputCode"),
    codeView: document.querySelector("#codeView"),
    copyBtn: document.querySelector("#copyBtn"),
    downloadBtn: document.querySelector("#downloadBtn"),
    toast: document.querySelector("#toast"),
  });

  dom.generateBtn.addEventListener("click", handleGenerate);
  dom.clearBtn.addEventListener("click", clearAll);
  dom.copyBtn.addEventListener("click", copyOutput);
  dom.downloadBtn.addEventListener("click", downloadOutput);
  dom.subscriptionUrls.addEventListener("input", updateUrlCount);
  dom.userAgent.addEventListener("input", updateUaPreview);
  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Enter" &&
      (event.metaKey || event.ctrlKey) &&
      event.target === dom.subscriptionUrls
    ) {
      event.preventDefault();
      handleGenerate();
    }
  });

  updateUrlCount();
  updateUaPreview();
  state.transportReady = detectTransport();
}

init();
