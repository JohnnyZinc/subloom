import json
import re
import sqlite3
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yaml

from subloom_console import (
    auth,
    base_configs,
    db,
    deliveries,
    policies,
    rule_catalog_sync,
)
from subloom_console.fetcher import (
    FetchResult,
    SubscriptionFetchError,
    parse_subscription_userinfo,
)
from subloom_console.nodes import (
    detect_region,
    is_promo_name,
    plan_node_processing,
    process_proxies,
    structural_invalid_reason,
    validate_rename_template,
)
from subloom_console.subscriptions import (
    SubscriptionServiceError,
    create_subscription,
    dedupe_subscription,
    delete_subscription,
    list_nodes,
    list_subscriptions,
    sync_subscription,
    update_subscription,
)
from subloom_console.policy_catalog import (
    REGION_GROUP_FEATURED,
    REGION_OTHER_GROUP_KEY,
    RULE_SET_LIBRARY,
    SERVICE_MODULES,
    build_template_config,
    other_region_exclude_filter,
)


class PromoAndRegionTests(unittest.TestCase):
    def test_actual_promo_names_are_detected(self):
        for name in (
            "剩余流量：132.39 GB",
            "距离下次重置剩余：20 天",
            "套餐到期：2027-01-04",
            "🌏 官网：chyvpn.com",
            "剩余流量：21.74 GB",
            "套餐到期：长期有效",
            "官网地址：example.com",
            "Expire Date: 2027-01-04",
            "Traffic: 12 GB",
        ):
            self.assertTrue(is_promo_name(name), name)

    def test_real_node_names_are_not_treated_as_promo(self):
        for name in (
            "🇭🇰 香港01-中继",
            "🇺🇸美国圣何塞01-0.1倍",
            "🇸🇬AWS新加坡01 | 电信移动联通推荐",
            "Hongkong 077-429",
            "SouthKorea 037",
            "TW01-直连",
            "日本01 实验性",
            "高速专线-hy2",
            "IPLC 专线",
        ):
            self.assertFalse(is_promo_name(name), name)

    def test_region_detection_for_actual_names(self):
        expectations = {
            "🇭🇰 香港01-中继": "香港",
            "Hongkong 077-429": "香港",
            "🇹🇼 台湾01-中继": "台湾",
            "TW01-直连": "台湾",
            "🇯🇵 日本01-中继": "日本",
            "Japan 083": "日本",
            "🇯🇵AWS日本03 | 电信推荐": "日本",
            "SouthKorea 037": "韩国",
            "🇸🇬 新加坡01-中继": "新加坡",
            "Singapore 057": "新加坡",
            "🇺🇸 美国01-中继": "美国",
            "USA 025": "美国",
            "US01": "美国",
            "Kingdom 045": "英国",
            "Germany 044": "德国",
            "India 048": "印度",
            "Indonesia 094": "印度尼西亚",
            "Russia 046": "俄罗斯",
            "Australia 071": "澳大利亚",
            "Turkey 042": "土耳其",
            "未知名称": "其他",
        }
        for name, expected in expectations.items():
            self.assertEqual(detect_region(name), expected, name)


class NodeProcessingTests(unittest.TestCase):
    def sample_proxies(self):
        return [
            {"name": "剩余流量：10 GB", "type": "ss", "server": "a.example", "port": 443},
            {"name": "香港 01", "type": "VLESS", "server": "hk.example", "port": "8443", "udp": True},
            {"name": "香港 01", "type": "trojan", "server": "hk2.example", "port": 443},
            {"name": "官网：example.com", "type": "ss", "server": "x.example", "port": 1},
            {"name": "日本 01", "type": "hysteria2", "server": "jp.example", "port": 3478},
        ]

    def test_filter_fake_promo_nodes_and_rename_template(self):
        result = process_proxies(
            self.sample_proxies(),
            airport="测试机场",
            filter_invalid=True,
            rename_enabled=True,
            rename_template="[{airport}] {name} ({protocol})",
        )
        self.assertEqual(result.source_count, 5)
        self.assertEqual(result.removed_invalid_count, 2)
        self.assertEqual(result.removed_duplicate_count, 0)
        self.assertEqual(len(result.nodes), 3)
        self.assertEqual(
            [node["name"] for node in result.nodes],
            [
                "[测试机场] 香港 01 (vless)",
                "[测试机场] 香港 01 (trojan)",
                "[测试机场] 日本 01 (hysteria2)",
            ],
        )
        self.assertEqual(result.nodes[0]["original_name"], "香港 01")
        self.assertEqual(result.nodes[0]["protocol"], "vless")
        self.assertEqual(result.nodes[0]["port"], 8443)
        self.assertEqual(result.nodes[0]["udp"], True)
        self.assertEqual(result.nodes[0]["region"], "香港")
        self.assertEqual(result.nodes[2]["region"], "日本")
        self.assertEqual(json.loads(result.nodes[0]["raw_json"])["name"], "香港 01")

    def test_rename_disabled_and_custom_template(self):
        result = process_proxies(
            self.sample_proxies(),
            airport="A",
            filter_invalid=False,
            dedupe_enabled=False,
            rename_enabled=False,
        )
        self.assertEqual(result.removed_invalid_count, 0)
        self.assertEqual(result.removed_duplicate_count, 0)
        self.assertEqual([n["name"] for n in result.nodes][:2], ["剩余流量：10 GB", "香港 01"])
        self.assertEqual(result.renamed_count, 0)

        custom = process_proxies(
            [{"name": "日本 01", "type": "vless", "server": "x", "port": 443}],
            airport="A",
            rename_enabled=True,
            rename_template="仅{airport}",
        )
        self.assertEqual(custom.nodes[0]["name"], "仅A")
        self.assertEqual(custom.nodes[0]["region"], "日本")

    def test_duplicate_rendered_names_get_automatic_numbers(self):
        proxies = [
            {"name": "同名", "type": "ss", "server": "a", "port": 443},
            {"name": "同名", "type": "ss", "server": "b", "port": 443},
        ]
        result = process_proxies(
            proxies, airport="A", rename_enabled=True, rename_template="固定名称"
        )
        self.assertEqual([n["name"] for n in result.nodes], ["固定名称 01", "固定名称 02"])

    def test_region_placeholders_and_automatic_numbering(self):
        proxies = [
            {"name": "🇭🇰 香港01", "type": "vless", "server": "hk1.example", "port": 443, "uuid": "a"},
            {"name": "🇭🇰 香港02", "type": "vless", "server": "hk2.example", "port": 443, "uuid": "b"},
            {"name": "🇯🇵 日本01", "type": "vless", "server": "jp1.example", "port": 443, "uuid": "c"},
            {"name": "未知出口", "type": "vless", "server": "other.example", "port": 443, "uuid": "d"},
        ]
        result = process_proxies(
            proxies,
            airport="樱桃",
            rename_enabled=True,
            rename_template="{airport}·{flag}·{region}·{region_en}·{region_code}",
        )
        self.assertEqual(
            [n["name"] for n in result.nodes],
            [
                "樱桃·🇭🇰·香港·Hongkong·HK 01",
                "樱桃·🇭🇰·香港·Hongkong·HK 02",
                "樱桃·🇯🇵·日本·Japan·JP",
                "樱桃·🏳️·其他·Other·OT",
            ],
        )
        self.assertEqual(result.nodes[0]["region"], "香港")
        self.assertEqual(result.nodes[2]["region"], "日本")
        self.assertTrue(all(n["name"] != n["original_name"] for n in result.nodes))

    def test_validate_template(self):
        self.assertIsNone(
            validate_rename_template(
                "{airport} · {flag} · {region} · {region_en} · {region_code} · {name} {protocol}"
            )
        )
        for bad in (
            "",
            "  ",
            "{airport} {index}",
            "{airport} {unknown}",
            "{airport",
            "{airport}}",
            "x" * 121,
        ):
            self.assertIsNotNone(validate_rename_template(bad), repr(bad))
        with self.assertRaises(ValueError):
            process_proxies(
                self.sample_proxies(), airport="A", rename_template="{unknown}"
            )

    def test_structural_invalid_checks(self):
        base = {
            "name": "正常节点",
            "type": "vless",
            "server": "node.example",
            "port": 443,
            "uuid": "demo",
        }
        self.assertIsNone(structural_invalid_reason(base))
        invalid_cases = [
            {**base, "server": "127.0.0.1"},
            {**base, "server": "localhost"},
            {**base, "server": "::1"},
            {**base, "server": "0.0.0.0"},
            {**base, "port": 0},
            {**base, "port": "70000"},
            {**base, "port": None},
            {**base, "server": ""},
            {**base, "type": ""},
            {**base, "cipher": "中文加密"},
            {**base, "password": "中文密码"},
            {
                **base,
                "network": "ws",
                "ws-opts": {"headers": {"Host": "例子.example"}},
            },
        ]
        for proxy in invalid_cases:
            self.assertIsNotNone(structural_invalid_reason(proxy), proxy)

    def test_fake_promos_are_filtered_but_promo_clones_are_left_for_dedupe(self):
        proxies = [
            {
                "name": "🇭🇰 香港01-中继",
                "type": "vless",
                "server": "hk.example",
                "port": 443,
                "uuid": "same",
            },
            {
                "name": "剩余流量：10 GB",
                "type": "vless",
                "server": "hk.example",
                "port": 443,
                "uuid": "same",
            },
            {
                "name": "套餐到期：明天",
                "type": "ss",
                "server": "127.0.0.1",
                "port": 6666,
                "cipher": "aes-128-gcm",
                "password": "demo",
            },
            {
                "name": "🇸🇬新加坡",
                "type": "hysteria2",
                "server": "sg.example",
                "port": 8443,
                "password": "same",
            },
            {
                "name": "🇸🇬新加坡2",
                "type": "hysteria2",
                "server": "sg.example",
                "port": 8443,
                "password": "same",
            },
        ]
        plan = plan_node_processing(proxies)
        self.assertEqual(plan.structurally_invalid, {2})
        self.assertEqual(plan.fake_promo, {2})
        self.assertEqual(plan.promo_duplicate, {1})
        self.assertEqual(plan.redundant_real, {4})
        self.assertEqual(plan.real_duplicate_group_count, 1)

        filter_only = process_proxies(
            proxies,
            airport="A",
            filter_invalid=True,
            dedupe_enabled=False,
            rename_enabled=False,
        )
        self.assertEqual(filter_only.removed_invalid_count, 1)
        self.assertEqual(filter_only.removed_duplicate_count, 0)
        self.assertEqual(filter_only.real_duplicate_group_count, 1)
        self.assertEqual(len(filter_only.nodes), 4)
        self.assertIn("剩余流量：10 GB", [n["original_name"] for n in filter_only.nodes])

        both = process_proxies(
            proxies,
            airport="A",
            filter_invalid=True,
            dedupe_enabled=True,
            rename_enabled=False,
        )
        self.assertEqual(both.removed_invalid_count, 1)
        self.assertEqual(both.removed_duplicate_count, 2)
        self.assertEqual(both.real_duplicate_group_count, 1)
        self.assertEqual(
            [n["original_name"] for n in both.nodes],
            ["🇭🇰 香港01-中继", "🇸🇬新加坡"],
        )

        dedupe_only = process_proxies(
            proxies,
            airport="A",
            filter_invalid=False,
            dedupe_enabled=True,
            rename_enabled=False,
        )
        self.assertEqual(dedupe_only.removed_invalid_count, 0)
        self.assertEqual(dedupe_only.removed_duplicate_count, 2)
        self.assertEqual(len(dedupe_only.nodes), 3)
        self.assertIn("套餐到期：明天", [n["original_name"] for n in dedupe_only.nodes])
        self.assertNotIn("剩余流量：10 GB", [n["original_name"] for n in dedupe_only.nodes])
        self.assertNotIn("🇸🇬新加坡2", [n["original_name"] for n in dedupe_only.nodes])


class AuthAndDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_bootstrap_admin_login_sessions_and_password_reset(self):
        created = auth.ensure_admin(
            self.db_path, username="admin", password="InitialPass-123"
        )
        self.assertEqual(created["username"], "admin")
        self.assertFalse(created["generated"])
        self.assertIsNone(
            auth.ensure_admin(self.db_path, username="other", password="OtherPass-123")
        )
        self.assertIsNone(auth.verify_login(self.db_path, "admin", "wrong"))
        user = auth.verify_login(self.db_path, "admin", "InitialPass-123")
        self.assertEqual(user["username"], "admin")

        connection = db.connect(self.db_path)
        row = connection.execute("SELECT password_hash FROM users").fetchone()
        connection.close()
        self.assertNotIn("InitialPass-123", row["password_hash"])

        token = auth.create_session(self.db_path, user["id"])
        self.assertEqual(auth.session_user(self.db_path, token)["username"], "admin")
        self.assertTrue(auth.set_password(self.db_path, "admin", "NewPassword-456"))
        self.assertIsNone(auth.session_user(self.db_path, token))
        self.assertIsNone(auth.verify_login(self.db_path, "admin", "InitialPass-123"))
        self.assertIsNotNone(auth.verify_login(self.db_path, "admin", "NewPassword-456"))

        token2 = auth.create_session(self.db_path, user["id"])
        auth.delete_session(self.db_path, token2)
        self.assertIsNone(auth.session_user(self.db_path, token2))

    def test_v1_database_migrates_without_losing_subscription_settings(self):
        legacy_path = Path(self.tempdir.name) / "legacy.sqlite3"
        connection = sqlite3.connect(legacy_path)
        connection.executescript(
            """
            CREATE TABLE subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                url TEXT NOT NULL,
                user_agent TEXT NOT NULL,
                use_proxy INTEGER NOT NULL DEFAULT 0,
                remove_promo INTEGER NOT NULL DEFAULT 1,
                rename_enabled INTEGER NOT NULL DEFAULT 1,
                rename_template TEXT NOT NULL DEFAULT '{airport} · {name}',
                status TEXT NOT NULL DEFAULT 'pending',
                last_error TEXT,
                last_synced_at TEXT,
                total_count INTEGER NOT NULL DEFAULT 0,
                node_count INTEGER NOT NULL DEFAULT 0,
                removed_promo_count INTEGER NOT NULL DEFAULT 0,
                dns_policy_count INTEGER NOT NULL DEFAULT 0,
                dns_policy_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO subscriptions
                (name, url, user_agent, remove_promo, removed_promo_count, created_at, updated_at)
            VALUES ('旧订阅', 'https://example.com/sub', 'clash.meta/1.19.35', 1, 4, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
            PRAGMA user_version = 1;
            """
        )
        connection.commit()
        connection.close()

        db.initialize(legacy_path)
        migrated = db.connect(legacy_path)
        row = migrated.execute(
            "SELECT name, filter_invalid, dedupe_enabled, rename_template, user_agent, removed_invalid_count, removed_duplicate_count, traffic_total FROM subscriptions"
        ).fetchone()
        self.assertEqual(
            migrated.execute("PRAGMA user_version").fetchone()[0],
            db.SCHEMA_VERSION,
        )
        self.assertEqual(
            migrated.execute("SELECT count(*) FROM base_configs").fetchone()[0], 1
        )
        self.assertEqual(
            migrated.execute("SELECT count(*) FROM rule_sets").fetchone()[0],
            len(RULE_SET_LIBRARY),
        )
        migrated.close()
        self.assertEqual(row["name"], "旧订阅")
        self.assertEqual(row["filter_invalid"], 1)
        self.assertEqual(row["dedupe_enabled"], 1)
        self.assertEqual(row["rename_template"], "{airport} · {flag}{region}")
        self.assertEqual(row["user_agent"], "clash.meta")
        self.assertEqual(row["removed_duplicate_count"], 4)
        self.assertEqual(row["removed_invalid_count"], 0)
        self.assertIsNone(row["traffic_total"])


class SubscriptionServiceTests(unittest.TestCase):
    SAMPLE_YAML = """
proxies:
  - {name: "剩余流量：10 GB", type: ss, server: info.example, port: 1}
  - {name: "香港 01", type: vless, server: hk.example, port: 443, uuid: demo}
  - {name: "日本 01", type: trojan, server: jp.example, port: 443, password: demo}
dns:
  nameserver-policy:
    "+.example": ["tls://192.0.2.53:853"]
"""

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def _fetched(self, text=None, userinfo=None):
        return FetchResult(
            text=text or self.SAMPLE_YAML,
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
            subscription_userinfo=userinfo,
        )

    def test_create_list_nodes_update_and_delete_with_mocked_fetch(self):
        payload = {
            "name": "测试机场",
            "url": "https://example.com/sub?token=demo",
            "user_agent": "clash.meta/1.19.35",
            "use_proxy": False,
            "filter_invalid": True,
            "rename_enabled": True,
            "rename_template": "{airport} · {name}",
        }
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(),
        ) as fetch_mock:
            subscription = create_subscription(self.db_path, payload)
        fetch_mock.assert_called_once()
        self.assertEqual(subscription["status"], "ok")
        self.assertEqual(subscription["total_count"], 3)
        self.assertEqual(subscription["node_count"], 2)
        self.assertEqual(subscription["removed_invalid_count"], 1)
        self.assertEqual(subscription["removed_duplicate_count"], 0)
        self.assertEqual(subscription["real_duplicate_group_count"], 0)
        self.assertTrue(subscription["dedupe_enabled"])
        self.assertEqual(subscription["dns_policy_count"], 1)
        self.assertNotIn("url", subscription)
        self.assertEqual(subscription["link_host"], "example.com")

        listed = list_subscriptions(self.db_path)
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]["rename_enabled"])
        nodes = list_nodes(self.db_path)
        self.assertEqual(len(nodes), 2)
        self.assertEqual(nodes[0]["name"], "测试机场 · 香港 01")
        self.assertEqual(nodes[0]["airport"], "测试机场")
        self.assertEqual(nodes[0]["protocol"], "vless")
        self.assertNotIn("raw_json", nodes[0])
        self.assertNotIn("password", nodes[0])

        updated_payload = {
            **payload,
            "url": "",
            "rename_enabled": False,
            "filter_invalid": False,
        }
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(),
        ):
            updated = update_subscription(self.db_path, subscription["id"], updated_payload)
        self.assertEqual(updated["node_count"], 3)
        self.assertEqual(updated["removed_invalid_count"], 0)
        self.assertFalse(updated["rename_enabled"])
        self.assertEqual(list_nodes(self.db_path)[0]["name"], "剩余流量：10 GB")

        with self.assertRaises(SubscriptionServiceError) as duplicate_context:
            with mock.patch(
                "subloom_console.subscriptions.fetch_subscription",
                return_value=self._fetched(),
            ):
                create_subscription(
                    self.db_path,
                    {**payload, "name": "测试机场"},
                )
        self.assertEqual(duplicate_context.exception.status, 409)

        delete_subscription(self.db_path, subscription["id"])
        self.assertEqual(list_subscriptions(self.db_path), [])
        self.assertEqual(list_nodes(self.db_path), [])

    def test_failed_sync_preserves_last_nodes_and_records_error(self):
        payload = {
            "name": "容错机场",
            "url": "https://example.com/sub",
            "filter_invalid": True,
            "rename_enabled": True,
            "rename_template": "{airport} · {name}",
        }
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(),
        ):
            created = create_subscription(self.db_path, payload)
        self.assertEqual(created["node_count"], 2)

        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            side_effect=SubscriptionFetchError("订阅站点不可达"),
        ):
            failed = sync_subscription(self.db_path, created["id"])
        self.assertEqual(failed["status"], "error")
        self.assertEqual(failed["last_error"], "订阅站点不可达")
        self.assertEqual(failed["node_count"], 2)
        self.assertEqual(len(list_nodes(self.db_path)), 2)

    def test_parses_subscription_userinfo_header(self):
        parsed = parse_subscription_userinfo(
            "upload=1024; download=2048; total=8192; expire=1893456000"
        )
        self.assertEqual(
            parsed,
            {
                "upload": 1024,
                "download": 2048,
                "total": 8192,
                "expire": 1893456000,
            },
        )
        self.assertEqual(
            parse_subscription_userinfo("upload=10; download=20; expire="),
            {"upload": 10, "download": 20, "total": None, "expire": None},
        )
        self.assertIsNone(parse_subscription_userinfo(None))
        self.assertIsNone(parse_subscription_userinfo("upload=; download=;"))
        self.assertIsNone(parse_subscription_userinfo("foo=bar"))

    def test_traffic_header_is_stored_and_exposed(self):
        payload = {"name": "用量机场", "url": "https://example.com/sub"}
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(
                userinfo="upload=1024; download=2048; total=8192; expire=1893456000"
            ),
        ):
            created = create_subscription(self.db_path, payload)
        self.assertEqual(
            created["traffic"],
            {
                "upload": 1024,
                "download": 2048,
                "used": 3072,
                "total": 8192,
                "expire_at": 1893456000,
            },
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(userinfo=None),
        ):
            cleared = sync_subscription(self.db_path, created["id"])
        self.assertIsNone(cleared["traffic"])

    def test_dedupe_button_removes_promo_and_identical_real_duplicates(self):
        yaml_text = """
proxies:
  - {name: "🇭🇰 香港01-中继", type: vless, server: hk.example, port: 443, uuid: same}
  - {name: "剩余流量：10 GB", type: vless, server: hk.example, port: 443, uuid: same}
  - {name: "套餐到期：明天", type: ss, server: 127.0.0.1, port: 6666, cipher: aes-128-gcm, password: demo}
  - {name: "🇸🇬新加坡", type: hysteria2, server: sg.example, port: 8443, password: same}
  - {name: "🇸🇬新加坡2", type: hysteria2, server: sg.example, port: 8443, password: same}
dns: {}
"""
        payload = {
            "name": "去重机场",
            "url": "https://example.com/sub",
            "filter_invalid": True,
            "dedupe_enabled": False,
            "rename_enabled": True,
            "rename_template": "{airport} · {name}",
        }
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(text=yaml_text),
        ):
            created = create_subscription(self.db_path, payload)
        self.assertEqual(created["total_count"], 5)
        self.assertEqual(created["node_count"], 4)
        self.assertEqual(created["removed_invalid_count"], 1)
        self.assertEqual(created["removed_duplicate_count"], 0)
        self.assertEqual(created["real_duplicate_group_count"], 1)
        self.assertIn("剩余流量", " ".join(n["original_name"] for n in list_nodes(self.db_path)))

        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched(text=yaml_text),
        ):
            deduped = dedupe_subscription(self.db_path, created["id"])
        self.assertTrue(deduped["dedupe_enabled"])
        self.assertEqual(deduped["node_count"], 2)
        self.assertEqual(deduped["removed_invalid_count"], 1)
        self.assertEqual(deduped["removed_duplicate_count"], 2)
        self.assertEqual(deduped["real_duplicate_group_count"], 1)
        self.assertEqual(
            [node["original_name"] for node in list_nodes(self.db_path)],
            ["🇭🇰 香港01-中继", "🇸🇬新加坡"],
        )

    def test_use_proxy_requires_configured_proxy(self):
        payload = {
            "name": "代理取订",
            "url": "https://example.com/sub",
            "use_proxy": True,
        }
        with (
            mock.patch(
                "subloom_console.subscriptions.detect_system_proxy",
                return_value=None,
            ),
            mock.patch(
                "subloom_console.subscriptions.fetch_subscription"
            ) as fetch_mock,
        ):
            created = create_subscription(self.db_path, payload, fetch_proxy=None)
        fetch_mock.assert_not_called()
        self.assertEqual(created["status"], "error")
        self.assertIn("未发现可用的出站代理", created["last_error"])

    def test_use_proxy_uses_system_proxy_when_available(self):
        payload = {
            "name": "系统代理取订",
            "url": "https://example.com/sub",
            "use_proxy": True,
        }
        with (
            mock.patch(
                "subloom_console.subscriptions.detect_system_proxy",
                return_value="http://127.0.0.1:7897",
            ),
            mock.patch(
                "subloom_console.subscriptions.fetch_subscription",
                return_value=self._fetched(),
            ) as fetch_mock,
        ):
            created = create_subscription(self.db_path, payload, fetch_proxy=None)
        self.assertEqual(fetch_mock.call_args.kwargs["proxy_url"], "http://127.0.0.1:7897")
        self.assertEqual(created["status"], "ok")
        self.assertEqual(created["node_count"], 2)

    def test_non_clash_subscription_produces_readable_error(self):
        payload = {
            "name": "格式错误",
            "url": "https://example.com/sub",
        }
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self._fetched("dmxlc3M6Ly9leGFtcGxl"),
        ):
            created = create_subscription(self.db_path, payload)
        self.assertEqual(created["status"], "error")
        self.assertTrue(created["last_error"])
        self.assertEqual(created["node_count"], 0)


