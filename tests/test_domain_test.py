import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from subloom_console import db, domain_test, policies
from subloom_console.fetcher import FetchBytesResult, FetchResult, SubscriptionFetchError
from subloom_console.rule_matching import (
    DomainMatchError,
    DomainPatterns,
    compile_domain_patterns,
    decode_mrs_domain_patterns,
    match_domain_rule,
    normalize_test_domain,
    parse_domain_rule_set,
    wildcard_match,
)
from subloom_console.subscriptions import create_subscription


# MetaCubeX/meta-rules-dat meta 分支 geo/geosite/openai.mrs（505 字节）。
# 来源：https://github.com/MetaCubeX/meta-rules-dat/blob/meta/geo/geosite/openai.mrs
OPENAI_MRS_B64 = "".join(
    [
        "KLUv/UQAsgFVDwAyZXA2UGtjALdSJnMx3lHwLqA46t73tKF3EStefq31/9dFRnIrsbdWrulJ0uhv",
        "4WHmCei1jARf7pYB7hAyvwd3Y7e35twnSWoO/I0N3b2hew5PDua15W5fYet2huvQXwYjH8NF4FHu",
        "427+OPO+ZqlQMh6i151XIqTEaEuPP8/DS9s6XKFAPMSlGIdSohIhYXG0aaT+fR5d3r6i5a6OP8RD",
        "K3xQVyGmyZiRsDzn5+if1fVaFNq36zk0vfYe0ubei6UrYVxX3nhyTc3qq/91bEqBXqU6DjWztLFm",
        "H1iXZAy37K4aV99QOSnHNe3qt9NqLWVM075s23Rf5fbTiIG2ixsaRW9Ls/4tl/Plfhme5LYX9R1c",
        "6XXhX0hOw5E/+m7R+XnlM9SQr+MHsUbU0JPxvR/8zohQ5uHjbdE21NH3VUOyiy8xGuK2r7VpA1Wp",
        "edq8ndvjT+8SxG7DY142D6WUusx5YRwWHXPOChVsM+ecFJuOC2OMY+LCZHMyDdNiU8EYwzAvE+ac",
        "Bxibcy6gMOdMwBhjDOIgQCklGTCJMHGgJkpJFEQCiaiJgkiIKGUhQAQABJVBoiAOBJSKUAw8UEqp",
        "SAH1oJhQEBAACzNnzxtCDTtV8qVayZQLbuIGtHID2PathoCQAcGaJFjIJXNaU3simQ==",
    ]
)
OPENAI_MRS = base64.b64decode(OPENAI_MRS_B64)


def mrs_result(data=OPENAI_MRS):
    return FetchBytesResult(
        data=data, status=200, content_type="", final_host="rules.test", byte_count=len(data)
    )


class DomainInputTests(unittest.TestCase):
    def test_normalizes_domains_and_urls(self):
        self.assertEqual(normalize_test_domain("  WWW.Google.com. "), "www.google.com")
        self.assertEqual(
            normalize_test_domain("https://WWW.Example.com/path?q=1#frag"),
            "www.example.com",
        )
        self.assertEqual(normalize_test_domain("example.com:443"), "example.com")
        self.assertEqual(normalize_test_domain("localhost"), "localhost")
        self.assertEqual(normalize_test_domain("例子.测试").split(".")[0][:2], "xn")

    def test_rejects_non_domain_inputs(self):
        for value in ("", "   ", "*.google.com", "1.2.3.4", "exa mple.com", "-bad.com", "a..b.com"):
            with self.subTest(value=value):
                with self.assertRaises(DomainMatchError):
                    normalize_test_domain(value)


