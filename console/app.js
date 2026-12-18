import { api, ApiError } from "./api.js";
import {
  load as parseYaml,
  dump as dumpYaml,
  JSON_SCHEMA,
} from "./vendor/js-yaml.esm.min.mjs";
import {
  BASE_CONFIG_MODULES,
  baseConfigAllFields,
  baseConfigGetPath,
  baseConfigSetPath,
  splitBaseConfigLines,
  splitBaseConfigPortTokens,
  parseBaseConfigPolicyMap,
  serializeBaseConfigPolicyMap,
  parseBaseConfigHostsMap,
  serializeBaseConfigHostsMap,
} from "./base-config-schema.js";
import {
  RULE_DRAG_HOLD_MS,
  RULE_DRAG_SLOP_PX,
  moveRuleByInsertIndex,
  ruleDropIndicator,
  ruleDropInsertIndex,
} from "./rule-reorder.js";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const DEFAULT_UA = "clash.meta";
const DEFAULT_TEMPLATE = "{airport} · {flag}{region}";
const RENAME_TOKENS = [
  "airport",
  "name",
  "protocol",
  "flag",
  "region",
  "region_en",
  "region_code",
];
const PAGE_SIZE = 25;

const ICONS = {
  plus: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>`,
  refresh: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M20 11a8 8 0 0 0-14.4-4L4 9m0 0V4m0 5h5M4 13a8 8 0 0 0 14.4 4L20 15m0 0v5m0-5h-5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  dedupe: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="8" y="8" width="11" height="11" rx="2" stroke="currentColor" stroke-width="1.7"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="m10.7 13.5 2 2 3.5-4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  edit: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 20h4l10.5-10.5a1.8 1.8 0 0 0 0-2.5l-1.5-1.5a1.8 1.8 0 0 0-2.5 0L4 16v4Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="m13.5 6.5 4 4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`,
  trash: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 7h16M9 7V5h6v2m-8 0 1 12h8l1-12M10 11v5m4-5v5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  search: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.3" stroke="currentColor" stroke-width="1.7"/><path d="m16 16 4.2 4.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`,
  inbox: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 5h14v14H5V5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M5 13h4l1.2 2h3.6l1.2-2h4" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  nodes: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="6" cy="12" r="2.5" stroke="currentColor" stroke-width="1.7"/><circle cx="18" cy="6" r="2.5" stroke="currentColor" stroke-width="1.7"/><circle cx="18" cy="18" r="2.5" stroke="currentColor" stroke-width="1.7"/><path d="M8.2 11.1 15.7 6.9M8.2 12.9l7.5 4.2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`,
  filter: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 7h14M5 12h9M5 17h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="18" cy="12" r="2" stroke="currentColor" stroke-width="1.7"/><circle cx="15" cy="17" r="2" stroke="currentColor" stroke-width="1.7"/></svg>`,
  sliders: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 8h8M17 8h2M5 16h2M11 16h8" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="15" cy="8" r="2.2" stroke="currentColor" stroke-width="1.7"/><circle cx="9" cy="16" r="2.2" stroke="currentColor" stroke-width="1.7"/></svg>`,
  gear: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="3.1" stroke="currentColor" stroke-width="1.7"/><path d="M19.2 13.2a7.8 7.8 0 0 0 0-2.4l2-1.5-2-3.4-2.3.9a7.6 7.6 0 0 0-2-1.2L14.5 3h-4l-.4 2.6a7.6 7.6 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5a7.8 7.8 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-.9a7.6 7.6 0 0 0 2 1.2l.4 2.6h4l.4-2.6a7.6 7.6 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>`,
  upload: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 15V4m0 0L8 8m4-4 4 4M5 14v4.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  alert: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 4.5 3.8 19h16.4L12 4.5Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M12 9.5v4.4M12 16.7h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`,
  route: `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 7h14M5 12h9M5 17h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="18" cy="12" r="2" stroke="currentColor" stroke-width="1.7"/><circle cx="15" cy="17" r="2" stroke="currentColor" stroke-width="1.7"/></svg>`,
};

const REGION_FLAGS = {
  "香港": "🇭🇰",
  "台湾": "🇹🇼",
  "日本": "🇯🇵",
  "韩国": "🇰🇷",
  "新加坡": "🇸🇬",
  "美国": "🇺🇸",
  "英国": "🇬🇧",
  "法国": "🇫🇷",
  "德国": "🇩🇪",
  "荷兰": "🇳🇱",
  "加拿大": "🇨🇦",
  "澳大利亚": "🇦🇺",
  "俄罗斯": "🇷🇺",
  "土耳其": "🇹🇷",
  "印度": "🇮🇳",
  "印度尼西亚": "🇮🇩",
  "马来西亚": "🇲🇾",
  "泰国": "🇹🇭",
  "越南": "🇻🇳",
  "菲律宾": "🇵🇭",
  "哈萨克斯坦": "🇰🇿",
  "巴西": "🇧🇷",
  "意大利": "🇮🇹",
  "瑞士": "🇨🇭",
  "乌克兰": "🇺🇦",
  "阿联酋": "🇦🇪",
};

const PLACEHOLDERS = {
  "/policies": {
    eyebrow: "POLICY STUDIO",
    title: "策略与分流",
    description: "把节点编成真正可用于分流的策略与规则。这里将在后续版本接入可视化策略组与分流规则集。",
    icon: ICONS.route,
    points: [
      ["策略组", "香港节点、日本节点、美国节点等地区组", "以及自动选择、手动选择、故障转移等类型"],
      ["分流规则", "按规则集、域名、IP 与应用匹配流量", "为 AI、Google、流媒体等设置独立出口"],
      ["联动节点库", "按节点名称或地区自动归组", "随订阅刷新与节点变化保持同步"],
    ],
  },
  "/base-config": {
    eyebrow: "BASE PROFILE",
    title: "基础配置",
    description: "集中维护所有配置共用的基础运行参数、DNS、Tun 与其它 Mihomo 设置，保存为可复用的配置条目。",
    icon: ICONS.sliders,
    points: [
      ["运行参数", "mixed-port、模式、IPv6、日志级别等", "设置一次，多处复用"],
      ["DNS 策略", "公共解析器、fake-ip 与节点域名例外", "把订阅提取的 DNS 策略接入完整配置"],
      ["Tun 模式", "栈类型、自动路由与 DNS 劫持", "按客户端或使用场景保存不同方案"],
    ],
  },
  "/deliver": {
    eyebrow: "DELIVER CONFIG",
    title: "生成订阅",
    description: "把节点集合、一套策略与分流、一个基础配置组合起来，生成可直接导入客户端的订阅链接。",
    icon: ICONS.upload,
    points: [
      ["选择节点", "选用一个或多个订阅来源", "或只保留筛选后的节点集合"],
      ["绑定配置", "关联策略与分流体、基础配置条目", "生成一份完整的 Mihomo YAML"],
      ["发布订阅", "输出可自动更新的订阅地址", "为不同客户端提供不同组合"],
    ],
  },
};

const ROUTES = {
  "/home": { crumb: "概览", kind: "home" },
  "/subscriptions": { crumb: "订阅管理", kind: "subscriptions" },
  "/nodes": { crumb: "节点管理", kind: "nodes" },
  "/policies": { crumb: "策略与分流", kind: "policies" },
  "/base-config": { crumb: "基础配置", kind: "base-config" },
  "/deliver": { crumb: "生成订阅", kind: "deliver" },
  "/settings": { crumb: "设置", kind: "settings" },
};

const state = {
  user: null,
  meta: null,
  route: "/home",
  routeSeq: 0,
  subscriptions: [],
  subscriptionsLoaded: false,
  nodes: [],
  nodesLoaded: false,
  policies: [],
  policiesLoaded: false,
  policyId: null,
  policyDetail: null,
  policyRuleSets: [],
  policyTemplates: [],
  policyTab: "groups",
  policyDirty: false,
  policySaving: false,
  policyDialog: null,
  policyBusyAction: null,
  policyRuleSetQuery: "",
  policyDragKey: null,
  policyDragTarget: null,
  policyRulePress: null,
  policyTestDomain: "",
  policyTestLoading: false,
  policyTestResult: null,
  policyTestError: "",
  policyTestSignature: "",
  policyTestRequestSeq: 0,
  baseConfigs: [],
  baseConfigsLoaded: false,
  baseConfigId: null,
  baseConfigDraft: null,
  baseConfigDirty: false,
  baseConfigSaving: false,
  baseConfigCollapsed: {},
  deliveries: [],
  deliveriesLoaded: false,
  deliveryEditingId: null,
  deliveryDrawerOpen: false,
  deliverySaving: false,
  deliveryPreview: null,
  deliveryPreviewLoading: false,
  settings: null,
  settingsLoaded: false,
  settingsSaving: false,
  subscriptionSyncSaving: false,
  syncingId: null,
  syncingKind: null,
  batchSyncing: false,
  savingSubscription: false,
  editingId: null,
  nodeFilters: { query: "", airport: "all", protocol: "all", region: "all", page: 1 },
  confirmResolver: null,
  loggingOut: false,
};

const dom = {};

/* ---------- helpers ---------- */

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString("zh-CN");
}

function firstChar(value) {
  const text = String(value || "").trim();
  const chars = Array.from(text);
  return (chars[0] || "S").toUpperCase();
}

function asDate(value) {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function formatShortDate(value) {
  const date = asDate(value);
  if (!date) {
    return "—";
  }
  const pad = (number) => String(number).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatFullDate(value) {
  const date = asDate(value);
  return date ? date.toLocaleString("zh-CN", { hour12: false }) : "—";
}

function relativeTime(value) {
  const date = asDate(value);
  if (!date) {
    return "尚未同步";
  }
  const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (seconds < 60) {
    return "刚刚";
  }
  if (seconds < 3600) {
    return `${Math.floor(seconds / 60)} 分钟前`;
  }
  if (seconds < 86400) {
    return `${Math.floor(seconds / 3600)} 小时前`;
  }
  if (seconds < 86400 * 7) {
    return `${Math.floor(seconds / 86400)} 天前`;
  }
  return formatShortDate(value);
}

function formatBytes(bytes) {
  let value = Number(bytes);
  if (!Number.isFinite(value) || value < 0) {
    return "—";
  }
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  const digits = value >= 100 ? 0 : value >= 10 ? 1 : 2;
  return `${Number(value.toFixed(digits))} ${units[index]}`;
}

function formatEpochDate(seconds) {
  const date = new Date(Number(seconds) * 1000);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  const pad = (number) => String(number).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function trafficCellHtml(traffic) {
  if (!traffic) {
    return `<span class="usage-empty">未提供套餐信息</span>`;
  }
  const upload = Number(traffic.upload || 0);
  const download = Number(traffic.download || 0);
  const used = Number(traffic.used ?? upload + download);
  const total = traffic.total != null ? Number(traffic.total) : null;
  const hasTotal = total !== null && Number.isFinite(total) && total > 0;
  const ratio = hasTotal ? Math.min(1, Math.max(0, used / total)) : null;

  let expiryText = "到期时间未提供";
  let expiryTone = "";
  let expired = false;
  if (traffic.expire_at) {
    const expireDate = new Date(Number(traffic.expire_at) * 1000);
    if (!Number.isNaN(expireDate.getTime())) {
      const dateText = formatEpochDate(traffic.expire_at);
      const milliseconds = expireDate.getTime() - Date.now();
      const daysLeft = Math.ceil(milliseconds / 86400000);
      if (milliseconds <= 0) {
        expired = true;
        expiryText = `已于 ${dateText} 过期`;
        expiryTone = "is-danger";
      } else {
        expiryText = `${dateText} 到期 · 剩 ${daysLeft} 天`;
        if (daysLeft <= 7) {
          expiryTone = "is-danger";
        } else if (daysLeft <= 30) {
          expiryTone = "is-warn";
        }
      }
    }
  }

  let barTone = "";
  if (ratio !== null) {
    if (ratio >= 0.95) {
      barTone = "is-danger";
    } else if (ratio >= 0.8) {
      barTone = "is-warn";
    }
  }
  if (expired) {
    barTone = "is-danger";
  }
  const percent = ratio === null ? null : Math.round(ratio * 100);
  const title = `上传 ${formatBytes(upload)} · 下载 ${formatBytes(download)}${traffic.expire_at ? ` · ${expiryText}` : ""}`;

  return `
    <div class="usage-block" title="${esc(title)}">
      <div class="usage-line">
        <strong>${esc(formatBytes(used))}</strong>
        <span class="usage-total">${hasTotal ? `/ ${esc(formatBytes(total))}` : "已用 · 总量未提供"}</span>
        ${percent !== null ? `<span class="usage-percent">${percent}%</span>` : ""}
      </div>
      ${ratio !== null ? `<div class="usage-bar ${barTone}"><span style="width:${(ratio * 100).toFixed(1)}%"></span></div>` : ""}
      <div class="usage-sub ${expiryTone}">${esc(expiryText)}</div>
    </div>
  `;
}

function toast(message, type = "success") {
  const item = document.createElement("div");
  item.className = `toast-item${type === "error" ? " is-error" : type === "info" ? " is-info" : ""}`;
  item.textContent = message;
  dom.toastStack.append(item);
  window.setTimeout(() => {
    item.style.opacity = "0";
    item.style.transform = "translateY(7px)";
    window.setTimeout(() => item.remove(), 180);
  }, 3700);
}

function hideLoginError() {
  dom.loginError.hidden = true;
  dom.loginError.textContent = "";
}

function showLoginError(message) {
  dom.loginError.textContent = message;
  dom.loginError.hidden = false;
}

function setLoginBusy(busy) {
  dom.loginSubmit.disabled = busy;
  dom.loginSubmit.classList.toggle("is-busy", busy);
  dom.loginSubmitLabel.textContent = busy ? "正在验证…" : "进入控制台";
}

function accountHandler(error) {
  if (error instanceof ApiError && error.status === 401) {
    returnToLogin("登录已过期，请重新登录");
    return true;
  }
  return false;
}

function syncScrollLock() {
  const drawerOpen = !dom.drawerOverlay.hidden;
  const deliveryDrawerOpen = Boolean(
    dom.deliveryDrawerOverlay && !dom.deliveryDrawerOverlay.hidden,
  );
  const confirmOpen = !dom.confirmOverlay.hidden;
  const policyOpen = Boolean(dom.policyOverlay && !dom.policyOverlay.hidden);
  const sidebarOpen = dom.sidebar.classList.contains("is-open");
  document.body.classList.toggle(
    "no-scroll",
    drawerOpen || deliveryDrawerOpen || confirmOpen || policyOpen || sidebarOpen,
  );
}

/* ---------- auth & shell ---------- */

async function boot() {
  bindEvents();
  try {
    const data = await api.me();
    await enterApp(data.user);
  } catch (error) {
    showLoginView(error instanceof ApiError && error.status !== 401 ? error.message : "");
  } finally {
    dom.bootScreen.hidden = true;
  }
}

function showLoginView(message = "") {
  dom.appShell.hidden = true;
  dom.loginView.hidden = false;
  dom.pageRoot.replaceChildren();
  dom.loginPassword.value = "";
  setLoginBusy(false);
  if (message) {
    showLoginError(message);
  } else {
    hideLoginError();
  }
  window.requestAnimationFrame(() => dom.loginUsername.focus());
}

function returnToLogin(message = "") {
  state.user = null;
  state.meta = null;
  state.routeSeq += 1;
  state.subscriptions = [];
  state.subscriptionsLoaded = false;
  state.nodes = [];
  state.nodesLoaded = false;
  state.policies = [];
  state.policiesLoaded = false;
  state.policyId = null;
  state.policyDetail = null;
  state.policyRuleSets = [];
  state.policyTemplates = [];
  state.policyTab = "groups";
  state.policyDirty = false;
  state.policySaving = false;
  state.policyDialog = null;
  state.policyBusyAction = null;
  state.policyRuleSetQuery = "";
  state.policyDragKey = null;
  state.policyDragTarget = null;
  resetPolicyTestState();
  state.baseConfigs = [];
  state.baseConfigsLoaded = false;
  state.baseConfigId = null;
  state.baseConfigDraft = null;
  state.baseConfigDirty = false;
  state.baseConfigSaving = false;
  state.deliveries = [];
  state.deliveriesLoaded = false;
  state.deliveryEditingId = null;
  state.deliveryDrawerOpen = false;
  state.deliverySaving = false;
  state.deliveryPreview = null;
  state.deliveryPreviewLoading = false;
  state.settings = null;
  state.settingsLoaded = false;
  state.settingsSaving = false;
  state.subscriptionSyncSaving = false;
  state.syncingId = null;
  state.syncingKind = null;
  state.batchSyncing = false;
  state.savingSubscription = false;
  state.editingId = null;
  hideDrawer(true);
  hideDeliveryDrawer(true);
  closeConfirm(false);
  closePolicyDialog();
  closeSidebar();
  updateNavCounts();
  history.replaceState(null, "", location.pathname);
  showLoginView(message);
}

function setUserChrome(user) {
  dom.userName.textContent = user.username;
  dom.userAvatar.textContent = firstChar(user.username);
}

async function enterApp(user) {
  state.user = user;
  setUserChrome(user);
  dom.loginView.hidden = true;
  dom.appShell.hidden = false;
  hideLoginError();
  const current = getRoutePath();
  if (location.hash !== `#${current}`) {
    history.replaceState(null, "", `${location.pathname}${location.search}#${current}`);
  }
  loadMeta();
  if (current !== "/subscriptions") {
    refreshSubscriptionsCache().catch((error) => accountHandler(error));
  }
  await renderRoute();
}

async function loadMeta() {
  try {
    state.meta = await api.meta();
  } catch (error) {
    if (accountHandler(error)) {
      return;
    }
  }
}

async function refreshSubscriptionsCache() {
  const data = await api.listSubscriptions();
  state.subscriptions = data.subscriptions;
  state.subscriptionsLoaded = true;
  updateNavCounts();
  return state.subscriptions;
}

function updateNavCounts() {
  if (state.subscriptionsLoaded) {
    const subscriptionCount = state.subscriptions.length;
    dom.navSubscriptionCount.hidden = subscriptionCount === 0;
    dom.navSubscriptionCount.textContent = String(subscriptionCount);
    const nodeCount = state.nodesLoaded
      ? state.nodes.length
      : state.subscriptions.reduce((sum, item) => sum + Number(item.node_count || 0), 0);
    dom.navNodeCount.hidden = nodeCount === 0;
    dom.navNodeCount.textContent = String(nodeCount);
    return;
  }
  if (state.nodesLoaded) {
    dom.navNodeCount.hidden = state.nodes.length === 0;
    dom.navNodeCount.textContent = String(state.nodes.length);
  }
}

async function handleLoginSubmit(event) {
  event.preventDefault();
  const username = dom.loginUsername.value.trim();
  const password = dom.loginPassword.value;
  if (!username || !password) {
    showLoginError("请输入用户名和密码");
    return;
  }
  hideLoginError();
  setLoginBusy(true);
  try {
    const data = await api.login(username, password);
    await enterApp(data.user);
    toast(`欢迎回来，${data.user.username}`);
  } catch (error) {
    showLoginError(error.message || "登录失败");
    dom.loginPassword.focus();
    dom.loginPassword.select();
  } finally {
    setLoginBusy(false);
  }
}

async function handleLogout() {
  if (state.loggingOut) {
    return;
  }
  state.loggingOut = true;
  try {
    await api.logout();
  } catch {
    // 本地状态仍应退出。
  } finally {
    state.loggingOut = false;
  }
  returnToLogin();
  toast("已退出登录", "info");
}

/* ---------- routing ---------- */

