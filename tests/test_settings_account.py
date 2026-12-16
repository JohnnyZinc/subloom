import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from subloom_console import app_settings, auth, db
from subloom_console.fetcher import DEFAULT_USER_AGENT, FetchResult
from subloom_console.nodes import DEFAULT_RENAME_TEMPLATE
from subloom_console import subscription_sync_scheduler
from subloom_console.subscriptions import create_subscription


class AccountUpdateTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)
        self.created = auth.ensure_admin(
            self.db_path, username="admin", password="InitialPass-123"
        )
        self.user = auth.verify_login(self.db_path, "admin", "InitialPass-123")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_update_username_and_password_revokes_old_sessions(self):
        token = auth.create_session(self.db_path, self.user["id"])
        updated = auth.update_account(
            self.db_path,
            self.user["id"],
            username="operator",
            new_password="NewPassword-456",
        )
        self.assertEqual(updated["username"], "operator")
        self.assertIsNone(auth.session_user(self.db_path, token))
        self.assertIsNone(auth.verify_login(self.db_path, "admin", "InitialPass-123"))
        self.assertIsNone(auth.verify_login(self.db_path, "operator", "InitialPass-123"))
        self.assertIsNotNone(
            auth.verify_login(self.db_path, "operator", "NewPassword-456")
        )

    def test_update_rejects_duplicate_or_noop_and_empty_values(self):
        connection = db.connect(self.db_path)
        try:
            auth.create_user(connection, "second", "SecondPass-123")
            connection.commit()
        finally:
            connection.close()
        with self.assertRaisesRegex(ValueError, "已被使用"):
            auth.update_account(
                self.db_path, self.user["id"], username="SECOND"
            )
        with self.assertRaisesRegex(ValueError, "没有需要保存"):
            auth.update_account(self.db_path, self.user["id"], username="admin")
        with self.assertRaisesRegex(ValueError, "用户名不能为空"):
            auth.update_account(self.db_path, self.user["id"], username="   ")
        with self.assertRaisesRegex(ValueError, "至少需要 8"):
            auth.update_account(
                self.db_path,
                self.user["id"],
                username="admin",
                new_password="short",
            )

    def test_username_only_update_keeps_password_and_revokes_session(self):
        token = auth.create_session(self.db_path, self.user["id"])
        auth.update_account(self.db_path, self.user["id"], username="renamed")
        self.assertIsNone(auth.session_user(self.db_path, token))
        self.assertIsNotNone(
            auth.verify_login(self.db_path, "renamed", "InitialPass-123")
        )


class PersistentSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_fetch_proxy_saved_value_overrides_startup_fallback(self):
        self.assertEqual(app_settings.get_fetch_proxy_url(self.db_path), "")
        self.assertEqual(app_settings.get_sync_state(self.db_path)["interval_hours"], 0)
        saved = app_settings.set_fetch_proxy_url(
            self.db_path, "  http://192.0.2.10:7890  "
        )
        self.assertEqual(saved, "http://192.0.2.10:7890")
        self.assertEqual(
            app_settings.get_fetch_proxy_url(self.db_path),
            "http://192.0.2.10:7890",
        )
        self.assertEqual(
            app_settings.resolve_fetch_proxy(self.db_path, "http://192.0.2.20:7890"),
            "http://192.0.2.10:7890",
        )
        info = app_settings.get_proxy_info(self.db_path, "http://192.0.2.20:7890")
        self.assertEqual(info["source"], "saved")
        self.assertTrue(info["configured"])
        with self.assertRaises(ValueError):
            app_settings.set_fetch_proxy_url(self.db_path, "socks5://192.0.2.1:1080")
        app_settings.set_fetch_proxy_url(self.db_path, "")
        self.assertEqual(
            app_settings.resolve_fetch_proxy(self.db_path, "http://192.0.2.20:7890"),
            "http://192.0.2.20:7890",
        )
        self.assertEqual(
            app_settings.get_proxy_info(self.db_path, "http://192.0.2.20:7890")[
                "source"
            ],
            "explicit",
        )

    def test_sync_interval_validation_and_next_run(self):
        state = app_settings.set_sync_interval_hours(self.db_path, 6)
        self.assertTrue(state["enabled"])
        self.assertEqual(state["interval_hours"], 6)
        self.assertIsNotNone(state["next_run_at"])
        first_next = app_settings.get_sync_next_run_at(self.db_path)
        self.assertIsNotNone(first_next)
        app_settings.set_sync_interval_hours(self.db_path, 6)
        self.assertEqual(app_settings.get_sync_next_run_at(self.db_path), first_next)
        disabled = app_settings.set_sync_interval_hours(self.db_path, 0)
        self.assertFalse(disabled["enabled"])
        self.assertIsNone(disabled["next_run_at"])
        for invalid in (-1, 721, True, "6", None):
            with self.assertRaises(ValueError):
                app_settings.set_sync_interval_hours(self.db_path, invalid)

    def test_scheduler_runs_when_due_records_result_and_skips_when_not_due(self):
        app_settings.set_sync_interval_hours(self.db_path, 1)
        future = datetime.now(timezone.utc) + timedelta(hours=2)
        with mock.patch.object(
            subscription_sync_scheduler.subscriptions_service,
            "sync_all_subscriptions",
            return_value=[{"status": "ok", "name": "测试机场"}],
        ) as sync:
            result = subscription_sync_scheduler.run_due_subscription_sync(
                self.db_path,
                timeout=7,
                allow_private=True,
                proxy_resolver=lambda: "http://192.0.2.10:7890",
                now=future,
            )
        self.assertTrue(result["executed"])
        self.assertTrue(result["success"])
        self.assertEqual(result["total"], 1)
        sync.assert_called_once()
        self.assertEqual(
            sync.call_args.kwargs["fetch_proxy"], "http://192.0.2.10:7890"
        )
        state = app_settings.get_sync_state(self.db_path)
        self.assertIsNotNone(state["last_attempt_at"])
        self.assertIsNotNone(state["last_success_at"])
        self.assertIsNone(state["last_error"])
        self.assertIsNotNone(state["next_run_at"])
        with mock.patch.object(
            subscription_sync_scheduler.subscriptions_service,
            "sync_all_subscriptions",
        ) as skipped_sync:
            skipped = subscription_sync_scheduler.run_due_subscription_sync(
                self.db_path,
                timeout=7,
                allow_private=True,
                proxy_resolver=lambda: None,
                now=future,
            )
        self.assertFalse(skipped["executed"])
        self.assertEqual(skipped["reason"], "not_due")
        skipped_sync.assert_not_called()

    def test_scheduler_records_subscription_failure(self):
        app_settings.set_sync_interval_hours(self.db_path, 1)
        future = datetime.now(timezone.utc) + timedelta(hours=2)
        with mock.patch.object(
            subscription_sync_scheduler.subscriptions_service,
            "sync_all_subscriptions",
            return_value=[{"status": "error", "last_error": "订阅站点不可达"}],
        ):
            result = subscription_sync_scheduler.run_due_subscription_sync(
                self.db_path,
                timeout=7,
                allow_private=True,
                proxy_resolver=lambda: None,
                now=future,
            )
        self.assertTrue(result["executed"])
        self.assertFalse(result["success"])
        self.assertEqual(result["failed"], 1)
        self.assertIn("订阅站点不可达", app_settings.get_sync_state(self.db_path)["last_error"])


class DefaultSubscriptionTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_new_defaults_enable_dedupe_new_rename_and_clash_meta_ua(self):
        self.assertEqual(DEFAULT_USER_AGENT, "clash.meta")
        self.assertEqual(DEFAULT_RENAME_TEMPLATE, "{airport} · {flag}{region}")
        fetched = FetchResult(
            text=(
                "proxies:\n"
                "  - {name: '香港 01', type: vless, server: hk.example, port: 443, uuid: demo}\n"
            ),
            status=200,
            content_type="text/plain",
            final_host="example.test",
            byte_count=1,
            subscription_userinfo=None,
        )
        with mock.patch(
            "subloom_console.subscriptions.fetch_subscription", return_value=fetched
        ) as fetch_mock:
            created = create_subscription(
                self.db_path,
                {"name": "默认机场", "url": "https://example.com/sub"},
            )
        self.assertTrue(created["dedupe_enabled"])
        self.assertEqual(created["rename_template"], "{airport} · {flag}{region}")
        self.assertEqual(created["user_agent"], "clash.meta")
        fetch_mock.assert_called_once()
        self.assertEqual(fetch_mock.call_args.kwargs["user_agent"], "clash.meta")
        with db.connect(self.db_path) as connection:
            node = connection.execute(
                "SELECT name, region FROM nodes ORDER BY id LIMIT 1"
            ).fetchone()
        self.assertEqual(node["name"], "默认机场 · 🇭🇰香港")
        self.assertEqual(node["region"], "香港")


class PolicyTemplateMigrationTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.sqlite3"
        db.initialize(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_v6_removes_only_extra_full_template_region_groups(self):
        config = {
            "groups": [
                {
                    "key": "select",
                    "name": "节点选择",
                    "type": "select",
                    "members": [
                        {"kind": "group", "key": "region_hk"},
                        {"kind": "group", "key": "region_uk"},
                        {"kind": "group", "key": "region_other"},
                        {"kind": "builtin", "name": "DIRECT"},
                    ],
                },
                {
                    "key": "region_hk",
                    "name": "香港节点",
                    "type": "url-test",
                    "members": [],
                    "filter": "(?i)香港",
                },
                {
                    "key": "region_uk",
                    "name": "英国节点",
                    "type": "url-test",
                    "members": [],
                    "filter": "(?i)英国",
                },
                {
                    "key": "region_other",
                    "name": "其他地区节点",
                    "type": "url-test",
                    "members": [],
                    "exclude_filter": "(?i)香港",
                },
            ],
            "rules": [
                {"type": "DOMAIN", "value": "example.com", "target": {"kind": "group", "key": "region_uk"}},
                {"type": "DOMAIN", "value": "example.org", "target": {"kind": "group", "key": "region_hk"}},
            ],
            "match_target": {"kind": "group", "key": "region_uk"},
        }
        now = db.utc_now()
        connection = db.connect(self.db_path)
        try:
            connection.execute(
                "INSERT INTO policy_profiles (name, description, template, config_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("旧完整版", "", "full", json.dumps(config, ensure_ascii=False), now, now),
            )
            connection.execute(
                "INSERT INTO policy_profiles (name, description, template, config_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("标准版保持不变", "", "standard", json.dumps(config, ensure_ascii=False), now, now),
            )
            connection.execute("PRAGMA user_version = 5")
            connection.commit()
        finally:
            connection.close()
        db.initialize(self.db_path)
        connection = db.connect(self.db_path)
        try:
            full = json.loads(
                connection.execute(
                    "SELECT config_json FROM policy_profiles WHERE name = '旧完整版'"
                ).fetchone()["config_json"]
            )
            standard = json.loads(
                connection.execute(
                    "SELECT config_json FROM policy_profiles WHERE name = '标准版保持不变'"
                ).fetchone()["config_json"]
            )
        finally:
            connection.close()
        full_keys = {group["key"] for group in full["groups"]}
        self.assertNotIn("region_uk", full_keys)
        self.assertTrue({"region_hk", "region_other"} <= full_keys)
        select_group = next(group for group in full["groups"] if group["key"] == "select")
        self.assertNotIn(
            {"kind": "group", "key": "region_uk"}, select_group["members"]
        )
        self.assertEqual(full["rules"][0]["target"], {"kind": "group", "key": "region_other"})
        self.assertEqual(full["rules"][1]["target"], {"kind": "group", "key": "region_hk"})
        self.assertEqual(full["match_target"], {"kind": "group", "key": "region_other"})
        self.assertIn("region_uk", {group["key"] for group in standard["groups"]})


if __name__ == "__main__":
    unittest.main()
