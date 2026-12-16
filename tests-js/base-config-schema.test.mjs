import test from "node:test";
import assert from "node:assert/strict";

import {
  BASE_CONFIG_MODULES,
  baseConfigAllFields,
  baseConfigGetPath,
  baseConfigSetPath,
  parseBaseConfigHostsMap,
  parseBaseConfigPolicyMap,
  serializeBaseConfigHostsMap,
  serializeBaseConfigPolicyMap,
  splitBaseConfigLines,
  splitBaseConfigPortTokens,
} from "../console/base-config-schema.js";

test("base config schema covers required modules and new fields", () => {
  assert.deepEqual(
    BASE_CONFIG_MODULES.map((module) => module.key),
    [
      "general",
      "auth",
      "dns",
      "tun",
      "sniffer",
      "geo",
      "controller",
      "hosts",
      "ntp",
      "experimental",
      "tls",
      "iptables",
      "advanced",
    ],
  );
  const paths = new Set(baseConfigAllFields().map((field) => field.path));
  const required = [
    "general.mixed_port",
    "general.port",
    "general.socks_port",
    "general.allow_lan",
    "general.authentication",
    "general.find_process_mode",
    "general.geox_url.geoip",
    "dns.prefer_h3",
    "dns.fallback",
    "dns.fallback_filter.geoip_code",
    "dns.fake_ip_filter_mode",
    "dns.fake_ip_range6",
    "dns.direct_nameserver",
    "dns.cache_algorithm",
    "tun.enable",
    "tun.stack",
    "tun.dns_mode",
    "tun.auto_redirect",
    "tun.gso_max_size",
    "tun.include_uid_range",
    "tun.include_mac_address",
    "sniffer.force_domain",
    "sniffer.http_override_destination",
    "controller.external_controller",
    "hosts",
    "ntp.enable",
    "experimental.quic_go_disable_ecn",
    "tls.certificate",
    "iptables.enable",
    "advanced.listeners",
    "advanced.tunnels",
  ];
  for (const path of required) {
    assert.ok(paths.has(path), `缺少字段 ${path}`);
  }
  assert.equal(paths.size, baseConfigAllFields().length, "字段路径不应重复");
  assert.ok(paths.has("dns.enable"));
  assert.ok(paths.has("tun.enable"));
  assert.ok(paths.has("sniffer.enable"));
  assert.ok(paths.has("ntp.enable"));
  assert.ok(paths.has("iptables.enable"));
});

test("base config fields carry usable labels and yaml mappings", () => {
  for (const field of baseConfigAllFields()) {
    assert.ok(field.path, "field.path 必填");
    assert.ok(field.label, `${field.path} 缺少 label`);
    assert.ok(field.yaml, `${field.path} 缺少 yaml 映射`);
    assert.ok(field.kind, `${field.path} 缺少 kind`);
  }
});

test("base config path helpers handle nested values", () => {
  const config = {};
  baseConfigSetPath(config, "general.geox_url.geoip", "https://example.com/geoip.dat");
  baseConfigSetPath(config, "dns.fallback_filter.domain", ["+.example.com"]);
  assert.equal(
    baseConfigGetPath(config, "general.geox_url.geoip"),
    "https://example.com/geoip.dat",
  );
  assert.deepEqual(baseConfigGetPath(config, "dns.fallback_filter.domain"), [
    "+.example.com",
  ]);
  assert.equal(baseConfigGetPath(config, "missing.path"), undefined);
});

test("hosts lines roundtrip single and multiple targets", () => {
  const parsed = parseBaseConfigHostsMap(
    "example.com=1.2.3.4\nexample.org = 1.2.3.4, 5.6.7.8\n",
  );
  assert.deepEqual(parsed, {
    "example.com": "1.2.3.4",
    "example.org": ["1.2.3.4", "5.6.7.8"],
  });
  assert.equal(
    serializeBaseConfigHostsMap(parsed),
    "example.com=1.2.3.4\nexample.org=1.2.3.4, 5.6.7.8",
  );
  assert.deepEqual(parseBaseConfigHostsMap(""), {});
  assert.throws(() => parseBaseConfigHostsMap("no-equals-sign"), /hosts/);
});

test("DNS policy lines roundtrip and reject malformed lines", () => {
  const parsed = parseBaseConfigPolicyMap(
    "+.example.com=https://dns.example/dns-query,1.1.1.1\nexample.org=system",
  );
  assert.deepEqual(parsed, {
    "+.example.com": ["https://dns.example/dns-query", "1.1.1.1"],
    "example.org": ["system"],
  });
  assert.equal(
    serializeBaseConfigPolicyMap(parsed),
    "+.example.com=https://dns.example/dns-query,1.1.1.1\nexample.org=system",
  );
  assert.throws(() => parseBaseConfigPolicyMap("example.com"), /DNS 例外/);
  assert.throws(() => parseBaseConfigPolicyMap("=1.1.1.1"), /DNS 例外/);
  assert.throws(() => parseBaseConfigPolicyMap("example.com="), /DNS 例外/);
});

test("line and port token parsers trim empty entries", () => {
  assert.deepEqual(splitBaseConfigLines(" one \n\n two\r\n"), ["one", "two"]);
  assert.deepEqual(splitBaseConfigPortTokens("80, 443 8080-8880\n9000"), [
    "80",
    "443",
    "8080-8880",
    "9000",
  ]);
});