function getRoutePath() {
  const raw = location.hash.replace(/^#/, "");
  return ROUTES[raw] ? raw : "/home";
}

function setActiveNav(path) {
  $$(".nav-item").forEach((item) => {
    const active = item.dataset.route === path;
    item.classList.toggle("is-active", active);
    if (active) {
      item.setAttribute("aria-current", "page");
    } else {
      item.removeAttribute("aria-current");
    }
  });
}

function renderInto(html, animate = true) {
  cancelPolicyRulePress();
  dom.pageRoot.innerHTML = html;
  if (animate) {
    dom.pageRoot.firstElementChild?.classList.add("page-enter");
  }
}

async function renderRoute() {
  if (!state.user) {
    return;
  }
  const path = getRoutePath();
  if (location.hash !== `#${path}`) {
    history.replaceState(null, "", `${location.pathname}${location.search}#${path}`);
  }
  state.route = path;
  state.routeSeq += 1;
  const seq = state.routeSeq;
  if (state.policyDialog) {
    closePolicyDialog();
  }
  hideDeliveryDrawer(true);
  const route = ROUTES[path];
  dom.topbarCrumb.textContent = route.crumb;
  setActiveNav(path);
  closeSidebar();
  window.scrollTo({ top: 0, behavior: "auto" });

  if (route.kind === "home") {
    await loadOverviewPage(seq);
    return;
  }
  if (route.kind === "subscriptions") {
    await loadSubscriptionsPage(seq);
    return;
  }
  if (route.kind === "nodes") {
    await loadNodesPage(seq);
    return;
  }
  if (route.kind === "policies") {
    await loadPoliciesPage(seq);
    return;
  }
  if (route.kind === "base-config") {
    await loadBaseConfigsPage(seq);
    return;
  }
  if (route.kind === "deliver") {
    await loadDeliveriesPage(seq);
    return;
  }
  if (route.kind === "settings") {
    await loadSettingsPage(seq);
    return;
  }
  renderPlaceholder(path);
}

function pageHeaderHtml({ eyebrow, title, description, actions = "" }) {
  return `
    <header class="page-head">
      <div>
        <p class="page-eyebrow">${esc(eyebrow)}</p>
        <h2 class="page-title">${esc(title)}</h2>
        <p class="page-desc">${esc(description)}</p>
      </div>
      ${actions ? `<div class="page-actions">${actions}</div>` : ""}
    </header>
  `;
}

function loadingHtml(title, eyebrow, description, loadingText) {
  return `
    ${pageHeaderHtml({ eyebrow, title, description })}
    <section class="card">
      <div class="loading-block">
        <span class="load-spinner" aria-hidden="true"></span>
        <span>${esc(loadingText)}</span>
      </div>
    </section>
  `;
}

function loadErrorHtml(title, message, retryAction) {
  return `
    ${pageHeaderHtml({
      eyebrow: "LOAD ERROR",
      title,
      description: "从服务端读取数据时遇到了问题。",
    })}
    <section class="card">
      <div class="empty-state">
        <span class="empty-icon is-danger" aria-hidden="true">${ICONS.alert}</span>
        <h3>无法加载数据</h3>
        <p>${esc(message || "请稍后重试。")}</p>
        <button class="btn btn-secondary" type="button" data-action="${retryAction}">
          <span class="btn-icon">${ICONS.refresh}</span>
          <span>重新加载</span>
        </button>
      </div>
    </section>
  `;
}

/* ---------- overview ---------- */

function overviewDistRowHtml(name, count, total, kind) {
  const percent = total > 0 ? (count / total) * 100 : 0;
  const width = Math.max(percent, 1.5);
  const percentText = percent > 0 && percent < 1 ? "<1%" : `${Math.round(percent)}%`;
  let label;
  if (kind === "region") {
    const flag = REGION_FLAGS[name] || (name === "其他" ? "🏳️" : "🌐");
    label = `<span class="overview-dist-flag" aria-hidden="true">${flag}</span><span class="overview-dist-name">${esc(name)}</span>`;
  } else {
    label = `<span class="proto-badge proto-${esc(protoClass(name))}">${esc(name)}</span>`;
  }
  return `
    <div class="overview-dist-row overview-dist-row-${esc(kind)}">
      <div class="overview-dist-label">${label}</div>
      <div class="overview-dist-track" aria-hidden="true">
        <span class="overview-dist-fill" style="width:${width.toFixed(1)}%"></span>
      </div>
      <div class="overview-dist-value"><strong>${formatNumber(count)}</strong><span>${percentText}</span></div>
    </div>
  `;
}

function overviewPanelEmptyHtml(text) {
  return `<div class="overview-panel-empty">${text}</div>`;
}

function overviewDeliveryItemHtml(delivery, policies, baseConfigs) {
  const policyName = policies.find((item) => item.id === Number(delivery.policy_id))?.name || `策略方案 #${delivery.policy_id}`;
  const baseName = baseConfigs.find((item) => item.id === Number(delivery.base_config_id))?.name || `基础配置 #${delivery.base_config_id}`;
  const urlId = `overviewDeliveryUrl-${delivery.id}`;
  const path = esc(delivery.path);
  const description = delivery.description || "未填写说明";
  const sourceCount = delivery.subscription_ids.length;
  return `
    <div class="overview-delivery-item">
      <div class="overview-delivery-main">
        <div class="overview-delivery-head">
          <h4>${esc(delivery.name)}</h4>
          <span class="overview-delivery-source">${formatNumber(sourceCount)} 个节点来源</span>
        </div>
        <p class="overview-delivery-desc">${esc(description)}</p>
        <div class="overview-delivery-meta">
          <span class="delivery-meta-chip">策略方案 · <strong>${esc(policyName)}</strong></span>
          <span class="delivery-meta-chip">基础配置 · <strong>${esc(baseName)}</strong></span>
        </div>
      </div>
      <div class="overview-delivery-link-row">
        <input class="text-input mono-input" id="${urlId}" type="text" readonly value="${esc(deliveryUrl(delivery))}" aria-label="「${esc(delivery.name)}」的订阅链接">
        <button class="btn btn-secondary btn-sm" type="button" data-delivery-action="copy-delivery-link" data-copy-target="${urlId}">复制链接</button>
        <a class="btn btn-secondary btn-sm" href="${path}?download=1">下载 YAML</a>
        <a class="btn btn-secondary btn-sm" href="${path}" target="_blank" rel="noopener">打开 YAML</a>
      </div>
    </div>
  `;
}

function renderOverviewPage(overview, animate = true) {
  const subscriptions = overview.subscriptions || [];
  const nodes = overview.nodes || [];
  const deliveries = overview.deliveries || [];
  const policies = overview.policies || [];
  const baseConfigs = overview.baseConfigs || [];
  const okSubscriptions = subscriptions.filter((item) => item.status === "ok").length;
  const errorSubscriptions = subscriptions.filter((item) => item.status === "error").length;
  const regions = countsBy(nodes, (node) => node.region || "其他");
  const protocols = countsBy(nodes, (node) => node.protocol || "unknown");
  const totalNodes = nodes.length;

  const airportSub = subscriptions.length
    ? errorSubscriptions
      ? `${formatNumber(okSubscriptions)} 个同步正常 · ${formatNumber(errorSubscriptions)} 个异常`
      : "已添加的订阅来源均状态正常"
    : "尚未添加订阅来源";
  const regionSub = regions.length
    ? regions.slice(0, 3).map(([name, count]) => `${name} ${formatNumber(count)}`).join(" · ")
    : "暂无地区分布数据";
  const protocolSub = protocols.length
    ? protocols.slice(0, 3).map(([name, count]) => `${name} ${formatNumber(count)}`).join(" · ")
    : "暂无协议分类数据";

  const stats = `
    <div class="stat-grid overview-stat-grid">
      ${statCard("机场总数", formatNumber(subscriptions.length), airportSub, ICONS.inbox)}
      ${statCard("节点总数", formatNumber(totalNodes), "全部订阅来源保留的可用节点", ICONS.nodes)}
      ${statCard("覆盖地区", formatNumber(regions.length), regionSub, ICONS.route)}
      ${statCard("协议种类", formatNumber(protocols.length), protocolSub, ICONS.filter)}
    </div>
  `;

  const regionRows = regions.length
    ? `<div class="overview-dist-list is-regions">${regions.map(([name, count]) => overviewDistRowHtml(name, count, totalNodes, "region")).join("")}</div>`
    : overviewPanelEmptyHtml(
        subscriptions.length
          ? "还没有可统计的节点，请到<a href=\"#/subscriptions\">订阅管理</a>同步节点。"
          : "还没有节点数据，先在<a href=\"#/subscriptions\">订阅管理</a>添加一个订阅。",
      );
  const protocolRows = protocols.length
    ? `<div class="overview-dist-list">${protocols.map(([name, count]) => overviewDistRowHtml(name, count, totalNodes, "protocol")).join("")}</div>`
    : overviewPanelEmptyHtml("同步订阅后，这里会按节点协议统计分布。");

  const deliveriesHtml = deliveries.length
    ? `<div class="overview-delivery-list">${deliveries.map((delivery) => overviewDeliveryItemHtml(delivery, policies, baseConfigs)).join("")}</div>`
    : overviewPanelEmptyHtml("还没有生成订阅链接，前往<a href=\"#/deliver\">生成订阅</a>创建第一条。");

  const head = pageHeaderHtml({
    eyebrow: "OVERVIEW",
    title: "概览",
    description: "查看已添加的机场、节点分布与生成的订阅链接。",
    actions: `<button class="btn btn-secondary" type="button" data-action="refresh-overview"><span class="btn-icon">${ICONS.refresh}</span><span>刷新概览</span></button>`,
  });

  renderInto(
    `${head}
    ${stats}
    <div class="overview-grid">
      <section class="card overview-panel overview-region-panel">
        <div class="overview-panel-head">
          <div>
            <h3>地区分布</h3>
            <p>按节点名称识别出的归属地区统计。</p>
          </div>
          <span class="overview-panel-count">${formatNumber(regions.length)} 个地区</span>
        </div>
        ${regionRows}
      </section>
      <section class="card overview-panel overview-protocol-panel">
        <div class="overview-panel-head">
          <div>
            <h3>协议分类</h3>
            <p>节点使用的代理协议分布。</p>
          </div>
          <span class="overview-panel-count">${formatNumber(protocols.length)} 种协议</span>
        </div>
        ${protocolRows}
      </section>
      <section class="card overview-panel overview-deliveries-card">
        <div class="overview-panel-head">
          <div>
            <h3>生成的订阅链接</h3>
            <p>每个条目对应一份自动更新的完整 Mihomo 配置。</p>
          </div>
          <div class="overview-panel-actions">
            <span class="overview-panel-count">${formatNumber(deliveries.length)} 条</span>
            <a class="btn btn-secondary btn-sm" href="#/deliver">管理生成订阅</a>
          </div>
        </div>
        ${deliveriesHtml}
      </section>
    </div>`,
    animate,
  );
}

async function loadOverviewPage(seq) {
  renderInto(
    loadingHtml(
      "概览",
      "OVERVIEW",
      "查看已添加的机场、节点分布与生成的订阅链接。",
      "正在读取概览数据…",
    ),
    false,
  );
  try {
    const [subscriptionsData, nodesData, deliveriesData, policiesData, baseData] =
      await Promise.all([
        api.listSubscriptions(),
        api.listNodes(),
        api.listDeliveries(),
        api.listPolicies(),
        api.listBaseConfigs(),
      ]);
    if (seq !== state.routeSeq) {
      return;
    }
    const overview = {
      subscriptions: subscriptionsData.subscriptions || [],
      nodes: nodesData.nodes || [],
      deliveries: deliveriesData.deliveries || [],
      policies: policiesData.policies || [],
      baseConfigs: baseData.base_configs || [],
    };
    state.subscriptions = overview.subscriptions;
    state.subscriptionsLoaded = true;
    state.nodes = overview.nodes;
    state.nodesLoaded = true;
    updateNavCounts();
    renderOverviewPage(overview, true);
  } catch (error) {
    if (seq !== state.routeSeq) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    renderInto(loadErrorHtml("概览", error.message, "retry-overview"), true);
  }
}

/* ---------- service settings ---------- */

function applyProxyInfoToMeta(proxy) {
  if (!proxy) {
    return;
  }
  state.meta = state.meta || {};
  state.meta.fetch_proxy_configured = proxy.configured;
  state.meta.fetch_proxy_source = proxy.source;
}

function settingsProxySourceText(proxy) {
  if (!proxy?.configured) {
    return "当前没有可用的订阅抓取代理。保存后立即生效；未配置时勾选“经代理获取订阅”的订阅会同步失败。";
  }
  if (proxy.source === "saved") {
    return "当前生效：页面保存的网络代理。";
  }
  if (proxy.source === "explicit") {
    return "当前生效：启动参数或环境变量提供的代理。在页面保存一个地址会覆盖它；清空页面地址则回退到启动参数/系统代理。";
  }
  if (proxy.source === "system") {
    return "当前生效：系统代理。在页面保存一个地址会覆盖它；清空页面地址则回退到系统代理。";
  }
  return "";
}

function settingsAccountCardHtml() {
  const username = state.user?.username || "";
  return `
    <section class="card settings-card">
      <div class="settings-card-head">
        <span class="settings-card-icon" aria-hidden="true">${ICONS.edit}</span>
        <div>
          <p class="eyebrow">ACCOUNT SECURITY</p>
          <h3>管理员账号</h3>
          <p>在页面内修改登录用户名或密码；保存前需要验证当前密码。保存成功后其他登录会话会被注销。</p>
        </div>
        <span class="tag is-on">当前用户 ${esc(username)}</span>
      </div>
      <form class="settings-form" id="accountSettingsForm" data-settings-form="account" novalidate>
        <div class="settings-fields-grid">
          <div class="form-field">
            <label class="field-label" for="accountUsername">新用户名</label>
            <input class="text-input" id="accountUsername" name="username" type="text" required maxlength="64" autocomplete="username" value="${esc(username)}">
            <p class="field-help">不能为空，最多 64 个字符；用户名不区分大小写，不能与现有账号重复。</p>
          </div>
          <div class="form-field">
            <label class="field-label" for="accountCurrentPassword">当前密码 <em>必填</em></label>
            <input class="text-input" id="accountCurrentPassword" name="current_password" type="password" required autocomplete="current-password" placeholder="验证当前登录密码">
            <p class="field-help">为了防止他人借已登录的会话修改账号，修改用户名或密码都需要输入当前密码。</p>
          </div>
          <div class="form-field">
            <label class="field-label" for="accountNewPassword">新密码</label>
            <input class="text-input" id="accountNewPassword" name="new_password" type="password" minlength="8" maxlength="512" autocomplete="new-password" placeholder="留空则不修改密码">
            <p class="field-help">至少 8 个字符；留空时只保存用户名更改。</p>
          </div>
          <div class="form-field">
            <label class="field-label" for="accountConfirmPassword">确认新密码</label>
            <input class="text-input" id="accountConfirmPassword" name="confirm_password" type="password" autocomplete="new-password" placeholder="再次输入新密码">
            <p class="field-help">两次输入必须一致。</p>
          </div>
        </div>
        <div class="form-error" id="accountSettingsError" role="alert" hidden></div>
        <div class="settings-form-foot">
          <p class="field-help">密码只以 PBKDF2 哈希保存在本机数据库中，不会写入浏览器日志或订阅配置。</p>
          <button class="btn btn-primary" type="submit">保存账号更改</button>
        </div>
      </form>
    </section>
  `;
}

function settingsProxyCardHtml() {
  const proxy = state.settings?.proxy || { configured: false, source: null, saved_url: "" };
  return `
    <section class="card settings-card">
      <div class="settings-card-head">
        <span class="settings-card-icon" aria-hidden="true">${ICONS.route}</span>
        <div>
          <p class="eyebrow">OUTBOUND PROXY</p>
          <h3>网络代理</h3>
          <p>给“经代理获取订阅”的订阅添加一个 HTTP(S) 出站代理，也会用于规则集目录自动更新。保存后无需重启服务，下一次同步立即生效。</p>
        </div>
        <span class="tag ${proxy.configured ? "is-on" : "is-off"}">${proxy.configured ? "已配置" : "未配置"}</span>
      </div>
      <form class="settings-form" id="proxySettingsForm" data-settings-form="proxy" novalidate>
        <div class="form-field">
          <label class="field-label" for="settingsProxyUrl">HTTP(S) 代理地址</label>
          <input class="text-input mono-input" id="settingsProxyUrl" name="fetch_proxy_url" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(proxy.saved_url || "")}" placeholder="http://192.168.31.40:7890">
          <p class="field-help">例如 Clash/Mihomo 的混合端口 <code>http://192.168.31.40:7890</code>。只支持 <code>http://</code> 或 <code>https://</code> 地址；保存空值会清除页面代理，并回退到启动参数或系统代理。地址必须从服务所在网络可达，容器部署时不要填写容器内部的 127.0.0.1。</p>
          <p class="field-help settings-proxy-current">${esc(settingsProxySourceText(proxy))}</p>
        </div>
        <div class="form-error" id="proxySettingsError" role="alert" hidden></div>
        <div class="settings-form-foot">
          <p class="field-help">保存后可回到订阅管理，勾选对应订阅的“经代理获取订阅”并同步验证。</p>
          <button class="btn btn-primary" type="submit">保存代理设置</button>
        </div>
      </form>
    </section>
  `;
}

function renderSettingsPage(animate = true) {
  const head = pageHeaderHtml({
    eyebrow: "SERVICE SETTINGS",
    title: "设置",
    description: "管理管理员账号和订阅抓取使用的网络代理。添加订阅时默认开启节点去重；订阅的自动更新频率在“订阅管理”页面设置。",
    actions: `<a class="btn btn-secondary" href="#/subscriptions"><span class="btn-icon">${ICONS.refresh}</span><span>订阅与定时更新</span></a>`,
  });
  if (!state.settings) {
    renderInto(`${head}<section class="card"><div class="loading-block"><span class="load-spinner" aria-hidden="true"></span><span>正在读取设置…</span></div></section>`, animate);
    return;
  }
  renderInto(`${head}<div class="settings-grid">${settingsAccountCardHtml()}${settingsProxyCardHtml()}</div>`, animate);
}

async function loadSettingsPage(seq) {
  renderInto(
    loadingHtml(
      "设置",
      "SERVICE SETTINGS",
      "管理管理员账号和订阅抓取使用的网络代理。",
      "正在读取设置…",
    ),
    false,
  );
  try {
    const data = await api.getSettings();
    if (seq !== state.routeSeq) {
      return;
    }
    state.settings = data.settings;
    state.settingsLoaded = true;
    applyProxyInfoToMeta(data.settings?.proxy);
    renderSettingsPage(true);
  } catch (error) {
    if (accountHandler(error) || seq !== state.routeSeq) {
      return;
    }
    renderInto(loadErrorHtml("设置", error.message || "读取设置失败", "retry-settings"), false);
  }
}

function showSettingsFormError(id, message) {
  const box = document.getElementById(id);
  if (!box) {
    return;
  }
  box.textContent = message;
  box.hidden = !message;
}

function setSettingsFormBusy(form, busy) {
  const button = form?.querySelector('button[type="submit"]');
  if (!button) {
    return;
  }
  if (!button.dataset.idleLabel) {
    button.dataset.idleLabel = button.textContent.trim();
  }
  button.disabled = busy;
  button.textContent = busy ? "保存中…" : button.dataset.idleLabel;
}

async function handleSettingsSubmit(event) {
  const form = event.target.closest?.("[data-settings-form]");
  if (!form) {
    return;
  }
  event.preventDefault();
  const type = form.dataset.settingsForm;
  if (type === "account") {
    const username = form.querySelector("#accountUsername")?.value.trim() || "";
    const currentPassword = form.querySelector("#accountCurrentPassword")?.value || "";
    const newPassword = form.querySelector("#accountNewPassword")?.value || "";
    const confirmPassword = form.querySelector("#accountConfirmPassword")?.value || "";
    const errorId = "accountSettingsError";
    if (!username) {
      showSettingsFormError(errorId, "请输入用户名");
      return;
    }
    if (!currentPassword) {
      showSettingsFormError(errorId, "请输入当前密码");
      return;
    }
    if (newPassword && newPassword !== confirmPassword) {
      showSettingsFormError(errorId, "两次输入的新密码不一致");
      return;
    }
    if (username === (state.user?.username || "") && !newPassword) {
      showSettingsFormError(errorId, "请修改用户名或输入新密码");
      return;
    }
    showSettingsFormError(errorId, "");
    setSettingsFormBusy(form, true);
    try {
      const data = await api.updateAccount({
        username,
        current_password: currentPassword,
        new_password: newPassword,
      });
      state.user = data.user;
      setUserChrome(data.user);
      form.querySelector("#accountUsername").value = data.user.username;
      form.querySelector("#accountCurrentPassword").value = "";
      form.querySelector("#accountNewPassword").value = "";
      form.querySelector("#accountConfirmPassword").value = "";
      toast("账号信息已更新，其他登录会话已失效");
      renderSettingsPage(false);
    } catch (error) {
      if (!accountHandler(error)) {
        showSettingsFormError(errorId, error.message || "保存账号更改失败");
      }
    } finally {
      setSettingsFormBusy(form, false);
    }
    return;
  }
  if (type === "proxy") {
    const input = form.querySelector("#settingsProxyUrl");
    const value = String(input?.value || "").trim();
    const errorId = "proxySettingsError";
    showSettingsFormError(errorId, "");
    setSettingsFormBusy(form, true);
    try {
      const data = await api.updateProxy({ fetch_proxy_url: value });
      state.settings = { ...(state.settings || {}), proxy: data.proxy };
      applyProxyInfoToMeta(data.proxy);
      toast(value ? "网络代理已保存，下一次同步立即生效" : "已清除页面保存的网络代理");
      renderSettingsPage(false);
    } catch (error) {
      if (!accountHandler(error)) {
        showSettingsFormError(errorId, error.message || "保存网络代理失败");
      }
    } finally {
      setSettingsFormBusy(form, false);
    }
  }
}

/* ---------- base configs ---------- */

function baseConfigCurrent() {
  if (state.baseConfigDraft) {
    return state.baseConfigDraft;
  }
  return state.baseConfigs.find((item) => item.id === state.baseConfigId) || null;
}

function baseConfigCheckboxHtml(field, config) {
  const id = baseConfigFieldId(field);
  const value = Boolean(baseConfigGetPath(config.config, field.path));
  return `
    <div class="base-config-field base-config-field-check">
      <label class="policy-check-row base-config-check" for="${id}">
        <input id="${id}" type="checkbox" data-base-path="${esc(field.path)}" ${value ? "checked" : ""}>
        <span>
          <strong>${esc(field.label)}</strong>
          <small><code>${esc(field.yaml)}</code>${field.help ? ` · ${esc(field.help)}` : ""}</small>
        </span>
      </label>
    </div>
  `;
}

function baseConfigFieldHtml(field, config) {
  if (field.kind === "checkbox") {
    return baseConfigCheckboxHtml(field, config);
  }
  const id = baseConfigFieldId(field);
  const value = baseConfigGetPath(config.config, field.path);
  const label = `<label class="field-label" for="${id}">${esc(field.label)} <code>${esc(field.yaml)}</code></label>`;
  const placeholder = field.placeholder ? ` placeholder="${esc(field.placeholder)}"` : "";
  const wide = field.wide ? " is-wide" : "";
  let control = "";

  if (field.kind === "select") {
    const selected = String(value ?? "");
    control = `<select class="filter-control" id="${id}" data-base-path="${esc(field.path)}">${field.options
      .map(([optionValue, optionLabel]) => {
        const rawValue = String(optionValue);
        return `<option value="${esc(rawValue)}" ${selected === rawValue ? "selected" : ""}>${esc(optionLabel)}</option>`;
      })
      .join("")}</select>`;
  } else if (field.kind === "number") {
    const numericValue = value === null || value === undefined ? "" : String(value);
    const min = field.min !== undefined ? ` min="${field.min}"` : "";
    const max = field.max !== undefined ? ` max="${field.max}"` : "";
    control = `<input class="text-input" id="${id}" data-base-path="${esc(field.path)}" type="number" step="1"${min}${max} value="${esc(numericValue)}"${placeholder} autocomplete="off">`;
  } else if (["lines", "policy", "hosts", "textarea"].includes(field.kind)) {
    let content = "";
    if (field.kind === "lines") {
      content = (Array.isArray(value) ? value : []).join("\n");
    } else if (field.kind === "policy") {
      content = serializeBaseConfigPolicyMap(value);
    } else if (field.kind === "hosts") {
      content = serializeBaseConfigHostsMap(value);
    } else {
      content = String(value ?? "");
    }
    control = `<textarea class="text-input policy-textarea base-config-textarea mono-input" id="${id}" data-base-path="${esc(field.path)}" rows="${field.rows || 3}"${placeholder} spellcheck="false">${esc(content)}</textarea>`;
  } else if (field.kind === "ports") {
    const content = (Array.isArray(value) ? value : []).join(", ");
    control = `<input class="text-input mono-input" id="${id}" data-base-path="${esc(field.path)}" type="text" value="${esc(content)}"${placeholder} autocomplete="off" spellcheck="false">`;
  } else if (field.kind === "yaml") {
    const fallback = field.expected === "array" ? [] : {};
    let content = "";
    try {
      content = dumpYaml(value === undefined ? fallback : value, {
        lineWidth: -1,
        noRefs: true,
        sortKeys: false,
      }).trimEnd();
    } catch {
      content = "";
    }
    control = `<textarea class="text-input policy-textarea base-config-textarea mono-input" id="${id}" data-base-path="${esc(field.path)}" rows="${field.rows || 5}"${placeholder} spellcheck="false">${esc(content)}</textarea>`;
  } else {
    control = `<input class="text-input" id="${id}" data-base-path="${esc(field.path)}" type="text" value="${esc(value ?? "")}"${placeholder} autocomplete="off" spellcheck="false">`;
  }

  return `
    <div class="base-config-field${wide}">
      ${label}
      ${control}
      ${field.help ? `<p class="field-help">${esc(field.help)}</p>` : ""}
    </div>
  `;
}

function baseConfigModuleCollapsed(module, config) {
  const stored = state.baseConfigCollapsed?.[module.key];
  if (module.enablePath) {
    if (!baseConfigGetPath(config.config, module.enablePath)) {
      return true;
    }
    return stored === true;
  }
  if (stored === true || stored === false) {
    return stored;
  }
  return Boolean(module.defaultCollapsed);
}

function baseConfigModuleHtml(module, config, index) {
  const enabled = module.enablePath
    ? Boolean(baseConfigGetPath(config.config, module.enablePath))
    : true;
  const collapsed = baseConfigModuleCollapsed(module, config);
  const bodyId = `baseConfigModuleBody-${module.key}`;
  const hidden = !enabled || collapsed;
  const groups = (module.groups || [])
    .map(
      (group) => `
        <div class="base-config-group">
          ${group.title ? `<h4 class="base-config-group-title">${esc(group.title)}</h4>` : ""}
          <div class="base-config-fields-grid">
            ${(group.fields || []).map((field) => baseConfigFieldHtml(field, config)).join("")}
          </div>
        </div>
      `,
    )
    .join("");
  return `
    <section class="policy-edit-section base-config-section ${enabled ? "" : "is-disabled"}" data-base-module="${esc(module.key)}" id="baseConfigModule-${esc(module.key)}">
      <div class="policy-edit-section-head base-config-module-head">
        <span class="policy-edit-number">${String(index + 1).padStart(2, "0")}</span>
        <div class="policy-edit-section-title">
          <h3>${esc(module.title)}</h3>
          <p>${esc(module.description)}</p>
        </div>
        <div class="base-config-module-actions">
          ${
            module.enablePath
              ? `<label class="base-config-module-enable" for="baseConfigEnable-${esc(module.key)}"><input id="baseConfigEnable-${esc(module.key)}" type="checkbox" data-module-enable="${esc(module.key)}" data-base-path="${esc(module.enablePath)}" ${enabled ? "checked" : ""}><span>${esc(module.enableLabel || "启用")}</span></label>`
              : ""
          }
          <button class="base-config-collapse-btn" type="button" data-base-module-toggle="${esc(module.key)}" aria-expanded="${collapsed ? "false" : "true"}" aria-controls="${esc(bodyId)}" ${module.enablePath && !enabled ? "hidden" : ""}>
            <span class="base-config-collapse-text">${collapsed ? "展开" : "收起"}</span>
            <span class="base-config-chevron" aria-hidden="true">${collapsed ? "＋" : "－"}</span>
          </button>
        </div>
      </div>
      <div class="policy-edit-section-body base-config-module-body" id="${esc(bodyId)}" ${hidden ? "hidden" : ""}>
        ${groups}
      </div>
    </section>
  `;
}

function baseConfigPageHtml(config) {
  const modules = BASE_CONFIG_MODULES
    .map((module, index) => baseConfigModuleHtml(module, config, index))
    .join("");
  return `
    <form class="base-config-form" id="baseConfigForm" data-base-config-form novalidate>
      <section class="policy-edit-section base-config-section base-config-meta-section">
        <div class="policy-edit-section-head">
          <span class="policy-edit-number">00</span>
          <div class="policy-edit-section-title">
            <h3>基础信息</h3>
            <p>命名和说明这个基础配置条目，便于生成订阅时选择。</p>
          </div>
        </div>
        <div class="policy-edit-section-body">
          <div class="policy-form-grid">
            <label class="field-label" for="baseConfigName">基础配置名称</label>
            <label class="field-label" for="baseConfigDescription">说明（可选）</label>
            <input class="text-input" id="baseConfigName" type="text" maxlength="80" required value="${esc(config.name)}" placeholder="例如：桌面 TUN 配置" autocomplete="off">
            <input class="text-input" id="baseConfigDescription" type="text" maxlength="500" value="${esc(config.description || "")}" placeholder="用途或适用场景">
          </div>
        </div>
      </section>
      ${modules}
      <p class="field-help">基础配置负责 Mihomo 顶层运行字段；proxies、proxy-groups、rule-providers 和 rules 由节点与策略模块组合生成。高级入站里的 YAML 文本按安全加载方式解析。</p>
    </form>
  `;
}

function baseConfigToolbarHtml(config) {
  const dirty = state.baseConfigDirty;
  const isDraft = Boolean(state.baseConfigDraft);
  return `
    <section class="card policy-toolbar">
      <div class="policy-toolbar-main">
        <div class="policy-select-row">
          <button class="btn btn-secondary btn-sm" type="button" data-base-action="back-to-base-configs" ${state.baseConfigSaving ? "disabled" : ""}>← 返回配置列表</button>
          <span class="base-config-save-state policy-save-state ${dirty ? "is-dirty" : ""}">${state.baseConfigSaving ? "正在保存…" : dirty ? "未保存更改" : "已保存"}</span>
        </div>
        <h3 class="policy-editor-name">${esc(config.name || "新基础配置")}</h3>
        <p class="policy-desc">${esc(config.description || "一个可复用的基础配置条目。")}</p>
      </div>
      <div class="policy-toolbar-actions">
        <button class="btn btn-secondary btn-sm" type="button" data-base-action="delete-base-config" ${state.baseConfigSaving ? "disabled" : ""}>${isDraft ? "放弃新建" : "删除配置"}</button>
        <button class="btn btn-primary btn-sm" type="button" data-base-action="save-base-config" ${!dirty || state.baseConfigSaving ? "disabled" : ""}>${state.baseConfigSaving ? "保存中…" : isDraft ? "创建并保存" : "保存更改"}</button>
      </div>
    </section>
  `;
}

function renderBaseConfigsPage(animate = true) {
  const head = pageHeaderHtml({
    eyebrow: "BASE PROFILE",
    title: "基础配置",
    description:
      "集中维护 Mihomo 顶层字段：常规运行、认证、DNS、Tun、Sniffer、控制器与高级扩展。点击条目进入编辑；保存后返回列表，可在生成订阅时复用。",
    actions: state.baseConfigId || state.baseConfigDraft
      ? ""
      : `<button class="btn btn-primary" type="button" data-base-action="add-base-config"><span class="btn-icon">${ICONS.plus}</span><span>新建基础配置</span></button>`,
  });
  const editing = Boolean(state.baseConfigId || state.baseConfigDraft);
  if (!editing) {
    if (!state.baseConfigs.length) {
      renderInto(
        `${head}<section class="card"><div class="empty-state"><span class="empty-icon" aria-hidden="true">${ICONS.sliders}</span><h3>还没有基础配置</h3><p>新建一个基础配置条目，维护端口、DNS、Tun、Sniffer 与其它顶层参数；保存后会显示在配置列表中。</p><button class="btn btn-primary" type="button" data-base-action="add-base-config"><span class="btn-icon">${ICONS.plus}</span><span>新建基础配置</span></button></div></section>`,
        animate,
      );
      return;
    }
    const rows = state.baseConfigs
      .map(
        (item) => `
          <button class="profile-row profile-row-button" type="button" data-base-action="open-base-config" data-id="${item.id}" aria-label="编辑基础配置 ${esc(item.name)}">
            <span class="profile-row-main">
              <span class="profile-row-heading">
                <span class="profile-row-icon" aria-hidden="true">${ICONS.sliders}</span>
                <span class="profile-row-copy">
                  <span class="profile-row-title">${esc(item.name)}</span>
                  <span class="profile-row-meta">
                    <span class="tag is-on">基础配置</span>
                    <span title="${esc(formatFullDate(item.updated_at))}">更新于 ${esc(relativeTime(item.updated_at))}</span>
                  </span>
                </span>
              </span>
              <span class="profile-row-desc">${esc(item.description || "未填写配置说明。")}</span>
            </span>
            <span class="profile-row-open">打开编辑 ${ICONS.edit}</span>
          </button>
        `,
      )
      .join("");
    renderInto(
      `${head}<section class="card profile-panel"><div class="profile-panel-head"><div><h3>已保存的基础配置</h3><p>点击任意条目进入编辑；可调整全部 Mihomo 顶层字段。</p></div><span class="table-card-count">${formatNumber(state.baseConfigs.length)} 个配置</span></div><div class="profile-list">${rows}</div></section>`,
      animate,
    );
    return;
  }
  const config = baseConfigCurrent();
  if (!config) {
    renderInto(
      `${head}<section class="card"><div class="empty-state"><span class="empty-icon" aria-hidden="true">${ICONS.sliders}</span><h3>还没有基础配置</h3><p>新建一个基础配置条目，维护端口、DNS、Tun、Sniffer 与其它顶层参数。</p><button class="btn btn-primary" type="button" data-base-action="add-base-config"><span class="btn-icon">${ICONS.plus}</span><span>新建基础配置</span></button></div></section>`,
      animate,
    );
    return;
  }
  renderInto(`${head}${baseConfigToolbarHtml(config)}${baseConfigPageHtml(config)}`, animate);
}

async function loadBaseConfigsPage(seq) {
  if (!state.baseConfigsLoaded) {
    renderInto(
      loadingHtml(
        "基础配置",
        "BASE PROFILE",
        "维护可复用的 Mihomo 顶层运行字段与扩展配置。",
        "正在读取基础配置…",
      ),
      false,
    );
  }
  try {
    const data = await api.listBaseConfigs();
    if (seq !== state.routeSeq) {
      return;
    }
    state.baseConfigs = data.base_configs || [];
    state.baseConfigsLoaded = true;
    state.baseConfigCollapsed = {};
    state.baseConfigId = null;
    state.baseConfigDraft = null;
    state.baseConfigDirty = false;
    state.baseConfigSaving = false;
    renderBaseConfigsPage(false);
  } catch (error) {
    if (seq !== state.routeSeq) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    renderInto(loadErrorHtml("基础配置", error.message, "retry-base-configs"), true);
  }
}

function markBaseConfigDirty() {
  state.baseConfigDirty = true;
  const status = document.querySelector(".base-config-save-state");
  if (status) {
    status.textContent = "未保存更改";
    status.classList.add("is-dirty");
  }
  const save = document.querySelector('[data-base-action="save-base-config"]');
  if (save) {
    save.disabled = state.baseConfigSaving;
  }
}

function baseConfigFieldId(field) {
  return `baseField_${field.path.replace(/[^A-Za-z0-9]/g, "_")}`;
}

function baseConfigReadField(field, control) {
  if (field.kind === "checkbox") {
    return control.checked;
  }
  if (field.kind === "number") {
    const raw = control.value.trim();
    if (raw === "") {
      return undefined;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || !Number.isInteger(parsed)) {
      throw new Error(`${field.label}必须是整数`);
    }
    return parsed;
  }
  if (field.kind === "lines") {
    return splitBaseConfigLines(control.value);
  }
  if (field.kind === "ports") {
    return splitBaseConfigPortTokens(control.value);
  }
  if (field.kind === "policy") {
    return parseBaseConfigPolicyMap(control.value);
  }
  if (field.kind === "hosts") {
    return parseBaseConfigHostsMap(control.value);
  }
  if (field.kind === "yaml") {
    const raw = control.value.trim();
    const fallback = field.expected === "array" ? [] : {};
    if (!raw) {
      return fallback;
    }
    let parsed;
    try {
      parsed = parseYaml(raw, { schema: JSON_SCHEMA });
    } catch (error) {
      throw new Error(`${field.label} YAML 解析失败：${error.reason || error.message}`);
    }
    if (field.expected === "array") {
      if (!Array.isArray(parsed)) {
        throw new Error(`${field.label}必须是 YAML 数组`);
      }
      return parsed;
    }
    if (field.expected === "object") {
      if (parsed === null) {
        return {};
      }
      if (typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error(`${field.label}必须是 YAML 对象`);
      }
      return parsed;
    }
    return parsed;
  }
  if (field.kind === "select") {
    return control.value;
  }
  return control.value.trim();
}

function readBaseConfigForm() {
  const form = document.getElementById("baseConfigForm");
  if (!form) {
    return { name: "", description: "", config: {} };
  }
  const controls = new Map(
    $$("[data-base-path]", form).map((control) => [control.dataset.basePath, control]),
  );
  const config = {};
  for (const field of baseConfigAllFields()) {
    const control = controls.get(field.path);
    if (!control) {
      continue;
    }
    baseConfigSetPath(config, field.path, baseConfigReadField(field, control));
  }
  return {
    name: String(document.getElementById("baseConfigName")?.value || "").trim(),
    description: String(document.getElementById("baseConfigDescription")?.value || "").trim(),
    config,
  };
}

function baseConfigSetModuleDom(section, collapsed) {
  const body = section?.querySelector(".base-config-module-body");
  const button = section?.querySelector("[data-base-module-toggle]");
  if (body) {
    body.hidden = collapsed;
  }
  if (button) {
    button.setAttribute("aria-expanded", collapsed ? "false" : "true");
    const text = button.querySelector(".base-config-collapse-text");
    if (text) {
      text.textContent = collapsed ? "展开" : "收起";
    }
    const chevron = button.querySelector(".base-config-chevron");
    if (chevron) {
      chevron.textContent = collapsed ? "＋" : "－";
    }
  }
}

function toggleBaseConfigModule(button) {
  const section = button.closest("[data-base-module]");
  const key = section?.dataset.baseModule;
  const body = section?.querySelector(".base-config-module-body");
  if (!key || !body) {
    return;
  }
  const collapsed = !body.hidden;
  state.baseConfigCollapsed = state.baseConfigCollapsed || {};
  state.baseConfigCollapsed[key] = collapsed;
  baseConfigSetModuleDom(section, collapsed);
}

function syncBaseConfigModuleEnabled(input) {
  const section = input.closest("[data-base-module]");
  const key = input.dataset.moduleEnable;
  const enabled = Boolean(input.checked);
  if (!section || !key) {
    return;
  }
  state.baseConfigCollapsed = state.baseConfigCollapsed || {};
  state.baseConfigCollapsed[key] = !enabled;
  section.classList.toggle("is-disabled", !enabled);
  baseConfigSetModuleDom(section, !enabled);
  const button = section.querySelector("[data-base-module-toggle]");
  if (button) {
    button.hidden = !enabled;
  }
}

function openBaseConfigEditor(id) {
  const numeric = Number(id);
  if (!numeric || !state.baseConfigs.some((item) => item.id === numeric)) {
    return;
  }
  state.baseConfigId = numeric;
  state.baseConfigDraft = null;
  state.baseConfigDirty = false;
  state.baseConfigCollapsed = {};
  renderBaseConfigsPage(false);
}

async function backToBaseConfigList() {
  if (state.baseConfigDirty) {
    const confirmed = await showConfirm({
      title: "返回配置列表？",
      message: "当前基础配置有未保存的更改，返回后这些修改会丢失。",
      confirmLabel: "放弃更改并返回",
      danger: true,
    });
    if (!confirmed) {
      return;
    }
  }
  state.baseConfigId = null;
  state.baseConfigDraft = null;
  state.baseConfigDirty = false;
  state.baseConfigCollapsed = {};
  await loadBaseConfigsPage(state.routeSeq);
}

async function addBaseConfig() {
  try {
    const data = await api.getDefaultBaseConfig();
    const used = new Set(state.baseConfigs.map((item) => item.name.toLowerCase()));
    let name = "新基础配置";
    let suffix = 2;
    while (used.has(name.toLowerCase())) {
      name = `新基础配置 ${suffix}`;
      suffix += 1;
    }
    state.baseConfigDraft = {
      id: null,
      name,
      description: "",
      config: data.config,
      created_at: null,
      updated_at: null,
    };
    state.baseConfigId = null;
    state.baseConfigDirty = true;
    state.baseConfigCollapsed = {};
    renderBaseConfigsPage(false);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "无法准备新的基础配置", "error");
    }
  }
}

async function deleteBaseConfig() {
  const config = baseConfigCurrent();
  if (!config) {
    return;
  }
  if (state.baseConfigDraft) {
    const discard = await showConfirm({
      title: "放弃新建基础配置？",
      message: "当前基础配置还没有创建条目，放弃后尚未保存的草稿会丢失。",
      confirmLabel: "放弃新建",
      danger: true,
    });
    if (!discard) {
      return;
    }
    state.baseConfigDraft = null;
    state.baseConfigId = null;
    state.baseConfigDirty = false;
    state.baseConfigCollapsed = {};
    await loadBaseConfigsPage(state.routeSeq);
    return;
  }
  const confirmed = await showConfirm({
    title: `删除基础配置「${config.name}」？`,
    message: state.baseConfigDirty
      ? "这个基础配置会被永久删除；当前未保存的修改也会丢失。节点、策略方案和规则集不受影响。"
      : "只删除这一条基础配置，节点、策略方案和规则集不受影响。",
    confirmLabel: "删除基础配置",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  try {
    await api.deleteBaseConfig(config.id);
    state.baseConfigs = state.baseConfigs.filter((item) => item.id !== config.id);
    state.baseConfigId = null;
    state.baseConfigDraft = null;
    state.baseConfigDirty = false;
    state.baseConfigCollapsed = {};
    toast(`已删除基础配置「${config.name}」`);
    await loadBaseConfigsPage(state.routeSeq);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "删除基础配置失败", "error");
    }
  }
}

async function saveBaseConfig() {
  if (state.baseConfigSaving) {
    return;
  }
  const config = baseConfigCurrent();
  if (!config) {
    return;
  }
  let payload;
  try {
    payload = readBaseConfigForm();
  } catch (error) {
    toast(error.message || "DNS 例外格式无效", "error");
    return;
  }
  if (!payload.name) {
    toast("请输入基础配置名称", "error");
    document.getElementById("baseConfigName")?.focus();
    return;
  }
  const isDraft = Boolean(state.baseConfigDraft);
  state.baseConfigSaving = true;
  renderBaseConfigsPage(false);
  try {
    const data = isDraft
      ? await api.createBaseConfig(payload)
      : await api.updateBaseConfig(config.id, payload);
    if (isDraft) {
      state.baseConfigs.push(data.base_config);
      state.baseConfigs.sort((left, right) => left.id - right.id);
    } else {
      state.baseConfigs = state.baseConfigs.map((item) =>
        item.id === config.id ? data.base_config : item,
      );
    }
    state.baseConfigId = null;
    state.baseConfigDraft = null;
    state.baseConfigDirty = false;
    state.baseConfigSaving = false;
    state.baseConfigCollapsed = {};
    toast(`已保存基础配置「${data.base_config.name}」，已返回配置列表`);
    await loadBaseConfigsPage(state.routeSeq);
  } catch (error) {
    state.baseConfigSaving = false;
    if (!accountHandler(error)) {
      toast(error.message || "保存基础配置失败", "error");
      renderBaseConfigsPage(false);
    }
  }
}