class DomainPatternTests(unittest.TestCase):
    def test_exact_suffix_shorthand_and_wildcards(self):
        matcher = compile_domain_patterns(
            ["example.com", ".wild.test", "+.apple.cn", "*.star.test"]
        )
        self.assertTrue(matcher.matches("example.com"))
        self.assertFalse(matcher.matches("www.example.com"))
        self.assertFalse(matcher.matches("notexample.com"))

        self.assertFalse(matcher.matches("wild.test"))
        self.assertTrue(matcher.matches("a.wild.test"))
        self.assertTrue(matcher.matches("a.b.wild.test"))

        self.assertTrue(matcher.matches("apple.cn"))
        self.assertFalse(matcher.matches("www.apple.com.cn"))
        self.assertTrue(matcher.matches("www.apple.cn"))
        self.assertTrue(matcher.matches("WWW.APPLE.CN"))

        self.assertFalse(matcher.matches("star.test"))
        self.assertTrue(matcher.matches("a.star.test"))
        self.assertFalse(matcher.matches("a.b.star.test"))

    def test_rule_set_wildcard_matches_one_label_only(self):
        # 与 DOMAIN-WILDCARD 的字符级通配不同，domain set 里的 * 只占一个标签。
        matcher = DomainPatterns()
        matcher.add("*.example.com")
        self.assertTrue(matcher.matches("a.example.com"))
        self.assertFalse(matcher.matches("a.b.example.com"))

    def test_parses_yaml_and_text_rule_sets(self):
        yaml_matcher = parse_domain_rule_set(
            "yaml",
            b"payload:\n  - '+.google.com'\n  - example.org\n  - '*.foo.test'\n",
        )
        self.assertTrue(yaml_matcher.matches("google.com"))
        self.assertTrue(yaml_matcher.matches("www.google.com"))
        self.assertTrue(yaml_matcher.matches("example.org"))
        self.assertTrue(yaml_matcher.matches("a.foo.test"))
        self.assertFalse(yaml_matcher.matches("a.b.foo.test"))

        text_matcher = parse_domain_rule_set(
            "text",
            b"# comment\n\n+.example.net\nfoo.test # inline\n*.bar.test\n",
        )
        self.assertTrue(text_matcher.matches("example.net"))
        self.assertTrue(text_matcher.matches("sub.example.net"))
        self.assertTrue(text_matcher.matches("foo.test"))
        self.assertTrue(text_matcher.matches("x.bar.test"))

    def test_invalid_rule_set_contents_raise(self):
        with self.assertRaises(ValueError):
            parse_domain_rule_set("yaml", b"foo: bar\n")
        with self.assertRaises(ValueError):
            parse_domain_rule_set("mrs", b"definitely not zstd")
        with self.assertRaises(ValueError):
            parse_domain_rule_set("unknown", b"example.com")

    def test_wildcard_match_character_semantics(self):
        self.assertTrue(wildcard_match("*.google.com", "www.google.com"))
        self.assertTrue(wildcard_match("*.google.com", "a.b.google.com"))
        self.assertFalse(wildcard_match("*.google.com", "google.com"))
        self.assertTrue(wildcard_match("www?.google.com", "www1.google.com"))
        self.assertFalse(wildcard_match("www?.google.com", "www.google.com"))


class MrsDecodeTests(unittest.TestCase):
    def test_decodes_openai_mrs_fixture(self):
        patterns = decode_mrs_domain_patterns(OPENAI_MRS)
        self.assertEqual(len(patterns), 46)
        self.assertIn(".openai.com", patterns)
        self.assertIn("openai.com", patterns)

        matcher = parse_domain_rule_set("mrs", OPENAI_MRS)
        for domain in (
            "api.openai.com",
            "openai.com",
            "chatgpt.com",
            "www.chatgpt.com",
            "sora.com",
            "o207216.ingest.sentry.io",
            "openai.qualtrics.com",
            "production-openaicom-storage.azureedge.net",
        ):
            self.assertTrue(matcher.matches(domain), domain)
        for domain in (
            "evil-openai.com",
            "openai.com.evil.example",
            "notchatgpt.com",
            "example.com",
        ):
            self.assertFalse(matcher.matches(domain), domain)

    def test_rejects_non_domain_or_broken_mrs(self):
        with self.assertRaises(ValueError):
            decode_mrs_domain_patterns(OPENAI_MRS[:20])
        with self.assertRaises(ValueError):
            decode_mrs_domain_patterns(b"")


