"""Discord side of the private RSGY Control panel. Install before SupportBot's tree.sync."""
import asyncio
import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

log = logging.getLogger("RSGY.Control")
NO_MENTIONS = discord.AllowedMentions.none()
SNOWFLAKE = re.compile(r"[1-9][0-9]{14,21}")
MAX_TICKETS = 500
POLL_SECONDS = 20
TicketNumber = app_commands.Range[int, 1, 9007199254740991]
Body = app_commands.Range[str, 1, 1000]


class SettingsError(ValueError):
    """Contains only fixed diagnostics, never environment values."""


@dataclass(frozen=True)
class Settings:
    origin: str
    key: str
    guild: int
    allow_moderation: bool

    @classmethod
    def load(cls):
        errors = []
        origin = os.getenv("ORIGIN", "").strip().rstrip("/")
        try:
            url = urlsplit(origin)
            valid_origin = (url.port != 0 and url.scheme == "https" and url.hostname
                            and url.username is None and not url.path and not url.query
                            and not url.fragment and "\\" not in origin and not re.search(r"\s", origin))
        except ValueError:
            # URL parser errors can contain the original input.
            valid_origin = False
        if not origin:
            errors.append("ORIGIN が未設定")
        elif not valid_origin:
            errors.append("ORIGIN は運営Webの HTTPS URL のみ（パスなし）")
        key = os.getenv("BRIDGE_KEY", "")
        if not key:
            errors.append("BRIDGE_KEY が未設定")
        elif len(key) < 32 or not key.isascii() or not key.isprintable() or " " in key:
            errors.append("BRIDGE_KEY は空白なしの半角英数字・記号で32文字以上")
        guild = os.getenv("GUILD_ID", "")
        if not guild:
            errors.append("GUILD_ID が未設定")
        elif not SNOWFLAKE.fullmatch(guild):
            errors.append("GUILD_ID は Discord サーバーIDの半角数字のみ")
        if errors:
            raise SettingsError(" / ".join(errors))
        return cls(origin, key, int(guild),
                   os.getenv("RSGY_ALLOW_MODERATION") == "1")


class BridgeError(Exception):
    pass


def order_report(orders, archive, sale_record, is_staff, now=None):
    """Bot-wide accounting, like /売上. Only the counters leave the bot."""
    jst = timezone(timedelta(hours=9))
    today = (now or datetime.now(jst)).astimezone(jst).date()

    def bucket():
        return dict(requests=0, paid=0, yen=0, unknown=0)

    groups = {key: {"total": bucket(), "undated": bucket()} for key in ("boost", "cheat")}

    def targets(group, stamp):
        yield group["total"]
        try:
            day = datetime.fromtimestamp(stamp, jst).date() if stamp else None
        except (OSError, OverflowError, TypeError, ValueError):
            day = None
        if not day or day > today:
            yield group["undated"]
            return
        if (today.year - day.year) * 12 + today.month - day.month < 12:
            yield group.setdefault(day.isoformat()[:7], bucket())
        if (today - day).days < 62:
            yield group.setdefault(day.isoformat(), bucket())

    def count(category, owner, sale):
        if not sale or category not in groups or is_staff(owner):
            return
        amount = sale.get("amount")
        for row in targets(groups[category], sale.get("paid_at")):
            # Both wire keys describe the same paid order, including its JST period.
            row["requests"] += 1
            row["paid"] += 1
            if type(amount) is int and amount >= 0:
                row["yen"] += amount
            else:
                row["unknown"] += 1

    # A live record supersedes its archive entry even after cancellation.
    for order_id, record in archive.items():
        if order_id not in orders and not record.get("test_order"):
            count(record.get("category"), record.get("owner_id"), record)
    for entry in orders.values():
        state = entry.get("state") or {}
        category = (state.get("answers") or {}).get("category")
        if not state.get("test_order") and category in groups and state.get("status") in ("paid", "done"):
            count(category, state.get("owner_id"), sale_record(state))
    return {"date": today.isoformat(), **groups}