async function handleBaseConfigAction(action, trigger) {
  if (action === "add-base-config") {
    await addBaseConfig();
  } else if (action === "open-base-config") {
    openBaseConfigEditor(trigger?.dataset.id);
  } else if (action === "back-to-base-configs") {
    await backToBaseConfigList();
  } else if (action === "delete-base-config") {
    await deleteBaseConfig();
  } else if (action === "save-base-config") {
    await saveBaseConfig();
  }
}

/* ---------- delivery profiles ---------- */

function deliveryPolicyName(id) {
  return state.policies.find((item) => item.id === Number(id))?.name || `策略方案 #${id}`;
}

function deliveryBaseConfigName(id) {
  return state.baseConfigs.find((item) => item.id === Number(id))?.name || `基础配置 #${id}`;
}

function deliveryUrl(delivery) {
  return delivery ? `${location.origin}${delivery.path}` : "";
}

function deliveryMissingPrerequisites() {
  const missing = [];
  if (!state.subscriptions.length) missing.push("订阅来源");
  if (!state.policies.length) missing.push("策略方案");
  if (!state.baseConfigs.length) missing.push("基础配置");
  return missing;
}

function deliveryCardHtml(delivery) {
  const sourceNames = delivery.subscription_ids
    .map((id) => state.subscriptions.find((item) => item.id === id)?.name)
    .filter(Boolean);
  const missingSourceCount = delivery.subscription_ids.length - sourceNames.length;
  const sourceSummary = sourceNames.length
    ? `${sourceNames.join("、")}${missingSourceCount > 0 ? `（另有 ${missingSourceCount} 个来源不存在）` : ""}`
    : "没有可用的订阅来源";
  const description = delivery.description || "未填写说明";
  const path = esc(delivery.path);
  const url = deliveryUrl(delivery);
  const urlId = `deliveryUrl-${delivery.id}`;
  return `
    <article class="card delivery-card" id="deliveryCard-${delivery.id}" data-delivery-card="${delivery.id}">
      <div class="delivery-card-main" role="button" tabindex="0" data-delivery-open="${delivery.id}" aria-label="编辑生成订阅「${esc(delivery.name)}」">
        <div class="delivery-card-heading">
          <div class="delivery-card-title">
            <h3>${esc(delivery.name)}</h3>
            <p class="delivery-card-desc ${delivery.description ? "" : "is-empty"}">${esc(description)}</p>
          </div>
          <span class="delivery-card-edit-hint">点击编辑 <span aria-hidden="true">→</span></span>
        </div>
        <div class="delivery-card-meta">
          <span class="delivery-meta-chip"><strong>${formatNumber(delivery.subscription_ids.length)}</strong> 个节点来源</span>
          <span class="delivery-meta-chip">策略方案 · <strong>${esc(deliveryPolicyName(delivery.policy_id))}</strong></span>
          <span class="delivery-meta-chip">基础配置 · <strong>${esc(deliveryBaseConfigName(delivery.base_config_id))}</strong></span>
        </div>
        <p class="delivery-card-sources" title="${esc(sourceSummary)}">来源：${esc(sourceSummary)}</p>
      </div>
      <div class="delivery-card-link-row">
        <input class="text-input mono-input delivery-card-url" id="${urlId}" type="text" readonly value="${esc(url)}" aria-label="「${esc(delivery.name)}」的订阅链接">
        <button class="btn btn-secondary btn-sm" type="button" data-delivery-action="copy-delivery-link" data-copy-target="${urlId}">复制链接</button>
        <a class="btn btn-secondary btn-sm" href="${path}?download=1">下载 YAML</a>
        <a class="btn btn-secondary btn-sm" href="${path}" target="_blank" rel="noopener">打开 YAML</a>
      </div>
    </article>
  `;
}

function renderDeliveriesPage(animate = true) {
  const missing = deliveryMissingPrerequisites();
  const canCreate = missing.length === 0;
  const missingText = missing.join("、");
  const headerActions = `
    <button class="btn btn-primary" type="button" data-delivery-action="add-delivery" ${canCreate ? "" : "disabled"} ${canCreate ? "" : `title="需要先创建：${esc(missingText)}"`}>
      <span class="btn-icon">${ICONS.plus}</span>
      <span>新建生成订阅</span>
    </button>
  `;
  const head = pageHeaderHtml({
    eyebrow: "DELIVER CONFIG",
    title: "生成订阅",
    description:
      "按条目管理生成订阅。每个条目绑定订阅来源、策略方案和基础配置；点击条目可修改配置，订阅链接会随节点和配置更新自动重新生成。",
    actions: headerActions,
  });

  if (!state.deliveries.length) {
    const hint = canCreate
      ? "点击“新建生成订阅”，选择订阅来源、策略方案和基础配置，保存后这里会出现生成的条目和订阅链接。"
      : `需要先创建 ${esc(missingText)}，才能新建生成订阅。`;
    renderInto(
      `${head}
      <section class="card">
        <div class="empty-state">
          <span class="empty-icon" aria-hidden="true">${ICONS.upload}</span>
          <h3>还没有生成订阅</h3>
          <p>${hint}</p>
          <button class="btn btn-primary" type="button" data-delivery-action="add-delivery" ${canCreate ? "" : "disabled"}>
            <span class="btn-icon">${ICONS.plus}</span>
            <span>新建生成订阅</span>
          </button>
        </div>
      </section>`,
      animate,
    );
    return;
  }

  const cards = state.deliveries.map((delivery) => deliveryCardHtml(delivery)).join("");
  renderInto(
    `${head}
    ${missing.length ? `<p class="delivery-prereq-note">当前缺少：${esc(missingText)}，暂时不能新建生成订阅；已有条目的编辑和链接不受影响。</p>` : ""}
    <div class="delivery-list" id="deliveryList">${cards}</div>`,
    animate,
  );
}

async function loadDeliveriesPage(seq) {
  if (!state.deliveriesLoaded) {
    renderInto(
      loadingHtml(
        "生成订阅",
        "DELIVER CONFIG",
        "按条目管理生成订阅，把节点来源、策略方案和基础配置组合成完整 Mihomo YAML。",
        "正在读取生成订阅…",
      ),
      false,
    );
  }
  try {
    const [deliveriesData, policiesData, baseData, subscriptionsData] = await Promise.all([
      api.listDeliveries(),
      api.listPolicies(),
      api.listBaseConfigs(),
      api.listSubscriptions(),
    ]);
    if (seq !== state.routeSeq) {
      return;
    }
    state.deliveries = deliveriesData.deliveries || [];
    state.policies = policiesData.policies || [];
    state.baseConfigs = baseData.base_configs || [];
    state.baseConfigsLoaded = true;
    state.subscriptions = subscriptionsData.subscriptions || [];
    state.subscriptionsLoaded = true;
    state.deliveriesLoaded = true;
    state.deliverySaving = false;
    hideDeliveryDrawer(true);
    renderDeliveriesPage(false);
  } catch (error) {
    if (seq !== state.routeSeq) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    renderInto(loadErrorHtml("生成订阅", error.message, "retry-deliveries"), true);
  }
}

function deliveryPreviewHtml() {
  if (state.deliveryPreviewLoading) {
    return `<div class="delivery-preview-loading"><span class="load-spinner" aria-hidden="true"></span><span>正在生成完整配置预览…</span></div>`;
  }
  if (state.deliveryPreview?.error) {
    return `<div class="delivery-preview-error" role="alert"><strong>无法生成订阅</strong><p>${esc(state.deliveryPreview.error)}</p></div>`;
  }
  const preview = state.deliveryPreview;
  if (!preview) {
    return `<div class="delivery-preview-loading"><span>暂无生成结果。</span></div>`;
  }
  const stats = preview.stats || {};
  const warnings = preview.warnings || [];
  return `
    <div class="delivery-stats">
      <span><strong>${formatNumber(stats.node_count)}</strong> 个节点</span>
      <span><strong>${formatNumber(stats.subscription_count)}</strong> 个订阅来源</span>
      <span><strong>${formatNumber(stats.group_count)}</strong> 个策略组</span>
      <span><strong>${formatNumber(stats.rule_count)}</strong> 条规则</span>
      <span><strong>${formatNumber(stats.provider_count)}</strong> 个规则集</span>
      <span><strong>${formatNumber(stats.dns_policy_count)}</strong> 条 DNS 例外</span>
    </div>
    ${warnings.length ? `<div class="delivery-warnings">${warnings.map((item) => `<p>${esc(item.message || JSON.stringify(item))}</p>`).join("")}</div>` : ""}
    <details class="delivery-yaml-details">
      <summary>查看生成的 YAML</summary>
      <textarea class="text-input policy-textarea base-config-textarea mono-input" rows="14" readonly spellcheck="false">${esc(preview.yaml)}</textarea>
    </details>
  `;
}

function updateDeliveryPreviewDom() {
  const host = dom.deliveryDrawerPreview;
  if (host) {
    host.innerHTML = deliveryPreviewHtml();
  }
}

async function loadDeliveryPreview(id, seq) {
  try {
    const data = await api.previewDelivery(id);
    if (seq !== state.routeSeq || state.deliveryEditingId !== id || !state.deliveryDrawerOpen) {
      return;
    }
    state.deliveryPreview = data;
  } catch (error) {
    if (seq !== state.routeSeq || state.deliveryEditingId !== id || !state.deliveryDrawerOpen) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    state.deliveryPreview = { error: error.message || "生成配置失败" };
  } finally {
    if (seq === state.routeSeq && state.deliveryEditingId === id && state.deliveryDrawerOpen) {
      state.deliveryPreviewLoading = false;
      updateDeliveryPreviewDom();
    }
  }
}

function showDeliveryDrawerError(message) {
  if (!dom.deliveryDrawerError) return;
  dom.deliveryDrawerError.textContent = message;
  dom.deliveryDrawerError.hidden = false;
  dom.deliveryDrawerError.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function hideDeliveryDrawerError() {
  if (!dom.deliveryDrawerError) return;
  dom.deliveryDrawerError.hidden = true;
  dom.deliveryDrawerError.textContent = "";
}

function setDeliveryDrawerBusy(busy) {
  state.deliverySaving = busy;
  if (!dom.deliveryDrawerSubmit) return;
  dom.deliveryDrawerSubmit.disabled = busy;
  dom.deliveryDrawerCancel.disabled = busy;
  dom.deliveryDrawerClose.disabled = busy;
  dom.deliveryDrawerDelete.disabled = busy;
  dom.deliveryDrawerSubmit.classList.toggle("is-busy", busy);
  dom.deliveryDrawerSubmitLabel.textContent = busy
    ? state.deliveryEditingId !== null
      ? "保存中…"
      : "创建中…"
    : state.deliveryEditingId !== null
      ? "保存更改"
      : "创建生成订阅";
}

function renderDeliveryDrawerOptions(editing) {
  const selectedSubscriptions = new Set(
    editing ? editing.subscription_ids : state.subscriptions.map((item) => item.id),
  );
  const policyId = editing ? editing.policy_id : state.policies[0]?.id;
  const baseConfigId = editing ? editing.base_config_id : state.baseConfigs[0]?.id;
  dom.deliveryPolicyId.innerHTML = state.policies
    .map(
      (policy) =>
        `<option value="${policy.id}" ${policy.id === policyId ? "selected" : ""}>${esc(policy.name)}</option>`,
    )
    .join("");
  dom.deliveryBaseConfigId.innerHTML = state.baseConfigs
    .map(
      (item) =>
        `<option value="${item.id}" ${item.id === baseConfigId ? "selected" : ""}>${esc(item.name)}</option>`,
    )
    .join("");
  dom.deliveryDrawerSubscriptions.innerHTML = state.subscriptions.length
    ? state.subscriptions
        .map(
          (sub) => `
            <label class="policy-check-row delivery-subscription-option">
              <input type="checkbox" name="deliverySubscription" value="${sub.id}" ${selectedSubscriptions.has(sub.id) ? "checked" : ""}>
              <span><strong>${esc(sub.name)}</strong><small>${formatNumber(sub.node_count)} 个节点</small></span>
            </label>
          `,
        )
        .join("")
    : `<p class="field-help delivery-drawer-empty-sources">还没有订阅来源，请先到“订阅管理”添加。</p>`;
}

function openDeliveryDrawer(deliveryId = null) {
  const editing =
    deliveryId === null
      ? null
      : state.deliveries.find((item) => item.id === Number(deliveryId)) || null;
  if (deliveryId !== null && !editing) {
    toast("生成订阅不存在或已被删除", "error");
    return;
  }
  if (!editing) {
    const missing = deliveryMissingPrerequisites();
    if (missing.length) {
      toast(`请先创建：${missing.join("、")}`, "error");
      return;
    }
  }
  state.deliveryEditingId = editing ? editing.id : null;
  state.deliveryDrawerOpen = true;
  state.deliveryPreview = null;
  state.deliveryPreviewLoading = Boolean(editing);
  hideDeliveryDrawerError();
  if (dom.drawerOverlay && !dom.drawerOverlay.hidden) {
    hideDrawer(true);
  }
  dom.deliveryDrawerTitle.textContent = editing ? "编辑生成订阅" : "新建生成订阅";
  dom.deliveryDrawerSubtitle.textContent = editing
    ? "修改名称、绑定配置或节点来源，保存后关闭表单并更新列表中的条目。"
    : "选择节点来源、策略方案和基础配置，保存后关闭表单并在列表中生成条目。";
  dom.deliveryName.value = editing ? editing.name : "";
  dom.deliveryDescription.value = editing ? editing.description || "" : "";
  renderDeliveryDrawerOptions(editing);
  dom.deliveryDrawerDelete.hidden = !editing;
  dom.deliveryDrawerPreviewBlock.hidden = !editing;
  dom.deliveryDrawerPreview.innerHTML = editing ? deliveryPreviewHtml() : "";
  setDeliveryDrawerBusy(false);
  dom.deliveryDrawerOverlay.hidden = false;
  dom.deliveryDrawer.setAttribute("aria-hidden", "false");
  syncScrollLock();
  window.requestAnimationFrame(() => dom.deliveryName.focus());
  if (editing) {
    void loadDeliveryPreview(editing.id, state.routeSeq);
  }
}

function hideDeliveryDrawer(force = false) {
  if (!dom.deliveryDrawerOverlay || (state.deliverySaving && !force)) {
    return;
  }
  dom.deliveryDrawerOverlay.hidden = true;
  dom.deliveryDrawer.setAttribute("aria-hidden", "true");
  state.deliveryDrawerOpen = false;
  state.deliveryEditingId = null;
  state.deliveryPreview = null;
  state.deliveryPreviewLoading = false;
  hideDeliveryDrawerError();
  syncScrollLock();
}

function readDeliveryForm() {
  return {
    name: document.getElementById("deliveryName").value.trim(),
    description: document.getElementById("deliveryDescription").value.trim(),
    subscription_ids: [
      ...document.querySelectorAll(
        '#deliveryDrawerSubscriptions input[name="deliverySubscription"]:checked',
      ),
    ].map((input) => Number(input.value)),
    policy_id: Number(document.getElementById("deliveryPolicyId").value),
    base_config_id: Number(document.getElementById("deliveryBaseConfigId").value),
  };
}

async function saveDelivery(event) {
  if (event) {
    event.preventDefault();
  }
  if (state.deliverySaving) {
    return;
  }
  hideDeliveryDrawerError();
  const payload = readDeliveryForm();
  if (!payload.name) {
    showDeliveryDrawerError("请输入订阅名称");
    dom.deliveryName.focus();
    return;
  }
  if (!payload.subscription_ids.length) {
    showDeliveryDrawerError("至少选择一个订阅来源");
    return;
  }
  const editingId = state.deliveryEditingId;
  setDeliveryDrawerBusy(true);
  try {
    const data = editingId !== null
      ? await api.updateDelivery(editingId, payload)
      : await api.createDelivery(payload);
    const saved = data.delivery;
    if (editingId !== null) {
      state.deliveries = state.deliveries.map((item) => (item.id === saved.id ? saved : item));
    } else {
      state.deliveries.push(saved);
      state.deliveries.sort((left, right) => left.id - right.id);
    }
    setDeliveryDrawerBusy(false);
    hideDeliveryDrawer(true);
    renderDeliveriesPage(false);
    window.requestAnimationFrame(() => {
      document.getElementById(`deliveryCard-${saved.id}`)?.scrollIntoView({
        block: "nearest",
        behavior: "smooth",
      });
    });
    toast(
      editingId !== null
        ? `已保存生成订阅「${saved.name}」`
        : `已创建生成订阅「${saved.name}」`,
    );
  } catch (error) {
    if (accountHandler(error)) {
      return;
    }
    setDeliveryDrawerBusy(false);
    showDeliveryDrawerError(error.message || "保存生成订阅失败");
  }
}

async function deleteDeliveryFromDrawer() {
  if (state.deliverySaving || state.deliveryEditingId === null) {
    return;
  }
  const delivery = state.deliveries.find((item) => item.id === state.deliveryEditingId);
  if (!delivery) {
    return;
  }
  const confirmed = await showConfirm({
    title: `删除生成订阅「${delivery.name}」？`,
    message: "这个生成订阅及其订阅链接会被永久删除。节点、策略方案和基础配置不受影响。",
    confirmLabel: "删除生成订阅",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  setDeliveryDrawerBusy(true);
  try {
    await api.deleteDelivery(delivery.id);
    state.deliveries = state.deliveries.filter((item) => item.id !== delivery.id);
    setDeliveryDrawerBusy(false);
    hideDeliveryDrawer(true);
    renderDeliveriesPage(false);
    toast(`已删除生成订阅「${delivery.name}」`);
  } catch (error) {
    if (accountHandler(error)) {
      return;
    }
    setDeliveryDrawerBusy(false);
    showDeliveryDrawerError(error.message || "删除生成订阅失败");
  }
}

async function copyDeliveryLink(trigger) {
  const targetId = trigger?.dataset?.copyTarget;
  const input = targetId
    ? document.getElementById(targetId)
    : trigger?.closest(".delivery-link-row")?.querySelector("input");
  const value = input?.value || trigger?.dataset?.deliveryCopy || "";
  if (!value) {
    toast("没有可复制的订阅链接", "error");
    return;
  }
  try {
    if (!navigator.clipboard?.writeText) {
      throw new Error("Clipboard unavailable");
    }
    await navigator.clipboard.writeText(value);
    toast("已复制订阅链接");
  } catch {
    if (input) {
      input.focus();
      input.select();
    }
    try {
      document.execCommand("copy");
      toast("已复制订阅链接");
    } catch {
      toast("无法复制，请手动选择链接", "error");
    }
  }
}

async function handleDeliveryAction(action, trigger) {
  if (action === "add-delivery") {
    openDeliveryDrawer();
  } else if (action === "copy-delivery-link") {
    await copyDeliveryLink(trigger);
  }
}

/* ---------- placeholder pages ---------- */

function renderPlaceholder(path) {
  const page = PLACEHOLDERS[path];
  if (!page) {
    dom.pageRoot.replaceChildren();
    return;
  }
  const points = page.points
    .map(
      ([tag, title, detail], index) => `
        <div class="placeholder-point">
          <span>${String(index + 1).padStart(2, "0")} · ${esc(tag)}</span>
          <strong>${esc(title)}</strong>
          <small>${esc(detail)}</small>
        </div>
      `,
    )
    .join("");
  renderInto(`
    <section class="placeholder-card">
      <span class="placeholder-mark" aria-hidden="true">${page.icon}</span>
      <span class="soon-badge">占位页面 · 后续开放</span>
      <h2>${esc(page.title)}</h2>
      <p>${esc(page.description)}</p>
      <div class="placeholder-points">${points}</div>
    </section>
  `);
}

/* ---------- subscription management ---------- */

function subscriptionStatus(status) {
  if (status === "ok") {
    return ["已同步", "is-ok"];
  }
  if (status === "error") {
    return ["同步失败", "is-error"];
  }
  if (status === "syncing") {
    return ["同步中", "is-syncing"];
  }
  return ["待同步", "is-pending"];
}

function statCard(label, value, sub, icon, extraClass = "") {
  return `
    <div class="stat-card">
      <div class="stat-top">
        <span>${esc(label)}</span>
        <span class="stat-icon" aria-hidden="true">${icon}</span>
      </div>
      <strong class="stat-value ${extraClass}">${esc(String(value))}</strong>
      <span class="stat-sub">${esc(sub)}</span>
    </div>
  `;
}

function subscriptionStatsHtml(subs) {
  const nodeCount = subs.reduce((sum, item) => sum + Number(item.node_count || 0), 0);
  const removedInvalid = subs.reduce((sum, item) => sum + Number(item.removed_invalid_count || 0), 0);
  const removedDuplicate = subs.reduce((sum, item) => sum + Number(item.removed_duplicate_count || 0), 0);
  const removed = removedInvalid + removedDuplicate;
  const errors = subs.filter((item) => item.status === "error").length;
  return `
    <div class="stat-grid">
      ${statCard("订阅来源", formatNumber(subs.length), "已接入工作台的机场订阅", ICONS.inbox)}
      ${statCard("可用节点", formatNumber(nodeCount), "过滤与去重后的真实节点数量", ICONS.nodes)}
      ${statCard("已清理节点", formatNumber(removed), `过滤非法 ${formatNumber(removedInvalid)} · 节点去重 ${formatNumber(removedDuplicate)}`, ICONS.filter)}
      ${statCard(
        "同步异常",
        formatNumber(errors),
        errors ? "最近有订阅同步失败，请查看错误信息" : "全部订阅状态正常",
        ICONS.alert,
        errors ? "is-danger" : "is-accent",
      )}
    </div>
  `;
}

const SUBSCRIPTION_SYNC_INTERVALS = [0, 1, 3, 6, 12, 24, 48, 72, 168];

function subscriptionSyncIntervalLabel(hours) {
  const value = Number(hours || 0);
  if (!value) {
    return "关闭";
  }
  return value % 24 === 0 ? `每 ${value / 24} 天` : `每 ${value} 小时`;
}

function subscriptionSyncStatusHtml(sync) {
  const interval = Number(sync?.interval_hours || 0);
  if (!interval) {
    return `<div class="subscription-sync-status"><span class="sync-state-dot" aria-hidden="true"></span><span>当前已关闭；只会通过“全部刷新”或单个订阅的“刷新”按钮手动更新。</span></div>`;
  }
  const bits = [
    `<span class="sync-state-dot is-on" aria-hidden="true"></span>`,
    `<span><strong>${esc(subscriptionSyncIntervalLabel(interval))}</strong>在后台重新抓取全部订阅，使用各订阅保存的 UA 与取订代理。</span>`,
  ];
  if (sync.next_run_at) {
    bits.push(`<span class="sync-time-note">下次自动更新：<span title="${esc(formatFullDate(sync.next_run_at))}">${esc(formatShortDate(sync.next_run_at))}</span></span>`);
  }
  if (sync.last_attempt_at) {
    bits.push(`<span class="sync-time-note">上次运行：<span title="${esc(formatFullDate(sync.last_attempt_at))}">${esc(relativeTime(sync.last_attempt_at))}</span></span>`);
  }
  if (sync.last_error) {
    bits.push(`<span class="sync-error-note" title="${esc(sync.last_error)}">${esc(sync.last_error)}</span>`);
  }
  return `<div class="subscription-sync-status">${bits.join("")}</div>`;
}

function subscriptionSyncCardHtml() {
  const sync = state.settings?.subscription_sync || { interval_hours: 0 };
  const selected = Number(sync.interval_hours || 0);
  const options = [...new Set([...SUBSCRIPTION_SYNC_INTERVALS, selected])]
    .sort((left, right) => left - right)
    .map(
      (hours) =>
        `<option value="${hours}" ${hours === selected ? "selected" : ""}>${esc(subscriptionSyncIntervalLabel(hours))}</option>`,
    )
    .join("");
  const saving = state.subscriptionSyncSaving;
  return `
    <section class="card subscription-sync-card">
      <div class="subscription-sync-copy">
        <div class="subscription-sync-title">
          <span class="settings-card-icon" aria-hidden="true">${ICONS.refresh}</span>
          <div>
            <h3>订阅定时更新</h3>
            <p>按固定间隔在后台同步全部订阅；每个订阅仍使用自己的下载 UA、是否经代理和节点处理设置。</p>
          </div>
        </div>
        ${subscriptionSyncStatusHtml(sync)}
      </div>
      <div class="subscription-sync-control">
        <label class="field-label" for="subscriptionSyncInterval">自动更新频率</label>
        <select class="filter-control" id="subscriptionSyncInterval" ${saving ? "disabled" : ""}>${options}</select>
        <button class="btn btn-secondary btn-sm" type="button" data-action="save-subscription-schedule" ${saving ? "disabled" : ""}>${saving ? "保存中…" : "保存定时更新"}</button>
      </div>
    </section>
  `;
}

function renderSubscriptionsPage(animate = true) {
  const subs = state.subscriptions;
  const busy = Boolean(state.syncingId || state.batchSyncing);
  const headerActions = `
    <button class="btn btn-secondary" id="syncAllBtn" type="button" data-action="sync-all" ${busy || subs.length === 0 ? "disabled" : ""}>
      <span class="btn-icon ${state.batchSyncing ? "is-spinning" : ""}">${ICONS.refresh}</span>
      <span>${state.batchSyncing ? "正在刷新…" : "全部刷新"}</span>
    </button>
    <button class="btn btn-primary" type="button" data-action="add-subscription" ${state.batchSyncing ? "disabled" : ""}>
      <span class="btn-icon">${ICONS.plus}</span>
      <span>添加订阅</span>
    </button>
  `;
  const head = pageHeaderHtml({
    eyebrow: "SUBSCRIPTION SOURCES",
    title: "订阅管理",
    description: "集中保存机场订阅、取订方式和节点处理规则。每次同步会重新抓取订阅，按规则整理节点并更新节点库。",
    actions: headerActions,
  });

  if (subs.length === 0) {
    renderInto(
      `
      ${head}
      ${subscriptionSyncCardHtml()}
      <section class="card">
        <div class="empty-state">
          <span class="empty-icon" aria-hidden="true">${ICONS.inbox}</span>
          <h3>还没有订阅来源</h3>
          <p>添加第一个机场订阅。它会使用你设置的 User-Agent 抓取完整配置，过滤非法节点、清理推广重复项、按模板重命名，并把所有节点收进节点管理。</p>
          <button class="btn btn-primary" type="button" data-action="add-subscription">
            <span class="btn-icon">${ICONS.plus}</span>
            <span>添加第一个订阅</span>
          </button>
        </div>
      </section>
      `,
      animate,
    );
    return;
  }

  const rows = subs.map((sub) => subscriptionRowHtml(sub, busy)).join("");
  renderInto(
    `
    ${head}
    ${subscriptionStatsHtml(subs)}
    ${subscriptionSyncCardHtml()}
    <section class="card">
      <div class="table-card-head">
        <h3>已添加的订阅</h3>
        <span class="table-card-count">${formatNumber(subs.length)} 个来源</span>
      </div>
      <div class="table-wrap">
        <table class="admin-table subscriptions-table">
          <thead>
            <tr>
              <th>订阅 / 机场</th>
              <th>状态</th>
              <th>节点</th>
              <th>套餐与用量</th>
              <th>节点处理</th>
              <th>最近同步</th>
              <th class="actions-col">操作</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>
    `,
    animate,
  );
}

function subscriptionRowHtml(sub, pageBusy) {
  const [statusLabel, statusClass] = subscriptionStatus(sub.status);
  const disabled = pageBusy || state.syncingId === sub.id || state.batchSyncing;
  const safeName = esc(sub.name);
  const detail =
    sub.status === "error" && sub.last_error
      ? `<span class="status-detail" title="${esc(sub.last_error)}">${esc(sub.last_error)}</span>`
      : "";
  const renameText = sub.rename_enabled ? "重命名" : "保留原名";
  const invalidText = sub.filter_invalid ? "过滤非法" : "未过滤非法";
  const dedupeText = sub.dedupe_enabled ? "节点去重" : "未去重";
  const realDuplicateGroups = Number(sub.real_duplicate_group_count || 0);
  const realDuplicateTag =
    realDuplicateGroups > 0
      ? sub.dedupe_enabled
        ? `<span class="tag is-on" title="连接参数相同的真实节点重复组，每个重复组只保留第一条">真实重复 ${formatNumber(realDuplicateGroups)} 组已去重</span>`
        : `<span class="tag is-warn" title="连接参数相同的真实节点重复组；可点击“去重”按钮清理，每组保留第一条">真实重复 ${formatNumber(realDuplicateGroups)} 组未去重</span>`
      : "";
  const template = sub.rename_enabled
    ? `<span class="template-text" title="${esc(sub.rename_template)}">${esc(sub.rename_template)}</span>`
    : "";
  const dnsText = sub.dns_policy_count
    ? ` · DNS 例外 ${formatNumber(sub.dns_policy_count)}`
    : "";
  const proxyTag = sub.use_proxy ? `<span class="tag">经代理取订</span>` : "";
  const lastSync = sub.last_synced_at
    ? `<span class="sync-time">${esc(relativeTime(sub.last_synced_at))}<small title="${esc(formatFullDate(sub.last_synced_at))}">${esc(formatShortDate(sub.last_synced_at))}</small></span>`
    : `<span class="sync-time">尚未成功同步</span>`;
  const refreshSpinning =
    (state.syncingId === sub.id && state.syncingKind === "sync") ||
    (sub.status === "syncing" && !state.syncingId);
  const dedupeSpinning = state.syncingId === sub.id && state.syncingKind === "dedupe";

  return `
    <tr data-subscription-id="${sub.id}">
      <td>
        <div class="subscription-cell">
          <span class="sub-icon" aria-hidden="true">${esc(firstChar(sub.name))}</span>
          <div class="cell-main">
            <span class="cell-title" title="${safeName}">${safeName}</span>
            <span class="cell-sub" title="${esc(sub.link_host)}">${esc(sub.link_host || "—")}</span>
          </div>
        </div>
      </td>
      <td>
        <span class="status-badge ${statusClass}">${statusLabel}</span>
        ${detail}
      </td>
      <td>
        <div class="node-count">${formatNumber(sub.node_count)}<small>节点</small></div>
        <span class="cell-sub">原始 ${formatNumber(sub.total_count)} · 过滤非法 ${formatNumber(sub.removed_invalid_count)} · 去重 ${formatNumber(sub.removed_duplicate_count)}${dnsText}</span>
      </td>
      <td>${trafficCellHtml(sub.traffic)}</td>
      <td>
        <div class="tag-row">
          <span class="tag ${sub.filter_invalid ? "is-on" : "is-off"}">${invalidText}</span>
          <span class="tag ${sub.dedupe_enabled ? "is-on" : "is-off"}">${dedupeText}</span>
          <span class="tag ${sub.rename_enabled ? "is-on" : "is-off"}">${renameText}</span>
          ${proxyTag}
          ${realDuplicateTag}
        </div>
        ${template}
      </td>
      <td>${lastSync}</td>
      <td class="actions-col">
        <div class="row-actions">
          <button class="row-dedupe-button ${dedupeSpinning ? "is-spinning" : ""}" type="button" data-action="dedupe-subscription" data-id="${sub.id}" title="节点去重：移除推广重复项" aria-label="节点去重 ${safeName}" ${disabled ? "disabled" : ""}>
            ${ICONS.dedupe}<span>去重</span>
          </button>
          <button class="icon-button ${refreshSpinning ? "is-spinning" : ""}" type="button" data-action="sync-subscription" data-id="${sub.id}" title="刷新节点" aria-label="刷新 ${safeName}" ${disabled ? "disabled" : ""}>
            ${ICONS.refresh}
          </button>
          <button class="icon-button" type="button" data-action="edit-subscription" data-id="${sub.id}" title="编辑订阅" aria-label="编辑 ${safeName}" ${disabled ? "disabled" : ""}>
            ${ICONS.edit}
          </button>
          <button class="icon-button is-danger" type="button" data-action="delete-subscription" data-id="${sub.id}" title="删除订阅" aria-label="删除 ${safeName}" ${disabled ? "disabled" : ""}>
            ${ICONS.trash}
          </button>
        </div>
      </td>
    </tr>
  `;
}

async function loadSubscriptionsPage(seq) {
  renderInto(
    loadingHtml(
      "订阅管理",
      "SUBSCRIPTION SOURCES",
      "集中保存机场订阅、取订方式和节点处理规则。每次同步会重新抓取订阅，按规则整理节点并更新节点库。",
      "正在读取订阅来源…",
    ),
  );
  try {
    const [data, settingsData] = await Promise.all([
      api.listSubscriptions(),
      api.getSettings(),
    ]);
    if (seq !== state.routeSeq) {
      return;
    }
    state.subscriptions = data.subscriptions;
    state.subscriptionsLoaded = true;
    state.settings = settingsData.settings;
    state.settingsLoaded = true;
    if (state.meta && settingsData.settings?.proxy) {
      state.meta.fetch_proxy_configured = settingsData.settings.proxy.configured;
      state.meta.fetch_proxy_source = settingsData.settings.proxy.source;
    }
    updateNavCounts();
    renderSubscriptionsPage(true);
  } catch (error) {
    if (seq !== state.routeSeq) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    renderInto(loadErrorHtml("订阅管理", error.message, "retry-subscriptions"));
  }
}

async function saveSubscriptionSyncSetting() {
  if (state.subscriptionSyncSaving) {
    return;
  }
  const select = document.getElementById("subscriptionSyncInterval");
  if (!select) {
    return;
  }
  const intervalHours = Number(select.value);
  state.subscriptionSyncSaving = true;
  renderSubscriptionsPage(false);
  try {
    const data = await api.updateSubscriptionSync({ interval_hours: intervalHours });
    state.settings = {
      ...(state.settings || {}),
      subscription_sync: data.subscription_sync,
    };
    toast(
      intervalHours
        ? `订阅定时更新已设置为${subscriptionSyncIntervalLabel(intervalHours)}`
        : "已关闭订阅定时更新",
    );
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "保存订阅定时更新设置失败", "error");
    }
  } finally {
    state.subscriptionSyncSaving = false;
    if (state.user && state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
  }
}

async function syncOne(id) {
  if (state.syncingId || state.batchSyncing) {
    return;
  }
  const sub = state.subscriptions.find((item) => item.id === id);
  if (!sub) {
    return;
  }
  state.syncingId = id;
  state.syncingKind = "sync";
  renderSubscriptionsPage(false);
  try {
    const data = await api.syncSubscription(id);
    replaceSubscription(data.subscription);
    state.nodesLoaded = false;
    if (data.subscription.status === "ok") {
      toast(`「${sub.name}」已同步：${data.subscription.node_count} 个节点`);
    } else {
      toast(`「${sub.name}」同步失败：${data.subscription.last_error || "未知错误"}`, "error");
    }
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "刷新订阅失败", "error");
    }
  } finally {
    state.syncingId = null;
    state.syncingKind = null;
    if (state.user && state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
  }
}

async function dedupeOne(id) {
  if (state.syncingId || state.batchSyncing) {
    return;
  }
  const sub = state.subscriptions.find((item) => item.id === id);
  if (!sub) {
    return;
  }
  state.syncingId = id;
  state.syncingKind = "dedupe";
  renderSubscriptionsPage(false);
  try {
    const data = await api.dedupeSubscription(id);
    const result = data.subscription;
    replaceSubscription(result);
    state.nodesLoaded = false;
    if (result.status !== "ok") {
      toast(`「${sub.name}」节点去重失败：${result.last_error || "未知错误"}`, "error");
    } else {
      const removed = Number(result.removed_duplicate_count || 0);
      const realGroups = Number(result.real_duplicate_group_count || 0);
      if (removed > 0) {
        toast(
          `「${result.name}」节点去重完成：移除 ${formatNumber(removed)} 个重复节点，保留 ${formatNumber(result.node_count)} 个节点${realGroups > 0 ? `（含 ${formatNumber(realGroups)} 组真实重复）` : ""}`,
        );
      } else if (realGroups > 0) {
        toast(
          `「${result.name}」仍有 ${formatNumber(realGroups)} 组真实节点连接参数相同，请检查去重开关`,
          "info",
        );
      } else {
        toast(`「${result.name}」没有发现需要清理的重复节点`);
      }
    }
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "节点去重失败", "error");
    }
  } finally {
    state.syncingId = null;
    state.syncingKind = null;
    if (state.user && state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
  }
}

