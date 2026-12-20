"""Discord side of the private RSGY Control panel. Install before SupportBot's tree.sync."""
import asyncio
import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Settings:
    origin: str
    key: str
    guild: int
    staff_channel: int
    allow_moderation: bool

    @classmethod
    def load(cls):
        origin = os.environ["ORIGIN"].strip().rstrip("/")
        url = urlsplit(origin)
        if (url.port == 0 or url.scheme != "https" or not url.hostname or url.username is not None
                or url.path or url.query or url.fragment or "\\" in origin
                or re.search(r"\s", origin)):
            raise ValueError("ORIGIN must be an HTTPS origin")
        key = os.environ["BRIDGE_KEY"]
        if len(key) < 32 or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Invalid BRIDGE_KEY")

        def snowflake(name, required=False):
            value = os.getenv(name, "")
            if not value and not required:
                return 0
            if not SNOWFLAKE.fullmatch(value):
                raise ValueError("Invalid " + name)
            return int(value)

        staff = snowflake("RSGY_STAFF_CHANNEL_ID")
        return cls(origin, key, snowflake("GUILD_ID", True), staff,
                   os.getenv("RSGY_ALLOW_MODERATION") == "1")


class BridgeError(Exception):
    pass


class Control:
    def __init__(self, bot, config, guard, is_other_ticket, get_ticket_owner, ticket_is_open):
        self.bot = bot
        self.config = config
        self.guard = guard
        self.is_other_ticket = is_other_ticket
        self.get_ticket_owner = get_ticket_owner
        self.ticket_is_open = ticket_is_open
        self.snapshot_due = 0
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
        if dest == "staff":
            target = guild.get_channel(self.config.staff_channel)
            if not self.config.staff_channel or not isinstance(target, discord.TextChannel):
                raise ValueError("Set a text channel in the configured guild")
            if target.permissions_for(guild.default_role).view_channel:
                raise ValueError("Staff channel must be private")
            # Never forward arbitrary queued text or management links into channels.
            match = re.search(r"#([1-9][0-9]{0,15})\b", str(item.get("body", "")))
            ref = f" #{match[1]}" if match else ""
            text = f"チケット{ref} に更新があります。`/rsgy staff_list` で確認できます。"
        elif isinstance(dest, str) and SNOWFLAKE.fullmatch(dest):
            target = guild.get_member(int(dest))
            if not target or target.bot:
                raise ValueError("Current guild member required")
            text = "お問い合わせに更新があります。サーバー内で `/rsgy mine` で番号を確認し、`/rsgy read` で返信をご覧ください。"
        else:
            raise ValueError("Unexpected destination")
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
            try:
                await self.deliver(guild, item)
            except (ValueError, discord.DiscordException, aiohttp.ClientError, asyncio.TimeoutError) as exc:
                log.warning("RSGY delivery failed (%s): %s", item["id"], type(exc).__name__)
                await self.call("nack", id=item["id"])
            else:
                await self.call("ack", id=item["id"])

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

    def register(self):
        group = app_commands.Group(name="rsgy", description="RSGY サポート", guild_only=True)

        @group.command(name="open", description="新規の問い合わせ。パスワード・認証コードは入力しないでください")
        async def open_ticket(interaction: discord.Interaction, body: Body):
            await self.support(interaction, "open", body=body)

        @group.command(name="mine", description="自分の問い合わせ状況を表示")
        async def mine(interaction: discord.Interaction):
            await self.support(interaction, "mine")

        @group.command(name="read", description="自分のチケットに届いた運営の返信を表示")
        @app_commands.describe(id="チケット番号", number="返信番号。指定しない場合は最新の返信")
        async def read(interaction: discord.Interaction, id: TicketNumber, number: TicketNumber = None):
            await self.support(interaction, "read", id=id, number=number)

        @group.command(name="reply", description="自分のチケットに返信。パスワード・認証コードは入力しないでください")
        async def reply(interaction: discord.Interaction, id: TicketNumber, body: Body):
            await self.support(interaction, "reply", id=id, body=body)

        @group.command(name="staff_list", description="運営用 ・ チケットの一覧を表示")
        async def staff_list(interaction: discord.Interaction):
            await self.support(interaction, "staff_list")

        @group.command(name="staff_reply", description="運営用 ・ チケットに返信")
        async def staff_reply(interaction: discord.Interaction, id: TicketNumber, body: Body):
            await self.support(interaction, "staff_reply", id=id, body=body)

        self.bot.tree.add_command(group)
        for handler in (self.on_rsgy_guard, self.on_guild_role_update,
                        self.on_member_update, self.on_message):
            self.bot.add_listener(handler)
        self.poll.start()


def install(bot, guard, is_other_ticket, get_ticket_owner, ticket_is_open):
    if not os.getenv("BRIDGE_KEY"):
        return
    try:
        config = Settings.load()
    except (KeyError, ValueError):
        log.error("RSGY Control disabled. Check deployment settings.")
        return
    Control(bot, config, guard, is_other_ticket, get_ticket_owner, ticket_is_open).register()