class PolicyServiceTests(unittest.TestCase):
    SAMPLE = """
proxies:
  - {name: "🇭🇰 香港01", type: vless, server: hk1.example, port: 443, uuid: hk1}
  - {name: "🇭🇰 香港02", type: vless, server: hk2.example, port: 443, uuid: hk2}
  - {name: "🇯🇵 日本01", type: vless, server: jp1.example, port: 443, uuid: jp1}
  - {name: "🇸🇬 新加坡01", type: vless, server: sg1.example, port: 443, uuid: sg1}
  - {name: "🇺🇸 美国01", type: vless, server: us1.example, port: 443, uuid: us1}
dns: {}
"""

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "policy.sqlite3"
        db.initialize(self.db_path)
        fetched = FetchResult(
            text=self.SAMPLE,
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=fetched,
        ):
            create_subscription(
                self.db_path,
                {"name": "测试机场", "url": "https://example.com/sub"},
            )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_templates_cover_minimal_standard_and_full(self):
        self.assertEqual(
            [item["key"] for item in policies.list_policy_templates()],
            ["minimal", "standard", "full"],
        )
        minimal = build_template_config("minimal", ["香港"])
        minimal_keys = {group["key"] for group in minimal["groups"]}
        self.assertEqual(
            minimal_keys,
            {"select", "auto", "manual", "ad", "private", "cn", "non_cn", "final"},
        )
        self.assertNotIn("region_hk", minimal_keys)

        standard = build_template_config(
            "standard", ["香港", "日本", "新加坡", "美国", "英国"]
        )
        standard_keys = {group["key"] for group in standard["groups"]}
        self.assertTrue(
            {"region_hk", "region_jp", "region_sg", "region_us", "ai"} <= standard_keys
        )
        self.assertIn(REGION_OTHER_GROUP_KEY, standard_keys)
        self.assertNotIn("gemini", standard_keys)
        hk = next(group for group in standard["groups"] if group["key"] == "region_hk")
        self.assertEqual(hk["type"], "url-test")
        self.assertTrue(hk["include_all"])
        self.assertIn("香港", hk["filter"])
        auto = next(group for group in standard["groups"] if group["key"] == "auto")
        self.assertEqual(auto["type"], "url-test")
        self.assertEqual(auto["interval"], 300)
        self.assertEqual(auto["tolerance"], 20)
        self.assertTrue(auto["include_all"])
        other = next(
            group
            for group in standard["groups"]
            if group["key"] == REGION_OTHER_GROUP_KEY
        )
        self.assertEqual(other["name"], "🏳️ 其他地区节点")
        self.assertEqual(other["type"], "url-test")
        self.assertTrue(other["include_all"])
        self.assertEqual(other["filter"], "")
        self.assertIn("香港", other["exclude_filter"])
        standard_order = [group["key"] for group in standard["groups"]]
        region_order = [key for key in standard_order if key.startswith("region_")]
        self.assertEqual(region_order[-1], REGION_OTHER_GROUP_KEY)
        self.assertEqual(standard_order[-len(region_order) :], region_order)
        self.assertEqual(
            region_order,
            ["region_hk", "region_jp", "region_sg", "region_us", "region_other"],
        )

        full = build_template_config("full", ["香港", "日本", "英国"])
        full_keys = {group["key"] for group in full["groups"]}
        self.assertTrue({module["key"] for module in SERVICE_MODULES} <= full_keys)
        self.assertTrue(
            {
                "region_hk",
                "region_jp",
                "region_other",
                "gemini",
                "streaming_west",
            }
            <= full_keys
        )
        self.assertIn("region_us", standard_keys)
        # 完整版和标准版一样，只为六个常用地区与“其他地区”生成地区组。
        self.assertNotIn("region_us", full_keys)
        self.assertNotIn("region_uk", full_keys)
        full_order = [group["key"] for group in full["groups"]]
        full_regions = [key for key in full_order if key.startswith("region_")]
        self.assertEqual(full_order[-len(full_regions) :], full_regions)
        self.assertEqual(
            full_regions,
            ["region_hk", "region_jp", "region_other"],
        )
        self.assertTrue({"streaming_west", "streaming_asia", "netflix"} <= full_keys)
        self.assertFalse(
            {"streaming_west", "streaming_asia", "netflix"} & standard_keys
        )

    def test_other_region_exclude_filter_matches_only_featured_regions(self):
        pattern = re.compile(other_region_exclude_filter())
        for name in (
            "🇭🇰 香港 01",
            "🇹🇼 台湾 01",
            "🇯🇵 日本 01",
            "🇰🇷 韩国 01",
            "🇸🇬 新加坡 01",
            "🇺🇸 美国 01",
            "South Korea 01",
            "United States 01",
            "HK 01",
            "US 01",
        ):
            self.assertIsNotNone(pattern.search(name), name)
        for name in (
            "🇬🇧 英国 01",
            "🇩🇪 德国 01",
            "🇮🇳 印度 01",
            "🇷🇺 Russia 01",
            "🇨🇦 Canada 01",
            "🏳️ 其他地区 01",
        ):
            self.assertIsNone(pattern.search(name), name)

    def test_catalog_preserves_upstream_rule_set_identity(self):
        catalog = policies.list_rule_sets(self.db_path)
        by_key = {item["key"]: item for item in catalog}
        self.assertIn("geosite/category-ai-chat-!cn", by_key)
        self.assertNotIn("ai_chat_domain", by_key)
        self.assertNotIn("category-ai-chat-!cn", by_key)
        item = by_key["geosite/category-ai-chat-!cn"]
        self.assertEqual(item["name"], "geosite/category-ai-chat-!cn")
        self.assertTrue(
            item["url"].endswith("/geo/geosite/category-ai-chat-!cn.mrs")
        )
        self.assertTrue(
            {"geosite/sky", "geosite/dell", "geosite/deepseek"} <= set(by_key)
        )
        self.assertEqual(len(by_key), 2300)
        self.assertIn("geoip/google", by_key)

    def test_seed_syncs_legacy_internal_rule_set_key(self):
        connection = db.connect(self.db_path)
        connection.execute(
            "UPDATE rule_sets SET key = 'category-ai-chat-!cn' WHERE key = 'geosite/category-ai-chat-!cn'"
        )
        connection.commit()
        connection.close()
        db.initialize(self.db_path)
        relisted = db.connect(self.db_path)
        keys = {
            row["key"]
            for row in relisted.execute("SELECT key FROM rule_sets").fetchall()
        }
        relisted.close()
        self.assertIn("geosite/category-ai-chat-!cn", keys)
        self.assertNotIn("category-ai-chat-!cn", keys)
        self.assertNotIn("ai_chat_domain", keys)
        self.assertEqual(len(keys), len(RULE_SET_LIBRARY))

    def test_upstream_sync_adds_new_entries_and_records_state(self):
        files = [f"geo/{item['key']}.mrs" for item in RULE_SET_LIBRARY]
        files.append("geo/geosite/unit-test-new.mrs")
        now = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        with mock.patch.object(
            rule_catalog_sync,
            "fetch_upstream_rule_files",
            return_value=(files, "unit-test-tree"),
        ):
            result = rule_catalog_sync.sync_rule_catalog_from_upstream(
                self.db_path, now=now
            )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["file_count"], len(files))
        self.assertEqual(result["inserted"], 1)
        keys = {item["key"] for item in policies.list_rule_sets(self.db_path)}
        self.assertIn("geosite/unit-test-new", keys)
        state = rule_catalog_sync.get_sync_state(self.db_path)
        self.assertEqual(state["tree_sha"], "unit-test-tree")
        self.assertEqual(state["file_count"], len(files))
        self.assertIsNone(state["last_error"])
        self.assertIsNotNone(state["last_success_at"])

        # 未到下一次间隔时不应再次请求上游。
        with mock.patch.object(
            rule_catalog_sync,
            "fetch_upstream_rule_files",
            side_effect=AssertionError("sync should be skipped"),
        ):
            skipped = rule_catalog_sync.sync_rule_catalog_if_due(
                self.db_path,
                86400,
                now=now + timedelta(hours=1),
            )
        self.assertTrue(skipped["skipped"])

        # 到期后再次同步：现有条目保留，新条目仍然存在。
        with mock.patch.object(
            rule_catalog_sync,
            "fetch_upstream_rule_files",
            return_value=(files, "unit-test-tree-2"),
        ):
            due = rule_catalog_sync.sync_rule_catalog_if_due(
                self.db_path,
                86400,
                now=now + timedelta(hours=25),
            )
        self.assertTrue(due["ok"])
        self.assertFalse(due.get("skipped", False))
        self.assertEqual(due["inserted"], 0)
        self.assertEqual(
            len(policies.list_rule_sets(self.db_path)), len(files)
        )

    def test_upstream_sync_failure_keeps_existing_catalog(self):
        before = len(policies.list_rule_sets(self.db_path))
        with mock.patch.object(
            rule_catalog_sync,
            "fetch_upstream_rule_files",
            side_effect=RuntimeError("network unavailable"),
        ):
            result = rule_catalog_sync.sync_rule_catalog_from_upstream(self.db_path)
        self.assertFalse(result["ok"])
        self.assertIn("network unavailable", result["error"])
        self.assertEqual(len(policies.list_rule_sets(self.db_path)), before)
        state = rule_catalog_sync.get_sync_state(self.db_path)
        self.assertIn("network unavailable", state["last_error"])
        self.assertIsNone(state["last_success_at"])

    def test_upstream_tree_fetch_keeps_only_top_level_mrs_files(self):
        def fake_tree(url, **_kwargs):
            if url.endswith("/git/trees/meta"):
                return {
                    "sha": "root",
                    "tree": [{"path": "geo", "type": "tree", "sha": "geo-sha"}],
                }
            if url.endswith("/git/trees/geo-sha"):
                return {
                    "tree": [
                        {"path": "geosite", "type": "tree", "sha": "gs-sha"},
                        {"path": "geoip", "type": "tree", "sha": "gi-sha"},
                    ]
                }
            if url.endswith("/git/trees/gs-sha"):
                return {
                    "tree": [
                        {"path": "sky.mrs", "type": "blob"},
                        {"path": "sky.yaml", "type": "blob"},
                        {"path": "classical", "type": "tree"},
                        {"path": "classical/nested.mrs", "type": "blob"},
                    ]
                }
            if url.endswith("/git/trees/gi-sha"):
                return {
                    "tree": [
                        {"path": "google.mrs", "type": "blob"},
                        {"path": "google.list", "type": "blob"},
                    ]
                }
            raise AssertionError(url)

        with mock.patch.object(
            rule_catalog_sync, "_fetch_json", side_effect=fake_tree
        ):
            files, tree_sha = rule_catalog_sync.fetch_upstream_rule_files()
        self.assertEqual(
            set(files), {"geo/geosite/sky.mrs", "geo/geoip/google.mrs"}
        )
        self.assertEqual(tree_sha, "root")

    def test_node_keys_are_exposed_and_stable_between_syncs(self):
        first = list_nodes(self.db_path)
        self.assertEqual(len(first), 5)
        self.assertTrue(all(node["key"] for node in first))
        self.assertEqual(len({node["key"] for node in first}), 5)
        fetched = FetchResult(
            text=self.SAMPLE,
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=fetched,
        ):
            sync_subscription(self.db_path, 1)
        second = list_nodes(self.db_path)
        self.assertEqual([node["key"] for node in first], [node["key"] for node in second])

    def test_standard_preview_and_adding_gemini_to_preset_ai_group(self):
        detail = policies.create_policy(
            self.db_path, {"name": "标准方案", "template": "standard"}
        )
        policy = detail["policy"]
        self.assertEqual(policy["template"], "standard")
        self.assertEqual(len(policy["groups"]), 19)
        self.assertEqual(len(policy["rules"]), 21)
        preview = detail["preview"]
        self.assertEqual(preview["errors"], [])
        self.assertEqual(preview["warnings"], [])
        summaries = {item["key"]: item for item in preview["groups"]}
        self.assertEqual(summaries["auto"]["auto_node_count"], 5)
        self.assertEqual(summaries["region_hk"]["auto_node_count"], 2)
        self.assertEqual(summaries["region_jp"]["auto_node_count"], 1)
        self.assertFalse(summaries["region_hk"]["empty"])

        rule_sets = policies.list_rule_sets(self.db_path)
        gemini = next(item for item in rule_sets if item["key"] == "geosite/google-gemini")
        rules = deepcopy(policy["rules"])
        ai_index = max(
            index
            for index, rule in enumerate(rules)
            if rule["target"].get("kind") == "group" and rule["target"].get("key") == "ai"
        )
        rules.insert(
            ai_index + 1,
            {
                "rule_set_id": gemini["id"],
                "target": {"kind": "group", "key": "ai"},
                "no_resolve": False,
                "enabled": True,
            },
        )
        updated = policies.update_policy(
            self.db_path,
            policy["id"],
            {"rules": rules, "groups": policy["groups"], "match_target": policy["match_target"]},
        )
        updated_policy = updated["policy"]
        ai_rules = [
            rule
            for rule in updated_policy["rules"]
            if rule["target"].get("kind") == "group" and rule["target"].get("key") == "ai"
        ]
        self.assertEqual(ai_rules[-1]["rule_set_id"], gemini["id"])
        self.assertIn("- RULE-SET,geosite/google-gemini,🤖 AI 服务", updated["preview"]["yaml"])
        self.assertIn("  geosite/google-gemini:", updated["preview"]["yaml"])
        self.assertGreater(updated["preview"]["provider_count"], preview["provider_count"])
        self.assertEqual(updated["preview"]["errors"], [])

        # 停用后规则和未引用规则集不应出现在生成片段里。
        disabled_rules = deepcopy(updated_policy["rules"])
        for rule in disabled_rules:
            if rule["rule_set_id"] == gemini["id"]:
                rule["enabled"] = False
        disabled = policies.update_policy(
            self.db_path,
            policy["id"],
            {"rules": disabled_rules, "groups": updated_policy["groups"], "match_target": updated_policy["match_target"]},
        )
        self.assertNotIn("geosite/google-gemini", disabled["preview"]["yaml"])

    def test_custom_rule_set_lifecycle_and_reference_guard(self):
        detail = policies.create_policy(
            self.db_path, {"name": "精简方案", "template": "minimal"}
        )
        policy = detail["policy"]
        custom = policies.create_rule_set(
            self.db_path,
            {
                "name": "Gemini 补充",
                "key": "gemini_extra",
                "behavior": "domain",
                "format": "mrs",
                "url": "https://example.com/gemini-extra.mrs",
                "interval": 3600,
                "description": "测试自定义规则集",
                "category": "AI",
            },
        )
        rules = deepcopy(policy["rules"]) + [
            {
                "rule_set_id": custom["id"],
                "target": {"kind": "group", "key": "select"},
                "no_resolve": False,
                "enabled": True,
            }
        ]
        updated = policies.update_policy(
            self.db_path,
            policy["id"],
            {"rules": rules, "groups": policy["groups"], "match_target": policy["match_target"]},
        )
        self.assertIn("gemini_extra", updated["preview"]["yaml"])
        with self.assertRaises(policies.PolicyServiceError) as caught:
            policies.delete_rule_set(self.db_path, custom["id"])
        self.assertEqual(caught.exception.status, 409)

        rules = deepcopy(updated["policy"]["rules"])
        rules = [rule for rule in rules if rule["rule_set_id"] != custom["id"]]
        updated = policies.update_policy(
            self.db_path,
            policy["id"],
            {"rules": rules, "groups": updated["policy"]["groups"], "match_target": updated["policy"]["match_target"]},
        )
        policies.delete_rule_set(self.db_path, custom["id"])
        self.assertNotIn(custom["id"], [item["id"] for item in policies.list_rule_sets(self.db_path)])
        self.assertNotIn("gemini_extra", updated["preview"]["yaml"])

        builtin = next(item for item in policies.list_rule_sets(self.db_path) if item["source"] == "builtin")
        with self.assertRaises(policies.PolicyServiceError) as caught:
            policies.delete_rule_set(self.db_path, builtin["id"])
        self.assertEqual(caught.exception.status, 400)

    def test_custom_rules_cover_supported_types_and_render_preview(self):
        detail = policies.create_policy(
            self.db_path, {"name": "自定义规则测试", "template": "minimal"}
        )
        policy = detail["policy"]
        samples = {
            "DOMAIN": "example.com",
            "DOMAIN-SUFFIX": ".Example.COM",
            "DOMAIN-KEYWORD": "Example",
            "DOMAIN-WILDCARD": "*.example.com",
            "DOMAIN-REGEX": "^ads.*\\.example\\.com$",
            "GEOSITE": "category-ai-chat-!cn",
            "IP-CIDR": "203.0.113.0/24",
            "IP-CIDR6": "2001:db8::/32",
            "IP-SUFFIX": "8.8.8.8/24",
            "IP-ASN": "AS13335",
            "GEOIP": "cn",
            "SRC-IP-CIDR": "192.168.1.0/24",
            "SRC-IP-SUFFIX": "192.168.1.201/24",
            "SRC-IP-ASN": "AS9808",
            "SRC-GEOIP": "US",
            "DST-PORT": "80, 8000-9000",
            "SRC-PORT": "7777",
            "IN-PORT": "7890",
            "IN-TYPE": "SOCKS/HTTP",
            "IN-USER": "mihomo",
            "IN-NAME": "listener",
            "PROCESS-NAME": "curl",
            "PROCESS-NAME-WILDCARD": "*telegram*",
            "PROCESS-NAME-REGEX": "(?i)Telegram",
            "PROCESS-PATH": "/usr/bin/wget",
            "PROCESS-PATH-WILDCARD": "/usr/*/wget",
            "PROCESS-PATH-REGEX": ".*bin/wget",
            "UID": "1001",
            "NETWORK": "UDP",
            "DSCP": "4",
        }
        self.assertEqual(set(samples), set(policies.CUSTOM_RULE_TYPES))
        custom_rules = [
            {
                "type": rule_type,
                "value": value,
                "target": {"kind": "group", "key": "select"},
                "no_resolve": rule_type == "IP-CIDR",
                "enabled": True,
            }
            for rule_type, value in samples.items()
        ]
        updated = policies.update_policy(
            self.db_path,
            policy["id"],
            {
                "groups": policy["groups"],
                "rules": deepcopy(policy["rules"]) + custom_rules,
                "match_target": policy["match_target"],
            },
        )
        self.assertEqual(updated["preview"]["errors"], [])
        normalized = {
            rule["type"]: rule
            for rule in updated["policy"]["rules"]
            if "type" in rule
        }
        self.assertEqual(
            set(normalized), set(policies.CUSTOM_RULE_TYPES)
        )
        self.assertEqual(normalized["DOMAIN-SUFFIX"]["value"], "example.com")
        self.assertEqual(normalized["DOMAIN-KEYWORD"]["value"], "example")
        self.assertEqual(normalized["IP-ASN"]["value"], "13335")
        self.assertEqual(normalized["GEOIP"]["value"], "CN")
        self.assertEqual(normalized["NETWORK"]["value"], "udp")
        self.assertEqual(normalized["DST-PORT"]["value"], "80,8000-9000")
        self.assertIn(
            "- IP-CIDR,203.0.113.0/24,🚀 节点选择,no-resolve",
            updated["preview"]["yaml"],
        )
        for rule_type, rule in normalized.items():
            self.assertIn(f"{rule_type},{rule['value']},", updated["preview"]["yaml"])

    def test_custom_rules_reject_invalid_values(self):
        detail = policies.create_policy(
            self.db_path, {"name": "自定义规则校验", "template": "minimal"}
        )
        policy = detail["policy"]
        invalid = [
            ("DOMAIN", "*.example.com"),
            ("DOMAIN-SUFFIX", "example.com,evil.com"),
            ("DOMAIN-REGEX", "("),
            ("IP-CIDR", "not-a-network"),
            ("IP-ASN", "abc"),
            ("DST-PORT", "70000"),
            ("NETWORK", "icmp"),
            ("DSCP", "64"),
        ]
        for rule_type, value in invalid:
            with self.subTest(rule_type=rule_type, value=value):
                rules = deepcopy(policy["rules"]) + [
                    {
                        "type": rule_type,
                        "value": value,
                        "target": {"kind": "group", "key": "select"},
                        "enabled": True,
                    }
                ]
                with self.assertRaises(policies.PolicyServiceError):
                    policies.update_policy(
                        self.db_path,
                        policy["id"],
                        {
                            "groups": policy["groups"],
                            "rules": rules,
                            "match_target": policy["match_target"],
                        },
                    )
        with self.assertRaises(policies.PolicyServiceError):
            policies.update_policy(
                self.db_path,
                policy["id"],
                {
                    "groups": policy["groups"],
                    "rules": deepcopy(policy["rules"])
                    + [
                        {
                            "type": "NOT-A-RULE",
                            "value": "example.com",
                            "target": {"kind": "group", "key": "select"},
                            "enabled": True,
                        }
                    ],
                    "match_target": policy["match_target"],
                },
            )

    def test_validation_rejects_group_cycles(self):
        detail = policies.create_policy(
            self.db_path, {"name": "循环检查", "template": "minimal"}
        )
        policy = detail["policy"]
        groups = deepcopy(policy["groups"])
        select = next(group for group in groups if group["key"] == "select")
        select["members"].append({"kind": "group", "key": "cn"})
        with self.assertRaises(policies.PolicyServiceError) as caught:
            policies.update_policy(
                self.db_path,
                policy["id"],
                {
                    "groups": groups,
                    "rules": policy["rules"],
                    "match_target": policy["match_target"],
                },
            )
        self.assertIn("循环", caught.exception.message)
        unchanged = policies.get_policy_detail(self.db_path, policy["id"])
        self.assertNotIn(
            "cn",
            [member.get("key") for member in next(group for group in unchanged["policy"]["groups"] if group["key"] == "select")["members"]],
        )

    def test_groups_reject_explicit_node_members(self):
        detail = policies.create_policy(
            self.db_path, {"name": "节点解耦检查", "template": "minimal"}
        )
        policy = detail["policy"]
        groups = deepcopy(policy["groups"])
        select = next(group for group in groups if group["key"] == "select")
        node = list_nodes(self.db_path)[0]
        select["members"].append({"kind": "node", "key": node["key"]})
        with self.assertRaises(policies.PolicyServiceError) as caught:
            policies.update_policy(
                self.db_path,
                policy["id"],
                {
                    "groups": groups,
                    "rules": policy["rules"],
                    "match_target": policy["match_target"],
                },
            )
        self.assertIn("不支持指定节点成员", caught.exception.message)


class BaseConfigTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "base-config.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_default_config_is_seeded_and_convertible_to_mihomo_fragment(self):
        items = base_configs.list_base_configs(self.db_path)
        self.assertEqual([item["name"] for item in items], ["默认配置"])
        config = items[0]["config"]
        self.assertEqual(config["general"]["mixed_port"], 7890)
        self.assertEqual(config["dns"]["enhanced_mode"], "fake-ip")
        self.assertFalse(config["tun"]["enable"])
        self.assertFalse(config["sniffer"]["enable"])
        fragment = base_configs.to_mihomo_config(config)
        self.assertEqual(fragment["mixed-port"], 7890)
        self.assertEqual(fragment["profile"]["store-fake-ip"], True)
        self.assertEqual(fragment["dns"]["enhanced-mode"], "fake-ip")
        self.assertEqual(fragment["tun"]["stack"], "system")
        self.assertFalse(fragment["sniffer"]["enable"])
        self.assertIn("HTTP", fragment["sniffer"]["sniff"])
        self.assertIn("mixed-port", fragment)
        self.assertNotIn("proxies", fragment)
        self.assertNotIn("proxy-groups", fragment)
        self.assertNotIn("rules", fragment)

    def test_base_config_crud_and_name_rules(self):
        created = base_configs.create_base_config(
            self.db_path,
            {
                "name": "桌面 TUN",
                "description": "macOS TUN 配置",
                "config": {
                    "general": {
                        "mixed_port": 7891,
                        "allow_lan": True,
                        "bind_address": "127.0.0.1",
                        "mode": "rule",
                        "log_level": "debug",
                        "ipv6": True,
                        "unified_delay": False,
                        "tcp_concurrent": False,
                        "store_selected": True,
                        "store_fake_ip": False,
                    },
                    "dns": {
                        "enable": True,
                        "ipv6": True,
                        "enhanced_mode": "fake-ip",
                        "fake_ip_range": "198.18.0.1/16",
                        "fake_ip_filter": ["*.lan", "*.local"],
                        "default_nameserver": ["223.5.5.5"],
                        "nameserver": ["https://dns.alidns.com/dns-query"],
                        "proxy_server_nameserver": ["1.1.1.1"],
                    },
                    "tun": {
                        "enable": True,
                        "stack": "mixed",
                        "auto_route": False,
                        "auto_detect_interface": True,
                        "strict_route": True,
                        "mtu": 1400,
                        "dns_hijack": ["any:53", "tcp://any:53"],
                    },
                },
            },
        )
        self.assertEqual(created["name"], "桌面 TUN")
        self.assertEqual(created["config"]["general"]["mixed_port"], 7891)
        self.assertTrue(created["config"]["tun"]["enable"])
        self.assertEqual(created["config"]["tun"]["stack"], "mixed")
        self.assertEqual(
            created["config"]["dns"]["fake_ip_filter"], ["*.lan", "*.local"]
        )
        converted = base_configs.to_mihomo_config(created["config"])
        self.assertEqual(converted["bind-address"], "127.0.0.1")
        self.assertEqual(converted["tun"]["dns-hijack"], ["any:53", "tcp://any:53"])
        updated = base_configs.update_base_config(
            self.db_path,
            created["id"],
            {
                "name": "桌面 TUN 2",
                "description": "updated",
                "config": {
                    **created["config"],
                    "general": {**created["config"]["general"], "mixed_port": 7892},
                },
            },
        )
        self.assertEqual(updated["name"], "桌面 TUN 2")
        self.assertEqual(updated["config"]["general"]["mixed_port"], 7892)
        self.assertEqual(
            len(base_configs.list_base_configs(self.db_path)), 2
        )
        with self.assertRaises(base_configs.BaseConfigError) as caught:
            base_configs.create_base_config(
                self.db_path, {"name": "桌面 TUN 2"}
            )
        self.assertEqual(caught.exception.status, 409)
        base_configs.delete_base_config(self.db_path, created["id"])
        with self.assertRaises(base_configs.BaseConfigError) as caught:
            base_configs.get_base_config(self.db_path, created["id"])
        self.assertEqual(caught.exception.status, 404)

    def test_base_config_rejects_invalid_values(self):
        invalid = [
            {"general": {"mixed_port": 0}},
            {"general": {"mode": "proxy"}},
            {"general": {"log_level": "verbose"}},
            {"general": {"allow_lan": "yes"}},
            {"dns": {"enhanced_mode": "normal"}},
            {"dns": {"fake_ip_range": "not-a-cidr"}},
            {"dns": {"default_nameserver": ["dns.example.com"]}},
            {"dns": {"nameserver": "not-a-list"}},
            {"tun": {"mtu": 100}},
            {"tun": {"stack": "unknown"}},
            {"sniffer": {"http_ports": ["70000"]}},
            {"sniffer": {"sniff_http": "yes"}},
        ]
        for index, patch in enumerate(invalid):
            with self.subTest(index=index, patch=patch):
                config = deepcopy(base_configs.default_config())
                for section, values in patch.items():
                    if isinstance(values, dict):
                        config[section].update(values)
                    else:
                        config[section] = values
                with self.assertRaises(base_configs.BaseConfigError):
                    base_configs.normalize_config(config)

    def test_base_config_preserves_manual_dns_policies(self):
        config = base_configs.default_config()
        config["dns"]["nameserver_policy"] = {
            "+.example.com": ["https://dns.example/dns-query"],
        }
        config["dns"]["proxy_server_nameserver_policy"] = {
            "+.proxy.example": ["1.1.1.1"],
        }
        normalized = base_configs.normalize_config(config)
        self.assertEqual(
            normalized["dns"]["nameserver_policy"],
            {"+.example.com": ["https://dns.example/dns-query"]},
        )
        self.assertEqual(
            normalized["dns"]["proxy_server_nameserver_policy"],
            {"+.proxy.example": ["1.1.1.1"]},
        )

    def test_default_config_exposes_new_fields_without_extra_optional_blocks(self):
        config = base_configs.default_config()
        self.assertEqual(config["general"]["port"], 0)
        self.assertEqual(config["general"]["find_process_mode"], "strict")
        self.assertEqual(config["general"]["geodata_loader"], "memconservative")
        self.assertTrue(config["general"]["etag_support"])
        self.assertEqual(config["dns"]["fake_ip_filter_mode"], "blacklist")
        self.assertEqual(config["dns"]["ipv6_timeout"], 100)
        self.assertEqual(config["dns"]["fallback_filter"]["geoip_code"], "CN")
        self.assertIn("mips", {"system", "gvisor", "mixed", "mips"})
        fragment = base_configs.to_mihomo_config(config)
        self.assertEqual(fragment["find-process-mode"], "strict")
        self.assertEqual(fragment["geodata-loader"], "memconservative")
        self.assertTrue(fragment["etag-support"])
        self.assertEqual(fragment["dns"]["fallback-filter"]["geoip-code"], "CN")
        self.assertEqual(
            fragment["sniffer"]["sniff"]["TLS"], {"ports": ["443", "8443"]}
        )
        for optional_key in (
            "port",
            "socks-port",
            "authentication",
            "external-controller",
            "hosts",
            "ntp",
            "experimental",
            "tls",
            "iptables",
            "listeners",
            "tunnels",
        ):
            self.assertNotIn(optional_key, fragment)

    def test_empty_values_are_omitted_without_dropping_false(self):
        fragment = base_configs.to_mihomo_config(base_configs.default_config())
        # 空的数组/对象/字符串不写入，让内核使用自带默认值（例如 Windows 联网检测域名）。
        for key in (
            "fake-ip-filter",
            "fallback",
            "direct-nameserver",
            "nameserver-policy",
            "proxy-server-nameserver-policy",
        ):
            self.assertNotIn(key, fragment["dns"])
        self.assertNotIn("skip-domain", fragment["sniffer"])
        self.assertNotIn("force-domain", fragment["sniffer"])
        self.assertNotIn("sniffing", fragment["sniffer"])
        self.assertNotIn("port-whitelist", fragment["sniffer"])
        self.assertIs(fragment["allow-lan"], False)
        self.assertIs(fragment["dns"]["prefer-h3"], False)
        self.assertIs(fragment["dns"]["fake-ip-disable-mapping"], False)
        self.assertIs(fragment["sniffer"]["override-destination"], True)
        # fallback 的过滤配置有明确的 true/CN，所以不因 fallback 数组为空而变空对象。
        self.assertEqual(
            fragment["dns"]["fallback-filter"], {"geoip": True, "geoip-code": "CN"}
        )
        # 用户填写的内容仍然保留。
        config = base_configs.default_config()
        config["dns"]["fake_ip_filter"] = ["*.lan"]
        config["sniffer"]["skip_domain"] = ["Mijia Cloud"]
        config["dns"]["fallback"] = ["tls://1.1.1.1"]
        non_empty = base_configs.to_mihomo_config(config)
        self.assertEqual(non_empty["dns"]["fake-ip-filter"], ["*.lan"])
        self.assertEqual(non_empty["sniffer"]["skip-domain"], ["Mijia Cloud"])
        self.assertEqual(non_empty["dns"]["fallback"], ["tls://1.1.1.1"])

    def test_empty_nested_arrays_are_pruned_from_fallback_and_sniff(self):
        config = base_configs.default_config()
        config["dns"]["fallback_filter"]["ipcidr"] = []
        config["sniffer"]["http_ports"] = []
        config["sniffer"]["http_override_destination"] = "true"
        fragment = base_configs.to_mihomo_config(config)
        self.assertNotIn("ipcidr", fragment["dns"]["fallback-filter"])
        http = fragment["sniffer"]["sniff"].get("HTTP", {})
        if http:
            self.assertNotIn("ports", http)

    def test_extended_dns_tun_and_sniffer_fields_roundtrip_and_render(self):
        config = base_configs.default_config()
        config["general"].update(
            {
                "port": 7891,
                "socks_port": 1080,
                "redir_port": 7893,
                "tproxy_port": 7894,
                "authentication": ["tester:secret123"],
                "skip_auth_prefixes": ["127.0.0.0/8"],
                "lan_allowed_ips": ["192.168.0.0/16"],
                "lan_disallowed_ips": ["192.168.0.9/32"],
                "interface_name": "utun-test",
                "routing_mark": 666,
                "find_process_mode": "always",
                "keep_alive_idle": 30,
                "keep_alive_interval": 10,
                "disable_keep_alive": True,
                "inbound_tfo": True,
                "inbound_mptcp": True,
                "geosite_matcher": "succinct",
                "global_ua": "subloom-test/1.0",
                "etag_support": False,
                "geox_url": {
                    "geoip": "https://example.com/geoip.dat",
                    "geosite": "https://example.com/geosite.dat",
                },
            }
        )
        config["dns"].update(
            {
                "prefer_h3": True,
                "ipv6_timeout": 250,
                "use_hosts": False,
                "use_system_hosts": False,
                "respect_rules": True,
                "fake_ip_range6": "fdfe:dcba:9876::1/64",
                "fake_ip_filter_mode": "rule",
                "fake_ip_filter": ["DOMAIN-SUFFIX,example.com,real-ip"],
                "fake_ip_disable_mapping": True,
                "fake_ip_ttl": 5,
                "fallback": ["tls://1.1.1.1"],
                "fallback_filter": {
                    "geoip": False,
                    "geoip_code": "US",
                    "ipcidr": ["240.0.0.0/4"],
                    "domain": ["+.example.com"],
                    "geosite": ["gfw"],
                },
                "fallback_lazy_query": True,
                "listen": "0.0.0.0:1053",
                "listen_routing_mark": 123,
                "cache_algorithm": "arc",
                "cache_max_size": 1024,
                "direct_nameserver": ["system", "1.1.1.1"],
                "direct_nameserver_follow_policy": True,
            }
        )
        config["tun"].update(
            {
                "enable": True,
                "stack": "mips",
                "device": "utun9",
                "dns_mode": "hijack",
                "gso": True,
                "gso_max_size": 65536,
                "inet6_address": ["fdfe:dcba:9876::1/126"],
                "auto_redirect": True,
                "auto_redirect_input_mark": 100,
                "auto_redirect_output_mark": 200,
                "auto_redirect_iproute2_fallback_rule_index": 9010,
                "iproute2_table_index": 2022,
                "iproute2_rule_index": 9000,
                "route_address": ["0.0.0.0/1", "128.0.0.0/1"],
                "route_exclude_address": ["192.168.0.0/16"],
                "route_address_set": ["my-set"],
                "include_interface": ["eth0"],
                "include_uid": [0, 1000],
                "include_uid_range": ["1000:9999"],
                "exclude_src_port": [5353],
                "exclude_src_port_range": ["1000:2000"],
                "include_android_user": [0, 10],
                "include_package": ["com.example.app"],
                "include_mac_address": ["00:11:22:33:44:55"],
                "endpoint_independent_nat": True,
                "udp_timeout": 300,
                "icmp_timeout": 60,
                "disable_icmp_forwarding": True,
                "congestion_controller": "bbr",
                "file_descriptor": 1024,
                "inet4_route_address": ["0.0.0.0/1"],
                "recvmsgx": True,
                "processors_per_channel": 2,
            }
        )
        config["sniffer"].update(
            {
                "enable": True,
                "force_domain": ["force.example.com"],
                "skip_src_address": ["10.0.0.0/8"],
                "skip_dst_address": ["192.0.2.0/24"],
                "http_override_destination": "true",
                "tls_override_destination": "false",
                "sniffing": ["HTTP", "TLS"],
                "port_whitelist": ["80", "443"],
            }
        )
        normalized = base_configs.normalize_config(config)
        self.assertEqual(
            normalized["tun"]["inet6_address"], ["fdfe:dcba:9876::1/126"]
        )
        self.assertEqual(
            normalized["general"]["lan_allowed_ips"], ["192.168.0.0/16"]
        )
        self.assertEqual(normalized["sniffer"]["tls_override_destination"], "false")
        fragment = base_configs.to_mihomo_config(normalized)
        for key in (
            "port",
            "socks-port",
            "redir-port",
            "tproxy-port",
            "authentication",
            "skip-auth-prefixes",
            "lan-allowed-ips",
            "lan-disallowed-ips",
            "interface-name",
            "routing-mark",
            "keep-alive-idle",
            "keep-alive-interval",
            "disable-keep-alive",
            "inbound-tfo",
            "inbound-mptcp",
            "geox-url",
            "global-ua",
        ):
            self.assertIn(key, fragment)
        self.assertFalse(fragment["etag-support"])
        self.assertEqual(fragment["geosite-matcher"], "succinct")
        dns = fragment["dns"]
        self.assertTrue(dns["prefer-h3"])
        self.assertEqual(dns["fallback-filter"]["geoip-code"], "US")
        self.assertFalse(dns["fallback-filter"]["geoip"])
        self.assertEqual(dns["fallback-filter"]["domain"], ["+.example.com"])
        self.assertTrue(dns["fallback-lazy-query"])
        self.assertEqual(dns["fake-ip-filter-mode"], "rule")
        self.assertEqual(dns["fake-ip-ttl"], 5)
        self.assertEqual(dns["fake-ip-range6"], "fdfe:dcba:9876::1/64")
        self.assertEqual(dns["cache-algorithm"], "arc")
        self.assertEqual(dns["cache-max-size"], 1024)
        self.assertEqual(dns["direct-nameserver"], ["system", "1.1.1.1"])
        self.assertTrue(dns["direct-nameserver-follow-policy"])
        self.assertEqual(dns["fallback"], ["tls://1.1.1.1"])
        self.assertEqual(dns["listen"], "0.0.0.0:1053")
        self.assertEqual(dns["listen-routing-mark"], 123)
        tun = fragment["tun"]
        self.assertEqual(tun["stack"], "mips")
        self.assertEqual(tun["inet6-address"], ["fdfe:dcba:9876::1/126"])
        self.assertEqual(tun["dns-mode"], "hijack")
        self.assertTrue(tun["gso"])
        self.assertEqual(tun["gso-max-size"], 65536)
        self.assertTrue(tun["auto-redirect"])
        self.assertEqual(tun["auto-redirect-input-mark"], 100)
        self.assertEqual(tun["auto-redirect-output-mark"], 200)
        self.assertEqual(tun["auto-redirect-iproute2-fallback-rule-index"], 9010)
        self.assertEqual(tun["iproute2-table-index"], 2022)
        self.assertEqual(tun["iproute2-rule-index"], 9000)
        self.assertEqual(tun["include-uid-range"], ["1000:9999"])
        self.assertEqual(tun["include-mac-address"], ["00:11:22:33:44:55"])
        self.assertEqual(tun["inet4-route-address"], ["0.0.0.0/1"])
        self.assertTrue(tun["recvmsgx"])
        self.assertEqual(tun["processors-per-channel"], 2)
        self.assertEqual(tun["endpoint-independent-nat"], True)
        self.assertEqual(tun["udp-timeout"], 300)
        self.assertEqual(tun["congestion-controller"], "bbr")
        sniffer = fragment["sniffer"]
        self.assertTrue(sniffer["sniff"]["HTTP"]["override-destination"])
        self.assertFalse(sniffer["sniff"]["TLS"]["override-destination"])
        self.assertNotIn("override-destination", sniffer["sniff"]["QUIC"])
        self.assertEqual(sniffer["force-domain"], ["force.example.com"])
        self.assertEqual(sniffer["skip-src-address"], ["10.0.0.0/8"])
        self.assertEqual(sniffer["skip-dst-address"], ["192.0.2.0/24"])
        self.assertEqual(sniffer["sniffing"], ["HTTP", "TLS"])
        self.assertEqual(sniffer["port-whitelist"], ["80", "443"])

    def test_extended_top_level_modules_roundtrip_and_render(self):
        config = base_configs.default_config()
        config["controller"].update(
            {
                "external_controller": "127.0.0.1:9090",
                "secret": "s3cr3t",
                "external_controller_tls": "127.0.0.1:9443",
                "external_controller_unix": "mihomo.sock",
                "external_controller_pipe": "\\\\.\\pipe\\mihomo",
                "external_controller_routing_mark": 1234,
                "external_controller_cors": {
                    "allow_origins": ["https://example.com"],
                    "allow_private_network": False,
                },
                "external_ui": "/opt/ui",
                "external_ui_url": "https://example.com/ui.zip",
                "external_ui_name": "xd",
                "external_doh_server": "/dns-query",
            }
        )
        config["hosts"] = {
            "example.com": "1.2.3.4",
            "example.org": ["1.2.3.4", "5.6.7.8"],
        }
        config["ntp"].update(
            {
                "enable": True,
                "server": "pool.ntp.org",
                "port": 1230,
                "interval": 60,
                "dialer_proxy": "DIRECT",
                "write_to_system": True,
            }
        )
        config["experimental"].update(
            {
                "fingerprints": ["chrome"],
                "quic_go_disable_gso": True,
                "quic_go_disable_ecn": False,
                "dialer_ip4p_convert": True,
            }
        )
        config["tls"].update(
            {
                "certificate": "CERT-LINE-1\nCERT-LINE-2",
                "private_key": "KEY-LINE",
                "client_auth_type": "RequireAnyClientCert",
                "client_auth_cert": "CLIENT-CERT",
                "ech_key": "ECH-KEY",
                "custom_trust_cert": ["/etc/ca.pem"],
            }
        )
        config["iptables"].update(
            {
                "enable": True,
                "inbound_interface": "br-lan",
                "bypass": ["192.168.0.0/16"],
                "dns_redirect": False,
            }
        )
        config["advanced"].update(
            {
                "ss_config": "/etc/ss.json",
                "vmess_config": "/etc/vmess.json",
                "tuic_server": {"enable": True, "listen": "0.0.0.0:10443"},
                "listeners": [
                    {"name": "mixed-in", "type": "mixed", "port": 7895}
                ],
                "tunnels": [
                    {
                        "network": "tcp",
                        "address": "127.0.0.1",
                        "target": "example.com:80",
                        "proxy": "DIRECT",
                    }
                ],
                "sub_rules": {"my-sub": ["DOMAIN-SUFFIX,example.com,DIRECT"]},
                "clash_for_android": {
                    "append_system_dns": True,
                    "ui_subtitle_pattern": "{name}",
                },
                "global_client_fingerprint": "chrome",
            }
        )
        normalized = base_configs.normalize_config(config)
        self.assertEqual(
            normalized["controller"]["external_controller_cors"]["allow_origins"],
            ["https://example.com"],
        )
        self.assertEqual(normalized["tls"]["certificate"], "CERT-LINE-1\nCERT-LINE-2")
        self.assertEqual(normalized["hosts"]["example.org"], ["1.2.3.4", "5.6.7.8"])
        fragment = base_configs.to_mihomo_config(normalized)
        self.assertEqual(fragment["external-controller"], "127.0.0.1:9090")
        self.assertEqual(fragment["secret"], "s3cr3t")
        self.assertEqual(fragment["external-controller-routing-mark"], 1234)
        self.assertEqual(
            fragment["external-controller-cors"],
            {
                "allow-origins": ["https://example.com"],
                "allow-private-network": False,
            },
        )
        self.assertEqual(fragment["hosts"]["example.com"], "1.2.3.4")
        self.assertEqual(fragment["hosts"]["example.org"], ["1.2.3.4", "5.6.7.8"])
        self.assertEqual(fragment["ntp"]["port"], 1230)
        self.assertEqual(fragment["ntp"]["dialer-proxy"], "DIRECT")
        self.assertTrue(fragment["ntp"]["write-to-system"])
        self.assertEqual(fragment["experimental"]["fingerprints"], ["chrome"])
        self.assertFalse(fragment["experimental"]["quic-go-disable-ecn"])
        self.assertTrue(fragment["experimental"]["dialer-ip4p-convert"])
        self.assertEqual(fragment["tls"]["certificate"], "CERT-LINE-1\nCERT-LINE-2")
        self.assertEqual(fragment["tls"]["custom-certifactes"], ["/etc/ca.pem"])
        self.assertEqual(
            fragment["iptables"],
            {
                "enable": True,
                "inbound-interface": "br-lan",
                "bypass": ["192.168.0.0/16"],
                "dns-redirect": False,
            },
        )
        self.assertEqual(fragment["ss-config"], "/etc/ss.json")
        self.assertEqual(fragment["vmess-config"], "/etc/vmess.json")
        self.assertEqual(fragment["tuic-server"], {"enable": True, "listen": "0.0.0.0:10443"})
        self.assertEqual(fragment["listeners"][0]["type"], "mixed")
        self.assertEqual(fragment["tunnels"][0]["target"], "example.com:80")
        self.assertEqual(
            fragment["sub-rules"], {"my-sub": ["DOMAIN-SUFFIX,example.com,DIRECT"]}
        )
        self.assertEqual(
            fragment["clash-for-android"],
            {"append-system-dns": True, "ui-subtitle-pattern": "{name}"},
        )
        self.assertEqual(fragment["global-client-fingerprint"], "chrome")

    def test_extended_fields_reject_invalid_values(self):
        invalid = [
            ("general", {"skip_auth_prefixes": ["not-a-cidr"]}),
            ("general", {"routing_mark": -1}),
            ("general", {"find_process_mode": "sometimes"}),
            ("general", {"geodata_loader": "unknown"}),
            ("general", {"geox_url": {"geoip": "ftp://example.com/geoip.dat"}}),
            ("dns", {"fake_ip_range6": "192.168.0.0/16"}),
            ("dns", {"fallback_filter": []}),
            ("dns", {"fake_ip_filter_mode": "blocklist"}),
            ("dns", {"fake_ip_filter_mode": "blacklist", "cache_algorithm": "fifo"}),
            ("dns", {"listen": "127.0.0.1 53"}),
            ("tun", {"inet6_address": ["192.168.0.0/24"]}),
            ("tun", {"include_uid_range": ["9999:1000"]}),
            ("tun", {"include_mac_address": ["not-a-mac"]}),
            ("sniffer", {"tls_override_destination": "maybe"}),
            ("sniffer", {"skip_src_address": ["not-a-cidr"]}),
            ("controller", {"external_ui_url": "ftp://example.com/ui.zip"}),
            ("hosts", {"bad domain": "1.2.3.4"}),
            ("ntp", {"port": 0}),
            ("iptables", {"bypass": "192.168.0.0/16"}),
            ("advanced", {"listeners": {}}),
            ("advanced", {"tuic_server": []}),
        ]
        for section, patch in invalid:
            with self.subTest(section=section, patch=patch):
                config = deepcopy(base_configs.default_config())
                for key, value in patch.items():
                    if (
                        isinstance(config[section].get(key), dict)
                        and isinstance(value, dict)
                    ):
                        config[section][key].update(value)
                    else:
                        config[section][key] = value
                with self.assertRaises(base_configs.BaseConfigError):
                    base_configs.normalize_config(config)

    def test_old_base_config_json_gains_new_defaults(self):
        legacy = {
            "general": {
                "mixed_port": 7999,
                "allow_lan": True,
                "log_level": "debug",
                "store_selected": False,
            },
            "dns": {
                "enable": True,
                "fake_ip_filter": ["*.lan"],
                "nameserver": ["1.1.1.1"],
            },
            "tun": {"enable": False, "stack": "mixed", "mtu": 1400},
            "sniffer": {"enable": False, "sniff_http": False},
        }
        normalized = base_configs.normalize_config(legacy)
        self.assertEqual(normalized["general"]["mixed_port"], 7999)
        self.assertTrue(normalized["general"]["allow_lan"])
        self.assertEqual(normalized["general"]["log_level"], "debug")
        self.assertEqual(normalized["general"]["port"], 0)
        self.assertEqual(normalized["general"]["find_process_mode"], "strict")
        self.assertEqual(normalized["dns"]["nameserver"], ["1.1.1.1"])
        self.assertEqual(normalized["dns"]["fallback"], [])
        self.assertEqual(normalized["dns"]["fake_ip_ttl"], 1)
        self.assertEqual(normalized["tun"]["stack"], "mixed")
        self.assertEqual(normalized["tun"]["udp_timeout"], 0)
        self.assertEqual(normalized["sniffer"]["http_ports"], ["80", "8080-8880"])
        self.assertEqual(normalized["controller"]["external_controller"], "")
        self.assertEqual(normalized["hosts"], {})
        self.assertEqual(normalized["advanced"]["listeners"], [])
        fragment = base_configs.to_mihomo_config(legacy)
        self.assertEqual(fragment["mixed-port"], 7999)
        self.assertEqual(fragment["dns"]["nameserver"], ["1.1.1.1"])
        self.assertNotIn("external-controller", fragment)
        self.assertNotIn("iptables", fragment)


