import { dump } from "../vendor/js-yaml.esm.min.mjs";
import { isRecord } from "./extractor.js";

export const GROUP_NAMES = Object.freeze({
  main: "🚀 节点选择",
  auto: "♻️ 自动选择",
  fallback: "🔯 故障转移",
  final: "🐟 漏网之鱼",
});

export const BUILTIN_PROXY_NAMES = Object.freeze([
  "DIRECT",
  "REJECT",
  "REJECT-DROP",
  "PASS",
  "COMPATIBLE",
  "GLOBAL",
]);

export const DEFAULT_DEFAULT_NAMESERVERS = Object.freeze([
  "223.5.5.5",
  "119.29.29.29",
]);

export const DEFAULT_PUBLIC_DNS = Object.freeze([
  "https://dns.alidns.com/dns-query",
  "https://doh.pub/dns-query",
]);

export const DEFAULT_RULES = Object.freeze([
  "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
  "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
  "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
  "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
  "DOMAIN-SUFFIX,local,DIRECT",
  "DOMAIN-SUFFIX,cn,DIRECT",
  `MATCH,${GROUP_NAMES.final}`,
]);

const TEST_URL = "https://www.gstatic.com/generate_204";
const YAML_HEADER = [
  "# 由 Subloom 生成",
  "# 包含节点凭据，请务必妥善保管，不要公开分享。",
  "# 当前策略组与分流规则为占位模板，可按需自定义。",
  "",
].join("\n");

export class ConfigError extends Error {
  constructor(message, details = {}) {
    super(message);
    this.name = "ConfigError";
    this.details = details;
  }
}

function resolveSet(values) {
  return values
    .map((value) => String(value).trim())
    .sort()
    .join("\u0000");
}

function uniqueNodeName(baseName, usedNames) {
  let candidate = baseName;
  let suffix = 2;
  while (usedNames.has(candidate)) {
    candidate = `${baseName} (${suffix})`;
    suffix += 1;
  }
  usedNames.add(candidate);
  return candidate;
}

/**
 * 合并多个来源的节点和 DNS 例外。
 *
 * 节点名称冲突（或与内置名/策略组名冲突）时自动加序号。DNS 规则按域名
 * 后缀合并；同一后缀对应不同解析器时视为冲突，不猜测应保留哪一个。
 */
export function mergeSources(sources) {
  if (!Array.isArray(sources) || sources.length === 0) {
    throw new ConfigError("至少需要一个解析成功的订阅来源");
  }

  const usedNames = new Set([
    ...BUILTIN_PROXY_NAMES,
    ...Object.values(GROUP_NAMES),
  ]);
  const nodes = [];
  const renamed = [];
  const policy = {};
  const policyOrigin = new Map();
  const conflicts = [];
  const warnings = [];

  for (const source of sources) {
    const label = source.label || "未知来源";
    const proxies = source.extraction?.proxies;
    if (!Array.isArray(proxies)) {
      throw new ConfigError(`来源「${label}」缺少 proxies 数组`);
    }

    for (const proxy of proxies) {
      if (!isRecord(proxy)) {
        throw new ConfigError(`来源「${label}」包含无效节点条目`);
      }
      const originalName =
        typeof proxy.name === "string" ? proxy.name.trim() : "";
      const baseName = originalName || `节点 ${nodes.length + 1}`;
      const name = uniqueNodeName(baseName, usedNames);
      if (name !== proxy.name) {
        renamed.push({ source: label, from: baseName, to: name });
      }
      nodes.push({ ...proxy, name });
    }

    const sourcePolicy = source.extraction?.policy;
    if (!isRecord(sourcePolicy)) {
      continue;
    }
    for (const [key, rawResolvers] of Object.entries(sourcePolicy)) {
      const resolvers = Array.isArray(rawResolvers)
        ? rawResolvers.map((value) => String(value).trim())
        : [String(rawResolvers).trim()];
      const normalizedKey = key.trim().toLowerCase();
      const existing = policyOrigin.get(normalizedKey);
      if (existing) {
        if (resolveSet(existing.resolvers) !== resolveSet(resolvers)) {
          conflicts.push({
            key,
            existingKey: existing.key,
            existingSource: existing.source,
            existingResolvers: existing.resolvers,
            source: label,
            resolvers,
          });
        }
        continue;
      }
      policyOrigin.set(normalizedKey, {
        key,
        resolvers: resolvers.slice(),
        source: label,
      });
      Object.defineProperty(policy, key, {
        value: resolvers.slice(),
        enumerable: true,
        configurable: true,
        writable: true,
      });
    }
  }

  if (conflicts.length > 0) {
    const lines = conflicts.map(
      (item) =>
        `  ${item.key}：${item.existingSource} → ${item.existingResolvers.join(", ")}；${item.source} → ${item.resolvers.join(", ")}`,
    );
    throw new ConfigError(
      `DNS 策略冲突，无法安全合并：\n${lines.join("\n")}`,
      { conflicts },
    );
  }

  if (renamed.length > 0) {
    const examples = renamed
      .slice(0, 3)
      .map((item) => `${item.from} → ${item.to}`)
      .join("；");
    warnings.push(
      `检测到 ${renamed.length} 个节点重名或与保留名冲突，已自动改名：${examples}${renamed.length > 3 ? " 等" : ""}`,
    );
  }

  return { nodes, policy, renamed, warnings };
}

