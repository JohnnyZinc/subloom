import test from "node:test";
import assert from "node:assert/strict";

import {
  extractFromDocument,
  extractFromText,
  isIpLiteral,
  matchDomainPolicyKey,
} from "../web/core/extractor.js";

test("+ wildcard matches apex and every subdomain level", () => {
  assert.equal(matchDomainPolicyKey("example.net", "+.example.net"), true);
  assert.equal(
    matchDomainPolicyKey("oss-cn-guangzhou.example.net", "+.example.net"),
    true,
  );
  assert.equal(
    matchDomainPolicyKey("a.b.example.net", "+.example.net"),
    true,
  );
  assert.equal(
    matchDomainPolicyKey("notexample.net", "+.example.net"),
    false,
  );
});

test("* wildcard only matches one label and not the apex", () => {
  assert.equal(
    matchDomainPolicyKey("node.example.org", "*.example.org"),
    true,
  );
  assert.equal(
    matchDomainPolicyKey("a.b.example.org", "*.example.org"),
    false,
  );
  assert.equal(
    matchDomainPolicyKey("example.org", "*.example.org"),
    false,
  );
});

test(". prefix excludes apex; embedded * matches one label", () => {
  assert.equal(matchDomainPolicyKey("a.example.com", ".example.com"), true);
  assert.equal(matchDomainPolicyKey("example.com", ".example.com"), false);
  assert.equal(
    matchDomainPolicyKey("node.hk.example.com", "node.*.example.com"),
    true,
  );
  assert.equal(
    matchDomainPolicyKey("node.a.hk.example.com", "node.*.example.com"),
    false,
  );
});

test("IP literals are recognized and skipped for DNS collection", () => {
  assert.equal(isIpLiteral("203.0.113.10"), true);
  assert.equal(isIpLiteral("2001:db8::1"), true);
  assert.equal(isIpLiteral("[2001:db8::1]"), true);
  assert.equal(isIpLiteral("node.example.com"), false);
});

test("extracts matching nameserver-policy when no dedicated resolver exists", () => {
  const document = {
    dns: {
      "nameserver-policy": {
        "+.google.com": "https://dns.google/dns-query",
        "+.example.net": [
          "tls://192.0.2.57:10853",
          "tls://192.0.2.58:10853",
        ],
      },
    },
    proxies: [
      { name: "a", type: "anytls", server: "oss.example.net" },
      { name: "b", type: "hysteria2", server: "hy2.example.net" },
      { name: "ip-only", type: "ss", server: "203.0.113.8" },
    ],
  };
  const result = extractFromDocument(document);
  assert.equal(result.sourceField, "dns.nameserver-policy");
  assert.deepEqual(result.policy, {
    "+.example.net": [
      "tls://192.0.2.57:10853",
      "tls://192.0.2.58:10853",
    ],
  });
  assert.deepEqual(result.nodeDomains, [
    "hy2.example.net",
    "oss.example.net",
  ]);
  assert.equal(result.coveredDomains.length, 2);
  assert.equal(result.uncoveredDomains.length, 0);
  assert.equal(result.coveredProxyCount, 2);
  assert.equal(result.proxies.length, 3);
});

test("uses only dedicated policy when proxy-server-nameserver is non-empty", () => {
  const document = {
    dns: {
      "proxy-server-nameserver": [
        "https://dns.alidns.com/dns-query",
      ],
      "proxy-server-nameserver-policy": {
        "*.example.org": "192.0.2.99:22850",
      },
      "nameserver-policy": {
        "+.example.net": ["tls://192.0.2.57:10853"],
      },
    },
    proxies: [
      { name: "a", type: "ss", server: "node.example.org" },
      { name: "b", type: "anytls", server: "oss.example.net" },
    ],
  };
  const result = extractFromDocument(document);
  assert.equal(result.sourceField, "dns.proxy-server-nameserver-policy");
  assert.deepEqual(result.policy, {
    "*.example.org": ["192.0.2.99:22850"],
  });
  assert.deepEqual(result.uncoveredDomains, ["oss.example.net"]);
  assert.equal(result.coveredProxyCount, 1);
});

test("ignores dedicated policy when dedicated resolver list is empty", () => {
  const document = {
    dns: {
      "proxy-server-nameserver": [],
      "proxy-server-nameserver-policy": {
        "*.example.org": "192.0.2.99:22850",
      },
      "nameserver-policy": { "+.example.org": "192.0.2.98:53" },
    },
    proxies: [{ name: "a", type: "ss", server: "node.example.org" }],
  };
  const result = extractFromDocument(document);
  assert.equal(result.sourceField, "dns.nameserver-policy");
  assert.deepEqual(result.policy, {
    "+.example.org": ["192.0.2.98:53"],
  });
});

test("first matching policy key wins, as in Mihomo", () => {
  const document = {
    dns: {
      "nameserver-policy": {
        "+.example.com": "192.0.2.10",
        "special.example.com": "192.0.2.20",
      },
    },
    proxies: [
      { name: "a", server: "special.example.com" },
      { name: "b", server: "other.example.com" },
    ],
  };
  const result = extractFromDocument(document);
  assert.deepEqual(result.policy, { "+.example.com": ["192.0.2.10"] });
});

test("no DNS section yields empty policy and leaves domains uncovered", () => {
  const result = extractFromDocument({
    proxies: [{ name: "a", server: "node.example.com" }],
  });
  assert.deepEqual(result.policy, {});
  assert.equal(result.sourceField, null);
  assert.deepEqual(result.uncoveredDomains, ["node.example.com"]);
});

test("string resolver is normalized to an array", () => {
  const result = extractFromDocument({
    dns: {
      "nameserver-policy": { "*.example.org": "192.0.2.99:22850" },
    },
    proxies: [{ name: "a", server: "node.example.org" }],
  });
  assert.deepEqual(result.policy, {
    "*.example.org": ["192.0.2.99:22850"],
  });
});

test("extractFromText rejects non-Clash YAML and provider-only configs", () => {
  assert.throws(() => extractFromText("dmxlc3M6Ly9leGFtcGxl"), {
    name: "ExtractError",
    code: "NOT_CLASH_YAML",
  });
  assert.throws(
    () =>
      extractFromText(
        "proxy-providers:\n  A:\n    type: http\n    url: https://example.com/sub\n",
      ),
    { name: "ExtractError", code: "PROVIDERS_ONLY" },
  );
});

test("warns about unsupported dynamic rule-set keys", () => {
  const result = extractFromDocument({
    dns: {
      "nameserver-policy": {
        "geosite:cn": "223.5.5.5",
        "+.node.example": "192.0.2.53",
      },
    },
    proxies: [{ name: "a", server: "node.example" }],
  });
  assert.equal(result.policy["+.node.example"][0], "192.0.2.53");
  assert.equal(
    result.warnings.some((warning) => warning.includes("geosite")),
    true,
  );
});