class DeliveryServiceTests(unittest.TestCase):
    SAMPLE = PolicyServiceTests.SAMPLE

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "deliveries.sqlite3"
        db.initialize(self.db_path)
        self.fetched = FetchResult(
            text=self.SAMPLE,
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self.fetched,
        ):
            create_subscription(
                self.db_path,
                {"name": "测试机场", "url": "https://example.com/sub"},
            )
        connection = db.connect(self.db_path)
        connection.execute(
            "UPDATE subscriptions SET dns_policy_json = ? WHERE id = 1",
            (
                json.dumps(
                    {"+.airport.test": ["tls://192.0.2.53:853"]},
                    ensure_ascii=False,
                ),
            ),
        )
        connection.commit()
        connection.close()
        self.policy = policies.create_policy(
            self.db_path, {"name": "标准方案", "template": "standard"}
        )["policy"]
        self.base_config = base_configs.list_base_configs(self.db_path)[0]

    def tearDown(self):
        self.tempdir.cleanup()

    def test_generate_full_config_with_nodes_policy_and_base(self):
        delivery = deliveries.create_delivery(
            self.db_path,
            {
                "name": "我的订阅",
                "description": "完整组合测试",
                "subscription_ids": [1],
                "policy_id": self.policy["id"],
                "base_config_id": self.base_config["id"],
            },
        )
        self.assertEqual(delivery["path"], f"/sub/{delivery['token']}")
        self.assertGreaterEqual(len(delivery["token"]), 24)
        preview = deliveries.preview_delivery(self.db_path, delivery["id"])
        parsed = yaml.safe_load(preview["yaml"])
        self.assertIn("mixed-port", parsed)
        self.assertEqual(parsed["mixed-port"], 7890)
        self.assertIn("proxies", parsed)
        self.assertIn("proxy-groups", parsed)
        self.assertIn("rule-providers", parsed)
        self.assertIn("rules", parsed)
        self.assertIn("dns", parsed)
        self.assertIn("tun", parsed)
        self.assertIn("sniffer", parsed)
        self.assertEqual(len(parsed["proxies"]), len(list_nodes(self.db_path)))
        self.assertTrue(all(proxy.get("name") for proxy in parsed["proxies"]))
        self.assertTrue(
            any(group["name"] == "🚀 节点选择" for group in parsed["proxy-groups"])
        )
        self.assertEqual(parsed["rules"][-1].split(",", 1)[0], "MATCH")
        self.assertIn(
            "+.airport.test", parsed["dns"]["proxy-server-nameserver-policy"]
        )
        self.assertIn("HTTP", parsed["sniffer"]["sniff"])
        self.assertEqual(preview["stats"]["node_count"], len(list_nodes(self.db_path)))
        self.assertGreater(preview["stats"]["group_count"], 0)
        self.assertGreater(preview["stats"]["rule_count"], 0)
        self.assertTrue(preview["yaml"].startswith("# 由 Subloom 生成"))
        by_token = deliveries.generate_delivery_by_token(
            self.db_path, delivery["token"]
        )
        self.assertEqual(by_token["yaml"], preview["yaml"])
        with self.assertRaises(deliveries.DeliveryError) as caught:
            deliveries.generate_delivery_by_token(self.db_path, "missing-token")
        self.assertEqual(caught.exception.status, 404)

    def test_delivery_filters_subscriptions_and_updates(self):
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription",
            return_value=self.fetched,
        ):
            create_subscription(
                self.db_path,
                {"name": "第二机场", "url": "https://example.com/sub2"},
            )
        nodes_first = {
            node["name"]
            for node in list_nodes(self.db_path)
            if node["subscription_id"] == 1
        }
        delivery = deliveries.create_delivery(
            self.db_path,
            {
                "name": "仅第一机场",
                "subscription_ids": [1],
                "policy_id": self.policy["id"],
                "base_config_id": self.base_config["id"],
            },
        )
        parsed = yaml.safe_load(
            deliveries.preview_delivery(self.db_path, delivery["id"])["yaml"]
        )
        self.assertEqual({proxy["name"] for proxy in parsed["proxies"]}, nodes_first)
        updated = deliveries.update_delivery(
            self.db_path,
            delivery["id"],
            {
                "name": "两个机场",
                "subscription_ids": [1, 2],
                "policy_id": self.policy["id"],
                "base_config_id": self.base_config["id"],
            },
        )
        self.assertEqual(updated["subscription_ids"], [1, 2])
        self.assertEqual(updated["token"], delivery["token"])
        parsed_updated = yaml.safe_load(
            deliveries.preview_delivery(self.db_path, delivery["id"])["yaml"]
        )
        self.assertEqual(len(parsed_updated["proxies"]), 10)
        with self.assertRaises(deliveries.DeliveryError) as caught:
            deliveries.create_delivery(
                self.db_path,
                {
                    "name": "两个机场",
                    "subscription_ids": [1],
                    "policy_id": self.policy["id"],
                    "base_config_id": self.base_config["id"],
                },
            )
        self.assertEqual(caught.exception.status, 409)

    def test_delivery_merges_dns_and_reports_conflicts(self):
        same = deliveries._merge_dns_policy(
            {".base.test": ["1.1.1.1"]},
            [
                {
                    "name": "A",
                    "dns_policy_json": json.dumps({".base.test": ["1.1.1.1"]}),
                },
                {
                    "name": "B",
                    "dns_policy_json": json.dumps({"+.other.test": ["9.9.9.9"]}),
                },
            ],
        )
        self.assertEqual(
            same,
            {".base.test": ["1.1.1.1"], "+.other.test": ["9.9.9.9"]},
        )
        with self.assertRaises(deliveries.DeliveryError) as caught:
            deliveries._merge_dns_policy(
                {".base.test": ["1.1.1.1"]},
                [
                    {
                        "name": "B",
                        "dns_policy_json": json.dumps(
                            {".base.test": ["9.9.9.9"]}
                        ),
                    }
                ],
            )
        self.assertIn("DNS 例外冲突", caught.exception.message)

    def test_delivery_blocks_deleting_referenced_policy_and_base_config(self):
        delivery = deliveries.create_delivery(
            self.db_path,
            {
                "name": "约束测试",
                "subscription_ids": [1],
                "policy_id": self.policy["id"],
                "base_config_id": self.base_config["id"],
            },
        )
        with self.assertRaises(policies.PolicyServiceError) as caught:
            policies.delete_policy(self.db_path, self.policy["id"])
        self.assertEqual(caught.exception.status, 409)
        with self.assertRaises(base_configs.BaseConfigError) as caught:
            base_configs.delete_base_config(self.db_path, self.base_config["id"])
        self.assertEqual(caught.exception.status, 409)
        deliveries.delete_delivery(self.db_path, delivery["id"])
        with self.assertRaises(deliveries.DeliveryError) as caught:
            deliveries.get_delivery(self.db_path, delivery["id"])
        self.assertEqual(caught.exception.status, 404)

    def test_reality_short_id_hex_lookalike_is_quoted_in_yaml(self):
        connection = db.connect(self.db_path)
        try:
            row = connection.execute(
                "SELECT id, raw_json FROM nodes ORDER BY id LIMIT 1"
            ).fetchone()
            proxy = json.loads(row["raw_json"])
            proxy["reality-opts"] = {
                "public-key": "test-public-key",
                "short-id": "4711e3",
            }
            connection.execute(
                "UPDATE nodes SET raw_json = ? WHERE id = ?",
                (json.dumps(proxy, ensure_ascii=False), row["id"]),
            )
            connection.commit()
        finally:
            connection.close()
        delivery = deliveries.create_delivery(
            self.db_path,
            {
                "name": "REALITY 测试",
                "subscription_ids": [1],
                "policy_id": self.policy["id"],
                "base_config_id": self.base_config["id"],
            },
        )
        yaml_text = deliveries.preview_delivery(self.db_path, delivery["id"])["yaml"]

        self.assertIsNotNone(
            re.search(r"short-id:\s*(['\"])4711e3\1", yaml_text),
            "REALITY short-id 必须显式加引号，避免被 YAML 解析成浮点数",
        )

        # Mihomo 的 YAML 解析器把不带小数点的指数样式当成浮点数；
        # 用同一个数字规则加载，确保输出不会从字符串变成 4711000.0。
        class ExponentFloatLoader(yaml.SafeLoader):
            pass

        ExponentFloatLoader.yaml_implicit_resolvers = {
            key: list(value)
            for key, value in yaml.SafeLoader.yaml_implicit_resolvers.items()
        }
        ExponentFloatLoader.add_implicit_resolver(
            "tag:yaml.org,2002:float",
            re.compile(r"^(?:[-+]?[0-9][0-9_]*[eE][-+]?[0-9]+)$"),
            list("-+0123456789"),
        )
        parsed = yaml.load(yaml_text, Loader=ExponentFloatLoader)
        short_ids = [
            proxy["reality-opts"]["short-id"]
            for proxy in parsed["proxies"]
            if isinstance(proxy.get("reality-opts"), dict)
            and "short-id" in proxy["reality-opts"]
        ]
        self.assertEqual(short_ids, ["4711e3"])
        self.assertIsInstance(short_ids[0], str)


if __name__ == "__main__":
    unittest.main()
