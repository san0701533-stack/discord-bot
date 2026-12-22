"""Run with 'python -m unittest discover -s tests -v' from the repository root. No network calls."""
import os
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch

import discord
from discord.ext import commands

import rsgy_control as rc
import sales_filter


GUILD = 100000000000000001
USER = 100000000000000002
CHANNEL = 100000000000000003
CONFIG = rc.Settings("https://community.example", "x" * 32, GUILD, False)


class ControlTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.guild = NS(id=GUILD, text_channels=[], me=object(), default_role=object())
        self.guard = NS(snapshots={GUILD: {"saved_at": "2026-01-01T12:00:00+00:00"}},
                        is_enabled=lambda _: True)
        self.bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
        self.v = rc.Control(self.bot, CONFIG, self.guard, lambda c: c.other,
                            lambda c: c.owner, lambda channel, uid: channel.open)

    async def asyncTearDown(self):
        self.v.poll.cancel()
        await self.bot.close()

    def test_configuration(self):
        cfg = dict(ORIGIN=CONFIG.origin, BRIDGE_KEY=CONFIG.key, GUILD_ID=str(GUILD))
        with patch.dict(os.environ, cfg, clear=True):
            self.assertFalse(rc.Settings.load().allow_moderation)
            for origin in ["http://test.example", "https://test.example/path", "https://user@test.example",
                           "https://example.org:wrong"]:
                os.environ["ORIGIN"] = origin
                with self.assertRaises(ValueError):
                    rc.Settings.load()

    def test_config_logs_identify_only_invalid_fields_without_values(self):
        cfg = dict(ORIGIN=CONFIG.origin, BRIDGE_KEY=CONFIG.key, GUILD_ID=str(GUILD))
        for invalid in [
            {"ORIGIN": "https://example.org:private-port"},
            {"ORIGIN": "https://[private-host"},
            {"GUILD_ID": "invalid-server"},
            {"BRIDGE_KEY": "private-key"},
            {"BRIDGE_KEY": "x" * 40 + " ", "GUILD_ID": "private-id", "ORIGIN": "bad-url"},
        ]:
            values = {**cfg, **invalid}
            with self.subTest(fields=list(invalid)), patch.dict(os.environ, values, clear=True):
                with self.assertLogs("RSGY.Control", "ERROR") as logs:
                    rc.install(self.bot, self.guard, None, None, None)
                line = logs.output[0]
                for field, value in values.items():
                    self.assertEqual(field in line, field in invalid)
                    self.assertNotIn(value, line)
                self.assertNotIn("private", line)
                self.assertIsNone(self.bot.tree.get_command("rsgy"))

    async def test_optional_install_preserves_guard(self):
        from anti_nuke import setup_anti_nuke
        guard = setup_anti_nuke(self.bot, backup_user_id=USER)
        args = (self.bot, guard, lambda _: False, lambda _: USER, lambda *_: True)
        with patch.dict(os.environ, {}, clear=True):
            rc.install(*args)
            self.assertIsNone(self.bot.tree.get_command("rsgy"))
        with patch.dict(os.environ, {"BRIDGE_KEY": CONFIG.key}, clear=True):
            with self.assertLogs("RSGY.Control", "ERROR") as logs:
                rc.install(*args)
            self.assertNotIn(CONFIG.key, str(logs.output))
            self.assertIn("ORIGIN が未設定", logs.output[0])
            self.assertIn("GUILD_ID が未設定", logs.output[0])
            self.assertIsNone(self.bot.tree.get_command("rsgy"))
        cfg = dict(ORIGIN=CONFIG.origin, GUILD_ID=str(GUILD), BRIDGE_KEY=CONFIG.key)
        with patch.dict(os.environ, cfg, clear=True), patch.object(rc.tasks.Loop, "start"):
            rc.install(*args)
        self.assertIsNotNone(self.bot.tree.get_command("nuke対策"))
        self.assertIsNotNone(self.bot.tree.get_command("rsgy"))
        self.assertEqual(len(self.bot.extra_events["on_member_update"]), 2)

    async def test_no_redirect_and_guild_scope(self):
        with patch.object(rc.aiohttp, "ClientSession") as session:
            post = session.return_value.__aenter__.return_value.post = MagicMock()
            post.return_value.__aenter__.return_value.status = 302
            with self.assertRaises(rc.BridgeError):
                await self.v.call("pulse")
            self.assertEqual(post.call_args.args[0], CONFIG.origin + "/bridge")
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            self.assertEqual(post.call_args.kwargs["json"], dict(action="pulse", guild=str(GUILD)))

    async def test_commands_and_actor_identity(self):
        self.v.register()
        command = self.bot.tree.get_command("rsgy")
        # 1つのコマンドに「やること」の選択肢（サブコマンドにしない）
        self.assertFalse(hasattr(command, "commands"))
        todo = command.get_parameter("action")
        self.assertEqual(todo.display_name, "やること")
        self.assertEqual({c.value for c in todo.choices},
                         {"open", "mine", "reply", "read", "staff_list", "staff_reply"})
        self.assertIn(self.v.on_message, self.bot.extra_events["on_message"])
        self.assertIn(self.v.on_rsgy_guard, self.bot.extra_events["on_rsgy_guard"])
        self.v.call = AsyncMock(return_value={"ref": 123})
        i = NS(guild_id=GUILD, response=AsyncMock(), user=NS(id=USER),
               edit_original_response=AsyncMock())
        await command.callback(i, NS(value="staff_reply"), id=123, body="test")
        self.v.call.assert_awaited_once_with("staff_reply", user=str(USER), id=123, body="test")
        i.response.defer.assert_awaited_once_with(ephemeral=True)
        self.assertIn(CONFIG.origin + "/platform/#Control", i.edit_original_response.await_args.kwargs["content"])
        i.guild_id = GUILD + 1
        await command.callback(i, NS(value="mine"))
        self.assertEqual(self.v.call.await_count, 1)
        i.response.send_message.assert_awaited_once()

    async def test_command_asks_for_missing_fields(self):
        self.v.call = AsyncMock(return_value={"ref": 1, "replies": [{"body": "a"}, {"body": "b"}]})
        for action, kwargs, missing in (("open", {}, "本文"), ("read", {}, "番号"),
                                        ("reply", {"id": 5}, "本文"), ("staff_reply", {"body": "x"}, "番号")):
            i = NS(guild_id=GUILD, response=AsyncMock(), user=NS(id=USER), edit_original_response=AsyncMock())
            await self.v.command(i, action, **kwargs)
            self.assertIn(missing, i.response.send_message.await_args.args[0])
            self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
        self.v.call.assert_not_awaited()
        i = NS(guild_id=GUILD, response=AsyncMock(), user=NS(id=USER), edit_original_response=AsyncMock())
        await self.v.command(i, "open", body="hello", id=9)
        self.v.call.assert_awaited_once_with("open", user=str(USER), body="hello")
        self.v.call.reset_mock()
        await self.v.command(i, "read", id=7, number=1)
        self.v.call.assert_awaited_once_with("read", user=str(USER), id=7)
        self.assertIn("返信 1/2", i.edit_original_response.await_args.kwargs["content"])

    async def test_private_replies_and_no_link_leak_on_denial(self):
        i = NS(guild_id=GUILD, response=AsyncMock(), user=NS(id=USER),
               edit_original_response=AsyncMock())
        self.v.call = AsyncMock(side_effect=rc.BridgeError(403))
        await self.v.support(i, "staff_list")
        self.assertNotIn(CONFIG.origin, i.edit_original_response.await_args.kwargs["content"])
        self.v.call = AsyncMock(return_value={"replies": [
            {"body": "earlier"}, {"body": "latest " + CONFIG.origin + "/platform/#Control"}]})
        await self.v.support(i, "read", id=123)
        self.v.call.assert_awaited_once_with("read", user=str(USER), id=123)
        answer = i.edit_original_response.await_args.kwargs["content"]
        self.assertIn("latest", answer)
        self.assertNotIn(CONFIG.origin, answer)
        await self.v.support(i, "read", id=123, number=1)
        self.assertIn("earlier", i.edit_original_response.await_args.kwargs["content"])
        self.assertTrue(all(c.kwargs["ephemeral"] for c in i.response.defer.await_args_list))

    async def test_sync_metadata_and_shield(self):
        self.guild.text_channels = [
            NS(id=CHANNEL + 1, owner=USER, other=False, open=True),
            NS(id=CHANNEL, owner=USER, other=True, open=False, topic="private")]
        self.v.call = AsyncMock(return_value={"cfg": {"spam": 7}, "queue": []})
        await self.v.on_rsgy_guard(GUILD, USER, 6)
        await self.v.on_rsgy_guard(GUILD + 1, USER, 6)
        await self.v.pulse(self.guild)
        pulse, alert = self.v.call.await_args_list
        self.assertEqual(pulse.kwargs["tickets"], [dict(id=str(CHANNEL), owner=str(USER), open=False)])
        self.assertTrue(pulse.kwargs["guard"])
        self.assertEqual(alert.args[0], "alert")
        self.assertIn("AntiNuke", alert.kwargs["body"])
        self.assertEqual(self.v.cfg, {"spam": 7})
        await self.v.pulse(self.guild)
        self.assertNotIn("tickets", self.v.call.await_args.kwargs)
        self.guild.text_channels = [NS(id=CHANNEL + x, owner=USER, other=True, open=True)
                                    for x in range(501)]
        meta = self.v.snapshot(self.guild)
        self.assertEqual(len(meta["tickets"]), 500)
        self.assertTrue(meta["truncated"])

    async def test_delivery_privacy_and_dedup(self):
        self.guild.get_channel = MagicMock()
        member = NS(bot=False, send=AsyncMock())
        self.guild.get_member = lambda _: member
        for dest in ("staff", "public", "", "other", None):
            with self.assertRaises(ValueError):
                await self.v.deliver(self.guild, {"id": 125, "owner": dest, "body": "announcement"})
        self.guild.get_channel.assert_not_called()
        member.send.assert_not_called()
        notice = {"id": 124, "owner": str(USER), "body": "not included"}
        await self.v.deliver(self.guild, notice)
        await self.v.deliver(self.guild, notice)
        member.send.assert_awaited_once()
        self.assertEqual(member.send.await_args.kwargs["allowed_mentions"].to_dict(), {"parse": []})
        self.assertNotIn("not included", member.send.await_args.args[0])
        self.assertNotIn(CONFIG.origin, member.send.await_args.args[0])
        self.assertIn("返信を見る", member.send.await_args.args[0])

    async def test_legacy_queue_skips_channel_and_delivers_dm(self):
        old = {"id": 4, "owner": "staff"}
        dm = {"id": 5, "owner": str(USER)}
        self.v.call = AsyncMock(return_value={"cfg": {}, "queue": [old, dm]})
        self.v.deliver = AsyncMock()
        await self.v.pulse(self.guild)
        self.v.deliver.assert_awaited_once_with(self.guild, dm)
        _, retired, sent = self.v.call.await_args_list
        self.assertEqual((retired.args[0], retired.kwargs["id"]), ("ack", 4))
        self.assertEqual((sent.args[0], sent.kwargs["id"]), ("ack", 5))

    async def test_nack_and_continue(self):
        self.v.call = AsyncMock(return_value={"cfg": {}, "queue": [{"id": 4}, {"id": 5}]})
        self.v.deliver = AsyncMock(side_effect=[ValueError("unconfigured"), None])
        with self.assertLogs("RSGY.Control", level="WARNING"):
            await self.v.pulse(self.guild)
        _, failure, success = self.v.call.await_args_list
        self.assertEqual((failure.args[0], failure.kwargs["id"]), ("nack", 4))
        self.assertEqual((success.args[0], success.kwargs["id"]), ("ack", 5))

    async def test_double_opt_in_moderation(self):
        member = MagicMock(spec=discord.Member, id=USER, bot=False)
        member.guild_permissions.manage_messages = False
        msg = NS(guild=self.guild, author=member, webhook_id=None, channel=MagicMock(), delete=AsyncMock())
        msg.channel.permissions_for.return_value.manage_messages = True
        self.v.cfg = {"spam": 3, "moderate": True}
        self.v.last_pulse = time.monotonic()
        for _ in range(4):
            await self.v.on_message(msg)
        self.assertEqual(len(self.v.alerts), 1)
        msg.delete.assert_not_called()
        self.v.config = replace(CONFIG, allow_moderation=True)
        self.v.cfg["moderate"] = False
        await self.v.on_message(msg)
        msg.delete.assert_not_called()
        self.v.cfg["moderate"] = True
        await self.v.on_message(msg)
        msg.delete.assert_awaited_once()
        self.v.last_pulse -= 61
        await self.v.on_message(msg)
        msg.delete.assert_awaited_once()