async function syncAll() {
  if (state.batchSyncing || state.syncingId || state.subscriptions.length === 0) {
    return;
  }
  state.batchSyncing = true;
  renderSubscriptionsPage(false);
  try {
    const data = await api.syncAllSubscriptions();
    state.subscriptions = data.subscriptions.slice().sort((a, b) => b.id - a.id);
    state.subscriptionsLoaded = true;
    state.nodesLoaded = false;
    updateNavCounts();
    const failed = data.subscriptions.filter((item) => item.status !== "ok").length;
    if (failed) {
      toast(`已刷新 ${data.subscriptions.length} 个订阅，其中 ${failed} 个同步失败`, "error");
    } else {
      toast(`已刷新全部 ${data.subscriptions.length} 个订阅`);
    }
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "刷新全部订阅失败", "error");
    }
  } finally {
    state.batchSyncing = false;
    if (state.user && state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
  }
}

function replaceSubscription(subscription) {
  const index = state.subscriptions.findIndex((item) => item.id === subscription.id);
  if (index >= 0) {
    state.subscriptions[index] = subscription;
  } else {
    state.subscriptions.unshift(subscription);
  }
  state.subscriptionsLoaded = true;
  updateNavCounts();
}

async function deleteSubscriptionById(id) {
  const sub = state.subscriptions.find((item) => item.id === id);
  if (!sub) {
    return;
  }
  const confirmed = await showConfirm({
    title: `删除「${sub.name}」？`,
    message: `该订阅及其 ${formatNumber(sub.node_count)} 个节点会从控制台移除，已保存的其它节点不受影响。此操作无法撤销。`,
    confirmLabel: "删除订阅",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  try {
    await api.deleteSubscription(id);
    state.subscriptions = state.subscriptions.filter((item) => item.id !== id);
    state.nodesLoaded = false;
    updateNavCounts();
    if (state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
    toast(`已删除「${sub.name}」`);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "删除订阅失败", "error");
    }
  }
}

/* ---------- subscription drawer ---------- */

function currentProxyHelp() {
  if (state.meta?.fetch_proxy_configured) {
    if (state.meta.fetch_proxy_source === "system") {
      return "已检测到系统代理；勾选后会经它下载订阅，适合直连不稳定的机场。";
    }
    return "已配置订阅抓取代理；勾选后抓取订阅时会经由该代理下载。";
  }
  return "当前未配置订阅抓取代理；勾选后同步会失败。可在“设置”页面添加网络代理，或使用启动参数 --fetch-proxy。";
}

function syncSubscriptionUaPreset() {
  const value = dom.subUa.value.trim();
  const presets = [...dom.subUaPreset.options].map((option) => option.value).filter(Boolean);
  dom.subUaPreset.value = presets.includes(value) ? value : "";
}

function updateRenamePreview() {
  const enabled = dom.subRenameEnabled.checked;
  dom.renameSettings.hidden = !enabled;
  dom.subRenameTemplate.disabled = !enabled;
  if (!enabled) {
    return;
  }
  const airport = dom.subName.value.trim() || "测试机场";
  const template = dom.subRenameTemplate.value || DEFAULT_TEMPLATE;
  const values = {
    airport,
    name: "香港 01",
    protocol: "vless",
    flag: "🇭🇰",
    region: "香港",
    region_en: "Hongkong",
    region_code: "HK",
  };
  const preview = template.replace(/\{(airport|name|protocol|flag|region|region_en|region_code)\}/g, (_, key) => values[key]);
  dom.renamePreview.textContent = preview.trim() || "—";
}

function openSubscriptionDrawer(subscription = null) {
  state.editingId = subscription ? subscription.id : null;
  const editing = Boolean(subscription);
  dom.drawerTitle.textContent = editing ? "编辑订阅" : "添加订阅";
  dom.drawerSubtitle.textContent = editing
    ? "调整取订方式或节点处理规则，保存后会重新抓取并同步。"
    : "登记一个机场订阅，抓取并整理它的节点。";
  dom.drawerSubmitLabel.textContent = editing ? "保存并同步" : "添加并同步";
  dom.subName.value = editing ? subscription.name : "";
  dom.subUrl.value = "";
  dom.subUrl.placeholder = editing
    ? "留空保留当前订阅链接"
    : "https://example.com/api/v1/client/subscribe?token=...";
  dom.urlHelp.textContent = editing
    ? `当前链接主机：${subscription.link_host || "未知"}。留空保留原链接；填写新链接会替换并重新同步。`
    : "需返回完整的 Clash/Mihomo YAML，支持 http/https。";
  dom.subUa.value = editing ? subscription.user_agent : "";
  syncSubscriptionUaPreset();
  dom.subUseProxy.checked = editing ? Boolean(subscription.use_proxy) : false;
  dom.subFilterInvalid.checked = editing ? Boolean(subscription.filter_invalid) : true;
  dom.subDedupeEnabled.checked = editing ? Boolean(subscription.dedupe_enabled) : true;
  dom.subRenameEnabled.checked = editing ? Boolean(subscription.rename_enabled) : true;
  dom.subRenameTemplate.value = editing
    ? subscription.rename_template
    : DEFAULT_TEMPLATE;
  dom.proxyHelp.textContent = currentProxyHelp();
  dom.drawerError.hidden = true;
  dom.drawerError.textContent = "";
  updateRenamePreview();
  dom.drawerOverlay.hidden = false;
  dom.subscriptionDrawer.setAttribute("aria-hidden", "false");
  syncScrollLock();
  window.requestAnimationFrame(() => dom.subName.focus());
}

function hideDrawer(force = false) {
  if (state.savingSubscription && !force) {
    return;
  }
  dom.drawerOverlay.hidden = true;
  dom.subscriptionDrawer.setAttribute("aria-hidden", "true");
  state.editingId = null;
  syncScrollLock();
}

function showDrawerError(message) {
  dom.drawerError.textContent = message;
  dom.drawerError.hidden = false;
  dom.drawerError.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function hideDrawerError() {
  dom.drawerError.hidden = true;
  dom.drawerError.textContent = "";
}

function setDrawerBusy(busy) {
  state.savingSubscription = busy;
  dom.drawerSubmit.disabled = busy;
  dom.drawerCancel.disabled = busy;
  dom.drawerClose.disabled = busy;
  dom.drawerSubmit.classList.toggle("is-busy", busy);
  dom.drawerSubmitLabel.textContent = busy
    ? "正在同步…"
    : state.editingId
      ? "保存并同步"
      : "添加并同步";
}

function readDrawerPayload() {
  const name = dom.subName.value.trim();
  const url = dom.subUrl.value.trim();
  const userAgent = dom.subUa.value.trim() || DEFAULT_UA;
  const renameEnabled = dom.subRenameEnabled.checked;
  const renameTemplate = dom.subRenameTemplate.value.trim() || DEFAULT_TEMPLATE;

  if (!name) {
    throw new Error("请填写机场名");
  }
  if (!state.editingId && !url) {
    throw new Error("请填写订阅链接");
  }
  if (url) {
    try {
      const parsed = new URL(url);
      if (!["http:", "https:"].includes(parsed.protocol)) {
        throw new Error();
      }
    } catch {
      throw new Error("订阅链接必须是 http 或 https URL");
    }
  }
  if (renameEnabled) {
    if (!dom.subRenameTemplate.value.trim()) {
      throw new Error("请填写重命名模板");
    }
    const unknown = [...dom.subRenameTemplate.value.matchAll(/\{([^{}]*)\}/g)]
      .map((match) => match[1])
      .filter((token) => !RENAME_TOKENS.includes(token));
    if (unknown.length) {
      throw new Error(`不支持的重命名占位符：${[...new Set(unknown)].join(", ")}`);
    }
  }

  const payload = {
    name,
    user_agent: userAgent,
    use_proxy: dom.subUseProxy.checked,
    filter_invalid: dom.subFilterInvalid.checked,
    dedupe_enabled: dom.subDedupeEnabled.checked,
    rename_enabled: renameEnabled,
  };
  if (url) {
    payload.url = url;
  }
  if (renameEnabled) {
    payload.rename_template = renameTemplate;
  }
  return payload;
}

async function handleSubscriptionSubmit(event) {
  event.preventDefault();
  if (state.savingSubscription) {
    return;
  }
  hideDrawerError();
  let payload;
  try {
    payload = readDrawerPayload();
  } catch (error) {
    showDrawerError(error.message);
    return;
  }

  const editingId = state.editingId;
  setDrawerBusy(true);
  try {
    const data = editingId
      ? await api.updateSubscription(editingId, payload)
      : await api.createSubscription(payload);
    const subscription = data.subscription;
    replaceSubscription(subscription);
    state.nodesLoaded = false;
    setDrawerBusy(false);
    hideDrawer(true);
    if (state.route === "/subscriptions") {
      renderSubscriptionsPage(false);
    }
    if (subscription.status === "ok") {
      const notes = [];
      if (Number(subscription.removed_invalid_count || 0) > 0) {
        notes.push(`过滤非法 ${formatNumber(subscription.removed_invalid_count)}`);
      }
      if (Number(subscription.removed_duplicate_count || 0) > 0) {
        notes.push(`去重 ${formatNumber(subscription.removed_duplicate_count)}`);
      }
      if (Number(subscription.real_duplicate_group_count || 0) > 0) {
        notes.push(`真实重复 ${formatNumber(subscription.real_duplicate_group_count)} 组`);
      }
      const note = notes.length ? `（${notes.join(" · ")}）` : "";
      toast(
        editingId
          ? `已保存「${subscription.name}」：${subscription.node_count} 个节点${note}`
          : `已添加「${subscription.name}」：${subscription.node_count} 个节点${note}`,
      );
    } else {
      toast(
        `${editingId ? "已保存" : "已添加"}「${subscription.name}」，但同步失败：${subscription.last_error || "未知错误"}`,
        "error",
      );
    }
  } catch (error) {
    setDrawerBusy(false);
    if (accountHandler(error)) {
      return;
    }
    if (error instanceof ApiError && error.status === 409) {
      showDrawerError(error.message);
    } else {
      showDrawerError(error.message || "保存订阅失败，请稍后重试");
    }
  }
}

/* ---------- node management ---------- */

function countsBy(items, selector) {
  const map = new Map();
  for (const item of items) {
    const key = selector(item) || "—";
    map.set(key, (map.get(key) || 0) + 1);
  }
  return [...map.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0]), "zh-CN"));
}

function resetNodeFilterState() {
  state.nodeFilters = { query: "", airport: "all", protocol: "all", region: "all", page: 1 };
}

function filteredNodes() {
  const query = state.nodeFilters.query.trim().toLowerCase();
  return state.nodes.filter((node) => {
    if (state.nodeFilters.airport !== "all" && node.airport !== state.nodeFilters.airport) {
      return false;
    }
    if (state.nodeFilters.protocol !== "all" && node.protocol !== state.nodeFilters.protocol) {
      return false;
    }
    if (state.nodeFilters.region !== "all" && node.region !== state.nodeFilters.region) {
      return false;
    }
    if (query) {
      const haystack = `${node.name} ${node.original_name} ${node.server} ${node.airport} ${node.protocol} ${node.region}`.toLowerCase();
      if (!haystack.includes(query)) {
        return false;
      }
    }
    return true;
  });
}

function hasActiveNodeFilters() {
  const filters = state.nodeFilters;
  return Boolean(filters.query.trim() || filters.airport !== "all" || filters.protocol !== "all" || filters.region !== "all");
}

function protoClass(protocol) {
  const cleaned = String(protocol || "unknown").toLowerCase().replace(/[^a-z0-9_-]/g, "");
  return cleaned || "unknown";
}

function nodeRowHtml(node) {
  const flag = REGION_FLAGS[node.region] || "";
  const original = node.original_name && node.original_name !== node.name
    ? `<span class="node-original" title="${esc(node.original_name)}">原名 ${esc(node.original_name)}</span>`
    : "";
  const flagHtml = flag ? `<span aria-hidden="true">${flag}</span>` : "";
  const port = node.port != null ? `:${node.port}` : "";
  return `
    <tr>
      <td>
        <div class="node-name">
          <span class="node-primary" title="${esc(node.name)}">${esc(node.name)}</span>
          ${original}
        </div>
      </td>
      <td><span class="proto-badge proto-${esc(protoClass(node.protocol))}">${esc(node.protocol)}</span></td>
      <td><span class="region-cell">${flagHtml}${esc(node.region)}</span></td>
      <td><span class="source-airport" title="${esc(node.airport)}"><span>${esc(node.airport)}</span></span></td>
      <td><span class="server-address" title="${esc(`${node.server}${port}`)}">${esc(node.server)}${esc(port)}</span></td>
      <td>${node.udp ? `<span class="udp-tag">UDP</span>` : `<span class="muted-dash">—</span>`}</td>
    </tr>
  `;
}

function updateNodeResults() {
  const tbody = $("#nodesTableBody");
  if (!tbody) {
    return;
  }
  const filtered = filteredNodes();
  const total = filtered.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  state.nodeFilters.page = Math.min(Math.max(1, state.nodeFilters.page), totalPages);
  const page = state.nodeFilters.page;
  const start = (page - 1) * PAGE_SIZE;
  const rows = filtered.slice(start, start + PAGE_SIZE);

  if (rows.length === 0) {
    tbody.innerHTML = `<tr class="nodes-empty-row"><td colspan="6">没有符合当前筛选条件的节点。调整关键词或筛选项后再试。</td></tr>`;
  } else {
    tbody.innerHTML = rows.map(nodeRowHtml).join("");
  }

  const info = $("#nodeResultInfo");
  if (info) {
    info.innerHTML = total === 0
      ? `未找到匹配节点 · 全量 <strong>${formatNumber(state.nodes.length)}</strong> 个`
      : `匹配 <strong>${formatNumber(total)}</strong> 个节点 · 全量 ${formatNumber(state.nodes.length)} 个`;
  }
  const resetButton = $("#resetNodeFilters");
  if (resetButton) {
    resetButton.disabled = !hasActiveNodeFilters();
  }
  const pagination = $("#nodePagination");
  if (pagination) {
    if (total === 0) {
      pagination.innerHTML = "";
    } else {
      const from = start + 1;
      const to = Math.min(total, start + PAGE_SIZE);
      pagination.innerHTML = `
        <span class="page-info">显示第 ${formatNumber(from)}–${formatNumber(to)} 个，共 <strong>${formatNumber(total)}</strong> 个节点</span>
        <div class="pager-controls">
          <button class="page-button" type="button" data-action="node-prev" ${page <= 1 ? "disabled" : ""}>上一页</button>
          <span class="page-number">${page} / ${totalPages}</span>
          <button class="page-button" type="button" data-action="node-next" ${page >= totalPages ? "disabled" : ""}>下一页</button>
        </div>
      `;
    }
  }
}

function resetNodeFilters() {
  resetNodeFilterState();
  const search = $("#nodeSearch");
  const airport = $("#filterAirport");
  const protocol = $("#filterProtocol");
  const region = $("#filterRegion");
  if (search) search.value = "";
  if (airport) airport.value = "all";
  if (protocol) protocol.value = "all";
  if (region) region.value = "all";
  updateNodeResults();
}

function buildFilterOptions(items, allLabel) {
  return [
    `<option value="all">${allLabel}</option>`,
    ...items.map(([value, count]) => `<option value="${esc(value)}">${esc(value)} · ${count}</option>`),
  ].join("");
}

function renderNodesPage(animate = true) {
  const nodes = state.nodes;
  const airports = countsBy(nodes, (node) => node.airport);
  const protocols = countsBy(nodes, (node) => node.protocol);
  const regions = countsBy(nodes, (node) => node.region);
  const filters = state.nodeFilters;
  const stats = `
    <div class="stat-grid">
      ${statCard("节点总数", formatNumber(nodes.length), "经过推广过滤后的可用节点", ICONS.nodes)}
      ${statCard("来源机场", formatNumber(airports.length), "所有订阅来源覆盖的机场", ICONS.inbox)}
      ${statCard("协议种类", formatNumber(protocols.length), protocols.slice(0, 3).map(([name]) => name).join(" · ") || "暂无协议", ICONS.filter)}
      ${statCard("覆盖地区", formatNumber(regions.length), regions.slice(0, 3).map(([name]) => name).join("、") || "暂无地区", ICONS.route)}
    </div>
  `;
  const head = pageHeaderHtml({
    eyebrow: "NODE LIBRARY",
    title: "节点管理",
    description: "所有订阅来源保留下来的节点。按机场、协议、地区或关键词筛选查看，原始名称和来源机场都会保留。",
    actions: `<button class="btn btn-secondary" type="button" data-action="refresh-nodes"><span class="btn-icon">${ICONS.refresh}</span><span>刷新节点</span></button>`,
  });

  if (nodes.length === 0) {
    renderInto(
      `
      ${head}
      <section class="card">
        <div class="empty-state">
          <span class="empty-icon" aria-hidden="true">${ICONS.nodes}</span>
          <h3>节点库里还没有节点</h3>
          <p>先去订阅管理添加一个订阅并同步节点，再回到这里筛选和查看。</p>
          <button class="btn btn-primary" type="button" data-action="goto-subscriptions">
            <span class="btn-icon">${ICONS.plus}</span>
            <span>前往订阅管理</span>
          </button>
        </div>
      </section>
      `,
      animate,
    );
    return;
  }

  renderInto(
    `
    ${head}
    ${stats}
    <section class="card">
      <div class="table-card-head">
        <h3>节点列表</h3>
        <span class="table-card-count">共 ${formatNumber(nodes.length)} 个节点</span>
      </div>
      <div class="filter-bar">
        <div class="filter-field is-search">
          <label for="nodeSearch">搜索节点</label>
          <div class="search-wrap">
            ${ICONS.search}
            <input class="filter-control" id="nodeSearch" type="search" placeholder="名称、原名、服务器…" value="${esc(filters.query)}" autocomplete="off" spellcheck="false">
          </div>
        </div>
        <div class="filter-field">
          <label for="filterAirport">来源机场</label>
          <select class="filter-control" id="filterAirport">${buildFilterOptions(airports, "全部机场")}</select>
        </div>
        <div class="filter-field">
          <label for="filterProtocol">协议</label>
          <select class="filter-control" id="filterProtocol">${buildFilterOptions(protocols, "全部协议")}</select>
        </div>
        <div class="filter-field">
          <label for="filterRegion">地区</label>
          <select class="filter-control" id="filterRegion">${buildFilterOptions(regions, "全部地区")}</select>
        </div>
        <button class="filter-reset" id="resetNodeFilters" type="button" data-action="reset-node-filters">重置筛选</button>
      </div>
      <div class="table-result-info"><span id="nodeResultInfo"></span></div>
      <div class="table-wrap">
        <table class="admin-table nodes-table">
          <thead>
            <tr>
              <th>节点名称</th>
              <th>协议</th>
              <th>地区</th>
              <th>来源机场</th>
              <th>服务器</th>
              <th>UDP</th>
            </tr>
          </thead>
          <tbody id="nodesTableBody"></tbody>
        </table>
      </div>
      <div class="pagination" id="nodePagination"></div>
    </section>
    `,
    animate,
  );
  updateNodeResults();
}

async function loadNodesPage(seq) {
  resetNodeFilterState();
  renderInto(
    loadingHtml(
      "节点管理",
      "NODE LIBRARY",
      "所有订阅来源保留下来的节点。按机场、协议、地区或关键词筛选查看，原始名称和来源机场都会保留。",
      "正在读取节点库…",
    ),
  );
  try {
    const data = await api.listNodes();
    if (seq !== state.routeSeq) {
      return;
    }
    state.nodes = data.nodes;
    state.nodesLoaded = true;
    updateNavCounts();
    renderNodesPage(true);
  } catch (error) {
    if (seq !== state.routeSeq) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    renderInto(loadErrorHtml("节点管理", error.message, "retry-nodes"));
  }
}

/* ---------- confirm dialog ---------- */

function showConfirm({ title, message, confirmLabel = "确认", danger = false }) {
  if (state.confirmResolver) {
    state.confirmResolver(false);
  }
  dom.confirmTitle.textContent = title;
  dom.confirmMessage.textContent = message;
  dom.confirmOk.textContent = confirmLabel;
  dom.confirmOk.className = danger ? "btn btn-danger" : "btn btn-primary";
  dom.confirmIcon.textContent = danger ? "!" : "?";
  dom.confirmOverlay.hidden = false;
  syncScrollLock();
  window.requestAnimationFrame(() => dom.confirmCancel.focus());
  return new Promise((resolve) => {
    state.confirmResolver = resolve;
  });
}

function closeConfirm(result) {
  if (dom.confirmOverlay.hidden) {
    return;
  }
  dom.confirmOverlay.hidden = true;
  const resolver = state.confirmResolver;
  state.confirmResolver = null;
  syncScrollLock();
  if (resolver) {
    resolver(Boolean(result));
  }
}

/* ---------- sidebar, event handlers ---------- */

function openSidebar() {
  dom.sidebar.classList.add("is-open");
  dom.sidebarBackdrop.hidden = false;
  dom.mobileMenuBtn.setAttribute("aria-expanded", "true");
  syncScrollLock();
}

function closeSidebar() {
  dom.sidebar.classList.remove("is-open");
  dom.sidebarBackdrop.hidden = true;
  dom.mobileMenuBtn.setAttribute("aria-expanded", "false");
  syncScrollLock();
}

function handlePageClick(event) {
  const moduleToggle = event.target.closest("[data-base-module-toggle]");
  if (moduleToggle) {
    toggleBaseConfigModule(moduleToggle);
    return;
  }
  const deliveryTrigger = event.target.closest("[data-delivery-action]");
  if (deliveryTrigger) {
    if (!deliveryTrigger.disabled) {
      handleDeliveryAction(deliveryTrigger.dataset.deliveryAction, deliveryTrigger);
    }
    return;
  }
  const deliveryOpen = event.target.closest("[data-delivery-open]");
  if (deliveryOpen) {
    openDeliveryDrawer(Number(deliveryOpen.dataset.deliveryOpen));
    return;
  }
  const baseTrigger = event.target.closest("[data-base-action]");
  if (baseTrigger) {
    if (!baseTrigger.disabled) {
      handleBaseConfigAction(baseTrigger.dataset.baseAction, baseTrigger);
    }
    return;
  }
  const policyTrigger = event.target.closest("[data-policy-action]");
  if (policyTrigger) {
    if (!policyTrigger.disabled) {
      handlePolicyAction(policyTrigger.dataset.policyAction, policyTrigger);
    }
    return;
  }
  const trigger = event.target.closest("[data-action]");
  if (!trigger || trigger.disabled) {
    return;
  }
  const action = trigger.dataset.action;
  if (action === "add-subscription") {
    openSubscriptionDrawer();
  } else if (action === "save-subscription-schedule") {
    saveSubscriptionSyncSetting();
  } else if (action === "sync-all") {
    syncAll();
  } else if (action === "dedupe-subscription") {
    dedupeOne(Number(trigger.dataset.id));
  } else if (action === "sync-subscription") {
    syncOne(Number(trigger.dataset.id));
  } else if (action === "edit-subscription") {
    const sub = state.subscriptions.find((item) => item.id === Number(trigger.dataset.id));
    if (sub) {
      openSubscriptionDrawer(sub);
    }
  } else if (action === "delete-subscription") {
    deleteSubscriptionById(Number(trigger.dataset.id));
  } else if (action === "reset-node-filters") {
    resetNodeFilters();
  } else if (action === "node-prev") {
    state.nodeFilters.page -= 1;
    updateNodeResults();
  } else if (action === "node-next") {
    state.nodeFilters.page += 1;
    updateNodeResults();
  } else if (action === "goto-subscriptions") {
    location.hash = "#/subscriptions";
  } else if (action === "refresh-nodes") {
    loadNodesPage(++state.routeSeq);
  } else if (action === "retry-subscriptions") {
    loadSubscriptionsPage(++state.routeSeq);
  } else if (action === "retry-nodes") {
    loadNodesPage(++state.routeSeq);
  } else if (action === "retry-base-configs") {
    loadBaseConfigsPage(++state.routeSeq);
  } else if (action === "retry-settings") {
    loadSettingsPage(++state.routeSeq);
  } else if (action === "retry-deliveries") {
    loadDeliveriesPage(++state.routeSeq);
  } else if (action === "refresh-overview" || action === "retry-overview") {
    loadOverviewPage(++state.routeSeq);
  }
}

function handlePageChange(event) {
  const target = event.target;
  if (target.closest("[data-base-config-form]")) {
    if (target.matches("[data-module-enable]")) {
      syncBaseConfigModuleEnabled(target);
    }
    markBaseConfigDirty();
    return;
  }
  if (handlePolicyPageChange(target)) {
    return;
  }
  if (target.id === "filterAirport") {
    state.nodeFilters.airport = target.value;
  } else if (target.id === "filterProtocol") {
    state.nodeFilters.protocol = target.value;
  } else if (target.id === "filterRegion") {
    state.nodeFilters.region = target.value;
  } else {
    return;
  }
  state.nodeFilters.page = 1;
  updateNodeResults();
}

function handlePageInput(event) {
  if (event.target.closest("[data-base-config-form]")) {
    markBaseConfigDirty();
    return;
  }
  if (event.target.matches?.("[data-policy-domain-test-input]")) {
    state.policyTestDomain = event.target.value;
    return;
  }
  if (event.target.id === "policyRuleSetSearch") {
    state.policyRuleSetQuery = event.target.value;
    filterPolicyRuleSetRows(event.target.value);
    return;
  }
  if (event.target.id !== "nodeSearch") {
    return;
  }
  state.nodeFilters.query = event.target.value;
  state.nodeFilters.page = 1;
  updateNodeResults();
}