class Control:
    def __init__(self, bot, config, guard, is_other_ticket, get_ticket_owner, ticket_is_open,
                 *, report_owner=None, report=None):
        self.bot = bot
        self.config = config
        self.guard = guard
        self.is_other_ticket = is_other_ticket
        self.get_ticket_owner = get_ticket_owner
        self.ticket_is_open = ticket_is_open
        self.snapshot_due = 0
        self.report_owner = str(report_owner) if report_owner else None
        self.report = report
        self.report_due = 0
        self.cfg = {}
        self.last_pulse = None
        self.alerts = deque(maxlen=200)
        self.delivered = deque(maxlen=500)
        self.bursts = {}
        self.last_alert = {}

    async def call(self, action, **data):
        cfg = self.config
        payload = dict(data, action=action, guild=str(cfg.guild))
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as http:
                async with http.post(cfg.origin + "/bridge", json=payload,
                                     headers={"Authorization": "Bearer " + cfg.key},
                                     allow_redirects=False) as response:
                    if response.status != 200:
                        raise BridgeError(response.status)
                    return await response.json()
        except (ValueError, aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise BridgeError(503) from exc

    def snapshot(self, guild):
        # Existing "other" channels are read-only. Never sync topics, names or message data.
        result = []
        for channel in sorted(guild.text_channels, key=lambda c: c.id, reverse=True):
            if not self.is_other_ticket(channel):
                continue
            owner = self.get_ticket_owner(channel)
            if not SNOWFLAKE.fullmatch(str(owner)):
                continue
            if len(result) == MAX_TICKETS:
                return {"tickets": result, "truncated": True}
            result.append({"id": str(channel.id), "owner": str(owner),
                           "open": bool(self.ticket_is_open(channel, owner))})
        return {"tickets": result, "truncated": False}

    async def deliver(self, guild, item):
        # Discord is at-least-once across restarts. Retry ACK without an extra send in-process.
        key = item["id"]
        if guild.id != self.config.guild:
            raise ValueError("Unexpected server")
        if key in self.delivered:
            return
        dest = item.get("owner")
        if not isinstance(dest, str) or not SNOWFLAKE.fullmatch(dest):
            raise ValueError("Unexpected DM recipient")
        target = guild.get_member(int(dest))
        if not target or target.bot:
            raise ValueError("Current guild member required")
        text = ("お問い合わせに更新があります。サーバー内で `/rsgy` を打ち、やること「自分の問い合わせを見る」で番号を確認して、"
                "「返信を見る」で返信をご覧ください。")
        await target.send(text, allowed_mentions=NO_MENTIONS)
        self.delivered.append(key)

    async def pulse(self, guild):
        now = time.monotonic()
        self.bursts = {key: values for key, values in self.bursts.items() if values[-1] > now - 10}
        self.last_alert = {key: stamp for key, stamp in self.last_alert.items() if stamp > now - 60}
        meta = self.snapshot(guild) if now >= self.snapshot_due else {}
        saved = self.guard.snapshots.get(guild.id) or {}
        result = await self.call("pulse", guard=bool(self.guard.is_enabled(guild.id)),
                                 guardSavedAt=saved.get("saved_at"),
                                 moderateAllowed=self.config.allow_moderation, **meta)
        self.cfg = result["cfg"]
        if self.last_pulse is None:
            log.info("RSGY Control sync connected")
        self.last_pulse = now
        if meta:
            self.snapshot_due = now + 180
        for _ in range(min(10, len(self.alerts))):
            body = self.alerts.popleft()
            try:
                await self.call("alert", body=body)
            except BridgeError:
                self.alerts.appendleft(body)
                raise
        for item in result["queue"][:10]:
            # Drain retired jobs from older Web deployments without sending anything.
            if item.get("owner") == "staff":
                await self.call("ack", id=item["id"])
                continue
            try:
                await self.deliver(guild, item)
            except (ValueError, discord.DiscordException, aiohttp.ClientError, asyncio.TimeoutError) as exc:
                log.warning("RSGY delivery failed (%s): %s", item["id"], type(exc).__name__)
                await self.call("nack", id=item["id"])
            else:
                await self.call("ack", id=item["id"])
        if self.report and self.report_owner and now >= self.report_due and result.get("reportOwner") == self.report_owner:
            self.report_due = now + 60
            try:
                await self.call("order_report", owner=self.report_owner, report=self.report())
            except Exception as exc:
                log.warning("RSGY 集計の同期に失敗しました (%s)", type(exc).__name__)

    @tasks.loop(seconds=POLL_SECONDS)
    async def poll(self):
        if self.bot.is_closed():
            self.poll.stop()
            return
        if not self.bot.is_ready():
            return
        guild = self.bot.get_guild(self.config.guild)
        if guild is None or guild.unavailable:
            return
        try:
            await asyncio.wait_for(self.pulse(guild), timeout=18)
        except BridgeError as exc:
            log.warning("RSGY Control sync failed (status %s)", exc.args[0])
        except Exception as exc:
            # Avoid logging API payloads or exceptions containing credentials.
            log.warning("RSGY sync failed (%s)", type(exc).__name__)

    async def on_rsgy_guard(self, guild_id, actor_id, count):
        if guild_id == self.config.guild:
            self.alerts.append(f"AntiNuke が異常操作を検知 ・ Bot {actor_id} ・ {count} 件")

    async def on_guild_role_update(self, before, after):
        if after.guild.id == self.config.guild and before.permissions != after.permissions:
            self.alerts.append(f"ロール権限の変更 ・ {after.id}")

    async def on_member_update(self, before, after):
        if after.guild.id == self.config.guild and before.roles != after.roles:
            self.alerts.append(f"メンバーのロール変更 ・ {after.id}")

    async def on_message(self, msg):
        if (not msg.guild or msg.guild.id != self.config.guild or msg.author.bot
                or msg.webhook_id or not isinstance(msg.author, discord.Member)
                or msg.author.guild_permissions.manage_messages):
            return
        now = time.monotonic()
        threshold = self.cfg.get("spam")
        if (self.last_pulse is None or now - self.last_pulse > 60
                or type(threshold) is not int or not 1 <= threshold <= 100):
            return
        uid = msg.author.id
        values = self.bursts.setdefault(uid, deque(maxlen=100))
        while values and values[0] <= now - 10:
            values.popleft()
        values.append(now)
        if len(values) < threshold:
            return
        if uid not in self.last_alert or now - self.last_alert[uid] >= 60:
            self.alerts.append(f"連投を検知 ・ {uid} ・ 10秒間に {len(values)} 件")
            self.last_alert[uid] = now
        if (self.config.allow_moderation and self.cfg.get("moderate") is True
                and threshold >= 3 and msg.channel.permissions_for(msg.guild.me).manage_messages):
            try:
                await msg.delete()
            except discord.NotFound:
                pass
            except discord.HTTPException:
                log.warning("Shield could not remove a message")

    async def support(self, interaction, action, *, number=None, **args):
        if interaction.guild_id != self.config.guild:
            await interaction.response.send_message("このサーバーでは利用できません。", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            data = await self.call(action, user=str(interaction.user.id), **args)
            if action in ("mine", "staff_list"):
                rows = [f"#{t['id']} ・ {t['state']}" for t in data[:20]]
                text = "\n".join(rows) or "問い合わせはありません。"
            elif action == "read":
                replies = data["replies"]
                index = number or len(replies)
                if not replies:
                    text = "まだ返信はありません。"
                elif not 1 <= index <= len(replies):
                    text = f"返信番号を 1〜{len(replies)} から選んでください。"
                else:
                    # Redact links to Control even if a staff member pasted one.
                    body = re.sub(re.escape(self.config.origin) + r"\S*", "［運営用リンク］",
                                  replies[index - 1]["body"], flags=re.IGNORECASE)
                    text = f"チケット #{args['id']} ・ 返信 {index}/{len(replies)}\n{body}"
            else:
                text = f"受け付けました。チケット #{data['ref']}"
            # Only staff-authorized API responses get the private Control link.
            if action in ("staff_list", "staff_reply"):
                text += "\n" + self.config.origin + "/platform/#Control"
        except BridgeError as exc:
            text = {403: "この操作は許可されていません。受付状況・権限をご確認ください。",
                    429: "投稿が続いています。少し待ってください。"}.get(
                        exc.args[0], "処理結果を確認できません。時間をおいて再度ご確認ください。")
        await interaction.edit_original_response(content=text, allowed_mentions=NO_MENTIONS)

    # コマンドは /rsgy の1つだけ。サブコマンドにすると一覧に6つ並ぶので、「やること」で選ぶ
    ACTIONS = (("問い合わせる", "open"), ("自分の問い合わせを見る", "mine"), ("返信を見る", "read"),
               ("返信する", "reply"), ("運営用：一覧を見る", "staff_list"), ("運営用：返信する", "staff_reply"))
    NEEDS_ID = ("read", "reply", "staff_reply")
    NEEDS_BODY = ("open", "reply", "staff_reply")

    async def command(self, interaction, action, id=None, body=None, number=None):
        missing = [label for label, value, needed in (("番号", id, action in self.NEEDS_ID),
                                                      ("本文", body, action in self.NEEDS_BODY))
                   if needed and value is None]
        if missing:
            name = dict((value, label) for label, value in self.ACTIONS)[action]
            await interaction.response.send_message(
                f"「{name}」には「{'」と「'.join(missing)}」も入れてください。", ephemeral=True)
            return
        args = {}
        if action in self.NEEDS_ID:
            args["id"] = id
        if action in self.NEEDS_BODY:
            args["body"] = body
        if action == "read":
            args["number"] = number
        await self.support(interaction, action, **args)

    def register(self):
        @app_commands.command(name="rsgy", description="RSGY サポート（問い合わせる・状況を見る・返信を見る・返信する）")
        @app_commands.guild_only()
        @app_commands.rename(action="やること", id="番号", body="本文", number="返信番号")
        @app_commands.describe(
            action="何をするか",
            id="返信を見る・返信するとき：チケット番号（「自分の問い合わせを見る」で出る # のあとの数字）",
            body="問い合わせる・返信するとき：内容。パスワード・認証コードは入力しないでください",
            number="返信を見るとき：前の返信を見たいときだけ。指定しない場合は最新の返信",
        )
        @app_commands.choices(action=[app_commands.Choice(name=label, value=value) for label, value in self.ACTIONS])
        async def rsgy(interaction: discord.Interaction, action: app_commands.Choice[str],
                       id: TicketNumber = None, body: Body = None, number: TicketNumber = None):
            await self.command(interaction, action.value, id, body, number)

        self.bot.tree.add_command(rsgy)
        for handler in (self.on_rsgy_guard, self.on_guild_role_update,
                        self.on_member_update, self.on_message):
            self.bot.add_listener(handler)
        self.poll.start()


def install(bot, guard, is_other_ticket, get_ticket_owner, ticket_is_open, *, report_owner=None, report=None):
    if not os.getenv("BRIDGE_KEY"):
        return
    try:
        config = Settings.load()
    except SettingsError as exc:
        log.error("RSGY Control disabled. Bot側の設定を確認してください。%s", exc)
        return
    Control(bot, config, guard, is_other_ticket, get_ticket_owner, ticket_is_open,
            report_owner=report_owner, report=report).register()