class ReportTests(unittest.IsolatedAsyncioTestCase):
    def test_role_markers_survive_removal_archive_and_panel_rebuild(self):
        for rid in [1569062644919566336, 1571087140886937672]:
            user = NS(id=USER, roles=[NS(id=rid)])
            other = NS(id=CHANNEL, roles=[NS(id=1234)])
            guild = NS(members=[user, other], get_member=lambda uid:user if uid==USER else other)
            ids = sales_filter.test_buyers([guild])
            self.assertEqual(ids,{USER})
            order = dict(owner_id=USER, status="paid", answers={"category":"boost"})
            orders = {"new":{"state":order}, "draft":{"state":dict(order,status="draft")},
                      "real":{"state":dict(order,owner_id=CHANNEL)}}
            ledger = {"old":dict(owner_id=str(USER), category="cheat", amount=700)}
            self.assertEqual(sales_filter.flag_existing(orders,ledger,ids),(True,True))
            self.assertEqual(sales_filter.flag_existing(orders,ledger,ids),(False,False))
            self.assertNotIn("test_order",orders["draft"]["state"])
            self.assertNotIn("test_order",orders["real"]["state"])
            incoming = dict(status="submitted",owner_id=USER)
            sales_filter.keep_marker(incoming, {}, [guild])
            self.assertTrue(incoming["test_order"])
            user.roles = []
            rebuilt = dict(status="done",owner_id=USER)
            sales_filter.keep_marker(rebuilt,incoming,[guild])
            self.assertTrue(rebuilt["test_order"])
            report = rc.order_report(orders,ledger,lambda s:dict(amount=200),lambda uid:False)
            self.assertEqual(report["boost"]["total"],dict(requests=1,paid=1,yen=200,unknown=0))
            self.assertEqual(report["cheat"]["total"],dict(requests=0,paid=0,yen=0,unknown=0))

    def test_paid_date_archive_and_exclusions(self):
        from datetime import datetime
        now = datetime.fromisoformat("2026-05-01T00:01:00+09:00")
        stamp = now.timestamp()
        def entry(status, category="boost", owner=USER):
            return {"state": {"owner_id": owner, "status": status, "answers": {"category": category},
                              "meta": {"submitted_at": stamp-120}}}

        archive = {key: {"category": "boost", "amount": 400, "paid_at": stamp, "owner_id": USER}
                   for key in ("cancel", "live", "archived")}
        orders = {"live":entry("done"), "waiting":entry("payment_select"), "cancel":entry("cancelled"),
                  "draft":entry("draft"), "staff":entry("paid", owner=CHANNEL), "unknown":entry("paid", "cheat"),
                  "ignored":entry("paid", "middle")}
        def sale(state):
            if state["status"] in ("paid", "done"):
                return {"amount": 880 if state["status"] == "done" else None, "paid_at": stamp}
        report = rc.order_report(orders, archive, sale, lambda x: x==CHANNEL, now)
        self.assertEqual(report["date"], "2026-05-01")
        for period in ("total", "2026-05", "2026-05-01"):
            self.assertEqual(report["boost"][period], dict(requests=2, paid=2, yen=1280, unknown=0))
        self.assertEqual(report["boost"]["undated"]["requests"], 0)
        self.assertNotIn("2026-04-30", report["boost"])
        self.assertNotIn("2026-04", report["boost"])
        self.assertEqual(report["cheat"]["total"], dict(requests=1, paid=1, yen=0, unknown=1))
        self.assertNotIn(str(USER), str(report))

    def test_one_request_only_after_confirmation(self):
        state = {"owner_id": USER, "answers": {"category": "boost"}}
        orders = {"one": {"state": state}}
        sale = MagicMock(return_value={"amount": 900})
        for status in ("draft", "payment_select", "submitted", "reported", "link_sent", "received",
                       "paid", "done", "cancelled"):
            with self.subTest(status=status):
                state["status"] = status
                sale.reset_mock()
                report = rc.order_report(orders, {}, sale, lambda _: False)
                n = int(status in ("paid", "done"))
                self.assertEqual(sale.call_count, n)
                for period in ("total", "undated"):
                    self.assertEqual(report["boost"][period], dict(requests=n, paid=n, yen=900*n, unknown=0))

    async def test_report_requires_same_owner_and_is_throttled(self):
        guild = NS(id=GUILD, text_channels=[])
        guard = NS(snapshots={}, is_enabled=lambda _: False)
        report = MagicMock(return_value={"date":"2026-05-01"})
        control = rc.Control(None, CONFIG, guard, None, None, None, report_owner=USER, report=report)
        response = {"cfg": {}, "queue": [], "reportOwner": str(CHANNEL)}
        control.call = AsyncMock(return_value=response)
        await control.pulse(guild)
        report.assert_not_called()
        response["reportOwner"] = str(USER)
        await control.pulse(guild)
        await control.pulse(guild)
        report.assert_called_once()
        control.call.assert_any_await("order_report", owner=str(USER), report=report.return_value)


if __name__ == "__main__":
    unittest.main()