function bindEvents() {
  dom.loginForm.addEventListener("submit", handleLoginSubmit);
  dom.togglePassword.addEventListener("click", () => {
    const show = dom.loginPassword.type === "password";
    dom.loginPassword.type = show ? "text" : "password";
    dom.togglePassword.textContent = show ? "隐藏" : "显示";
    dom.togglePassword.setAttribute("aria-label", show ? "隐藏密码" : "显示密码");
  });
  dom.logoutBtn.addEventListener("click", handleLogout);
  dom.mobileMenuBtn.addEventListener("click", () => {
    if (dom.sidebar.classList.contains("is-open")) {
      closeSidebar();
    } else {
      openSidebar();
    }
  });
  dom.sidebarBackdrop.addEventListener("click", closeSidebar);
  $$(".nav-item").forEach((item) => item.addEventListener("click", closeSidebar));
  window.addEventListener("hashchange", () => {
    if (state.user) {
      renderRoute();
    }
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 1024 && dom.sidebar.classList.contains("is-open")) {
      closeSidebar();
    }
  });
  dom.pageRoot.addEventListener("click", handlePageClick);
  dom.pageRoot.addEventListener("change", handlePageChange);
  dom.pageRoot.addEventListener("input", handlePageInput);
  dom.pageRoot.addEventListener("submit", handleSettingsSubmit);
  dom.pageRoot.addEventListener("submit", handlePolicyDomainTestSubmit);
  dom.pageRoot.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") {
      return;
    }
    const trigger = event.target.closest?.("[data-delivery-open]");
    if (!trigger) {
      return;
    }
    event.preventDefault();
    openDeliveryDrawer(Number(trigger.dataset.deliveryOpen));
  });
  dom.pageRoot.addEventListener("dragstart", handlePolicyDragStart);
  dom.pageRoot.addEventListener("dragover", handlePolicyDragOver);
  dom.pageRoot.addEventListener("drop", handlePolicyDrop);
  dom.pageRoot.addEventListener("dragend", handlePolicyDragEnd);
  dom.pageRoot.addEventListener("pointerdown", handlePolicyRulePointerDown);
  window.addEventListener("pointermove", handlePolicyRulePointerMove, { passive: false });
  window.addEventListener("pointerup", handlePolicyRulePointerUp);
  window.addEventListener("pointercancel", handlePolicyRulePointerCancel);
  window.addEventListener("scroll", handlePolicyRuleScroll, { passive: true });
  window.addEventListener("blur", cancelPolicyRulePress);
  dom.policyOverlay.addEventListener("click", (event) => {
    if (event.target === dom.policyOverlay || event.target.closest("[data-policy-dialog-close]")) {
      closePolicyDialog();
    } else {
      handlePolicyDialogClick(event);
    }
  });
  dom.policyDialog.addEventListener("submit", handlePolicyDialogSubmit);
  dom.policyDialog.addEventListener("change", handlePolicyDialogChange);
  dom.policyDialog.addEventListener("input", handlePolicyDialogInput);
  dom.drawerOverlay.addEventListener("click", (event) => {
    if (event.target === dom.drawerOverlay) {
      hideDrawer();
    }
  });
  dom.drawerClose.addEventListener("click", () => hideDrawer());
  dom.drawerCancel.addEventListener("click", () => hideDrawer());
  dom.deliveryDrawerOverlay.addEventListener("click", (event) => {
    if (event.target === dom.deliveryDrawerOverlay) {
      hideDeliveryDrawer();
    }
  });
  dom.deliveryDrawerClose.addEventListener("click", () => hideDeliveryDrawer());
  dom.deliveryDrawerCancel.addEventListener("click", () => hideDeliveryDrawer());
  dom.deliveryDrawerDelete.addEventListener("click", () => deleteDeliveryFromDrawer());
  dom.deliveryDrawerForm.addEventListener("submit", saveDelivery);
  dom.deliveryDrawerForm.addEventListener("input", () => hideDeliveryDrawerError());
  dom.subscriptionForm.addEventListener("submit", handleSubscriptionSubmit);
  dom.subscriptionForm.addEventListener("input", (event) => {
    hideDrawerError();
    updateRenamePreview();
    if (event.target === dom.subUa) {
      syncSubscriptionUaPreset();
    }
  });
  dom.subUaPreset.addEventListener("change", () => {
    dom.subUa.value = dom.subUaPreset.value;
    dom.subUa.dispatchEvent(new Event("input", { bubbles: true }));
  });
  dom.subRenameEnabled.addEventListener("change", updateRenamePreview);
  dom.renameTokenPalette.addEventListener("click", (event) => {
    const button = event.target.closest("[data-token]");
    if (!button || dom.subRenameTemplate.disabled) {
      return;
    }
    const input = dom.subRenameTemplate;
    const start = input.selectionStart ?? input.value.length;
    const end = input.selectionEnd ?? start;
    const token = button.dataset.token;
    input.value = `${input.value.slice(0, start)}${token}${input.value.slice(end)}`;
    const cursor = start + token.length;
    input.focus();
    input.setSelectionRange(cursor, cursor);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  dom.confirmCancel.addEventListener("click", () => closeConfirm(false));
  dom.confirmOk.addEventListener("click", () => closeConfirm(true));
  dom.confirmOverlay.addEventListener("click", (event) => {
    if (event.target === dom.confirmOverlay) {
      closeConfirm(false);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    if (state.policyRulePress) {
      cancelPolicyRulePress();
    } else if (!dom.confirmOverlay.hidden) {
      closeConfirm(false);
    } else if (!dom.policyOverlay.hidden) {
      closePolicyDialog();
    } else if (!dom.deliveryDrawerOverlay.hidden) {
      hideDeliveryDrawer();
    } else if (!dom.drawerOverlay.hidden) {
      hideDrawer();
    } else if (dom.sidebar.classList.contains("is-open")) {
      closeSidebar();
    }
  });
}

function collectDom() {
  Object.assign(dom, {
    bootScreen: $("#bootScreen"),
    loginView: $("#loginView"),
    loginForm: $("#loginForm"),
    loginUsername: $("#loginUsername"),
    loginPassword: $("#loginPassword"),
    loginError: $("#loginError"),
    loginSubmit: $("#loginSubmit"),
    loginSubmitLabel: $("#loginSubmitLabel"),
    togglePassword: $("#togglePassword"),
    appShell: $("#appShell"),
    sidebar: $("#sidebar"),
    sidebarBackdrop: $("#sidebarBackdrop"),
    mobileMenuBtn: $("#mobileMenuBtn"),
    topbarCrumb: $("#topbarCrumb"),
    pageRoot: $("#pageRoot"),
    userName: $("#userName"),
    userAvatar: $("#userAvatar"),
    logoutBtn: $("#logoutBtn"),
    navSubscriptionCount: $("#navSubscriptionCount"),
    navNodeCount: $("#navNodeCount"),
    drawerOverlay: $("#drawerOverlay"),
    subscriptionDrawer: $("#subscriptionDrawer"),
    drawerTitle: $("#drawerTitle"),
    drawerSubtitle: $("#drawerSubtitle"),
    drawerClose: $("#drawerClose"),
    subscriptionForm: $("#subscriptionForm"),
    subName: $("#subName"),
    subUrl: $("#subUrl"),
    urlHelp: $("#urlHelp"),
    subUa: $("#subUa"),
    subUaPreset: $("#subUaPreset"),
    subUseProxy: $("#subUseProxy"),
    proxyHelp: $("#proxyHelp"),
    subFilterInvalid: $("#subFilterInvalid"),
    subDedupeEnabled: $("#subDedupeEnabled"),
    subRenameEnabled: $("#subRenameEnabled"),
    renameSettings: $("#renameSettings"),
    renameTokenPalette: $("#renameTokenPalette"),
    subRenameTemplate: $("#subRenameTemplate"),
    renamePreview: $("#renamePreview"),
    drawerError: $("#drawerError"),
    drawerCancel: $("#drawerCancel"),
    drawerSubmit: $("#drawerSubmit"),
    drawerSubmitLabel: $("#drawerSubmitLabel"),
    deliveryDrawerOverlay: $("#deliveryDrawerOverlay"),
    deliveryDrawer: $("#deliveryDrawer"),
    deliveryDrawerTitle: $("#deliveryDrawerTitle"),
    deliveryDrawerSubtitle: $("#deliveryDrawerSubtitle"),
    deliveryDrawerClose: $("#deliveryDrawerClose"),
    deliveryDrawerForm: $("#deliveryDrawerForm"),
    deliveryName: $("#deliveryName"),
    deliveryDescription: $("#deliveryDescription"),
    deliveryPolicyId: $("#deliveryPolicyId"),
    deliveryBaseConfigId: $("#deliveryBaseConfigId"),
    deliveryDrawerSubscriptions: $("#deliveryDrawerSubscriptions"),
    deliveryDrawerPreviewBlock: $("#deliveryDrawerPreviewBlock"),
    deliveryDrawerPreview: $("#deliveryDrawerPreview"),
    deliveryDrawerError: $("#deliveryDrawerError"),
    deliveryDrawerDelete: $("#deliveryDrawerDelete"),
    deliveryDrawerCancel: $("#deliveryDrawerCancel"),
    deliveryDrawerSubmit: $("#deliveryDrawerSubmit"),
    deliveryDrawerSubmitLabel: $("#deliveryDrawerSubmitLabel"),
    confirmOverlay: $("#confirmOverlay"),
    confirmTitle: $("#confirmTitle"),
    confirmMessage: $("#confirmMessage"),
    confirmIcon: $("#confirmIcon"),
    confirmCancel: $("#confirmCancel"),
    confirmOk: $("#confirmOk"),
    policyOverlay: $("#policyOverlay"),
    policyDialog: $("#policyDialog"),
    toastStack: $("#toastStack"),
  });
}

/* ---------- policy & routing ---------- */

const POLICY_DEFAULT_HEALTH_URL = "https://www.gstatic.com/generate_204";
const POLICY_TYPE_LABELS = {
  select: "select · 手动选择",
  "url-test": "url-test · 自动测速",
  fallback: "fallback · 故障转移",
  "load-balance": "load-balance · 负载均衡",
};
const POLICY_HEALTH_TYPES = new Set(["url-test", "fallback", "load-balance"]);
const POLICY_BUILTINS = ["DIRECT", "REJECT"];
const POLICY_CUSTOM_RULE_TYPE_GROUPS = [
  {
    label: "域名",
    types: [
      { type: "DOMAIN", label: "DOMAIN · 完整域名", placeholder: "example.com", help: "只匹配这个完整域名。" },
      { type: "DOMAIN-SUFFIX", label: "DOMAIN-SUFFIX · 域名后缀", placeholder: "example.com", help: "匹配 example.com 本身及其所有子域名。" },
      { type: "DOMAIN-KEYWORD", label: "DOMAIN-KEYWORD · 域名关键词", placeholder: "example", help: "域名中包含这个关键词时匹配。" },
      { type: "DOMAIN-WILDCARD", label: "DOMAIN-WILDCARD · 域名通配符", placeholder: "*.example.com", help: "支持 * 和 ? 通配符。" },
      { type: "DOMAIN-REGEX", label: "DOMAIN-REGEX · 域名正则", placeholder: "^ads.*example", help: "使用正则表达式匹配域名。" },
      { type: "GEOSITE", label: "GEOSITE · GeoSite 分类", placeholder: "cn / category-ai-chat-!cn", help: "匹配 GeoSite 分类，需要 Mihomo 具备 GeoSite 数据。" },
    ],
  },
  {
    label: "IP",
    types: [
      { type: "IP-CIDR", label: "IP-CIDR · IP 段", placeholder: "203.0.113.0/24", help: "匹配 IPv4 或 IPv6 网段。" },
      { type: "IP-CIDR6", label: "IP-CIDR6 · IPv6 段（别名）", placeholder: "2001:db8::/32", help: "与 IP-CIDR 效果相同，是 IPv6 方向的别名。" },
      { type: "IP-SUFFIX", label: "IP-SUFFIX · IP 后缀", placeholder: "8.8.8.8/24", help: "按 IP 后缀匹配。" },
      { type: "IP-ASN", label: "IP-ASN · IP 所属 ASN", placeholder: "13335", help: "填写 ASN 数字，也可以写 AS13335。" },
      { type: "GEOIP", label: "GEOIP · IP 国家/地区", placeholder: "CN", help: "填写两位国家/地区代码，需要 GeoIP 数据。" },
      { type: "SRC-IP-CIDR", label: "SRC-IP-CIDR · 来源 IP 段", placeholder: "192.168.1.0/24", help: "匹配来源地址所在的 IP 段。" },
      { type: "SRC-IP-SUFFIX", label: "SRC-IP-SUFFIX · 来源 IP 后缀", placeholder: "192.168.1.201/24", help: "按来源 IP 后缀匹配。" },
      { type: "SRC-IP-ASN", label: "SRC-IP-ASN · 来源 IP ASN", placeholder: "9808", help: "填写来源地址的 ASN 数字。" },
      { type: "SRC-GEOIP", label: "SRC-GEOIP · 来源 IP 国家/地区", placeholder: "CN", help: "填写两位国家/地区代码。" },
    ],
  },
  {
    label: "端口与入站",
    types: [
      { type: "DST-PORT", label: "DST-PORT · 目标端口", placeholder: "80 / 8000-9000 / 443,8443", help: "支持单个端口、端口范围，以及用 / 或 , 分隔多个。" },
      { type: "SRC-PORT", label: "SRC-PORT · 来源端口", placeholder: "7777", help: "支持单个端口或端口范围。" },
      { type: "IN-PORT", label: "IN-PORT · 入站端口", placeholder: "7890", help: "匹配客户端接入 Mihomo 的入站端口。" },
      { type: "IN-TYPE", label: "IN-TYPE · 入站类型", placeholder: "SOCKS/HTTP", help: "例如 SOCKS/HTTP。" },
      { type: "IN-USER", label: "IN-USER · 入站用户名", placeholder: "mihomo", help: "多个用户名可用 / 分隔。" },
      { type: "IN-NAME", label: "IN-NAME · 入站名称", placeholder: "listener-name", help: "匹配入站监听器名称。" },
    ],
  },
  {
    label: "进程与系统",
    types: [
      { type: "PROCESS-NAME", label: "PROCESS-NAME · 进程名", placeholder: "chrome.exe", help: "匹配进程名；Android 上可匹配包名。" },
      { type: "PROCESS-NAME-WILDCARD", label: "PROCESS-NAME-WILDCARD · 进程名通配符", placeholder: "*telegram*", help: "进程名通配符，仅支持 * 和 ?。" },
      { type: "PROCESS-NAME-REGEX", label: "PROCESS-NAME-REGEX · 进程名正则", placeholder: ".*telegram.*", help: "使用正则表达式匹配进程名。" },
      { type: "PROCESS-PATH", label: "PROCESS-PATH · 进程路径", placeholder: "/usr/bin/wget", help: "匹配完整进程路径。" },
      { type: "PROCESS-PATH-WILDCARD", label: "PROCESS-PATH-WILDCARD · 进程路径通配符", placeholder: "/usr/*/wget", help: "路径通配符，仅支持 * 和 ?。" },
      { type: "PROCESS-PATH-REGEX", label: "PROCESS-PATH-REGEX · 进程路径正则", placeholder: ".*bin/wget", help: "使用正则表达式匹配进程路径。" },
      { type: "UID", label: "UID · 用户 ID", placeholder: "1001", help: "匹配 Linux 用户 ID。" },
      { type: "NETWORK", label: "NETWORK · 网络类型", placeholder: "tcp / udp", help: "只能是 tcp 或 udp。" },
      { type: "DSCP", label: "DSCP · DSCP 标记", placeholder: "4", help: "0–63 的整数，仅适用于 TPROXY UDP 入站。" },
    ],
  },
  {
    label: "外部 RULE-SET",
    types: [
      { type: "RULE-SET", label: "RULE-SET · 外部规则集文件", placeholder: "", help: "填写规则文件 URL、规则集 key、behavior 和 format，系统会先创建自定义规则集，再把 RULE-SET 规则加入当前方案。" },
    ],
  },
];

function policyCurrent() {
  return state.policyDetail?.policy || null;
}

function policyRuleSetById(id) {
  return state.policyRuleSets.find((item) => item.id === Number(id)) || null;
}

function policyRuleSetSourceLabel(ruleSet) {
  const url = String(ruleSet?.url || "");
  if (!url) {
    return "";
  }
  try {
    const pathname = new URL(url).pathname;
    const marker = pathname.indexOf("/geo/");
    return decodeURI(marker >= 0 ? pathname.slice(marker + 1) : pathname.split("/").pop() || url);
  } catch {
    return url;
  }
}

function policyRuleSetLabel(ruleSet, fallback = "规则集") {
  return ruleSet?.key || fallback;
}

function policyRuleSetBehaviorLabel(behavior) {
  return { domain: "域名规则", ipcidr: "IP 规则", classical: "经典规则" }[behavior] || String(behavior || "未知");
}

function policyRuleIsRuleSet(rule) {
  return rule?.rule_set_id !== undefined && rule?.rule_set_id !== null;
}

function policyRuleDisplayLabel(rule, fallback = "规则") {
  if (policyRuleIsRuleSet(rule)) {
    return policyRuleSetLabel(
      policyRuleSetById(rule.rule_set_id),
      `规则集 #${rule.rule_set_id}`,
    );
  }
  if (rule?.type) {
    return `${rule.type} ${rule.value || ""}`.trim();
  }
  return fallback;
}

function policyCustomRuleTypeSpec(type) {
  for (const group of POLICY_CUSTOM_RULE_TYPE_GROUPS) {
    const found = group.types.find((item) => item.type === type);
    if (found) {
      return found;
    }
  }
  return null;
}

function policyGroupByKey(key, policy = policyCurrent()) {
  return policy?.groups?.find((group) => group.key === key) || null;
}

function policyGroupName(key) {
  return policyGroupByKey(key)?.name || key;
}

function policyTemplateName(key) {
  return state.policyTemplates.find((item) => item.key === key)?.name || key || "自定义";
}

function policyTargetFromValue(value) {
  const text = String(value || "");
  const split = text.indexOf(":");
  const kind = split >= 0 ? text.slice(0, split) : "group";
  const rest = split >= 0 ? text.slice(split + 1) : text;
  return kind === "builtin"
    ? { kind: "builtin", name: rest }
    : { kind: "group", key: rest };
}

function policyTargetValue(target) {
  if (!target) {
    return "";
  }
  return target.kind === "builtin" ? `builtin:${target.name}` : `group:${target.key}`;
}

function policyTargetLabel(target, policy = policyCurrent()) {
  if (!target) {
    return "未设置";
  }
  return target.kind === "builtin" ? target.name : policyGroupByKey(target.key, policy)?.name || target.key;
}

function policyTargetOptionsHtml(selected, policy = policyCurrent()) {
  if (!policy) {
    return "";
  }
  const options = [];
  for (const group of policy.groups) {
    options.push(
      `<option value="group:${esc(group.key)}" ${policyTargetValue(selected) === `group:${group.key}` ? "selected" : ""}>${esc(group.name)}</option>`,
    );
  }
  const builtins = [...new Set([...POLICY_BUILTINS, ...(selected?.kind === "builtin" ? [selected.name] : [])])];
  for (const name of builtins) {
    options.push(
      `<option value="builtin:${esc(name)}" ${policyTargetValue(selected) === `builtin:${name}` ? "selected" : ""}>${esc(name)}</option>`,
    );
  }
  return options.join("");
}

function policyFormatInterval(seconds) {
  const value = Number(seconds || 0);
  if (!value) {
    return "未设置";
  }
  if (value % 86400 === 0) {
    return `${value / 86400} 天`;
  }
  if (value % 3600 === 0) {
    return `${value / 3600} 小时`;
  }
  return `${value} 秒`;
}

async function loadPoliciesPage(seq) {
  renderInto(
    loadingHtml(
      "策略与分流",
      "POLICY STUDIO",
      "读取策略方案、规则集与节点库。",
      "正在读取策略与分流…",
    ),
    false,
  );
  try {
    const [policiesData, templatesData, ruleSetsData, nodesData] = await Promise.all([
      api.listPolicies(),
      api.listPolicyTemplates(),
      api.listRuleSets(),
      api.listNodes(),
    ]);
    if (seq !== state.routeSeq) {
      return;
    }
    state.policies = policiesData.policies || [];
    state.policyTemplates = templatesData.templates || [];
    state.policyRuleSets = ruleSetsData.rule_sets || [];
    state.nodes = nodesData.nodes || [];
    state.nodesLoaded = true;
    state.policiesLoaded = true;
    updateNavCounts();

    state.policyId = null;
    state.policyDetail = null;
    state.policyDirty = false;
    if (!["groups", "rules", "test"].includes(state.policyTab)) {
      state.policyTab = "groups";
    }
    renderPoliciesPage(true);
  } catch (error) {
    if (accountHandler(error) || seq !== state.routeSeq) {
      return;
    }
    renderInto(
      loadErrorHtml(
        "策略与分流",
        error.message || "读取策略方案失败",
        "retry-policies",
      ).replace('data-action="retry-policies"', 'data-policy-action="retry-policies"'),
      false,
    );
  }
}

function renderPolicyPreview(preview, dirty) {
  const warnings = preview?.warnings || [];
  const errors = preview?.errors || [];
  const warningItems = warnings
    .slice(0, 6)
    .map((warning) => `<li>${esc(warning.message || warning)}</li>`)
    .join("");
  const extraWarnings = warnings.length > 6 ? `<li>还有 ${warnings.length - 6} 条提示…</li>` : "";
  const errorItems = errors.map((error) => `<li>${esc(error)}</li>`).join("");
  return `
    <aside class="card policy-preview" aria-label="生成片段预览">
      <div class="policy-preview-head">
        <div>
          <p class="eyebrow">GENERATED SNIPPET</p>
          <h3>生成片段预览</h3>
        </div>
        <button class="btn btn-secondary btn-sm" type="button" data-policy-action="copy-preview">复制 YAML</button>
      </div>
      <div class="policy-preview-stats">
        <span>${formatNumber(policyCurrent()?.groups?.length || 0)} 个策略组</span>
        <span>${formatNumber(preview?.rule_count || 0)} 条启用规则</span>
        <span>${formatNumber(preview?.provider_count || 0)} 个规则集</span>
      </div>
      ${dirty ? `<div class="policy-preview-stale">有未保存更改；当前预览对应上次保存的版本。</div>` : ""}
      ${errors.length ? `<div class="policy-preview-errors"><strong>需要处理</strong><ul>${errorItems}</ul></div>` : ""}
      ${warnings.length ? `<div class="policy-preview-warnings"><strong>${warnings.length} 条提示</strong><ul>${warningItems}${extraWarnings}</ul></div>` : ""}
      <pre class="policy-yaml" tabindex="0"><code>${esc(preview?.yaml || "")}</code></pre>
    </aside>
  `;
}

function renderPolicyEmptyPage() {
  const cards = state.policyTemplates
    .map(
      (template, index) => `
        <article class="card policy-template-card">
          <div class="policy-template-index">0${index + 1}</div>
          <h3>${esc(template.name)}</h3>
          <p>${esc(template.description)}</p>
          <button class="btn btn-secondary btn-sm" type="button" data-policy-action="open-template-dialog" data-template="${esc(template.key)}">用${esc(template.name)}创建</button>
        </article>
      `,
    )
    .join("");
  return state.policyTemplates.length
    ? `<section class="policy-template-grid">${cards}</section>`
    : `<section class="card"><div class="empty-state"><h3>还没有可用的模板</h3><p>请先确认服务端已初始化规则集和策略模板。</p></div></section>`;
}

function renderPolicyListPage() {
  const rows = state.policies
    .map(
      (policy) => `
        <button class="profile-row profile-row-button" type="button" data-policy-action="open-policy" data-policy-id="${policy.id}" aria-label="编辑策略方案 ${esc(policy.name)}">
          <span class="profile-row-main">
            <span class="profile-row-heading">
              <span class="profile-row-icon" aria-hidden="true">${ICONS.route}</span>
              <span class="profile-row-copy">
                <span class="profile-row-title">${esc(policy.name)}</span>
                <span class="profile-row-meta">
                  <span class="tag is-on">${esc(policyTemplateName(policy.template))}</span>
                  <span>${formatNumber(policy.group_count || 0)} 个策略组</span>
                  <span>${formatNumber(policy.rule_count || 0)} 条分流规则</span>
                  <span title="${esc(formatFullDate(policy.updated_at))}">更新于 ${esc(relativeTime(policy.updated_at))}</span>
                </span>
              </span>
            </span>
            <span class="profile-row-desc">${esc(policy.description || "未填写方案说明。")}</span>
          </span>
          <span class="profile-row-open">打开编辑 ${ICONS.edit}</span>
        </button>
      `,
    )
    .join("");
  return `
    <section class="card profile-panel">
      <div class="profile-panel-head">
        <div>
          <h3>已保存的策略方案</h3>
          <p>点击任意条目进入策略组和分流规则编辑；保存后返回这里。</p>
        </div>
        <span class="table-card-count">${formatNumber(state.policies.length)} 个方案</span>
      </div>
      <div class="profile-list">${rows}</div>
    </section>
  `;
}

function renderPolicyToolbar(policy) {
  const dirty = state.policyDirty;
  return `
    <section class="card policy-toolbar">
      <div class="policy-toolbar-main">
        <div class="policy-select-row">
          <button class="btn btn-secondary btn-sm" type="button" data-policy-action="back-to-policies">← 返回方案列表</button>
          <span class="tag is-on">${esc(policyTemplateName(policy.template))}</span>
          <span class="policy-save-state ${dirty ? "is-dirty" : ""}">${state.policySaving ? "正在保存…" : dirty ? "未保存更改" : "已保存"}</span>
        </div>
        <h3 class="policy-editor-name">${esc(policy.name)}</h3>
        <p class="policy-desc">${esc(policy.description || "")}</p>
      </div>
      <div class="policy-toolbar-actions">
        <button class="btn btn-secondary btn-sm" type="button" data-policy-action="delete-policy" ${state.policySaving ? "disabled" : ""}>删除方案</button>
        <button class="btn btn-primary btn-sm" type="button" data-policy-action="save-policy" ${!dirty || state.policySaving ? "disabled" : ""}>${state.policySaving ? "保存中…" : "保存更改"}</button>
      </div>
    </section>
  `;
}

function renderPolicyTabs(policy) {
  const tabs = [
    ["groups", "策略组", policy.groups.length],
    ["rules", "分流规则", policy.rules.length],
    ["test", "域名测试", null],
  ];
  return `
    <div class="policy-tabs" role="tablist" aria-label="策略与分流分区">
      ${tabs
        .map(
          ([key, label, count]) => `
            <button class="policy-tab ${state.policyTab === key ? "is-active" : ""}" type="button" role="tab" aria-selected="${state.policyTab === key}" data-policy-action="set-policy-tab" data-tab="${key}">
              <span>${esc(label)}</span>${count === null ? "" : `<span class="policy-tab-count">${formatNumber(count)}</span>`}
            </button>
          `,
        )
        .join("")}
    </div>
  `;
}

function policyShorten(value, maxLength = 72) {
  const text = String(value ?? "");
  return text.length > maxLength ? `${text.slice(0, maxLength)}…` : text;
}

function policyNodeDisplayName(key) {
  return state.nodes.find((node) => node.key === key)?.name || key;
}

function policyGroupMembersSummaryHtml(group, summary) {
  const groupMembers = group.members.filter((member) => member.kind === "group").map((member) => policyGroupName(member.key));
  const builtinMembers = group.members.filter((member) => member.kind === "builtin").map((member) => member.name);
  const nodeMembers = group.members.filter((member) => member.kind === "node");
  const nodeMemberNames = nodeMembers.map((member) => policyNodeDisplayName(member.key));
  const parts = [];
  if (group.include_all) {
    const count = !state.policyDirty && summary ? `（命中 ${formatNumber(summary.auto_node_count)} 个节点）` : "";
    parts.push(`<span class="policy-row-value">自动纳入全部节点${esc(count)}</span>`);
    if (group.filter) {
      parts.push(`<span class="policy-row-code">filter: <code title="${esc(group.filter)}">${esc(policyShorten(group.filter))}</code></span>`);
    }
    if (group.exclude_filter) {
      parts.push(`<span class="policy-row-code">exclude-filter: <code title="${esc(group.exclude_filter)}">${esc(policyShorten(group.exclude_filter))}</code></span>`);
    }
    const extras = [];
    if (groupMembers.length) {
      extras.push(`策略组：${esc(groupMembers.join("、"))}`);
    }
    if (builtinMembers.length) {
      extras.push(`内置：${esc(builtinMembers.join("、"))}`);
    }
    if (extras.length) {
      parts.push(`<span class="policy-row-value">另含 ${extras.join(" · ")}</span>`);
    }
  } else {
    if (groupMembers.length) {
      parts.push(`<span class="policy-row-value">策略组：${esc(groupMembers.join("、"))}</span>`);
    }
    if (builtinMembers.length) {
      parts.push(`<span class="policy-row-value">内置：${esc(builtinMembers.join("、"))}</span>`);
    }
    if (nodeMemberNames.length) {
      const names = nodeMemberNames.length <= 2
        ? nodeMemberNames.map((name) => esc(name)).join("、")
        : `${formatNumber(nodeMemberNames.length)} 个具体节点`;
      parts.push(`<span class="policy-row-value">节点：${names}</span>`);
    }
  }
  return parts.length
    ? parts.join(`<span class="policy-sep">·</span>`)
    : `<span class="policy-muted">未设置节点或策略组</span>`;
}

function renderPolicyGroupsTab(policy) {
  const previewGroups = new Map((state.policyDetail?.preview?.groups || []).map((item) => [item.key, item]));
  const cards = policy.groups
    .map((group) => {
      const summary = state.policyDirty ? null : previewGroups.get(group.key);
      const referencedRules = policy.rules.filter((rule) => rule.target?.kind === "group" && rule.target.key === group.key);
      const ruleSetNames = [...new Set(referencedRules.filter(policyRuleIsRuleSet).map((rule) => policyRuleSetLabel(policyRuleSetById(rule.rule_set_id), `规则集 #${rule.rule_set_id}`)))];
      const customRuleLabels = [...new Set(referencedRules.filter((rule) => !policyRuleIsRuleSet(rule)).map((rule) => policyRuleDisplayLabel(rule)))];
      const visibleRuleSetNames = ruleSetNames.slice(0, 6);
      const moreRuleSets = ruleSetNames.length > visibleRuleSetNames.length
        ? `<span class="policy-muted">+${formatNumber(ruleSetNames.length - visibleRuleSetNames.length)}</span>`
        : "";
      const visibleCustomRuleLabels = customRuleLabels.slice(0, 4);
      const moreCustomRules = customRuleLabels.length > visibleCustomRuleLabels.length
        ? `<span class="policy-muted">+${formatNumber(customRuleLabels.length - visibleCustomRuleLabels.length)}</span>`
        : "";
      return `
        <article class="policy-group-card" draggable="true" data-policy-group-card="${esc(group.key)}">
          <span class="policy-drag-handle" title="拖动调整策略组顺序" aria-hidden="true">⋮⋮</span>
          <div class="policy-group-main">
            <div class="policy-group-head">
              <div class="policy-group-title">
                <h3>${esc(group.name)}</h3>
                <span class="tag">${esc(POLICY_TYPE_LABELS[group.type] || group.type)}</span>
                <code class="policy-group-key">${esc(group.key)}</code>
              </div>
            </div>
            <div class="policy-group-summary">
              <div class="policy-group-summary-row">
                <span class="policy-kicker">节点 / 策略组</span>
                <div class="policy-row-values">${policyGroupMembersSummaryHtml(group, summary)}</div>
              </div>
              <div class="policy-group-summary-row">
                <span class="policy-kicker">规则集</span>
                <div class="policy-row-values">
                  ${visibleRuleSetNames.length ? visibleRuleSetNames.map((name) => `<span class="policy-rule-chip">${esc(name)}</span>`).join("") : `<span class="policy-muted">未应用规则集</span>`}
                  ${moreRuleSets}
                </div>
              </div>
              ${customRuleLabels.length ? `<div class="policy-group-summary-row">
                <span class="policy-kicker">自定义规则</span>
                <div class="policy-row-values">
                  ${visibleCustomRuleLabels.map((label) => `<span class="policy-rule-chip">${esc(label)}</span>`).join("")}
                  ${moreCustomRules}
                </div>
              </div>` : ""}
            </div>
          </div>
          <div class="policy-group-actions">
            <button class="btn btn-secondary btn-sm" type="button" data-policy-action="edit-group" data-group-key="${esc(group.key)}">编辑</button>
            <button class="btn btn-secondary btn-sm" type="button" data-policy-action="delete-group" data-group-key="${esc(group.key)}">删除</button>
          </div>
        </article>
      `;
    })
    .join("");
  return `
    <section class="policy-section">
      <div class="policy-section-head">
        <div>
          <h3>策略组</h3>
          <p>一个策略组一行。拖动左侧手柄调整顺序；点击“编辑”可在同一个弹窗里修改成员并添加、移除或移动这个组的规则集。</p>
        </div>
        <button class="btn btn-primary btn-sm" type="button" data-policy-action="add-group"><span class="btn-icon">${ICONS.plus}</span><span>添加策略组</span></button>
      </div>
      <div class="policy-group-list">${cards || `<div class="empty-state"><h3>至少需要一个策略组</h3></div>`}</div>
    </section>
  `;
}

function renderPoliciesPage(animate = true) {
  const head = pageHeaderHtml({
    eyebrow: "POLICY STUDIO",
    title: "策略与分流",
    description:
      "按条目管理 Mihomo 策略方案：点击一个方案进入编辑，保存后返回列表。策略组可拖拽排序；点击“编辑”在同一个弹窗里管理成员和应用的规则集；分流规则从上到下匹配。",
    actions: state.policyId
      ? ""
      : `<button class="btn btn-primary" type="button" data-policy-action="open-template-dialog"><span class="btn-icon">${ICONS.plus}</span><span>从模板新建</span></button>`,
  });
  if (!state.policies.length) {
    const empty = `<section class="card"><div class="empty-state"><span class="empty-icon" aria-hidden="true">${ICONS.route}</span><h3>还没有策略方案</h3><p>从模板新建一个策略方案；保存后会显示在方案列表中，点击条目即可进入编辑。</p></div></section>`;
    renderInto(`${head}${empty}${renderPolicyEmptyPage()}`, animate);
    return;
  }
  if (!state.policyId) {
    renderInto(`${head}${renderPolicyListPage()}`, animate);
    return;
  }
  const policy = policyCurrent();
  if (!policy) {
    renderInto(`${head}<section class="card"><div class="loading-block"><span class="load-spinner" aria-hidden="true"></span><span>正在读取策略方案…</span></div></section>`, animate);
    return;
  }

  let tabBody = "";
  if (state.policyTab === "groups") {
    tabBody = renderPolicyGroupsTab(policy);
  } else if (state.policyTab === "test") {
    tabBody = renderPolicyTestTab(policy);
  } else {
    tabBody = renderPolicyRulesTab(policy);
  }

  renderInto(
    `
      ${head}
      ${renderPolicyToolbar(policy)}
      ${renderPolicyTabs(policy)}
      ${state.policyDirty ? `<div class="policy-unsaved-banner">有未保存的更改。保存后，成员和规则集的修改才会写入策略方案。</div>` : ""}
      <div class="policy-main">${tabBody}</div>
    `,
    animate,
  );
}

function renderPolicyRulesTab(policy) {
  const rows = policy.rules
    .map((rule, index) => {
      const isRuleSet = policyRuleIsRuleSet(rule);
      const ruleSet = isRuleSet ? policyRuleSetById(rule.rule_set_id) : null;
      const targetText = policyTargetLabel(rule.target, policy);
      const expression = isRuleSet
        ? `RULE-SET,${ruleSet?.key || "?"},${targetText}${rule.no_resolve ? ",no-resolve" : ""}`
        : `${rule.type || "?"},${rule.value || "?"},${targetText}${rule.no_resolve ? ",no-resolve" : ""}`;
      return `
        <div class="policy-rule-card ${rule.enabled ? "" : "is-disabled"}" data-policy-rule-row="${index}" data-policy-rule-kind="${isRuleSet ? "rule-set" : "custom"}">
          <div class="policy-rule-order" title="长按条目拖动可调整顺序">${String(index + 1).padStart(2, "0")}</div>
          <div class="policy-rule-body">
            <div class="policy-rule-head">
              ${isRuleSet
                ? `<strong>${esc(policyRuleSetLabel(ruleSet, `规则集 #${rule.rule_set_id}`))}</strong>
                   <span class="tag">${esc(policyRuleSetBehaviorLabel(ruleSet?.behavior))}</span>`
                : `<strong class="policy-custom-rule-type">${esc(rule.type || "?")}</strong>
                   <code class="policy-rule-value">${esc(rule.value || "?")}</code>
                   <span class="tag">自定义</span>`}
            </div>
            <div class="policy-rule-controls">
              <label>出口 <select class="filter-control policy-rule-target" data-policy-rule-target="${index}">${policyTargetOptionsHtml(rule.target, policy)}</select></label>
              <label class="policy-check-label"><input type="checkbox" data-policy-rule-no-resolve="${index}" ${rule.no_resolve ? "checked" : ""}> <span><code>no-resolve</code></span></label>
              <label class="policy-check-label"><input type="checkbox" data-policy-rule-enabled="${index}" ${rule.enabled ? "checked" : ""}> <span>启用</span></label>
            </div>
            <code class="policy-rule-expression">${esc(expression)}</code>
          </div>
          <div class="policy-rule-actions">
            <button class="policy-move-btn" type="button" data-policy-action="move-rule" data-rule-index="${index}" data-direction="-1" title="上移规则" aria-label="上移第 ${index + 1} 条规则" ${index === 0 ? "disabled" : ""}>↑</button>
            <button class="policy-move-btn" type="button" data-policy-action="move-rule" data-rule-index="${index}" data-direction="1" title="下移规则" aria-label="下移第 ${index + 1} 条规则" ${index === policy.rules.length - 1 ? "disabled" : ""}>↓</button>
            <button class="icon-button" type="button" data-policy-action="delete-rule" data-rule-index="${index}" title="删除规则" aria-label="删除第 ${index + 1} 条规则">${ICONS.trash}</button>
          </div>
        </div>
      `;
    })
    .join("");
  return `
    <section class="policy-section">
      <div class="policy-section-head">
        <div>
          <h3>分流规则</h3>
          <p>规则从上到下匹配，第一条命中生效。长按条目并拖动可调整顺序，右侧 ↑ ↓ 可逐条微调；MATCH 固定最后一条。可以添加自定义匹配条件或从规则集目录添加 RULE-SET，任何策略组都可作为出口。</p>
        </div>
        <div class="policy-rule-add-actions">
          <button class="btn btn-primary btn-sm" type="button" data-policy-action="add-custom-rule"><span class="btn-icon">${ICONS.plus}</span><span>添加自定义规则</span></button>
          <button class="btn btn-secondary btn-sm" type="button" data-policy-action="add-rule"><span class="btn-icon">${ICONS.plus}</span><span>从规则集目录添加</span></button>
        </div>
      </div>
      <div class="policy-rule-list">
        ${rows || `<div class="policy-empty-block">还没有分流规则。可以“添加自定义规则”，或“从规则集目录添加”一个 RULE-SET；也可以到“策略组”页点击“编辑”，在组弹窗里直接搜索并添加规则集。</div>`}
        <div class="policy-rule-card is-match">
          <div class="policy-rule-order">END</div>
          <div class="policy-rule-body">
            <div class="policy-rule-head"><strong>兜底规则 MATCH</strong><code>MATCH</code><span class="tag">固定末尾</span></div>
            <div class="policy-rule-controls">
              <label>出口 <select class="filter-control policy-rule-target" data-policy-match-target>${policyTargetOptionsHtml(policy.match_target, policy)}</select></label>
            </div>
            <p class="policy-rule-note">前面所有 RULE-SET 都没有命中时，流量进入这个出口。</p>
          </div>
        </div>
      </div>
    </section>
  `;
}

/* ---------- policy domain test ---------- */

function policyDraftPayload(policy) {
  return {
    groups: policy.groups,
    rules: policy.rules,
    match_target: policy.match_target,
  };
}

function policyDraftSignature(policy) {
  return JSON.stringify(policyDraftPayload(policy));
}

function resetPolicyTestState() {
  state.policyTestRequestSeq += 1;
  state.policyTestDomain = "";
  state.policyTestLoading = false;
  state.policyTestResult = null;
  state.policyTestError = "";
  state.policyTestSignature = "";
}

function renderPolicyRouteSteps(route) {
  const steps = Array.isArray(route?.steps) ? route.steps : [];
  if (!steps.length) {
    return `<div class="policy-domain-test-empty">没有可展示的策略路径。</div>`;
  }
  return `<div class="policy-domain-route" role="list" aria-label="策略路径">${steps
    .map((step, index) => {
      const kindLabel =
        step.kind === "group"
          ? step.group_type || "group"
          : step.kind === "builtin"
            ? "内置出口"
            : step.kind === "node"
              ? "节点"
              : "未知";
      const dynamic = ["url-test", "fallback", "load-balance"].includes(step.group_type);
      const candidateText =
        dynamic && step.candidate_count
          ? ` · ${formatNumber(step.candidate_count)} 个候选`
          : "";
      return `
        <div class="policy-domain-route-step ${index === steps.length - 1 ? "is-terminal" : ""} ${step.kind === "builtin" ? "is-builtin" : ""}" role="listitem">
          <span class="policy-domain-route-step-top">
            <span class="policy-domain-route-kind">${esc(kindLabel)}</span>
            <strong>${esc(step.name || "—")}</strong>
          </span>
          ${step.note ? `<span class="policy-domain-route-step-note">${esc(step.note)}${candidateText}</span>` : ""}
        </div>
        ${index < steps.length - 1 ? `<span class="policy-domain-route-arrow" aria-hidden="true">→</span>` : ""}
      `;
    })
    .join("")}</div>`;
}

function policyDomainRouteTerminalNote(route) {
  const terminal = route?.terminal;
  if (terminal === "dynamic") {
    return "路径按策略组的默认成员顺序静态推导；url-test / fallback / load-balance 组的最终节点由客户端运行时决定，手动切换过策略组后实际出口也可能不同。";
  }
  if (["empty", "missing", "cycle"].includes(terminal)) {
    return "路径推导在当前策略组中断，请检查该策略组是否还有可用成员。";
  }
  return "路径按策略组的默认成员顺序推导（select 取第一个成员，节点按当前节点库顺序）；客户端里手动切换过策略组后，实际出口可能不同。";
}

function policyDomainUndeterminedHtml(undetermined) {
  if (!undetermined.length) {
    return "";
  }
  return `
    <div class="policy-domain-warning">
      <div class="policy-domain-warning-head">
        <strong>有 ${formatNumber(undetermined.length)} 条规则无法仅凭域名判断</strong>
        <span>这些规则排在命中结果之前，需要目标 IP、端口、进程或入站连接等额外信息，测试时已跳过；客户端实际运行时可能先命中它们，实际出口可能不同。</span>
      </div>
      <details class="policy-domain-warning-details">
        <summary>查看未判断的规则</summary>
        <ul>
          ${undetermined
            .map(
              (item) => `
                <li>
                  <span class="policy-domain-undetermined-number">#${esc(item.rule_number)}</span>
                  <code>${esc(item.expression || "")}</code>
                  <span class="policy-domain-undetermined-reason">${esc(item.reason || "")}</span>
                </li>
              `,
            )
            .join("")}
        </ul>
      </details>
    </div>
  `;
}

function renderPolicyDomainTestResult(result) {
  const matched = result?.matched || {};
  const target = matched.target || {};
  const undetermined = Array.isArray(result?.undetermined) ? result.undetermined : [];
  const stats = result?.stats || {};
  const isMatch = matched.kind === "match";
  const badge = isMatch ? "命中 MATCH" : `命中规则 #${matched.rule_number}`;
  const ruleLabel = isMatch
    ? "未命中域名规则，使用兜底规则"
    : matched.kind === "rule_set"
      ? "命中的规则（规则集）"
      : "命中的规则（自定义）";
  const checked = Number(stats.checked_domain_rules || 0);
  return `
    <div class="policy-domain-result">
      <div class="policy-domain-result-head">
        <div class="policy-domain-result-domain">
          <span class="policy-domain-result-kicker">测试域名</span>
          <strong class="mono">${esc(result?.domain || "")}</strong>
        </div>
        <span class="policy-domain-result-badge ${isMatch ? "is-match" : ""}">${esc(badge)}</span>
      </div>
      <div class="policy-domain-rule">
        <div class="policy-domain-rule-label">${esc(ruleLabel)}</div>
        <code class="policy-domain-rule-expression">${esc(matched.expression || "")}</code>
        <div class="policy-domain-rule-target">规则出口 → <strong>${esc(target.name || "—")}</strong></div>
      </div>
      <div class="policy-domain-route-block">
        <div class="policy-domain-route-title">策略路径</div>
        ${renderPolicyRouteSteps(result?.route)}
        <p class="policy-domain-route-note">${esc(policyDomainRouteTerminalNote(result?.route))}</p>
      </div>
      ${policyDomainUndeterminedHtml(undetermined)}
      <div class="policy-domain-result-foot">已按顺序检查 ${formatNumber(checked)} 条域名规则${undetermined.length ? `；${formatNumber(undetermined.length)} 条需要额外信息的规则未参与判断` : ""}。</div>
    </div>
  `;
}

function renderPolicyTestTab(policy) {
  const signature = policyDraftSignature(policy);
  if (state.policyTestResult && state.policyTestSignature !== signature) {
    state.policyTestResult = null;
    state.policyTestError = "";
  }
  const enabledCount = policy.rules.filter((rule) => rule.enabled !== false).length;
  const disabledCount = policy.rules.length - enabledCount;
  const busy = state.policyTestLoading;
  let body;
  if (busy) {
    body = `<div class="policy-domain-test-status"><span class="load-spinner" aria-hidden="true"></span><span>正在按规则顺序匹配，并加载需要的规则集…</span></div>`;
  } else if (state.policyTestError) {
    body = `<div class="policy-domain-test-error" role="alert"><strong>测试未完成</strong><p>${esc(state.policyTestError)}</p></div>`;
  } else if (state.policyTestResult) {
    body = renderPolicyDomainTestResult(state.policyTestResult);
  } else {
    body = `<div class="policy-domain-test-empty">输入一个具体域名开始测试，例如 <code>www.google.com</code>。测试按当前方案（包含尚未保存的修改）的分流规则顺序模拟匹配。</div>`;
  }
  return `
    <section class="policy-section policy-test-section">
      <div class="policy-section-head">
        <div>
          <h3>域名测试</h3>
          <p>输入一个具体域名，按当前方案的分流规则顺序模拟匹配（包含未保存的修改），查看命中的规则以及出口策略组的完整路径。</p>
        </div>
      </div>
      <form class="policy-domain-test-form" data-policy-domain-test-form novalidate>
        <label class="policy-domain-test-label" for="policyDomainTestInput">测试域名</label>
        <input class="text-input mono-input policy-domain-test-input" id="policyDomainTestInput" name="domain" type="text" value="${esc(state.policyTestDomain || "")}" placeholder="例如 www.google.com" autocomplete="off" autocapitalize="off" spellcheck="false" data-policy-domain-test-input ${busy ? "disabled" : ""}>
        <button class="btn btn-primary btn-sm" type="submit" ${busy ? "disabled" : ""}>${busy ? "测试中…" : "开始测试"}</button>
      </form>
      <div class="policy-domain-test-meta">
        <span>当前方案：${formatNumber(enabledCount)} 条启用规则${disabledCount ? `，${formatNumber(disabledCount)} 条已停用` : ""}</span>
        <span>仅按域名相关规则判断；IP、端口、进程等规则无法仅凭域名确定，会在结果中提示。</span>
      </div>
      ${body}
    </section>
  `;
}

function handlePolicyDomainTestSubmit(event) {
  const form = event.target.closest?.("[data-policy-domain-test-form]");
  if (!form) {
    return;
  }
  event.preventDefault();
  runPolicyDomainTest();
}

async function runPolicyDomainTest() {
  const policy = policyCurrent();
  if (!policy || state.policyTestLoading) {
    return;
  }
  const input = $("[data-policy-domain-test-input]", dom.pageRoot);
  const domain = String(input ? input.value : state.policyTestDomain || "").trim();
  state.policyTestDomain = domain;
  if (!domain) {
    state.policyTestError = "请输入要测试的域名";
    state.policyTestResult = null;
    renderPoliciesPage(false);
    $("[data-policy-domain-test-input]", dom.pageRoot)?.focus();
    return;
  }
  const seq = ++state.policyTestRequestSeq;
  const policyId = state.policyId;
  const signature = policyDraftSignature(policy);
  state.policyTestLoading = true;
  state.policyTestError = "";
  state.policyTestResult = null;
  renderPoliciesPage(false);
  try {
    const data = await api.testPolicyDomain({
      domain,
      policy: policyDraftPayload(policy),
    });
    if (seq !== state.policyTestRequestSeq || state.policyId !== policyId) {
      return;
    }
    state.policyTestResult = data;
    state.policyTestSignature = signature;
  } catch (error) {
    if (seq !== state.policyTestRequestSeq || state.policyId !== policyId) {
      return;
    }
    if (accountHandler(error)) {
      return;
    }
    state.policyTestError = error.message || "域名测试失败";
  } finally {
    if (seq === state.policyTestRequestSeq) {
      state.policyTestLoading = false;
      if (state.user && state.route === "/policies" && state.policyId === policyId) {
        renderPoliciesPage(false);
      }
    }
  }
}

function renderPolicyRuleSetsTab(policy) {
  const query = (state.policyRuleSetQuery || "").trim().toLowerCase();
  const rows = state.policyRuleSets
    .map((ruleSet) => {
      const searchText = `${ruleSet.name} ${ruleSet.key} ${ruleSet.category || ""} ${ruleSet.behavior} ${ruleSet.format} ${ruleSet.source} ${ruleSet.url}`.toLowerCase();
      const hidden = query && !searchText.includes(query);
      const localRefs = policy.rules.filter((rule) => rule.rule_set_id === ruleSet.id).length;
      const urlText = ruleSet.url.replace(/^https?:\/\//, "");
      const sourceLabel = ruleSet.source === "custom" ? "自定义" : "内置";
      return `
        <div class="policy-ruleset-row" data-ruleset-row data-search="${esc(searchText)}" ${hidden ? "hidden" : ""}>
          <div class="policy-ruleset-main">
            <div class="policy-ruleset-title">
              <strong>${esc(ruleSet.name)}</strong>
              <code>${esc(ruleSet.key)}</code>
              <span class="tag ${ruleSet.source === "custom" ? "is-on" : ""}">${sourceLabel}</span>
            </div>
            <div class="policy-ruleset-meta">${esc(ruleSet.category || "未分类")} · ${esc(ruleSet.behavior)} · ${esc(ruleSet.format)} · 每 ${esc(policyFormatInterval(ruleSet.interval))} 更新</div>
            <div class="policy-ruleset-url" title="${esc(ruleSet.url)}">${esc(urlText)}</div>
          </div>
          <div class="policy-ruleset-side">
            <span class="policy-ruleset-refs">本方案引用 ${formatNumber(localRefs)}</span>
            ${ruleSet.source === "custom" ? `<button class="icon-button" type="button" data-policy-action="delete-ruleset" data-ruleset-id="${ruleSet.id}" title="删除自定义规则集" aria-label="删除规则集 ${esc(ruleSet.name)}">${ICONS.trash}</button>` : ""}
          </div>
        </div>
      `;
    })
    .join("");
  return `
    <section class="policy-section">
      <div class="policy-section-head">
        <div>
          <h3>规则集库</h3>
          <p>内置规则来自 MetaCubeX meta-rules-dat；新增自定义规则集后，可在任何策略组或分流规则里引用它。</p>
        </div>
        <button class="btn btn-primary btn-sm" type="button" data-policy-action="add-ruleset"><span class="btn-icon">${ICONS.plus}</span><span>添加自定义规则集</span></button>
      </div>
      <div class="policy-ruleset-toolbar">
        <label for="policyRuleSetSearch">搜索规则集</label>
        <input class="filter-control" id="policyRuleSetSearch" type="search" placeholder="名称、key、分类、URL…" value="${esc(state.policyRuleSetQuery || "")}" autocomplete="off" spellcheck="false">
      </div>
      <div class="policy-ruleset-list">
        ${rows || `<div class="policy-empty-block">还没有规则集。</div>`}
        <div class="policy-empty-block" data-policy-ruleset-no-results ${!query ? "hidden" : ""}>没有匹配的规则集。</div>
      </div>
    </section>
  `;
}

function filterPolicyRuleSetRows(query) {
  const needle = String(query || "").trim().toLowerCase();
  const rows = [...document.querySelectorAll("[data-ruleset-row]")];
  let visible = 0;
  rows.forEach((row) => {
    const matches = !needle || String(row.dataset.search || "").includes(needle);
    row.hidden = !matches;
    if (matches) {
      visible += 1;
    }
  });
  const empty = document.querySelector("[data-policy-ruleset-no-results]");
  if (empty) {
    empty.hidden = visible !== 0;
  }
}

function policyDialogHeader(title, subtitle) {
  return `
    <div class="policy-dialog-head">
      <div>
        <p class="eyebrow">POLICY DIALOG</p>
        <h2 id="policyDialogTitle">${esc(title)}</h2>
        <p>${esc(subtitle || "")}</p>
      </div>
      <button class="policy-dialog-close" type="button" data-policy-dialog-close aria-label="关闭">×</button>
    </div>
    <div class="policy-dialog-error" role="alert" hidden></div>
  `;
}

function policyDialogFooter(submitLabel) {
  return `
    <div class="policy-dialog-foot">
      <button class="btn btn-secondary" type="button" data-policy-dialog-close>取消</button>
      <button class="btn btn-primary" type="submit">${esc(submitLabel)}</button>
    </div>
  `;
}

function openPolicyDialog(dialog) {
  state.policyDialog = dialog;
  renderPolicyDialog();
  if (dialog.type === "group") {
    updatePolicyGroupMemberSummary();
  }
  dom.policyOverlay.hidden = false;
  syncScrollLock();
  const firstInput = dom.policyDialog.querySelector("input:not([type=hidden]):not([type=radio]), select, textarea");
  window.requestAnimationFrame(() => firstInput?.focus());
}

function closePolicyDialog() {
  state.policyDialog = null;
  dom.policyOverlay.hidden = true;
  dom.policyDialog.replaceChildren();
  syncScrollLock();
}

function renderPolicyDialog() {
  const dialog = state.policyDialog;
  if (!dialog) {
    return;
  }
  if (dialog.type === "template") {
    dom.policyDialog.innerHTML = policyTemplateDialogHtml(dialog);
  } else if (dialog.type === "group") {
    dom.policyDialog.innerHTML = policyGroupDialogHtml(dialog);
  } else if (dialog.type === "rule") {
    dom.policyDialog.innerHTML = policyRuleDialogHtml(dialog);
  } else if (dialog.type === "custom-rule") {
    dom.policyDialog.innerHTML = policyCustomRuleDialogHtml();
  } else if (dialog.type === "ruleset") {
    dom.policyDialog.innerHTML = policyRuleSetDialogHtml();
  }
}

function policyTemplateDialogHtml(dialog) {
  const selected = dialog.template || state.policyTemplates[0]?.key || "standard";
  return `
    <form class="policy-dialog-form" data-policy-dialog-form="template" novalidate>
      ${policyDialogHeader("从模板新建方案", "三段模板都会生成可编辑的策略组和分流规则。模板内容创建后与模板定义独立。")}
      <div class="policy-dialog-body">
        <label class="field-label" for="policyNewName">方案名称</label>
        <input class="text-input" id="policyNewName" name="name" type="text" maxlength="80" placeholder="例如：标准分流" autocomplete="off">
        <label class="field-label" for="policyNewDescription">方案说明（可选）</label>
        <textarea class="text-input policy-textarea" id="policyNewDescription" name="description" maxlength="600" rows="2"></textarea>
        <div class="policy-template-options" role="radiogroup" aria-label="选择模板">
          ${state.policyTemplates
            .map(
              (template) => `
                <label class="policy-template-option">
                  <input type="radio" name="policyTemplate" value="${esc(template.key)}" ${template.key === selected ? "checked" : ""}>
                  <span>
                    <strong>${esc(template.name)}</strong>
                    <small>${esc(template.description)}</small>
                  </span>
                </label>
              `,
            )
            .join("")}
        </div>
        <p class="field-help">地区组按当前节点库实际存在的地区生成；完整版包含全部内置服务组。所有预设策略组的规则集都可以添加、删除和移动。</p>
      </div>
      ${policyDialogFooter("创建方案")}
    </form>
  `;
}

function policyGroupTypeVisibility(type) {
  document.querySelectorAll("[data-policy-type-only]").forEach((element) => {
    const allowed = String(element.dataset.policyTypeOnly || "").split(" ");
    element.hidden = !allowed.includes(type);
  });
}

function policyGroupRuleEntries(dialog) {
  return (dialog.rulesDraft || [])
    .map((rule, globalIndex) => ({ rule, globalIndex }))
    .filter(
      (entry) =>
        policyRuleIsRuleSet(entry.rule) &&
        entry.rule.target?.kind === "group" &&
        entry.rule.target.key === dialog.draftKey,
    );
}

function policyGroupAppliedRulesHtml(dialog) {
  const entries = policyGroupRuleEntries(dialog);
  if (!entries.length) {
    return `<div class="policy-empty-block">当前策略组还没有应用规则集。在上方搜索并点击一个规则集即可添加。</div>`;
  }
  return entries
    .map((entry, index) => {
      const ruleSet = policyRuleSetById(entry.rule.rule_set_id);
      const name = policyRuleSetLabel(ruleSet, `规则集 #${entry.rule.rule_set_id}`);
      return `
        <div class="policy-applied-rule-row" data-policy-applied-rule="${index}">
          <span class="policy-applied-index">${String(index + 1).padStart(2, "0")}</span>
          <span class="policy-applied-main">
            <strong>${esc(name)}</strong>
            <span class="tag">${esc(policyRuleSetBehaviorLabel(ruleSet?.behavior))}</span>
            ${entry.rule.no_resolve ? `<span class="tag">no-resolve</span>` : ""}
          </span>
          <span class="policy-applied-actions">
            <button class="policy-move-btn" type="button" data-policy-dialog-move-rule="-1" data-group-rule-index="${index}" title="上移规则集" aria-label="上移第 ${index + 1} 个规则集" ${index === 0 ? "disabled" : ""}>↑</button>
            <button class="policy-move-btn" type="button" data-policy-dialog-move-rule="1" data-group-rule-index="${index}" title="下移规则集" aria-label="下移第 ${index + 1} 个规则集" ${index === entries.length - 1 ? "disabled" : ""}>↓</button>
            <button class="icon-button" type="button" data-policy-dialog-remove-rule="${index}" title="移除规则集" aria-label="移除第 ${index + 1} 个规则集">${ICONS.trash}</button>
          </span>
        </div>
      `;
    })
    .join("");
}

function policyGroupRuleSearchResultsHtml(dialog) {
  const query = String(dialog.ruleQuery || "").trim().toLowerCase();
  if (!query) {
    return "";
  }
  const applied = new Set(
    policyGroupRuleEntries(dialog).map((entry) => entry.rule.rule_set_id),
  );
  const matches = state.policyRuleSets
    .filter(
      (ruleSet) =>
        `${ruleSet.name} ${ruleSet.key} ${ruleSet.category || ""} ${ruleSet.behavior} ${ruleSet.format || ""} ${ruleSet.url || ""} ${ruleSet.description || ""}`
          .toLowerCase()
          .includes(query),
    )
    .slice(0, 30);
  if (!matches.length) {
    return `<div class="policy-rule-search-empty">没有匹配的规则集。可以尝试文件名或路径中的关键词，例如 google、deepseek。</div>`;
  }
  return matches
    .map((ruleSet) => {
      const isApplied = applied.has(ruleSet.id);
      return `
        <button class="policy-rule-search-item ${isApplied ? "is-applied" : ""}" type="button" data-policy-dialog-add-rule-set="${ruleSet.id}" ${isApplied ? "disabled" : ""}>
          <span class="policy-rule-search-main">
            <strong>${esc(policyRuleSetLabel(ruleSet, "规则集"))}</strong>
            <small>${esc(policyRuleSetBehaviorLabel(ruleSet.behavior))} · ${esc(String(ruleSet.format || "").toUpperCase() || "—")}</small>
          </span>
          <span class="policy-rule-search-add">${isApplied ? "✓ 已应用" : "＋ 添加"}</span>
        </button>
      `;
    })
    .join("");
}

function policyGroupRulesEditorInnerHtml(dialog) {
  return `
    <legend>应用的规则集 <span>在本弹窗内添加和管理；顺序影响该组的规则匹配</span></legend>
    <div class="policy-rules-editor-search">
      <label class="field-label" for="policyGroupRuleSearch">搜索并添加规则集</label>
      <input class="filter-control" id="policyGroupRuleSearch" type="search" placeholder="输入关键词，例如 Gemini、OpenAI、YouTube…" value="${esc(dialog.ruleQuery || "")}" autocomplete="off" spellcheck="false">
    </div>
    <div class="policy-rule-search-results" id="policyGroupRuleResults" ${dialog.ruleQuery ? "" : "hidden"}>${policyGroupRuleSearchResultsHtml(dialog)}</div>
    <div class="policy-applied-rules" id="policyGroupAppliedRules">${policyGroupAppliedRulesHtml(dialog)}</div>
  `;
}

function refreshPolicyGroupRulesEditor({ focusSearch = false } = {}) {
  const dialog = state.policyDialog;
  if (!dialog || dialog.type !== "group") {
    return;
  }
  const editor = dom.policyDialog.querySelector("#policyGroupRulesEditor");
  if (editor) {
    editor.innerHTML = policyGroupRulesEditorInnerHtml(dialog);
  }
  if (focusSearch) {
    const search = dom.policyDialog.querySelector("#policyGroupRuleSearch");
    if (search) {
      search.focus();
      search.setSelectionRange(search.value.length, search.value.length);
    }
  }
}

function addPolicyGroupDraftRule(ruleSetId) {
  const dialog = state.policyDialog;
  const ruleSet = policyRuleSetById(ruleSetId);
  if (!dialog || dialog.type !== "group" || !ruleSet || !dialog.draftKey) {
    return;
  }
  const entries = policyGroupRuleEntries(dialog);
  if (entries.some((entry) => entry.rule.rule_set_id === ruleSet.id)) {
    return;
  }
  const newRule = {
    rule_set_id: ruleSet.id,
    target: { kind: "group", key: dialog.draftKey },
    no_resolve: ruleSet.behavior === "ipcidr",
    enabled: true,
  };
  const ruleSetAlreadyListed = dialog.rulesDraft.some(
    (rule) => rule.rule_set_id === ruleSet.id,
  );
  const insertAt = ruleSetAlreadyListed
    ? entries.length
      ? entries[entries.length - 1].globalIndex + 1
      : dialog.rulesDraft.length
    : 0;
  dialog.rulesDraft.splice(insertAt, 0, newRule);
  refreshPolicyGroupRulesEditor({ focusSearch: true });
}

function removePolicyGroupDraftRule(index) {
  const dialog = state.policyDialog;
  if (!dialog || dialog.type !== "group") {
    return;
  }
  const entries = policyGroupRuleEntries(dialog);
  const entry = entries[index];
  if (!entry) {
    return;
  }
  dialog.rulesDraft.splice(entry.globalIndex, 1);
  refreshPolicyGroupRulesEditor();
}

function movePolicyGroupDraftRule(index, direction) {
  const dialog = state.policyDialog;
  if (!dialog || dialog.type !== "group") {
    return;
  }
  const entries = policyGroupRuleEntries(dialog);
  const targetIndex = index + direction;
  if (index < 0 || index >= entries.length || targetIndex < 0 || targetIndex >= entries.length) {
    return;
  }
  const first = entries[index];
  const second = entries[targetIndex];
  const temp = dialog.rulesDraft[first.globalIndex];
  dialog.rulesDraft[first.globalIndex] = dialog.rulesDraft[second.globalIndex];
  dialog.rulesDraft[second.globalIndex] = temp;
  refreshPolicyGroupRulesEditor();
}

function handlePolicyDialogClick(event) {
  const dialog = state.policyDialog;
  if (!dialog || dialog.type !== "group") {
    return false;
  }
  const addButton = event.target.closest("[data-policy-dialog-add-rule-set]");
  if (addButton) {
    addPolicyGroupDraftRule(Number(addButton.dataset.policyDialogAddRuleSet));
    return true;
  }
  const removeButton = event.target.closest("[data-policy-dialog-remove-rule]");
  if (removeButton) {
    removePolicyGroupDraftRule(Number(removeButton.dataset.policyDialogRemoveRule));
    return true;
  }
  const moveButton = event.target.closest("[data-policy-dialog-move-rule]");
  if (moveButton) {
    if (!moveButton.disabled) {
      movePolicyGroupDraftRule(
        Number(moveButton.dataset.groupRuleIndex),
        Number(moveButton.dataset.policyDialogMoveRule),
      );
    }
    return true;
  }
  return false;
}

function policyGroupDialogHtml(dialog) {
  const policy = policyCurrent();
  const existing = dialog.groupKey ? policyGroupByKey(dialog.groupKey, policy) : null;
  const editing = Boolean(existing);
  const groupKey = existing?.key || "";
  const type = existing?.type || "select";
  const includeAll = Boolean(existing?.include_all);
  const existingMembers = existing?.members || [];
  const existingGroupKeys = new Set(existingMembers.filter((member) => member.kind === "group").map((member) => member.key));
  const existingBuiltinNames = new Set(existingMembers.filter((member) => member.kind === "builtin").map((member) => member.name));
  const builtinNames = [...new Set([...POLICY_BUILTINS, ...existingBuiltinNames])];
  const healthHidden = (allowed) => (allowed.includes(type) ? "" : "hidden");
  const otherGroups = policy.groups.filter((group) => group.key !== groupKey);
  const memberSummary = [];
  if (includeAll) memberSummary.push("自动纳入全部节点");
  if (existingGroupKeys.size) memberSummary.push(`${existingGroupKeys.size} 个嵌套策略组`);
  if (existingBuiltinNames.size) memberSummary.push(`${existingBuiltinNames.size} 个特殊节点`);
  if (!memberSummary.length) memberSummary.push("尚未设置成员");
  return `
    <form class="policy-dialog-form" data-policy-dialog-form="group" data-policy-member-mode="${includeAll ? "dynamic" : "fixed"}" novalidate>
      ${policyDialogHeader(editing ? `编辑策略组 · ${existing.name}` : "添加策略组", "保存后还需要点击页面顶部的“保存更改”，新方案设置才会生效。")}
      <div class="policy-dialog-body">
        <section class="policy-edit-section" aria-labelledby="policyBasicDataTitle">
          <div class="policy-edit-section-head">
            <span class="policy-edit-number">01</span>
            <div class="policy-edit-section-title">
              <h3 id="policyBasicDataTitle">基础数据</h3>
              <p>名称、类型以及该类型需要的健康检查或负载均衡参数。</p>
            </div>
          </div>
          <div class="policy-edit-section-body">
            <div class="policy-form-grid">
              <label class="field-label" for="policyGroupName">策略组名称</label>
              <label class="field-label" for="policyGroupType">类型</label>
              <input class="text-input" id="policyGroupName" name="name" type="text" maxlength="80" required value="${esc(existing?.name || "")}" placeholder="例如：🤖 AI 服务" autocomplete="off">
              <select class="filter-control" id="policyGroupType" name="type">
                ${Object.entries(POLICY_TYPE_LABELS)
                  .map(([value, label]) => `<option value="${value}" ${value === type ? "selected" : ""}>${esc(label)}</option>`)
                  .join("")}
              </select>
            </div>
            ${groupKey ? `<p class="field-help">内部 key：<code>${esc(groupKey)}</code>。规则通过 key 引用策略组，重命名不会断开引用。</p>` : ""}
            <div class="policy-form-grid policy-form-grid-2" data-policy-type-only="url-test fallback load-balance" ${healthHidden("url-test fallback load-balance")}>
              <label class="field-label" for="policyGroupUrl">健康检查 URL</label>
              <label class="field-label" for="policyGroupInterval">检查间隔（秒）<code>interval</code></label>
              <input class="text-input mono-input" id="policyGroupUrl" name="url" type="text" maxlength="500" value="${esc(existing?.url || POLICY_DEFAULT_HEALTH_URL)}" autocomplete="off" spellcheck="false">
              <input class="text-input" id="policyGroupInterval" name="interval" type="number" min="1" max="86400" value="${esc(existing?.interval || 300)}">
            </div>
            <div class="policy-form-grid policy-form-grid-single" data-policy-type-only="url-test" ${healthHidden("url-test")}>
              <label class="field-label" for="policyGroupTolerance">延迟容差（ms）<code>tolerance</code></label>
              <input class="text-input" id="policyGroupTolerance" name="tolerance" type="number" min="0" max="60000" value="${esc(existing?.tolerance || 20)}">
            </div>
            <div class="policy-form-grid policy-form-grid-single" data-policy-type-only="load-balance" ${healthHidden("load-balance")}>
              <label class="field-label" for="policyGroupStrategy">负载均衡策略 <code>strategy</code></label>
              <select class="filter-control" id="policyGroupStrategy" name="strategy">
                ${["consistent-hashing", "round-robin", "sticky-sessions"]
                  .map((value) => `<option value="${value}" ${value === (existing?.strategy || "consistent-hashing") ? "selected" : ""}>${value}</option>`)
                  .join("")}
              </select>
            </div>
          </div>
        </section>

        <details class="policy-edit-section policy-collapsible-section" id="policyGroupMembersSection">
          <summary class="policy-edit-section-head">
            <span class="policy-edit-number">02</span>
            <span class="policy-edit-section-title">
              <strong>纳入的节点或者策略组</strong>
              <small id="policyGroupMembersCount">${esc(memberSummary.join(" · "))}</small>
            </span>
          </summary>
          <div class="policy-edit-section-body">
            <label class="policy-switch-row" for="policyGroupIncludeAll">
              <span><strong>纳入全部节点</strong><small>对应 Mihomo 的 <code>include-all</code>。勾选后按节点名筛选自动纳入节点；三个条件都留空就是全部节点。不勾选则不纳入任何节点，但仍可以嵌套策略组和选择特殊节点。</small></span>
              <input id="policyGroupIncludeAll" type="checkbox" ${includeAll ? "checked" : ""}>
            </label>
            <div id="policyDynamicMemberFields" ${includeAll ? "" : "hidden"}>
              <div class="policy-form-grid policy-form-grid-single">
                <label class="field-label" for="policyGroupFilter">节点名筛选 <code>filter</code></label>
                <input class="text-input mono-input" id="policyGroupFilter" name="filter" type="text" maxlength="1200" value="${esc(existing?.filter || "")}" placeholder="例如：(?i)香港|Hongkong|HK" autocomplete="off" spellcheck="false">
                <label class="field-label" for="policyGroupExcludeFilter">排除节点名 <code>exclude-filter</code></label>
                <input class="text-input mono-input" id="policyGroupExcludeFilter" name="exclude_filter" type="text" maxlength="1200" value="${esc(existing?.exclude_filter || "")}" placeholder="可选：用反引号分隔多个正则" autocomplete="off" spellcheck="false">
                <label class="field-label" for="policyGroupExcludeType">排除协议类型 <code>exclude-type</code></label>
                <input class="text-input mono-input" id="policyGroupExcludeType" name="exclude_type" type="text" maxlength="300" value="${esc(existing?.exclude_type || "")}" placeholder="例如：ss|http" autocomplete="off" spellcheck="false">
              </div>
              <p class="field-help">节点由 Mihomo 在加载配置时按节点显示名实时匹配，不需要逐个勾选；以后新增的匹配节点会自动进入。排除协议类型用 | 分隔多个协议，只排除自动纳入的代理节点。</p>
            </div>

            <details class="policy-member-subdetails policy-nested-groups" id="policyNestedGroupsPicker">
              <summary><span>嵌套策略组</span><small id="policyNestedGroupCount">已选 ${existingGroupKeys.size} 个</small></summary>
              ${otherGroups.length
                ? `<div class="policy-member-grid">${otherGroups
                    .map(
                      (group) => `
                        <label class="policy-check-row"><input type="checkbox" data-policy-member-kind="group" value="${esc(group.key)}" ${existingGroupKeys.has(group.key) ? "checked" : ""}><span><strong>${esc(group.name)}</strong><small>${esc(group.type)}</small></span></label>
                      `,
                    )
                    .join("")}</div>`
                : `<p class="field-help">还没有其他策略组可嵌套。</p>`}
            </details>

            <div class="policy-special-node-block">
              <div class="policy-panel-subhead"><strong>特殊节点（内置出口）</strong><small>DIRECT 直连、REJECT 拒绝，作为成员写入 proxies</small></div>
              <div class="policy-member-grid policy-special-node-grid">
                ${builtinNames.map((name) => `<label class="policy-check-row"><input type="checkbox" data-policy-member-kind="builtin" value="${esc(name)}" ${existingBuiltinNames.has(name) ? "checked" : ""}><span><strong>${esc(name)}</strong></span></label>`).join("")}
              </div>
            </div>

          </div>
        </details>

        <section class="policy-edit-section" aria-labelledby="policyRulesSectionTitle">
          <div class="policy-edit-section-head">
            <span class="policy-edit-number">03</span>
            <div class="policy-edit-section-title">
              <h3 id="policyRulesSectionTitle">应用的规则集</h3>
              <p>在本弹窗内搜索、添加和调整顺序；顺序影响该组的规则匹配。</p>
            </div>
          </div>
          <fieldset class="policy-member-section" id="policyGroupRulesEditor">
            ${policyGroupRulesEditorInnerHtml(dialog)}
          </fieldset>
        </section>
      </div>
      ${policyDialogFooter(editing ? "应用修改" : "添加策略组")}
    </form>
  `;
}

function updatePolicyGroupMemberSummary() {
  const dialog = state.policyDialog;
  if (!dialog || dialog.type !== "group" || !dom.policyDialog) {
    return;
  }
  const includeAll = Boolean(
    dom.policyDialog.querySelector("#policyGroupIncludeAll")?.checked,
  );
  const dynamicFields = dom.policyDialog.querySelector("#policyDynamicMemberFields");
  if (dynamicFields) dynamicFields.hidden = !includeAll;
  const selectedGroups = dom.policyDialog.querySelectorAll(
    'input[data-policy-member-kind="group"]:checked',
  ).length;
  const selectedBuiltins = dom.policyDialog.querySelectorAll(
    'input[data-policy-member-kind="builtin"]:checked',
  ).length;
  const parts = [];
  if (includeAll) parts.push("自动纳入全部节点");
  if (selectedGroups) parts.push(`${selectedGroups} 个嵌套策略组`);
  if (selectedBuiltins) parts.push(`${selectedBuiltins} 个特殊节点`);
  const summary = dom.policyDialog.querySelector("#policyGroupMembersCount");
  if (summary) summary.textContent = parts.length ? parts.join(" · ") : "尚未设置成员";
  const nestedCount = dom.policyDialog.querySelector("#policyNestedGroupCount");
  if (nestedCount) nestedCount.textContent = `已选 ${selectedGroups} 个`;
}

function policyRuleDialogHtml(dialog) {
  const policy = policyCurrent();
  const groupKey = dialog.groupKey || "";
  const fromGroup = Boolean(groupKey && policyGroupByKey(groupKey, policy));
  const defaultTarget = fromGroup
    ? { kind: "group", key: groupKey }
    : { kind: "group", key: policyGroupByKey("select", policy)?.key || policy?.groups?.[0]?.key || "" };
  const sortedRuleSets = [...state.policyRuleSets].sort((left, right) => String(left.key).localeCompare(String(right.key)));
  const selectedRuleSet = sortedRuleSets[0] || null;
  return `
    <form class="policy-dialog-form" data-policy-dialog-form="rule" novalidate>
      ${policyDialogHeader(fromGroup ? `为「${policyGroupByKey(groupKey, policy)?.name || groupKey}」添加规则集` : "添加 RULE-SET 规则", fromGroup ? "新规则会插入在该组已有规则之后；随后可在分流规则里调整顺序，也可随时删除。" : "新规则会插入规则列表末尾；可在分流规则页上移或下移。")}
      <div class="policy-dialog-body">
        <label class="field-label" for="policyRuleSetSearchDialog">搜索规则集</label>
        <input class="filter-control" id="policyRuleSetSearchDialog" type="search" placeholder="例如：sky、dell、deepseek、google…" autocomplete="off" spellcheck="false">
        <label class="field-label" for="policyRuleSetSelect">规则集</label>
        <select class="filter-control" id="policyRuleSetSelect" name="rule_set_id" ${selectedRuleSet ? "" : "disabled"}>
          ${sortedRuleSets
            .map(
              (ruleSet) =>
                `<option value="${ruleSet.id}" data-rule-set-search="${esc(`${ruleSet.name} ${ruleSet.key} ${ruleSet.behavior} ${ruleSet.format} ${ruleSet.url} ${ruleSet.description || ""}`.toLowerCase())}">${esc(ruleSet.key)} · ${esc(policyRuleSetBehaviorLabel(ruleSet.behavior))}</option>`,
            )
            .join("")}
        </select>
        <p class="field-help" id="policyRuleSetSearchEmpty" hidden>没有匹配的规则集，可以清空搜索或尝试其他关键词。</p>
        <div class="policy-form-grid">
          <label class="field-label" for="policyRuleTargetSelect">出口策略组</label>
          <select class="filter-control" id="policyRuleTargetSelect" name="target">${policyTargetOptionsHtml(defaultTarget, policy)}</select>
          <label class="field-label" for="policyRuleNoResolve">规则选项</label>
          <label class="policy-check-label"><input id="policyRuleNoResolve" type="checkbox" ${selectedRuleSet?.behavior === "ipcidr" ? "checked" : ""}> <span><code>no-resolve</code>：不对域名做 DNS 解析</span></label>
        </div>
        <p class="field-help">RULE-SET 会引用内置规则集目录里的规则；规则集 key 会出现在生成的 <code>rule-providers</code> 中。</p>
      </div>
      ${policyDialogFooter("添加到规则列表")}
    </form>
  `;
}

function updatePolicyCustomRuleTypeFields(type = null) {
  const typeValue =
    type || dom.policyDialog.querySelector("#policyCustomRuleType")?.value || "DOMAIN-SUFFIX";
  const spec = policyCustomRuleTypeSpec(typeValue);
  const valueField = dom.policyDialog.querySelector("#policyCustomRuleValueField");
  const ruleSetFields = dom.policyDialog.querySelector("#policyCustomRuleRuleSetFields");
  const valueInput = dom.policyDialog.querySelector("#policyCustomRuleValue");
  const help = dom.policyDialog.querySelector("#policyCustomRuleHelp");
  const isRuleSet = typeValue === "RULE-SET";
  if (valueField) valueField.hidden = isRuleSet;
  if (ruleSetFields) ruleSetFields.hidden = !isRuleSet;
  if (valueInput && spec) valueInput.placeholder = spec.placeholder || "";
  if (help && spec) help.textContent = spec.help || "";
}

function policyCustomRuleDialogHtml() {
  const policy = policyCurrent();
  const defaultType = "DOMAIN-SUFFIX";
  const initialSpec = policyCustomRuleTypeSpec(defaultType);
  const defaultTarget = {
    kind: "group",
    key: policyGroupByKey("select", policy)?.key || policy?.groups?.[0]?.key || "",
  };
  return `
    <form class="policy-dialog-form" data-policy-dialog-form="custom-rule" novalidate>
      ${policyDialogHeader("添加自定义规则", "规则从上到下匹配，第一条命中生效。新规则会先加到规则列表最前方，保存方案后写入配置。")}
      <div class="policy-dialog-body">
        <div class="policy-form-grid">
          <label class="field-label" for="policyCustomRuleType">规则类型</label>
          <label class="field-label" for="policyCustomRuleTarget">出口策略组</label>
          <select class="filter-control" id="policyCustomRuleType" name="type">
            ${POLICY_CUSTOM_RULE_TYPE_GROUPS.map(
              (group) => `<optgroup label="${esc(group.label)}">${group.types
                .map(
                  (item) =>
                    `<option value="${esc(item.type)}" ${item.type === defaultType ? "selected" : ""}>${esc(item.label)}</option>`,
                )
                .join("")}</optgroup>`,
            ).join("")}
          </select>
          <select class="filter-control" id="policyCustomRuleTarget" name="target">${policyTargetOptionsHtml(defaultTarget, policy)}</select>
        </div>
        <div id="policyCustomRuleValueField">
          <label class="field-label" for="policyCustomRuleValue">匹配内容</label>
          <input class="text-input mono-input" id="policyCustomRuleValue" name="value" type="text" maxlength="1200" placeholder="${esc(initialSpec?.placeholder || "")}" autocomplete="off" spellcheck="false">
          <p class="field-help" id="policyCustomRuleHelp">${esc(initialSpec?.help || "")}</p>
        </div>
        <div id="policyCustomRuleRuleSetFields" hidden>
          <div class="policy-form-grid policy-form-grid-2">
            <label class="field-label" for="policyCustomRuleSetKey">规则集 key</label>
            <label class="field-label" for="policyCustomRuleSetUrl">规则文件 URL</label>
            <input class="text-input mono-input" id="policyCustomRuleSetKey" name="rule_set_key" type="text" maxlength="64" placeholder="例如：company-domains" autocomplete="off" spellcheck="false">
            <input class="text-input mono-input" id="policyCustomRuleSetUrl" name="rule_set_url" type="url" maxlength="2000" placeholder="https://example.com/rules.mrs" autocomplete="off" spellcheck="false">
          </div>
          <div class="policy-form-grid policy-form-grid-3">
            <label class="field-label" for="policyCustomRuleSetBehavior">behavior</label>
            <label class="field-label" for="policyCustomRuleSetFormat">format</label>
            <label class="field-label" for="policyCustomRuleSetInterval">更新间隔（秒）</label>
            <select class="filter-control" id="policyCustomRuleSetBehavior" name="rule_set_behavior">
              <option value="domain">domain · 域名规则</option>
              <option value="ipcidr">ipcidr · IP 规则</option>
              <option value="classical">classical · 经典规则</option>
            </select>
            <select class="filter-control" id="policyCustomRuleSetFormat" name="rule_set_format">
              <option value="mrs">mrs</option>
              <option value="yaml">yaml</option>
              <option value="text">text</option>
            </select>
            <input class="text-input" id="policyCustomRuleSetInterval" name="rule_set_interval" type="number" min="60" max="2592000" value="86400">
          </div>
          <p class="field-help">key 会作为 <code>rule-providers</code> 的名称，只能使用字母、数字、下划线和连字符。behavior 要匹配文件内容，format 是文件格式（MRS、YAML 或纯文本）。</p>
        </div>
        <label class="policy-check-label"><input id="policyCustomRuleNoResolve" type="checkbox"> <span><code>no-resolve</code>：IP 类规则不要解析域名</span></label>
        <p class="field-help">支持 Mihomo 的常用单值规则；AND / OR / NOT、SUB-RULE 等逻辑组合规则暂不在这个表单中。选择“外部 RULE-SET 文件”时，会先创建自定义规则集，再把 RULE-SET 规则加入当前方案。</p>
      </div>
      ${policyDialogFooter("添加规则")}
    </form>
  `;
}

function policyRuleSetDialogHtml() {
  return `
    <form class="policy-dialog-form" data-policy-dialog-form="ruleset" novalidate>
      ${policyDialogHeader("添加自定义规则集", "保存为 Subloom 的规则集库条目；只有在某个策略组的分流规则里引用它，才会写入生成配置。")}
      <div class="policy-dialog-body">
        <div class="policy-form-grid">
          <label class="field-label" for="policyRuleSetName">名称</label>
          <label class="field-label" for="policyRuleSetKey">key</label>
          <input class="text-input" id="policyRuleSetName" name="name" type="text" maxlength="80" required placeholder="例如：Gemini 补充">
          <input class="text-input mono-input" id="policyRuleSetKey" name="key" type="text" maxlength="64" required placeholder="例如：gemini-extra" autocomplete="off" spellcheck="false">
        </div>
        <p class="field-help">key 会作为 <code>rule-providers</code> 的 YAML 名，只能使用字母、数字、下划线和连字符。</p>
        <div class="policy-form-grid policy-form-grid-3">
          <label class="field-label" for="policyRuleSetBehavior">behavior</label>
          <label class="field-label" for="policyRuleSetFormat">format</label>
          <label class="field-label" for="policyRuleSetInterval">更新间隔（秒）</label>
          <select class="filter-control" id="policyRuleSetBehavior" name="behavior">
            <option value="domain">domain</option>
            <option value="ipcidr">ipcidr</option>
            <option value="classical">classical</option>
          </select>
          <select class="filter-control" id="policyRuleSetFormat" name="format">
            <option value="mrs">mrs</option>
            <option value="yaml">yaml</option>
            <option value="text">text</option>
          </select>
          <input class="text-input" id="policyRuleSetInterval" name="interval" type="number" min="60" max="2592000" value="86400">
        </div>
        <label class="field-label" for="policyRuleSetUrl">规则文件 URL</label>
        <input class="text-input mono-input" id="policyRuleSetUrl" name="url" type="url" maxlength="2000" required placeholder="https://…/rule.mrs" autocomplete="off" spellcheck="false">
        <div class="policy-form-grid policy-form-grid-2">
          <label class="field-label" for="policyRuleSetCategory">分类</label>
          <label class="field-label" for="policyRuleSetDescription">说明（可选）</label>
          <input class="text-input" id="policyRuleSetCategory" name="category" type="text" maxlength="40" value="自定义">
          <input class="text-input" id="policyRuleSetDescription" name="description" type="text" maxlength="300" placeholder="来源或适用范围">
        </div>
        <p class="field-help">MetaCubeX 的规则集通常使用 <code>mrs</code>。behavior 必须与规则文件内容一致：domain 用于域名列表，ipcidr 用于 IP 段，classical 用于经典规则文件。</p>
      </div>
      ${policyDialogFooter("添加规则集")}
    </form>
  `;
}

function policyNewGroupKey() {
  const policy = policyCurrent();
  const keys = new Set(policy?.groups?.map((group) => group.key) || []);
  let index = 1;
  while (keys.has(`custom_${index}`)) {
    index += 1;
  }
  return `custom_${index}`;
}

async function openPolicyEditor(id) {
  const numeric = Number(id);
  if (!numeric || !state.policies.some((item) => item.id === numeric)) {
    return;
  }
  state.policyId = numeric;
  state.policyDetail = null;
  state.policyDirty = false;
  state.policyTab = "groups";
  resetPolicyTestState();
  renderPoliciesPage(false);
  try {
    const detail = await api.getPolicy(numeric);
    if (state.policyId !== numeric) {
      return;
    }
    state.policyDetail = detail;
    renderPoliciesPage(true);
  } catch (error) {
    if (accountHandler(error)) {
      return;
    }
    toast(error.message || "读取策略方案失败", "error");
    state.policyId = null;
    state.policyDetail = null;
    await loadPoliciesPage(state.routeSeq);
  }
}

async function backToPolicyList() {
  if (state.policyDirty) {
    const ok = await showConfirm({
      title: "返回方案列表？",
      message: "当前策略方案有未保存的更改，返回后这些修改会丢失。",
      confirmLabel: "放弃更改并返回",
      danger: true,
    });
    if (!ok) {
      return;
    }
  }
  state.policyId = null;
  state.policyDetail = null;
  state.policyDirty = false;
  state.policyTab = "groups";
  resetPolicyTestState();
  await loadPoliciesPage(state.routeSeq);
}

function updatePolicySummary(policy) {
  const summary = {
    id: policy.id,
    name: policy.name,
    description: policy.description,
    template: policy.template,
    created_at: policy.created_at,
    updated_at: policy.updated_at,
    group_count: policy.groups.length,
    rule_count: policy.rules.length,
  };
  const index = state.policies.findIndex((item) => item.id === policy.id);
  if (index >= 0) {
    state.policies[index] = summary;
  } else {
    state.policies.push(summary);
  }
}

async function saveCurrentPolicy() {
  const policy = policyCurrent();
  if (!policy || !state.policyDirty || state.policySaving) {
    return;
  }
  let saved = false;
  state.policySaving = true;
  renderPoliciesPage(false);
  try {
    const data = await api.updatePolicy(policy.id, {
      name: policy.name,
      description: policy.description,
      groups: policy.groups,
      rules: policy.rules,
      match_target: policy.match_target,
    });
    updatePolicySummary(data.policy);
    try {
      state.policyRuleSets = (await api.listRuleSets()).rule_sets;
    } catch {
      // 规则集引用计数刷新失败不影响策略方案保存结果。
    }
    state.policyId = null;
    state.policyDetail = null;
    state.policyDirty = false;
    state.policyTab = "groups";
    saved = true;
    toast(`已保存策略方案「${data.policy.name}」，已返回方案列表`);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "保存策略方案失败", "error");
    }
  } finally {
    state.policySaving = false;
    if (state.user && state.route === "/policies") {
      if (saved) {
        await loadPoliciesPage(state.routeSeq);
      } else {
        renderPoliciesPage(false);
      }
    }
  }
}

async function deleteCurrentPolicy() {
  const policy = policyCurrent();
  if (!policy) {
    return;
  }
  const confirmed = await showConfirm({
    title: `删除策略方案「${policy.name}」？`,
    message: "该方案里的策略组、分流规则和设置会删除；既有订阅和节点不受影响。",
    confirmLabel: "删除方案",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  try {
    await api.deletePolicy(policy.id);
    state.policyId = null;
    state.policyDetail = null;
    state.policyDirty = false;
    toast(`已删除策略方案「${policy.name}」`);
    await loadPoliciesPage(state.routeSeq);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "删除策略方案失败", "error");
    }
  }
}

async function openPolicyTemplateDialog(templateKey = null) {
  if (state.policyDirty) {
    const confirmed = await showConfirm({
      title: "当前方案有未保存更改",
      message: "从模板新建会切换到一个新方案；当前未保存的修改会被丢弃。",
      confirmLabel: "放弃更改并继续",
      danger: true,
    });
    if (!confirmed) {
      return;
    }
    try {
      const detail = await api.getPolicy(state.policyId);
      state.policyDetail = detail;
      state.policyDirty = false;
      renderPoliciesPage(false);
    } catch (error) {
      if (!accountHandler(error)) {
        toast(error.message || "无法重新读取当前方案", "error");
      }
      return;
    }
  }
  openPolicyDialog({
    type: "template",
    template:
      templateKey ||
      (state.policyTemplates.some((item) => item.key === "standard")
        ? "standard"
        : state.policyTemplates[0]?.key || "standard"),
  });
}

function openPolicyGroupDialog(groupKey = null) {
  const policy = policyCurrent();
  if (!policy) {
    return;
  }
  if (groupKey && !policyGroupByKey(groupKey, policy)) {
    return;
  }
  const existing = groupKey ? policyGroupByKey(groupKey, policy) : null;
  openPolicyDialog({
    type: "group",
    groupKey: existing?.key || null,
    draftKey: existing?.key || policyNewGroupKey(),
    rulesDraft: JSON.parse(JSON.stringify(policy.rules || [])),
    ruleQuery: "",
  });
}

function openPolicyRuleDialog(groupKey = null) {
  const policy = policyCurrent();
  if (!policy) {
    return;
  }
  if (groupKey && !policyGroupByKey(groupKey, policy)) {
    return;
  }
  openPolicyDialog({ type: "rule", groupKey });
}

function openPolicyCustomRuleDialog() {
  if (!policyCurrent()) {
    return;
  }
  openPolicyDialog({ type: "custom-rule" });
}

function openPolicyRuleSetDialog() {
  openPolicyDialog({ type: "ruleset" });
}

function setPolicyDialogBusy(form, busy) {
  const submit = form?.querySelector('button[type="submit"]');
  if (!submit) {
    return;
  }
  submit.disabled = busy;
  if (busy) {
    submit.dataset.label = submit.textContent;
    submit.textContent = "处理中…";
  } else if (submit.dataset.label) {
    submit.textContent = submit.dataset.label;
  }
}

function showPolicyDialogError(message) {
  const errorBox = dom.policyDialog.querySelector(".policy-dialog-error");
  if (errorBox) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }
}