export function buildDefaultGroups(nodeNames) {
  return [
    {
      name: GROUP_NAMES.main,
      type: "select",
      proxies: [GROUP_NAMES.auto, GROUP_NAMES.fallback, ...nodeNames, "DIRECT"],
    },
    {
      name: GROUP_NAMES.auto,
      type: "url-test",
      proxies: nodeNames.slice(),
      url: TEST_URL,
      interval: 300,
      tolerance: 50,
    },
    {
      name: GROUP_NAMES.fallback,
      type: "fallback",
      proxies: nodeNames.slice(),
      url: TEST_URL,
      interval: 300,
    },
    {
      name: GROUP_NAMES.final,
      type: "select",
      proxies: [GROUP_NAMES.main, "DIRECT"],
    },
  ];
}

export function buildMihomoConfig(merged, overrides = {}) {
  if (!Array.isArray(merged.nodes) || merged.nodes.length === 0) {
    throw new ConfigError("没有可用节点，无法生成配置");
  }
  const nodeNames = merged.nodes.map((node) => node.name);
  const proxyGroups =
    overrides.proxyGroups ?? buildDefaultGroups(nodeNames);
  const rules = overrides.rules ?? [...DEFAULT_RULES];

  return {
    "mixed-port": 7890,
    "allow-lan": false,
    mode: "rule",
    "log-level": "info",
    ipv6: false,
    "unified-delay": true,
    "tcp-concurrent": true,
    profile: {
      "store-selected": true,
      "store-fake-ip": true,
    },
    dns: {
      enable: true,
      ipv6: false,
      "enhanced-mode": "fake-ip",
      "fake-ip-range": "198.18.0.1/16",
      "default-nameserver": [...DEFAULT_DEFAULT_NAMESERVERS],
      nameserver: [...DEFAULT_PUBLIC_DNS],
      "proxy-server-nameserver": [...DEFAULT_PUBLIC_DNS],
      "proxy-server-nameserver-policy": { ...merged.policy },
    },
    proxies: merged.nodes,
    "proxy-groups": proxyGroups,
    rules,
  };
}

export function generateConfig(sources, overrides = {}) {
  const merged = mergeSources(sources);
  const config = buildMihomoConfig(merged, overrides);
  const yaml =
    YAML_HEADER +
    dump(config, {
      noRefs: true,
      lineWidth: -1,
      sortKeys: false,
      indent: 2,
    });
  return {
    config,
    yaml,
    warnings: merged.warnings,
    renamed: merged.renamed,
    stats: {
      sourceCount: sources.length,
      nodeCount: merged.nodes.length,
      dnsPolicyCount: Object.keys(merged.policy).length,
      groupCount: config["proxy-groups"].length,
      ruleCount: config.rules.length,
    },
  };
}