class CustomRuleTests(unittest.TestCase):
    def test_domain_rule_types(self):
        self.assertTrue(match_domain_rule("DOMAIN", "example.com", "example.com"))
        self.assertFalse(match_domain_rule("DOMAIN", "example.com", "www.example.com"))
        self.assertTrue(match_domain_rule("DOMAIN-SUFFIX", "example.com", "example.com"))
        self.assertTrue(match_domain_rule("DOMAIN-SUFFIX", "example.com", "a.b.example.com"))
        self.assertFalse(match_domain_rule("DOMAIN-SUFFIX", "example.com", "badexample.com"))
        self.assertTrue(match_domain_rule("DOMAIN-KEYWORD", "google", "www.google.co.uk"))
        self.assertFalse(match_domain_rule("DOMAIN-KEYWORD", "google", "goo.gle"))
        self.assertTrue(match_domain_rule("DOMAIN-WILDCARD", "*.google.com", "www.google.com"))
        self.assertTrue(match_domain_rule("DOMAIN-REGEX", r"^google\.com$", "GOOGLE.COM"))

    def test_non_domain_rule_is_not_evaluated(self):
        with self.assertRaises(ValueError):
            match_domain_rule("IP-CIDR", "10.0.0.0/8", "example.com")


class DomainTestServiceTests(unittest.TestCase):
    SAMPLE = (
        'proxies:\n'
        '  - {name: "🇭🇰 香港01", type: vless, server: hk1.example, port: 443, uuid: hk1}\n'
        'dns: {}\n'
    )

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "domain.sqlite3"
        db.initialize(self.db_path)
        domain_test.clear_rule_set_cache()
        fetched = FetchResult(
            text=self.SAMPLE,
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription", return_value=fetched
        ):
            create_subscription(
                self.db_path,
                {"name": "测试机场", "url": "https://example.com/sub"},
            )

    def tearDown(self):
        domain_test.clear_rule_set_cache()
        self.tempdir.cleanup()

    def make_rule_set(self, key, fmt="text", behavior="domain"):
        return policies.create_rule_set(
            self.db_path,
            {
                "key": key,
                "name": key,
                "behavior": behavior,
                "format": fmt,
                "url": f"https://rules.test/{key}.{fmt}",
                "interval": 3600,
            },
        )

    def groups(self):
        return [
            {
                "key": "proxy",
                "name": "代理",
                "type": "select",
                "members": [
                    {"kind": "group", "key": "auto"},
                    {"kind": "builtin", "name": "DIRECT"},
                ],
            },
            {"key": "auto", "name": "自动选择", "type": "url-test", "include_all": True},
            {
                "key": "direct",
                "name": "直连",
                "type": "select",
                "members": [{"kind": "builtin", "name": "DIRECT"}],
            },
            {"key": "manual", "name": "手动选择", "type": "select", "include_all": True},
        ]

    def rule_set_rule(self, rule_set_id, target_key="proxy", enabled=True):
        return {
            "rule_set_id": rule_set_id,
            "target": {"kind": "group", "key": target_key},
            "enabled": enabled,
        }

    def custom_rule(self, value, target, rule_type="DOMAIN-SUFFIX"):
        return {"type": rule_type, "value": value, "target": target, "enabled": True}

    def test_hits_rule_set_and_reports_nested_route_with_undetermined_ip_rule(self):
        allowed = self.make_rule_set("allowed")
        ip_rules = self.make_rule_set("private_ip", behavior="ipcidr")
        disabled = self.make_rule_set("disabled_hit")
        contents = {
            allowed["url"]: b"+.example.com\n",
            disabled["url"]: b"www.example.com\n",
        }
        config = {
            "groups": self.groups(),
            "rules": [
                self.rule_set_rule(ip_rules["id"]),
                self.rule_set_rule(disabled["id"], enabled=False),
                self.rule_set_rule(allowed["id"]),
                self.custom_rule("direct.test", {"kind": "group", "key": "direct"}),
            ],
            "match_target": {"kind": "group", "key": "direct"},
        }

        def fake_fetch(url, **kwargs):
            return FetchBytesResult(
                data=contents[url], status=200, content_type="text/plain", final_host="rules.test", byte_count=1
            )

        with mock.patch("subloom_console.domain_test.fetch_bytes", side_effect=fake_fetch) as fetch:
            result = domain_test.test_policy_domain(
                self.db_path, config, "https://WWW.Example.com/path"
            )

        self.assertEqual(result["domain"], "www.example.com")
        matched = result["matched"]
        self.assertEqual(matched["kind"], "rule_set")
        self.assertEqual(matched["rule_number"], 3)
        self.assertEqual(matched["rule_index"], 2)
        self.assertEqual(matched["rule_set"]["key"], "allowed")
        self.assertEqual(matched["target"], {"kind": "group", "key": "proxy", "name": "代理"})
        self.assertEqual(matched["expression"], "RULE-SET,allowed,代理")

        # 禁用规则不会被下载/判断；命中的规则集只需要下载一次。
        self.assertEqual(fetch.call_count, 1)

        self.assertEqual(len(result["undetermined"]), 1)
        self.assertEqual(result["undetermined"][0]["rule_number"], 1)
        self.assertIn("ipcidr", result["undetermined"][0]["reason"])
        self.assertEqual(result["stats"]["total_rules"], 4)
        self.assertEqual(result["stats"]["enabled_rules"], 3)
        self.assertEqual(result["stats"]["disabled_rules"], 1)
        self.assertEqual(result["stats"]["checked_domain_rules"], 1)

        route = result["route"]
        self.assertEqual(route["terminal"], "dynamic")
        self.assertEqual([step["kind"] for step in route["steps"]], ["group", "group"])
        self.assertEqual(route["steps"][0]["key"], "proxy")
        self.assertEqual(route["steps"][0]["via"], "target")
        self.assertEqual(route["steps"][1]["key"], "auto")
        self.assertEqual(route["steps"][1]["via"], "first_member")
        self.assertEqual(route["steps"][1]["group_type"], "url-test")
        self.assertEqual(route["steps"][1]["candidate_count"], 1)

    def test_custom_rule_leads_to_select_group_and_builtin_terminal(self):
        config = {
            "groups": self.groups(),
            "rules": [
                self.custom_rule("example.com", {"kind": "group", "key": "proxy"}, rule_type="DOMAIN"),
                self.custom_rule("direct.test", {"kind": "group", "key": "direct"}),
            ],
            "match_target": {"kind": "group", "key": "direct"},
        }
        result = domain_test.test_policy_domain(self.db_path, config, "sub.direct.test")
        matched = result["matched"]
        self.assertEqual(matched["kind"], "custom")
        self.assertEqual(matched["type"], "DOMAIN-SUFFIX")
        self.assertEqual(matched["rule_number"], 2)
        route = result["route"]
        self.assertEqual(route["terminal"], "builtin")
        self.assertEqual([step["kind"] for step in route["steps"]], ["group", "builtin"])
        self.assertEqual(route["steps"][0]["key"], "direct")
        self.assertEqual(route["steps"][1]["name"], "DIRECT")
        self.assertEqual(route["steps"][1]["via"], "first_member")
        self.assertEqual(result["undetermined"], [])

    def test_select_group_with_include_all_follows_first_node(self):
        config = {
            "groups": self.groups(),
            "rules": [
                self.custom_rule("node.test", {"kind": "group", "key": "manual"})
            ],
            "match_target": {"kind": "group", "key": "direct"},
        }
        result = domain_test.test_policy_domain(self.db_path, config, "node.test")
        route = result["route"]
        self.assertEqual(route["terminal"], "node")
        self.assertEqual([step["kind"] for step in route["steps"]], ["group", "node"])
        self.assertEqual(route["steps"][0]["key"], "manual")
        self.assertEqual(route["steps"][0]["candidate_count"], 1)
        connection = db.connect(self.db_path)
        try:
            expected_node_name = policies._nodes_snapshot(connection)[0]["name"]
        finally:
            connection.close()
        self.assertEqual(route["steps"][1]["name"], expected_node_name)
        self.assertEqual(route["steps"][1]["via"], "default_node")

    def test_falls_back_to_match_when_no_domain_rule_hits(self):
        config = {
            "groups": self.groups(),
            "rules": [
                self.custom_rule("example.com", {"kind": "group", "key": "proxy"}, rule_type="DOMAIN"),
                self.custom_rule("direct.test", {"kind": "group", "key": "direct"}),
            ],
            "match_target": {"kind": "group", "key": "direct"},
        }
        result = domain_test.test_policy_domain(self.db_path, config, "unmatched.test")
        matched = result["matched"]
        self.assertEqual(matched["kind"], "match")
        self.assertIsNone(matched["rule_index"])
        self.assertIsNone(matched["rule_number"])
        self.assertEqual(matched["expression"], "MATCH,直连")
        self.assertEqual(matched["target"]["key"], "direct")
        self.assertEqual(result["route"]["terminal"], "builtin")
        self.assertEqual(result["route"]["steps"][-1]["name"], "DIRECT")
        self.assertEqual(result["stats"]["checked_domain_rules"], 2)

    def test_mrs_rule_set_is_matched_and_cached(self):
        rule_set = self.make_rule_set("openai", fmt="mrs")
        config = {
            "groups": self.groups(),
            "rules": [self.rule_set_rule(rule_set["id"], target_key="direct")],
            "match_target": {"kind": "group", "key": "direct"},
        }
        with mock.patch(
            "subloom_console.domain_test.fetch_bytes", return_value=mrs_result()
        ) as fetch:
            first = domain_test.test_policy_domain(self.db_path, config, "api.openai.com")
            second = domain_test.test_policy_domain(self.db_path, config, "api.openai.com")
            third = domain_test.test_policy_domain(self.db_path, config, "example.com")

        self.assertEqual(first["matched"]["kind"], "rule_set")
        self.assertEqual(first["matched"]["rule_set"]["key"], "openai")
        self.assertEqual(first["matched"]["target"]["kind"], "group")
        self.assertEqual(second["matched"]["rule_number"], 1)
        self.assertEqual(third["matched"]["kind"], "match")
        self.assertEqual(fetch.call_count, 1)
        self.assertTrue(list((self.db_path.parent / "rule-cache").glob("*.bin")))

    def test_fetch_failure_produces_clear_error(self):
        rule_set = self.make_rule_set("broken")
        config = {
            "groups": self.groups(),
            "rules": [self.rule_set_rule(rule_set["id"])],
            "match_target": {"kind": "group", "key": "direct"},
        }
        with mock.patch(
            "subloom_console.domain_test.fetch_bytes",
            side_effect=SubscriptionFetchError("规则集站点不可达"),
        ):
            with self.assertRaises(domain_test.DomainTestError) as caught:
                domain_test.test_policy_domain(self.db_path, config, "example.com")
        self.assertEqual(caught.exception.status, 502)
        self.assertIn("无法加载第 1 条规则引用的规则集「broken」", caught.exception.message)
        self.assertIn("规则集站点不可达", caught.exception.message)

    def test_invalid_domain_and_policy_config_are_rejected(self):
        valid_config = {
            "groups": self.groups(),
            "rules": [],
            "match_target": {"kind": "group", "key": "direct"},
        }
        with self.assertRaises(domain_test.DomainTestError) as caught:
            domain_test.test_policy_domain(self.db_path, valid_config, "*.example.com")
        self.assertEqual(caught.exception.status, 400)

        invalid_config = {
            "groups": self.groups(),
            "rules": [],
        }
        with self.assertRaises(domain_test.DomainTestError) as caught:
            domain_test.test_policy_domain(self.db_path, invalid_config, "example.com")
        self.assertEqual(caught.exception.status, 400)
        self.assertIn("MATCH", caught.exception.message)

    def test_non_domain_custom_rules_are_listed_as_undetermined(self):
        config = {
            "groups": self.groups(),
            "rules": [
                {
                    "type": "IP-CIDR",
                    "value": "10.0.0.0/8",
                    "target": {"kind": "group", "key": "proxy"},
                    "enabled": True,
                },
                {
                    "type": "GEOSITE",
                    "value": "openai",
                    "target": {"kind": "group", "key": "proxy"},
                    "enabled": True,
                },
            ],
            "match_target": {"kind": "builtin", "name": "DIRECT"},
        }
        result = domain_test.test_policy_domain(self.db_path, config, "example.com")
        self.assertEqual(result["matched"]["kind"], "match")
        self.assertEqual(result["matched"]["target"], {"kind": "builtin", "name": "DIRECT"})
        self.assertEqual(len(result["undetermined"]), 2)
        self.assertIn("IP", result["undetermined"][0]["reason"])
        self.assertIn("GeoSite", result["undetermined"][1]["reason"])
        self.assertEqual(result["route"]["terminal"], "builtin")
        self.assertEqual(result["route"]["steps"][0]["via"], "target")
        self.assertEqual(result["route"]["steps"][0]["name"], "DIRECT")


if __name__ == "__main__":
    unittest.main()