function policyGroupReferences(key) {
  const policy = policyCurrent();
  if (!policy) {
    return [];
  }
  const references = [];
  for (const group of policy.groups) {
    if (group.key !== key && group.members.some((member) => member.kind === "group" && member.key === key)) {
      references.push(`策略组「${group.name}」`);
    }
  }
  const ruleCount = policy.rules.filter((rule) => rule.target?.kind === "group" && rule.target.key === key).length;
  if (ruleCount) {
    references.push(`${ruleCount} 条分流规则`);
  }
  if (policy.match_target?.kind === "group" && policy.match_target.key === key) {
    references.push("兜底规则 MATCH");
  }
  return references;
}

async function deleteCurrentGroup(key) {
  const policy = policyCurrent();
  const group = policyGroupByKey(key, policy);
  if (!group) {
    return;
  }
  if (policy.groups.length <= 1) {
    toast("至少需要保留一个策略组", "error");
    return;
  }
  const remainingGroups = policy.groups.filter((item) => item.key !== key);
  const referencingGroups = remainingGroups.filter((item) =>
    item.members.some((member) => member.kind === "group" && member.key === key),
  );
  const affectedRules = policy.rules.filter(
    (rule) => rule.target?.kind === "group" && rule.target.key === key,
  );
  const referencingGroupNames = referencingGroups.map((item) => item.name);
  const affectedRuleDescriptions = affectedRules.map((rule) => {
    return `${policyRuleDisplayLabel(rule, "规则")} → ${group.name}`;
  });
  let nextMatchTarget = null;
  if (policy.match_target?.kind === "group" && policy.match_target.key === key) {
    const replacement =
      remainingGroups.find((item) => item.key === "select") ||
      remainingGroups.find((item) => item.key === "final") ||
      remainingGroups[0];
    nextMatchTarget = { kind: "group", key: replacement.key };
  }
  const lines = [];
  if (!affectedRules.length && !referencingGroupNames.length && !nextMatchTarget) {
    lines.push("当前没有分流规则或其他策略组引用它。");
  } else {
    lines.push(`删除「${group.name}」后将同步：`);
    if (affectedRules.length) {
      lines.push(`• 移除 ${formatNumber(affectedRules.length)} 条分流规则：`);
      for (const description of affectedRuleDescriptions) {
        lines.push(`  - ${description}`);
      }
    }
    if (referencingGroupNames.length) {
      lines.push(`• 移除嵌套引用（${formatNumber(referencingGroupNames.length)} 个策略组）：`);
      for (const name of referencingGroupNames) {
        lines.push(`  - ${name}`);
      }
    }
    if (nextMatchTarget) {
      lines.push(`• 兜底规则 MATCH 改为：${policyGroupByKey(nextMatchTarget.key, policy)?.name || nextMatchTarget.key}`);
    }
  }
  lines.push("点击“保存更改”后生效。");
  const confirmed = await showConfirm({
    title: `删除策略组「${group.name}」？`,
    message: lines.join("\n"),
    confirmLabel: "删除并同步清理",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  for (const item of policy.groups) {
    if (item.key !== key) {
      item.members = item.members.filter(
        (member) => !(member.kind === "group" && member.key === key),
      );
    }
  }
  policy.groups = remainingGroups;
  policy.rules = policy.rules.filter(
    (rule) => !(rule.target?.kind === "group" && rule.target.key === key),
  );
  if (nextMatchTarget) {
    policy.match_target = nextMatchTarget;
  }
  state.policyDirty = true;
  renderPoliciesPage(false);
}

async function deletePolicyRule(index) {
  const policy = policyCurrent();
  const rule = policy?.rules?.[index];
  if (!rule) {
    return;
  }
  const isRuleSet = policyRuleIsRuleSet(rule);
  const ruleSet = isRuleSet ? policyRuleSetById(rule.rule_set_id) : null;
  const confirmed = await showConfirm({
    title: isRuleSet
      ? `删除规则集「${policyRuleSetLabel(ruleSet, "未知")}」的这条规则？`
      : `删除自定义规则「${rule.type || "?"},${rule.value || "?"}」？`,
    message: isRuleSet
      ? `这条 RULE-SET 规则当前指向「${policyTargetLabel(rule.target, policy)}」。规则集本身不会删除。`
      : `这条自定义规则当前指向「${policyTargetLabel(rule.target, policy)}」。`,
    confirmLabel: "删除规则",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  policy.rules.splice(index, 1);
  state.policyDirty = true;
  renderPoliciesPage(false);
}

function movePolicyRule(index, direction) {
  const policy = policyCurrent();
  if (!policy) {
    return;
  }
  const target = index + direction;
  if (index < 0 || index >= policy.rules.length || target < 0 || target >= policy.rules.length) {
    return;
  }
  const [item] = policy.rules.splice(index, 1);
  policy.rules.splice(target, 0, item);
  state.policyDirty = true;
  renderPoliciesPage(false);
}

async function deleteCustomRuleSet(id) {
  const ruleSet = policyRuleSetById(id);
  const policy = policyCurrent();
  if (!ruleSet) {
    return;
  }
  const localRefs = policy?.rules?.filter((rule) => rule.rule_set_id === ruleSet.id).length || 0;
  if (localRefs) {
    toast(`规则集「${ruleSet.name}」仍被当前方案引用 ${localRefs} 次，请先删除这些规则`, "error");
    return;
  }
  const confirmed = await showConfirm({
    title: `删除自定义规则集「${ruleSet.name}」？`,
    message: "只有没有被任何策略方案引用的自定义规则集才能删除，内置规则集不能删除。",
    confirmLabel: "删除规则集",
    danger: true,
  });
  if (!confirmed) {
    return;
  }
  try {
    await api.deleteRuleSet(ruleSet.id);
    state.policyRuleSets = (await api.listRuleSets()).rule_sets;
    toast(`已删除规则集「${ruleSet.name}」`);
    renderPoliciesPage(false);
  } catch (error) {
    if (!accountHandler(error)) {
      toast(error.message || "删除规则集失败", "error");
    }
  }
}

async function copyPolicyPreview() {
  const yaml = state.policyDetail?.preview?.yaml || "";
  if (!yaml) {
    return;
  }
  try {
    await navigator.clipboard.writeText(yaml);
    toast("已复制策略组、规则集和规则的 YAML 片段");
  } catch {
    toast("无法访问剪贴板，请手动选择预览内容复制", "error");
  }
}

async function handlePolicyAction(action, trigger) {
  if (!action) {
    return;
  }
  if (action === "open-template-dialog") {
    await openPolicyTemplateDialog(trigger.dataset.template || null);
  } else if (action === "open-policy") {
    await openPolicyEditor(trigger.dataset.policyId);
  } else if (action === "back-to-policies") {
    await backToPolicyList();
  } else if (action === "retry-policies") {
    state.routeSeq += 1;
    await loadPoliciesPage(state.routeSeq);
  } else if (action === "set-policy-tab") {
    state.policyTab = trigger.dataset.tab;
    renderPoliciesPage(false);
  } else if (action === "add-group") {
    openPolicyGroupDialog();
  } else if (action === "edit-group") {
    openPolicyGroupDialog(trigger.dataset.groupKey);
  } else if (action === "delete-group") {
    await deleteCurrentGroup(trigger.dataset.groupKey);
  } else if (action === "add-rule-for-group") {
    openPolicyRuleDialog(trigger.dataset.groupKey);
  } else if (action === "add-rule") {
    openPolicyRuleDialog();
  } else if (action === "add-custom-rule") {
    openPolicyCustomRuleDialog();
  } else if (action === "move-rule") {
    movePolicyRule(Number(trigger.dataset.ruleIndex), Number(trigger.dataset.direction));
  } else if (action === "delete-rule") {
    await deletePolicyRule(Number(trigger.dataset.ruleIndex));
  } else if (action === "add-ruleset") {
    openPolicyRuleSetDialog();
  } else if (action === "delete-ruleset") {
    await deleteCustomRuleSet(Number(trigger.dataset.rulesetId));
  } else if (action === "save-policy") {
    await saveCurrentPolicy();
  } else if (action === "delete-policy") {
    await deleteCurrentPolicy();
  } else if (action === "copy-preview") {
    await copyPolicyPreview();
  } else if (action === "add-rule-from-dialog") {
    // 由对话框提交处理。
  }
}

async function handlePolicyDialogSubmit(event) {
  const form = event.target.closest("[data-policy-dialog-form]");
  if (!form) {
    return;
  }
  event.preventDefault();
  if (form.dataset.busy === "1") {
    return;
  }
  const type = form.dataset.policyDialogForm;
  const dialog = state.policyDialog;
  if (!dialog) {
    return;
  }

  if (type === "template") {
    const name = form.querySelector("#policyNewName").value.trim();
    const description = form.querySelector("#policyNewDescription").value.trim();
    const templateField = form.querySelector('input[name="policyTemplate"]:checked');
    if (!name) {
      showPolicyDialogError("请输入方案名称");
      return;
    }
    form.dataset.busy = "1";
    setPolicyDialogBusy(form, true);
    try {
      const data = await api.createPolicy({
        name,
        description,
        template: templateField?.value || dialog.template || "standard",
      });
      state.policyId = data.policy.id;
      state.policyDetail = data;
      state.policyDirty = false;
      state.policyTab = "groups";
      closePolicyDialog();
      toast(`已根据${policyTemplateName(data.policy.template)}创建「${data.policy.name}」`);
      await loadPoliciesPage(state.routeSeq);
    } catch (error) {
      if (!accountHandler(error)) {
        showPolicyDialogError(error.message || "创建策略方案失败");
      }
    } finally {
      form.dataset.busy = "";
      setPolicyDialogBusy(form, false);
    }
    return;
  }

  if (type === "group") {
    const policy = policyCurrent();
    if (!policy) {
      return;
    }
    const existing = dialog.groupKey ? policy.groups.find((group) => group.key === dialog.groupKey) : null;
    const name = form.querySelector("#policyGroupName").value.trim();
    const typeValue = form.querySelector("#policyGroupType").value;
    const includeAll = Boolean(
      form.querySelector("#policyGroupIncludeAll")?.checked,
    );
    if (!name) {
      showPolicyDialogError("请输入策略组名称");
      return;
    }
    if (policy.groups.some((group) => group.key !== existing?.key && group.name === name)) {
      showPolicyDialogError("已存在同名策略组");
      return;
    }
    if (state.nodes.some((node) => node.name === name)) {
      showPolicyDialogError("策略组名称与节点名冲突");
      return;
    }
    const selected = new Map();
    form.querySelectorAll("input[data-policy-member-kind]:checked").forEach((input) => {
      const kind = input.dataset.policyMemberKind;
      if (kind === "node" && includeAll) {
        return;
      }
      const value = input.value;
      const identity = `${kind}:${value}`;
      if (kind === "group") {
        selected.set(identity, { kind: "group", key: value });
      } else if (kind === "builtin") {
        selected.set(identity, { kind: "builtin", name: value });
      } else {
        selected.set(identity, { kind: "node", key: value });
      }
    });
    const ordered = [];
    for (const member of existing?.members || []) {
      const identity = member.kind === "builtin" ? `builtin:${member.name}` : `${member.kind}:${member.key}`;
      if (selected.has(identity)) {
        ordered.push(selected.get(identity));
        selected.delete(identity);
      }
    }
    for (const member of selected.values()) {
      ordered.push(member);
    }
    const isHealth = POLICY_HEALTH_TYPES.has(typeValue);
    const urlField = form.querySelector("#policyGroupUrl");
    const intervalField = form.querySelector("#policyGroupInterval");
    const toleranceField = form.querySelector("#policyGroupTolerance");
    const strategyField = form.querySelector("#policyGroupStrategy");
    const groupKey = dialog.draftKey || existing?.key || policyNewGroupKey();
    const group = {
      key: groupKey,
      name,
      type: typeValue,
      include_all: includeAll,
      filter: includeAll ? form.querySelector("#policyGroupFilter").value.trim() : "",
      exclude_filter: includeAll ? form.querySelector("#policyGroupExcludeFilter").value.trim() : "",
      exclude_type: includeAll ? form.querySelector("#policyGroupExcludeType").value.trim() : "",
      members: ordered,
      url: isHealth ? urlField?.value.trim() || POLICY_DEFAULT_HEALTH_URL : "",
      interval: isHealth ? Number(intervalField?.value || 300) : 0,
      tolerance: typeValue === "url-test" ? Number(toleranceField?.value || 20) : 0,
      strategy: typeValue === "load-balance" ? strategyField?.value || "consistent-hashing" : "",
    };
    const index = existing ? policy.groups.findIndex((item) => item.key === existing.key) : -1;
    if (index >= 0) {
      policy.groups.splice(index, 1, group);
    } else {
      policy.groups.push(group);
    }
    if (Array.isArray(dialog.rulesDraft)) {
      policy.rules = dialog.rulesDraft.map((rule) => {
        const copy = {
          ...rule,
          target: { ...rule.target },
          no_resolve: Boolean(rule.no_resolve),
          enabled: Boolean(rule.enabled),
        };
        if (policyRuleIsRuleSet(rule)) {
          copy.rule_set_id = Number(rule.rule_set_id);
        } else {
          delete copy.rule_set_id;
          copy.type = String(rule.type || "").toUpperCase();
          copy.value = String(rule.value || "");
        }
        return copy;
      });
    }
    state.policyDirty = true;
    closePolicyDialog();
    renderPoliciesPage(false);
    return;
  }

  if (type === "rule") {
    const policy = policyCurrent();
    if (!policy) {
      return;
    }
    const ruleSetId = Number(form.querySelector("#policyRuleSetSelect").value);
    const ruleSet = policyRuleSetById(ruleSetId);
    if (!ruleSet) {
      showPolicyDialogError("请选择一个有效的规则集");
      return;
    }
    const target = policyTargetFromValue(form.querySelector("#policyRuleTargetSelect").value);
    const rule = {
      rule_set_id: ruleSetId,
      target,
      no_resolve: form.querySelector("#policyRuleNoResolve").checked,
      enabled: true,
    };
    if (dialog.groupKey) {
      let insertAt = -1;
      policy.rules.forEach((item, index) => {
        if (item.target?.kind === "group" && item.target.key === dialog.groupKey) {
          insertAt = index;
        }
      });
      if (insertAt >= 0) {
        policy.rules.splice(insertAt + 1, 0, rule);
      } else {
        policy.rules.push(rule);
      }
    } else {
      policy.rules.push(rule);
    }
    state.policyDirty = true;
    closePolicyDialog();
    renderPoliciesPage(false);
    toast(`已添加「${policyRuleSetLabel(ruleSet, "规则集")}」规则，保存后生效`, "info");
    return;
  }

  if (type === "custom-rule") {
    const policy = policyCurrent();
    if (!policy) {
      return;
    }
    const ruleType = form.querySelector("#policyCustomRuleType").value;
    const target = policyTargetFromValue(form.querySelector("#policyCustomRuleTarget").value);
    const noResolve = form.querySelector("#policyCustomRuleNoResolve").checked;
    if (ruleType === "RULE-SET") {
      const key = form.querySelector("#policyCustomRuleSetKey").value.trim();
      const url = form.querySelector("#policyCustomRuleSetUrl").value.trim();
      const behavior = form.querySelector("#policyCustomRuleSetBehavior").value;
      const format = form.querySelector("#policyCustomRuleSetFormat").value;
      const interval = Number(form.querySelector("#policyCustomRuleSetInterval").value || 86400);
      if (!key || !url) {
        showPolicyDialogError("请填写规则集 key 和规则文件 URL");
        return;
      }
      form.dataset.busy = "1";
      setPolicyDialogBusy(form, true);
      try {
        const created = await api.createRuleSet({
          key,
          name: key,
          behavior,
          format,
          url,
          interval,
          category: "自定义",
          description: "",
        });
        state.policyRuleSets = (await api.listRuleSets()).rule_sets;
        const ruleSetId =
          created.rule_set?.id ||
          state.policyRuleSets.find((item) => item.key === key)?.id;
        if (!ruleSetId) {
          throw new Error("自定义规则集已创建，但没有返回有效的规则集 ID");
        }
        policy.rules.unshift({
          rule_set_id: Number(ruleSetId),
          target,
          no_resolve: noResolve,
          enabled: true,
        });
        state.policyDirty = true;
        closePolicyDialog();
        renderPoliciesPage(false);
        toast(`已添加自定义规则集「${key}」规则并置于最前方；保存方案后生效`, "info");
      } catch (error) {
        if (!accountHandler(error)) {
          showPolicyDialogError(error.message || "添加自定义规则集失败");
        }
      } finally {
        form.dataset.busy = "";
        setPolicyDialogBusy(form, false);
      }
      return;
    }
    const valueInput = form.querySelector("#policyCustomRuleValue");
    const value = valueInput.value.trim();
    if (!value) {
      showPolicyDialogError("请输入匹配内容");
      valueInput.focus();
      return;
    }
    policy.rules.unshift({
      type: ruleType,
      value,
      target,
      no_resolve: noResolve,
      enabled: true,
    });
    state.policyDirty = true;
    closePolicyDialog();
    renderPoliciesPage(false);
    toast(`已添加自定义规则「${ruleType},${value}」并置于最前方；保存方案后生效`, "info");
    return;
  }

  if (type === "ruleset") {
    const payload = {
      name: form.querySelector("#policyRuleSetName").value.trim(),
      key: form.querySelector("#policyRuleSetKey").value.trim(),
      behavior: form.querySelector("#policyRuleSetBehavior").value,
      format: form.querySelector("#policyRuleSetFormat").value,
      interval: Number(form.querySelector("#policyRuleSetInterval").value || 86400),
      url: form.querySelector("#policyRuleSetUrl").value.trim(),
      category: form.querySelector("#policyRuleSetCategory").value.trim() || "自定义",
      description: form.querySelector("#policyRuleSetDescription").value.trim(),
    };
    if (!payload.name || !payload.key || !payload.url) {
      showPolicyDialogError("请填写名称、key 和规则文件 URL");
      return;
    }
    form.dataset.busy = "1";
    setPolicyDialogBusy(form, true);
    try {
      await api.createRuleSet(payload);
      state.policyRuleSets = (await api.listRuleSets()).rule_sets;
      closePolicyDialog();
      toast(`已添加自定义规则集「${payload.name}」`);
      renderPoliciesPage(false);
    } catch (error) {
      if (!accountHandler(error)) {
        showPolicyDialogError(error.message || "添加规则集失败");
      }
    } finally {
      form.dataset.busy = "";
      setPolicyDialogBusy(form, false);
    }
    return;
  }
}

function handlePolicyDialogChange(event) {
  const target = event.target;
  if (target.id === "policyGroupType") {
    policyGroupTypeVisibility(target.value);
    if (target.value !== "select") {
      const urlInput = dom.policyDialog.querySelector("#policyGroupUrl");
      if (urlInput && !urlInput.value.trim()) {
        urlInput.value = POLICY_DEFAULT_HEALTH_URL;
      }
    }
  } else if (target.id === "policyGroupIncludeAll") {
    updatePolicyGroupMemberSummary();
  } else if (target.id === "policyCustomRuleType") {
    updatePolicyCustomRuleTypeFields(target.value);
  } else if (target.id === "policyRuleSetSelect") {
    const ruleSet = policyRuleSetById(target.value);
    const noResolve = dom.policyDialog.querySelector("#policyRuleNoResolve");
    if (noResolve) {
      noResolve.checked = ruleSet?.behavior === "ipcidr";
    }
  }
  if (target.matches?.('input[data-policy-member-kind]')) {
    updatePolicyGroupMemberSummary();
  }
}

function handlePolicyDialogInput(event) {
  const target = event.target;
  if (target.id === "policyGroupRuleSearch") {
    const dialog = state.policyDialog;
    if (dialog && dialog.type === "group") {
      dialog.ruleQuery = target.value;
      const results = dom.policyDialog.querySelector("#policyGroupRuleResults");
      if (results) {
        results.innerHTML = policyGroupRuleSearchResultsHtml(dialog);
        results.hidden = !target.value.trim();
      }
    }
  } else if (target.id === "policyRuleSetSearchDialog") {
    const needle = target.value.trim().toLowerCase();
    const select = dom.policyDialog.querySelector("#policyRuleSetSelect");
    let firstMatch = null;
    let visible = 0;
    select?.querySelectorAll("option").forEach((option) => {
      const matches = !needle || String(option.dataset.ruleSetSearch || "").includes(needle);
      option.hidden = !matches;
      option.disabled = !matches;
      if (matches && !firstMatch) {
        firstMatch = option;
      }
      if (matches) {
        visible += 1;
      }
    });
    if (select && visible && select.selectedOptions[0]?.disabled) {
      select.value = firstMatch.value;
    }
    const empty = dom.policyDialog.querySelector("#policyRuleSetSearchEmpty");
    if (empty) {
      empty.hidden = visible !== 0;
    }
  }
  const errorBox = dom.policyDialog.querySelector(".policy-dialog-error");
  if (errorBox) {
    errorBox.hidden = true;
  }
}

function handlePolicyPageChange(target) {
  const policy = policyCurrent();
  if (!policy) {
    return false;
  }
  if (target.dataset.policyRuleTarget !== undefined) {
    const rule = policy.rules[Number(target.dataset.policyRuleTarget)];
    if (rule) {
      rule.target = policyTargetFromValue(target.value);
      state.policyDirty = true;
      renderPoliciesPage(false);
    }
    return true;
  }
  if (target.dataset.policyRuleNoResolve !== undefined) {
    const rule = policy.rules[Number(target.dataset.policyRuleNoResolve)];
    if (rule) {
      rule.no_resolve = target.checked;
      state.policyDirty = true;
      renderPoliciesPage(false);
    }
    return true;
  }
  if (target.dataset.policyRuleEnabled !== undefined) {
    const rule = policy.rules[Number(target.dataset.policyRuleEnabled)];
    if (rule) {
      rule.enabled = target.checked;
      state.policyDirty = true;
      renderPoliciesPage(false);
    }
    return true;
  }
  if (target.dataset.policyMatchTarget !== undefined) {
    policy.match_target = policyTargetFromValue(target.value);
    state.policyDirty = true;
    renderPoliciesPage(false);
    return true;
  }
  return false;
}

function clearPolicyDragVisuals() {
  document.querySelectorAll(".policy-group-card.is-dragging, .policy-group-card.is-drag-over, .policy-group-card.is-drag-over-before, .policy-group-card.is-drag-over-after").forEach((row) => {
    row.classList.remove("is-dragging", "is-drag-over", "is-drag-over-before", "is-drag-over-after");
  });
}

function resetPolicyDrag() {
  state.policyDragKey = null;
  state.policyDragTarget = null;
  clearPolicyDragVisuals();
}

function handlePolicyDragStart(event) {
  const row = event.target.closest("[data-policy-group-card]");
  if (!row || event.target.closest("button, a, input, select, textarea")) {
    return;
  }
  state.policyDragKey = row.dataset.policyGroupCard;
  state.policyDragTarget = null;
  row.classList.add("is-dragging");
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = "move";
    try {
      event.dataTransfer.setData("text/plain", state.policyDragKey);
    } catch {
      // 某些浏览器在 dragstart 中拒绝 setData；仍可通过 state 完成排序。
    }
  }
}

function handlePolicyDragOver(event) {
  if (!state.policyDragKey) {
    return;
  }
  const row = event.target.closest("[data-policy-group-card]");
  if (!row) {
    return;
  }
  event.preventDefault();
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = "move";
  }
  const key = row.dataset.policyGroupCard;
  if (key === state.policyDragKey) {
    state.policyDragTarget = null;
    clearPolicyDragVisuals();
    return;
  }
  const rect = row.getBoundingClientRect();
  const after = event.clientY > rect.top + rect.height / 2;
  const previous = state.policyDragTarget;
  if (!previous || previous.key !== key || previous.after !== after) {
    clearPolicyDragVisuals();
    row.classList.add(after ? "is-drag-over-after" : "is-drag-over-before");
    state.policyDragTarget = { key, after };
  }
}

function handlePolicyDrop(event) {
  if (!state.policyDragKey) {
    return;
  }
  const policy = policyCurrent();
  if (!policy) {
    resetPolicyDrag();
    return;
  }
  const target = state.policyDragTarget;
  const row = event.target.closest("[data-policy-group-card]");
  if (!target || !row) {
    resetPolicyDrag();
    return;
  }
  event.preventDefault();
  const dragKey = state.policyDragKey;
  const from = policy.groups.findIndex((group) => group.key === dragKey);
  if (from < 0 || dragKey === target.key) {
    resetPolicyDrag();
    return;
  }
  const before = policy.groups.map((group) => group.key).join("\u0000");
  const [moved] = policy.groups.splice(from, 1);
  let targetIndex = policy.groups.findIndex((group) => group.key === target.key);
  if (targetIndex < 0) {
    targetIndex = policy.groups.length;
  } else if (target.after) {
    targetIndex += 1;
  }
  policy.groups.splice(targetIndex, 0, moved);
  const after = policy.groups.map((group) => group.key).join("\u0000");
  const changed = before !== after;
  resetPolicyDrag();
  if (changed) {
    state.policyDirty = true;
    renderPoliciesPage(false);
  }
}

function handlePolicyDragEnd() {
  resetPolicyDrag();
}

/* ---------- rule list: long-press drag reorder ---------- */

function policyRuleRows() {
  return $$("[data-policy-rule-row]", dom.pageRoot);
}

function policyRuleDragSpeed(clientY) {
  const edge = 76;
  const maxSpeed = 18;
  if (clientY < edge) {
    return -maxSpeed * Math.min(1, (edge - clientY) / edge);
  }
  const bottomEdge = window.innerHeight - edge;
  if (clientY > bottomEdge) {
    return maxSpeed * Math.min(1, (clientY - bottomEdge) / edge);
  }
  return 0;
}

function stopPolicyRuleAutoScroll(press) {
  press.scrollSpeed = 0;
  press.scrollTime = 0;
  if (press.scrollFrame) {
    cancelAnimationFrame(press.scrollFrame);
    press.scrollFrame = 0;
  }
}

function queuePolicyRuleAutoScroll(press) {
  if (press.scrollFrame) {
    return;
  }
  press.scrollFrame = requestAnimationFrame((time) => {
    press.scrollFrame = 0;
    if (state.policyRulePress !== press || press.phase !== "dragging") {
      return;
    }
    const speed = press.scrollSpeed;
    if (!speed || press.row.isConnected === false) {
      return;
    }
    const elapsed = press.scrollTime ? Math.min(48, time - press.scrollTime) : 16;
    press.scrollTime = time;
    window.scrollBy(0, (speed * elapsed) / 16);
    updatePolicyRuleDropTarget(press, press.lastY);
    queuePolicyRuleAutoScroll(press);
  });
}

function setPolicyRuleDropIndicator(press, row, position) {
  if (press.targetRow === row && press.targetPosition === position) {
    return;
  }
  if (press.targetRow) {
    press.targetRow.classList.remove("is-drag-over-before", "is-drag-over-after");
  }
  press.targetRow = row || null;
  press.targetPosition = position || null;
  if (press.targetRow) {
    press.targetRow.classList.add(position === "after" ? "is-drag-over-after" : "is-drag-over-before");
  }
}

function updatePolicyRuleDropTarget(press, clientY) {
  const rows = policyRuleRows();
  const midpoints = rows.map((row) => {
    const rect = row.getBoundingClientRect();
    return rect.top + rect.height / 2;
  });
  const sourceIndex = rows.indexOf(press.row);
  if (sourceIndex < 0) {
    setPolicyRuleDropIndicator(press, null, null);
    return;
  }
  press.sourceIndex = sourceIndex;
  press.insertIndex = ruleDropInsertIndex(midpoints, sourceIndex, clientY);
  const remaining = rows.filter((row) => row !== press.row);
  const indicator = ruleDropIndicator(press.insertIndex, sourceIndex, remaining.length);
  if (!indicator) {
    setPolicyRuleDropIndicator(press, null, null);
    return;
  }
  setPolicyRuleDropIndicator(
    press,
    remaining[indicator.index] || null,
    indicator.position,
  );
}

function positionPolicyRuleGhost(press, clientX, clientY) {
  if (!press.ghost) {
    return;
  }
  const x = clientX - press.offsetX - press.rect.left;
  const y = clientY - press.offsetY - press.rect.top;
  press.ghost.style.transform = `translate3d(${x}px, ${y}px, 0)`;
}

function beginPolicyRuleDrag(press) {
  if (state.policyRulePress !== press || press.phase !== "pending") {
    return;
  }
  press.timer = 0;
  if (!press.row.isConnected || !policyCurrent()) {
    cancelPolicyRulePress();
    return;
  }
  press.phase = "dragging";
  const rect = press.row.getBoundingClientRect();
  const ghost = press.row.cloneNode(true);
  ghost.classList.remove("is-press-pending");
  ghost.classList.add("policy-rule-drag-ghost");
  ghost.removeAttribute("data-policy-rule-row");
  ghost.setAttribute("aria-hidden", "true");
  ghost.inert = true;
  ghost.style.width = `${rect.width}px`;
  ghost.style.left = `${rect.left}px`;
  ghost.style.top = `${rect.top}px`;
  document.body.appendChild(ghost);
  press.ghost = ghost;
  press.rect = rect;
  press.offsetX = press.lastX - rect.left;
  press.offsetY = press.lastY - rect.top;
  press.previousScrollBehavior = document.documentElement.style.scrollBehavior;
  document.documentElement.style.scrollBehavior = "auto";
  press.row.classList.remove("is-press-pending");
  press.row.classList.add("is-dragging");
  document.body.classList.add("is-policy-rule-dragging");
  try {
    press.row.setPointerCapture(press.pointerId);
  } catch {
    // 少数环境不支持指针捕获，仍可依靠 window 上的监听完成拖拽。
  }
  window.getSelection()?.removeAllRanges();
  positionPolicyRuleGhost(press, press.lastX, press.lastY);
  updatePolicyRuleDropTarget(press, press.lastY);
}

function cancelPolicyRulePress() {
  const press = state.policyRulePress;
  if (!press) {
    return;
  }
  state.policyRulePress = null;
  if (press.timer) {
    clearTimeout(press.timer);
  }
  if (press.scrollFrame) {
    cancelAnimationFrame(press.scrollFrame);
  }
  press.row?.classList.remove("is-press-pending", "is-dragging");
  if (press.targetRow) {
    press.targetRow.classList.remove("is-drag-over-before", "is-drag-over-after");
  }
  press.ghost?.remove();
  document.body.classList.remove("is-policy-rule-dragging");
  if (press.previousScrollBehavior !== undefined) {
    document.documentElement.style.scrollBehavior = press.previousScrollBehavior;
  }
  try {
    if (press.row?.hasPointerCapture?.(press.pointerId)) {
      press.row.releasePointerCapture(press.pointerId);
    }
  } catch {
    // 指针或元素已经失效时无需释放。
  }
}

function handlePolicyRulePointerDown(event) {
  if (event.button !== 0 || !event.isPrimary || event.pointerType === "touch") {
    return;
  }
  const row = event.target.closest?.("[data-policy-rule-row]");
  if (!row || !dom.pageRoot.contains(row)) {
    return;
  }
  if (
    event.target.closest(
      "button, a, input, select, textarea, label, option, [contenteditable='true'], .policy-rule-controls, .policy-rule-actions",
    )
  ) {
    return;
  }
  const policy = policyCurrent();
  const index = Number(row.dataset.policyRuleRow);
  if (!policy || state.policyTab !== "rules" || !Number.isInteger(index) || !policy.rules[index]) {
    return;
  }
  cancelPolicyRulePress();
  const press = {
    phase: "pending",
    pointerId: event.pointerId,
    row,
    sourceIndex: index,
    insertIndex: index,
    startX: event.clientX,
    startY: event.clientY,
    lastX: event.clientX,
    lastY: event.clientY,
    timer: 0,
    ghost: null,
    rect: null,
    offsetX: 0,
    offsetY: 0,
    targetRow: null,
    targetPosition: null,
    scrollSpeed: 0,
    scrollFrame: 0,
    scrollTime: 0,
    previousScrollBehavior: undefined,
  };
  state.policyRulePress = press;
  row.classList.add("is-press-pending");
  press.timer = window.setTimeout(() => beginPolicyRuleDrag(press), RULE_DRAG_HOLD_MS);
}

function handlePolicyRulePointerMove(event) {
  const press = state.policyRulePress;
  if (!press || event.pointerId !== press.pointerId) {
    return;
  }
  if (event.pointerType === "mouse" && event.buttons === 0) {
    cancelPolicyRulePress();
    return;
  }
  press.lastX = event.clientX;
  press.lastY = event.clientY;
  if (press.phase === "pending") {
    if (Math.hypot(event.clientX - press.startX, event.clientY - press.startY) > RULE_DRAG_SLOP_PX) {
      cancelPolicyRulePress();
    }
    return;
  }
  if (press.phase !== "dragging") {
    return;
  }
  if (press.row.isConnected === false) {
    cancelPolicyRulePress();
    return;
  }
  if (event.cancelable) {
    event.preventDefault();
  }
  positionPolicyRuleGhost(press, event.clientX, event.clientY);
  updatePolicyRuleDropTarget(press, event.clientY);
  press.scrollSpeed = policyRuleDragSpeed(event.clientY);
  if (press.scrollSpeed) {
    queuePolicyRuleAutoScroll(press);
  } else {
    stopPolicyRuleAutoScroll(press);
  }
}

function handlePolicyRulePointerUp(event) {
  const press = state.policyRulePress;
  if (!press || event.pointerId !== press.pointerId) {
    return;
  }
  if (press.phase !== "dragging") {
    cancelPolicyRulePress();
    return;
  }
  if (event.cancelable) {
    event.preventDefault();
  }
  const policy = policyCurrent();
  const sourceIndex = press.sourceIndex;
  const insertIndex = press.insertIndex;
  const changed =
    Boolean(policy) &&
    press.row.isConnected !== false &&
    Number.isInteger(sourceIndex) &&
    Number.isInteger(insertIndex) &&
    insertIndex !== sourceIndex;
  cancelPolicyRulePress();
  if (!changed) {
    return;
  }
  policy.rules = moveRuleByInsertIndex(policy.rules, sourceIndex, insertIndex);
  state.policyDirty = true;
  renderPoliciesPage(false);
}

function handlePolicyRulePointerCancel(event) {
  const press = state.policyRulePress;
  if (press && event.pointerId === press.pointerId) {
    cancelPolicyRulePress();
  }
}

function handlePolicyRuleScroll() {
  const press = state.policyRulePress;
  if (press?.phase === "dragging" && press.row.isConnected !== false) {
    updatePolicyRuleDropTarget(press, press.lastY);
  }
}

collectDom();
boot();
