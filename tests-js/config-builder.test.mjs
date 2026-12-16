import test from "node:test";
import assert from "node:assert/strict";

import { load } from "../web/vendor/js-yaml.esm.min.mjs";
import { extractFromDocument } from "../web/core/extractor.js";
import {
  ConfigError,
  GROUP_NAMES,
  buildDefaultGroups,
  generateConfig,
  mergeSources,
} from "../web/core/config-builder.js";

function source(label, document) {
  return { label, extraction: extractFromDocument(document) };
}

const sampleA = source("a.example", {
  dns: {
    "nameserver-policy": {
      "+.node-a.example": ["tls://192.0.2.53:853"],
    },
  },
  proxies: [
    { name: "香港 01", type: "anytls", server: "node-a.example", port: 443 },
    { name: "DIRECT", type: "ss", server: "node-a2.example", port: 443 },
  ],
});

const sampleB = source("b.example", {
  dns: {},
  proxies: [
    { name: "香港 01", type: "vless", server: "node-b.example", port: 443 },
    { name: "日本 01", type: "trojan", server: "node-b2.example", port: 443 },
  ],
});

test("merges nodes and resolves name collisions with stable suffixes", () => {
  const merged = mergeSources([sampleA, sampleB]);
  assert.equal(merged.nodes.length, 4);
  assert.deepEqual(
    merged.nodes.map((node) => node.name),
    ["香港 01", "DIRECT (2)", "香港 01 (2)", "日本 01"],
  );
  assert.equal(merged.renamed.length, 2);
  assert.equal(merged.warnings.length, 1);
  assert.deepEqual(merged.policy, {
    "+.node-a.example": ["tls://192.0.2.53:853"],
  });
});

test("identical DNS mapping from multiple sources is deduplicated", () => {
  const duplicate = source("dup.example", {
    dns: {
      "nameserver-policy": {
        "+.node-a.example": ["tls://192.0.2.53:853"],
      },
    },
    proxies: [{ name: "额外节点", server: "node-extra.example" }],
  });
  const merged = mergeSources([sampleA, duplicate]);
  assert.deepEqual(merged.policy, {
    "+.node-a.example": ["tls://192.0.2.53:853"],
  });
});

test("conflicting DNS mappings for the same suffix are rejected", () => {
  const conflict = source("conflict.example", {
    dns: {
      "nameserver-policy": {
        "+.node-a.example": ["tls://198.51.100.53:853"],
      },
    },
    proxies: [{ name: "另一个节点", server: "node-a.example" }],
  });
  assert.throws(() => mergeSources([sampleA, conflict]), {
    name: "ConfigError",
    message: /DNS 策略冲突/,
  });
});

test("default groups include all nodes and are internally consistent", () => {
  const names = ["香港 01", "日本 01"];
  const groups = buildDefaultGroups(names);
  assert.equal(groups.find((group) => group.name === GROUP_NAMES.auto).proxies.length, 2);
  assert.equal(groups.find((group) => group.name === GROUP_NAMES.main).proxies.includes("DIRECT"), true);
  assert.equal(groups.find((group) => group.name === GROUP_NAMES.final).proxies[0], GROUP_NAMES.main);
});

test("generates a complete parseable Mihomo YAML config", () => {
  const result = generateConfig([sampleA, sampleB]);
  const config = load(result.yaml);

  assert.equal(config["mixed-port"], 7890);
  assert.equal(config["allow-lan"], false);
  assert.equal(config.mode, "rule");
  assert.equal(config.dns["proxy-server-nameserver-policy"]["+.node-a.example"][0], "tls://192.0.2.53:853");
  assert.equal(config.dns["proxy-server-nameserver"].length, 2);
  assert.equal(config.proxies.length, 4);
  assert.equal(config["proxy-groups"].length, 4);
  assert.equal(config.rules.at(-1), `MATCH,${GROUP_NAMES.final}`);

  const groupNames = new Set(config["proxy-groups"].map((group) => group.name));
  const availableTargets = new Set([
    ...config.proxies.map((proxy) => proxy.name),
    ...groupNames,
    "DIRECT",
    "REJECT",
    "REJECT-DROP",
    "PASS",
    "COMPATIBLE",
  ]);
  for (const group of config["proxy-groups"]) {
    for (const target of group.proxies) {
      assert.equal(availableTargets.has(target), true, `missing target ${target}`);
    }
  }
  assert.equal(result.stats.nodeCount, 4);
  assert.equal(result.stats.dnsPolicyCount, 1);
});

test("empty or node-less sources fail clearly", () => {
  assert.throws(() => generateConfig([]), ConfigError);
  const noNodes = [{ label: "empty", extraction: { proxies: [], policy: {} } }];
  assert.throws(() => generateConfig(noNodes), ConfigError);
});

test("supports overriding groups and rules for future customization", () => {
  const result = generateConfig([sampleA], {
    proxyGroups: [{ name: "CUSTOM", type: "select", proxies: ["DIRECT"] }],
    rules: ["MATCH,DIRECT"],
  });
  const config = load(result.yaml);
  assert.deepEqual(config["proxy-groups"], [
    { name: "CUSTOM", type: "select", proxies: ["DIRECT"] },
  ]);
  assert.deepEqual(config.rules, ["MATCH,DIRECT"]);
});
