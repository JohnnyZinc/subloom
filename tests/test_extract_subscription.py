import unittest

from extract_subscription import (
    extract_from_document,
    is_ip_literal,
    match_domain_policy_key,
    render_fragment,
)


class DomainMatchingTests(unittest.TestCase):
    def test_plus_matches_apex_and_all_levels(self):
        self.assertTrue(match_domain_policy_key("example.net", "+.example.net"))
        self.assertTrue(
            match_domain_policy_key("oss-cn-guangzhou.example.net", "+.example.net")
        )
        self.assertTrue(
            match_domain_policy_key("a.b.example.net", "+.example.net")
        )
        self.assertFalse(match_domain_policy_key("notexample.net", "+.example.net"))

    def test_star_only_matches_one_label(self):
        self.assertTrue(match_domain_policy_key("node.example.org", "*.example.org"))
        self.assertFalse(match_domain_policy_key("a.b.example.org", "*.example.org"))
        self.assertFalse(match_domain_policy_key("example.org", "*.example.org"))

    def test_dot_prefix_does_not_match_apex(self):
        self.assertTrue(match_domain_policy_key("a.example.com", ".example.com"))
        self.assertFalse(match_domain_policy_key("example.com", ".example.com"))

    def test_star_inside_pattern(self):
        self.assertTrue(
            match_domain_policy_key("node.hk.example.com", "node.*.example.com")
        )
        self.assertFalse(
            match_domain_policy_key("node.a.hk.example.com", "node.*.example.com")
        )

    def test_ip_literal(self):
        self.assertTrue(is_ip_literal("203.0.113.10"))
        self.assertTrue(is_ip_literal("2001:db8::1"))
        self.assertFalse(is_ip_literal("node.example.com"))


class ExtractionTests(unittest.TestCase):
    def test_extracts_nameserver_policy_when_no_dedicated_resolver(self):
        document = {
            "dns": {
                "nameserver-policy": {
                    "+.google.com": "https://dns.google/dns-query",
                    "+.example.net": [
                        "tls://192.0.2.57:10853",
                        "tls://192.0.2.58:10853",
                    ],
                }
            },
            "proxies": [
                {"name": "a", "type": "anytls", "server": "oss.example.net"},
                {"name": "b", "type": "hysteria2", "server": "hy2.example.net"},
                {"name": "ip-only", "type": "ss", "server": "203.0.113.8"},
            ],
        }
        result = extract_from_document(document)
        self.assertEqual(result.source_field, "dns.nameserver-policy")
        self.assertEqual(
            result.policy,
            {
                "+.example.net": [
                    "tls://192.0.2.57:10853",
                    "tls://192.0.2.58:10853",
                ]
            },
        )
        self.assertEqual(result.node_domains, ["hy2.example.net", "oss.example.net"])
        self.assertEqual(len(result.covered_domains), 2)
        self.assertEqual(len(result.proxies), 3)

    def test_uses_dedicated_policy_when_dedicated_resolver_exists(self):
        document = {
            "dns": {
                "proxy-server-nameserver": ["https://dns.alidns.com/dns-query"],
                "proxy-server-nameserver-policy": {
                    "*.example.org": "192.0.2.99:22850"
                },
                "nameserver-policy": {
                    "+.example.net": ["tls://192.0.2.57:10853"]
                },
            },
            "proxies": [
                {"name": "a", "type": "ss", "server": "node.example.org"},
                {"name": "b", "type": "anytls", "server": "oss.example.net"},
            ],
        }
        result = extract_from_document(document)
        self.assertEqual(result.source_field, "dns.proxy-server-nameserver-policy")
        self.assertEqual(
            result.policy, {"*.example.org": ["192.0.2.99:22850"]}
        )
        self.assertEqual(result.uncovered_domains, ["oss.example.net"])

    def test_ignores_dedicated_policy_when_dedicated_resolver_empty(self):
        document = {
            "dns": {
                "proxy-server-nameserver": [],
                "proxy-server-nameserver-policy": {
                    "*.example.org": "192.0.2.99:22850"
                },
                "nameserver-policy": {"+.example.org": "192.0.2.98:53"},
            },
            "proxies": [{"name": "a", "type": "ss", "server": "node.example.org"}],
        }
        result = extract_from_document(document)
        self.assertEqual(result.source_field, "dns.nameserver-policy")
        self.assertEqual(result.policy, {"+.example.org": ["192.0.2.98:53"]})

    def test_first_matching_key_wins(self):
        document = {
            "dns": {
                "nameserver-policy": {
                    "+.example.com": "192.0.2.10",
                    "special.example.com": "192.0.2.20",
                }
            },
            "proxies": [
                {"name": "a", "server": "special.example.com"},
                {"name": "b", "server": "other.example.com"},
            ],
        }
        result = extract_from_document(document)
        # special.example.com 被更靠前的 +.example.com 先匹配，符合源配置语义。
        self.assertEqual(result.policy, {"+.example.com": ["192.0.2.10"]})

    def test_no_dns_config_produces_empty_policy(self):
        document = {
            "proxies": [{"name": "a", "server": "node.example.com"}],
        }
        result = extract_from_document(document)
        self.assertEqual(result.policy, {})
        self.assertIsNone(result.source_field)
        output = render_fragment(result)
        self.assertIn("proxy-server-nameserver-policy: {}", output)

    def test_string_resolver_is_normalized_to_list(self):
        document = {
            "dns": {"nameserver-policy": {"*.example.org": "192.0.2.99:22850"}},
            "proxies": [{"name": "a", "server": "node.example.org"}],
        }
        result = extract_from_document(document)
        self.assertEqual(result.policy, {"*.example.org": ["192.0.2.99:22850"]})


if __name__ == "__main__":
    unittest.main()
