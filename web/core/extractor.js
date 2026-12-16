import { load } from "../vendor/js-yaml.esm.min.mjs";

export const DEFAULT_USER_AGENT = "clash.meta/1.19.35";
export const DNS_POLICY_FIELD = "proxy-server-nameserver-policy";
const DEDICATED_RESOLVER_FIELD = "proxy-server-nameserver";

export class ExtractError extends Error {
  constructor(message, code = "EXTRACT_ERROR") {
    super(message);
    this.name = "ExtractError";
    this.code = code;
  }
}

export function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function normalizeDomain(value) {
  return String(value).trim().replace(/\.+$/, "").toLowerCase();
}

export function isIpLiteral(value) {
  let candidate = String(value).trim();
  if (candidate.startsWith("[") && candidate.endsWith("]")) {
    candidate = candidate.slice(1, -1);
  }
  candidate = candidate.split("%", 1)[0];

  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(candidate)) {
    return candidate.split(".").every((part) => Number(part) <= 255);
  }
  if (!candidate.includes(":")) {
    return false;
  }
  try {
    new URL(`http://[${candidate}]/`);
    return true;
  } catch {
    return false;
  }
}

export function collectNodeDomains(proxies) {
  const domains = new Set();
  for (const entry of proxies) {
    if (!isRecord(entry) || typeof entry.server !== "string") {
      continue;
    }
    const server = entry.server.trim();
    if (!server || isIpLiteral(server)) {
      continue;
    }
    const domain = normalizeDomain(server);
    if (domain) {
      domains.add(domain);
    }
  }
  return Array.from(domains).sort();
}

export function isDynamicPolicyKey(key) {
  const lowered = String(key).trim().toLowerCase();
  return lowered.startsWith("geosite:") || lowered.startsWith("rule-set:");
}

/**
 * 按 Mihomo 的域名通配符语义判断 nameserver policy 的 key 是否匹配 host。
 *
 * +.example.com 匹配 example.com 及所有子域；
 * *.example.com 只匹配一级子域；
 * .example.com 匹配子域但不匹配裸域；
 * 其它 * 每个只匹配一级标签。
 */
export function matchDomainPolicyKey(host, key) {
  const normalizedHost = normalizeDomain(host);
  const normalizedKey = normalizeDomain(key);
  if (
    !normalizedHost ||
    !normalizedKey ||
    isDynamicPolicyKey(normalizedKey)
  ) {
    return false;
  }

  if (normalizedKey.startsWith("+.")) {
    const suffix = normalizedKey.slice(2);
    return (
      Boolean(suffix) &&
      (normalizedHost === suffix ||
        normalizedHost.endsWith(`.${suffix}`))
    );
  }
  if (normalizedKey.startsWith("*.")) {
    const suffix = normalizedKey.slice(2);
    if (!suffix || !normalizedHost.endsWith(`.${suffix}`)) {
      return false;
    }
    const label = normalizedHost.slice(0, -(suffix.length + 1));
    return Boolean(label) && !label.includes(".");
  }
  if (normalizedKey.startsWith(".")) {
    const suffix = normalizedKey.slice(1);
    return (
      Boolean(suffix) &&
      normalizedHost !== suffix &&
      normalizedHost.endsWith(`.${suffix}`)
    );
  }
  if (normalizedKey.includes("*")) {
    const pattern = normalizedKey
      .split("*")
      .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
      .join("[^.]+");
    return new RegExp(`^${pattern}$`).test(normalizedHost);
  }
  return normalizedHost === normalizedKey;
}

export function parseClashDocument(text) {
  let document;
  try {
    document = load(String(text).replace(/^\uFEFF/, ""));
  } catch (error) {
    const line = error?.mark?.line;
    const where = Number.isInteger(line) ? `（第 ${line + 1} 行）` : "";
    throw new ExtractError(`订阅响应不是有效的 YAML${where}`, "YAML_ERROR");
  }

  if (!isRecord(document)) {
    throw new ExtractError(
      "订阅响应不是 Clash/Mihomo YAML 对象",
      "NOT_CLASH_YAML",
    );
  }

  const proxies = document.proxies;
  if (
    proxies == null &&
    isRecord(document["proxy-providers"]) &&
    Object.keys(document["proxy-providers"]).length > 0
  ) {
    throw new ExtractError(
      "该订阅只包含 proxy-providers；当前页面只支持内联 proxies 的完整配置",
      "PROVIDERS_ONLY",
    );
  }
  if (!Array.isArray(proxies) || proxies.length === 0) {
    throw new ExtractError(
      "订阅响应中没有可用的 proxies 列表",
      "NO_PROXIES",
    );
  }
  proxies.forEach((entry, index) => {
    if (!isRecord(entry)) {
      throw new ExtractError(
        `proxies 第 ${index + 1} 项不是对象`,
        "BAD_PROXY",
      );
    }
  });
  return document;
}

function hasValues(value) {
  if (value == null) {
    return false;
  }
  if (typeof value === "string") {
    return value.trim().length > 0;
  }
  if (Array.isArray(value)) {
    return value.length > 0;
  }
  if (isRecord(value)) {
    return Object.keys(value).length > 0;
  }
  return Boolean(value);
}

function normalizeResolvers(value) {
  const values = typeof value === "string" ? [value] : value;
  if (!Array.isArray(values)) {
    return [];
  }
  return values
    .filter((item) => typeof item === "string" && item.trim())
    .map((item) => item.trim());
}

function setOwn(target, key, value) {
  Object.defineProperty(target, key, {
    value,
    enumerable: true,
    configurable: true,
    writable: true,
  });
}

export function extractFromDocument(document) {
  const proxies = document.proxies;
  if (!Array.isArray(proxies) || proxies.length === 0) {
    throw new ExtractError("订阅响应中没有可用的 proxies 列表", "NO_PROXIES");
  }
  proxies.forEach((entry, index) => {
    if (!isRecord(entry)) {
      throw new ExtractError(
        `proxies 第 ${index + 1} 项不是对象`,
        "BAD_PROXY",
      );
    }
  });

  const nodeDomains = collectNodeDomains(proxies);
  const result = {
    proxies,
    policy: {},
    sourceField: null,
    nodeDomains,
    coveredDomains: [],
    uncoveredDomains: [],
    coveredProxyCount: 0,
    warnings: [],
  };
  if (nodeDomains.length === 0) {
    return result;
  }

  const dns = document.dns;
  if (!isRecord(dns)) {
    result.uncoveredDomains = nodeDomains.slice();
    return result;
  }

  const usesDedicatedResolver = hasValues(
    dns[DEDICATED_RESOLVER_FIELD],
  );
  const policyField = usesDedicatedResolver
    ? DNS_POLICY_FIELD
    : "nameserver-policy";
  result.sourceField = `dns.${policyField}`;

  let rawPolicy = dns[policyField];
  if (rawPolicy == null) {
    rawPolicy = {};
  }
  if (!isRecord(rawPolicy)) {
    result.warnings.push(`${result.sourceField} 不是映射，已忽略`);
    result.uncoveredDomains = nodeDomains.slice();
    return result;
  }

  const dynamicKeys = Object.keys(rawPolicy).filter((key) =>
    isDynamicPolicyKey(key),
  );
  if (dynamicKeys.length > 0) {
    result.warnings.push(
      `存在未展开的规则集键（geosite/rule-set）：${dynamicKeys.join(", ")}；提取结果可能不完整，请人工复核`,
    );
  }

  const covered = new Set();
  for (const domain of nodeDomains) {
    for (const key of Object.keys(rawPolicy)) {
      if (isDynamicPolicyKey(key)) {
        continue;
      }
      if (matchDomainPolicyKey(domain, key)) {
        covered.add(domain);
        break;
      }
    }
  }
  result.coveredDomains = nodeDomains.filter((domain) =>
    covered.has(domain),
  );
  result.uncoveredDomains = nodeDomains.filter(
    (domain) => !covered.has(domain),
  );

  const selectedKeys = new Set();
  for (const domain of result.coveredDomains) {
    for (const key of Object.keys(rawPolicy)) {
      if (
        !isDynamicPolicyKey(key) &&
        matchDomainPolicyKey(domain, key)
      ) {
        selectedKeys.add(key);
        break;
      }
    }
  }

  for (const [key, value] of Object.entries(rawPolicy)) {
    if (!selectedKeys.has(key)) {
      continue;
    }
    const resolvers = normalizeResolvers(value);
    if (resolvers.length === 0) {
      result.warnings.push(
        `${result.sourceField}[${JSON.stringify(key)}] 的值无效，已跳过`,
      );
      continue;
    }
    setOwn(result.policy, key, resolvers);
    if (resolvers.some((resolver) => resolver.includes("#"))) {
      result.warnings.push(
        `${result.sourceField}[${JSON.stringify(key)}] 含有 '#...' 出口指定；已原样保留，请确认目标配置存在对应策略组`,
      );
    }
  }

  if (usesDedicatedResolver && result.uncoveredDomains.length > 0) {
    result.warnings.push(
      "源配置设置了 proxy-server-nameserver；未匹配专用策略的节点域名原本使用该解析器，这里没有迁移这个默认解析器",
    );
  }

  result.coveredProxyCount = proxies.filter((proxy) => {
    if (typeof proxy.server !== "string") {
      return false;
    }
    return covered.has(normalizeDomain(proxy.server));
  }).length;

  return result;
}

export function extractFromText(text) {
  return extractFromDocument(parseClashDocument(text));
}
