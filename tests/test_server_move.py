"""サーバーの引っ越し：id-table.txt（前のID → 新しいID）での切り替えと、案内の自動出し。
python -m unittest discover -s tests -v"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_GUILD, NEW_GUILD = 1569061615230386197, 1600000000000000001
# コードに書いてある、本サーバーのロール・チャンネル（引っ越すとIDが変わるもの）
MOVING = {
    1569062644919566336: "オーナー", 1571087140886937672: "従業員", 1575153786266325062: "無言チケット", 1571024474927800362: "購入者",
    1569067475725713609: "実績", 1575153532619726908: "w", 1578417977026420828: "試し",
    1569073024001646782: "認証", 1579605853357604968: "ルール", 1580233035415036045: "招待", 1580235567428534402: "クーポン",
    1584887955661660180: "bsreコード", 1579135877580328980: "チュートリアル", 1569638551321313342: "チケット",
    1570197034903011338: "bs", 1569061995565547550: "ガチバ", 1569067118534721606: "トロ",
}
# 引っ越しても変わらないもの：人・Bot、情報用サーバーのチャンネル、もう消えたロール・チケット
STAYING = {
    1318679308688036023, 1462791798891090084,
    1580160257462767649, 1580162249618759692, 1580162699357200516, 1582297099767259176, 1584889382001975406,
    1569106427065401354, 1577276578088358002, 1581987424085610557, 1581988759044358184,
    1571822760760442930,   # 引っ越し用のBot
}
NEW = {old: 1600000000000001000 + i for i, old in enumerate(MOVING)}

# main.py は読み込むと Bot を起動するので、別のプロセスで、起動だけ止めて読み込む
HEAD = r'''
import asyncio, json, os, sys
os.environ.update(DISCORD_TOKEN="dummy.token.value", PORT="0", VERIFY_SECRET="test", VERIFY_SITE_URL="https://site.test/")
from discord.ext import commands
commands.Bot.run = lambda *a, **k: None
sys.path.insert(0, sys.argv[1])
import discord, main
OLD_GUILD, NEW_GUILD = 1569061615230386197, 1600000000000000001


class Role:
    def __init__(self, i, name, guild=None): self.id, self.name, self.guild = i, name, guild
    @property
    def members(self): return [m for m in self.guild.members.values() if self in m.roles]
class Member:
    bot = False
    def __init__(self, guild, *roles): self.id, self.guild, self.roles = 42, guild, list(roles)
class Message:
    def __init__(self, view):   # Discord から読んだときと同じ部品にする
        self.components = [discord.components._component_factory(c) for c in view.to_components()]
class Channel:
    def __init__(self, i, guild):
        self.id, self.guild, self.name, self.mention = i, guild, str(i), f"<#{i}>"
        self.messages, self.sent, self.closed = [], [], False
    async def history(self, limit):
        if self.closed:
            raise discord.Forbidden(type("R", (), {"status": 403, "reason": "Forbidden"})(), "Missing Access")
        for m in self.messages[-limit:]:
            yield m
    async def send(self, view, files, allowed_mentions):
        self.sent.append({"json": json.dumps(view.to_components(), ensure_ascii=False), "files": [f.filename for f in files],
                          "size": [os.path.getsize(f.fp.name) for f in files], "mentions": allowed_mentions.to_dict()})
        self.messages.append(Message(view))
class Guild:
    def __init__(self, i, name):
        self.id, self.name, self.roles, self.members = i, name, [], {}
        self.channels = {c: Channel(c, self) for c, _, _ in main.AUTO_BOARDS.values()}
    def get_channel(self, i): return self.channels.get(i)
    def get_role(self, i): return next((r for r in self.roles if r.id == i), None)
    def get_member(self, i): return self.members.get(i)
    def join(self, *names):
        self.roles = [Role(self.id + n, name) for n, name in enumerate(["常連", "VIP"], 1)]
        self.members[42] = Member(self, *[r for r in self.roles if r.name in names])
        return self.members[42]


old, new, info = Guild(OLD_GUILD, "RSGY"), Guild(NEW_GUILD, "新しいRSGY"), Guild(3, "情報用")
guilds = [old, info, new]
main.commands.Bot.guilds = property(lambda self: guilds)
main.bot.get_guild = lambda i: next((g for g in guilds if g.id == i), None)
dms = []
async def dm(content, view=None): dms.append(content)
main._dm_body_staff = dm
result = {}
def sent(guild): return {name: guild.channels[c].sent for name, (c, _, _) in main.AUTO_BOARDS.items() if c in guild.channels and guild.channels[c].sent}
def done(): sys.stdout.write("RESULT" + json.dumps(result, ensure_ascii=False) + "\n")   # 1回で書く（別のログが途中に混ざらないように）
'''


def run(script, table=None, **env):
    """main.py を別の場所（ファイルは本物へのリンク）で読み込んで、script を動かす。"""
    with tempfile.TemporaryDirectory() as folder:
        for name in os.listdir(ROOT):
            if name not in ("data", "id-table.txt", "__pycache__", ".git"):
                os.symlink(os.path.join(ROOT, name), os.path.join(folder, name))
        if table is not None:
            with open(os.path.join(folder, "id-table.txt"), "w", encoding="utf-8") as f:
                f.write(table)
        got = subprocess.run([sys.executable, "-c", HEAD + script, folder], capture_output=True, text=True, timeout=120,
                             env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env})
    lines = [line for line in got.stdout.split("\n") if line.startswith("RESULT")]
    assert lines, got.stdout[-1500:] + got.stderr[-2500:]
    return json.loads(lines[-1][len("RESULT"):])


def table():
    """引っ越し用のBotがくれるものと同じ形。"""
    rows = "\n".join(f"{old}\t{NEW[old]}\t{name}" for old, name in MOVING.items())
    return f"前のID\t新しいID\t名前\n\n# サーバー\n{OLD_GUILD}\t{NEW_GUILD}\tRSGY\n\n# ロール\n1569999999999999999\t（なし）\t消えた\n{rows}\n"


IDS = r'''
result = {"home": main.HOME_GUILD_ID, "staff": main.STAFF_ROLES, "extra": main.TICKET_EXTRA_ACCESS_IDS, "test": sorted(main.sales_filter.TEST_ROLE_IDS),
          "exempt": sorted(main.WARN_EXEMPT_ROLE_IDS), "boards": {k: v[0] for k, v in main.AUTO_BOARDS.items()},
          "one": [main.NO_ORDER_ROLE_ID, main.NO_ORDER_NOTICE_CHANNEL_ID, main.JISSEKI_CHANNEL_ID, main.JISSEKI_ROLE_ID, main.WEEKLY_REPORT_CHANNEL_ID],
          "stay": [main.COMMAND_OWNER_ID, main.PAYPAY_BOOST_USER_ID, main.MEMBER_LOG_CHANNEL_ID, main.BSRE_DEVICE_CHANNEL_ID],
          "env": [main.STAFF_CHANNEL_ID, os.environ["GUILD_ID"], os.environ["BSRE_BUYER_ROLE_ID"], os.environ["OTHER"]]}
done()
'''
ENV = {"STAFF_CHANNEL_ID": "1578417977026420828", "GUILD_ID": str(OLD_GUILD), "BSRE_BUYER_ROLE_ID": "1571024474927800362", "OTHER": str(OLD_GUILD)}


class IdTests(unittest.TestCase):
    def check(self, got, guild, new):
        def both(old):   # スタッフなどは、切り替えたあとも、前のサーバーの人にも効く
            return list(dict.fromkeys((new(old), old)))
        self.assertEqual(got["home"], guild)
        self.assertEqual(got["staff"], [*both(1569062644919566336), 1569106427065401354])
        self.assertEqual(got["extra"], both(1571087140886937672))
        self.assertEqual(got["test"], sorted(both(1569062644919566336) + both(1571087140886937672)))
        self.assertEqual(got["exempt"], sorted(both(1571024474927800362)))
        self.assertEqual(got["one"], [new(i) for i in (1575153786266325062, 1575153532619726908, 1569067475725713609,
                                                       1571024474927800362, 1578417977026420828)])
        self.assertEqual(sorted(got["boards"].values()), sorted(new(i) for i in list(MOVING)[7:]))
        self.assertEqual(got["stay"], [1462791798891090084, 1318679308688036023, 1580160257462767649, 1584889382001975406])
        self.assertEqual(got["env"], [new(1578417977026420828), str(guild), str(new(1571024474927800362)), str(OLD_GUILD)])

    def test_without_table_nothing_changes(self):
        self.check(run(IDS, **ENV), OLD_GUILD, lambda i: i)

    def test_table_switches_every_id(self):
        self.check(run(IDS, table(), **ENV), NEW_GUILD, NEW.get)

    def test_wrong_file_is_ignored(self):
        self.check(run(IDS, "1569062644919566336\t1600000000000009999\tちがう表\n", **ENV), OLD_GUILD, lambda i: i)

    def test_every_id_in_the_code_is_sorted_out(self):
        # 本サーバーのIDを書くときは moved(…) か both(…) で囲む。囲まなくてよいものは STAYING に足す
        for name in sorted(f for f in os.listdir(ROOT) if f.endswith(".py")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            for match in re.finditer(r"((?:moved|both)\()?\b(\d{17,20})\b", text):
                wrapped, number = bool(match[1]), int(match[2])
                if number == OLD_GUILD or (name, number) in {("sales_filter.py", i) for i in MOVING}:
                    continue   # サーバーそのもの／main.py がまとめて切り替える
                self.assertTrue(number in MOVING if wrapped else number in STAYING, f"{name}: {number}")

    def test_table_in_the_repository(self):
        with open(os.path.join(ROOT, "id-table.txt"), encoding="utf-8") as f:
            rows = re.findall(r"^(\d{17,20})\t(\d{17,20})\b", f.read(), re.MULTILINE)
        real = {int(old): int(new) for old, new in rows}
        self.assertEqual(len(real), len(rows))
        self.assertEqual(len(set(real.values())), len(rows))
        self.assertFalse(set(real) & set(real.values()))
        self.assertLessEqual({OLD_GUILD, *MOVING}, set(real))
        self.assertFalse(STAYING & set(real))


BOARDS = r'''
async def go():
    home = main.bot.get_guild(main.HOME_GUILD_ID)
    home.channels[main.AUTO_BOARDS["bsre"][0]].closed = True          # 1つだけ、権限がない
    await main.post_missing_boards()
    result["first"], result["dm1"] = sent(home), list(dms); dms.clear()
    home.channels[main.AUTO_BOARDS["bsre"][0]].closed = False
    await main.post_missing_boards()                                  # 次に起動したとき
    result["dm2"], result["count2"] = list(dms), {k: len(v) for k, v in sent(home).items()}; dms.clear()
    home.channels[main.AUTO_BOARDS["招待"][0]].messages.clear()       # 手で消した
    await main.post_missing_boards()
    result["dm3"], result["count3"] = list(dms), {k: len(v) for k, v in sent(home).items()}
    result["other"] = [sent(g) for g in guilds if g is not home]
asyncio.run(go())
done()
'''
SHOWN = r'''
async def go():
    for c, build, files in main.AUTO_BOARDS.values():                 # もう全部出ている
        old.channels[c].messages.append(Message(build(old.id)))
    await main.post_missing_boards()
    old.channels[main.AUTO_BOARDS["招待"][0]].messages.clear()        # そのあと、手で消した
    await main.post_missing_boards()
    result.update(sent=[sent(g) for g in guilds], dms=dms)
asyncio.run(go())
done()
'''
MISSING = r'''
for name in main.AUTO_BOARDS:                                         # 「ルール」のほかは、チャンネルを消してある
    if name != "ルール": new.channels.pop(main.AUTO_BOARDS[name][0])
asyncio.run(main.post_missing_boards())
result["one"] = [list(sent(new)), list(dms)]; dms.clear()
guilds.remove(new)                                                    # Bot が新しいサーバーに入っていない
asyncio.run(main.post_missing_boards())
result.update(sent=[sent(g) for g in guilds], dms=dms)
done()
'''


class BoardTests(unittest.TestCase):
    def test_new_server_gets_every_board(self):
        got = run(BOARDS, table())
        first = got["first"]
        self.assertEqual(set(first), {"認証", "ルール", "招待", "クーポン", "bsreコード", "チュートリアル", "チケットパネル", "ガチバ", "トロ"})
        for name, (board,) in first.items():
            used = set(re.findall(r'attachment://([\w.]+)', board["json"]))
            self.assertEqual(used, set(board["files"]), name)                          # 使う動画・画像と、付けるファイルが同じ
            self.assertTrue(all(0 < size < 10 * 1024 * 1024 for size in board["size"]), name)   # ブーストなしのサーバーでも送れる
            self.assertEqual(board["mentions"], {"parse": []}, name)
            self.assertNotIn(str(OLD_GUILD), board["json"], name)
            self.assertFalse([i for i in MOVING if str(i) in board["json"]], name)     # 前のサーバーのチャンネルを案内しない
        self.assertIn(f"https://discord.com/channels/{NEW_GUILD}/{NEW[1569638551321313342]}", first["ガチバ"][0]["json"])
        self.assertIn("vf:start", first["認証"][0]["json"])
        self.assertIn("tp:menu", first["チケットパネル"][0]["json"])
        # 出せなかった1つは、理由を知らせて、次に起動したときに出す。ほかは2回出さない
        self.assertIn("「新しいRSGY」に、案内を自動で出しました", got["dm1"][0])
        self.assertIn(f"❌ bsre → <#{NEW[1570197034903011338]}>（Bot に、見る・書き込む権限がありません）", got["dm1"][0])
        self.assertEqual(got["dm1"][0].count("✅"), 9)
        self.assertEqual(got["dm2"][0].count("✅"), 1)
        self.assertEqual(got["count2"], {**{name: 1 for name in first}, "bsre": 1})
        # 手で消した案内は、勝手に出し直さない
        self.assertEqual((got["dm3"], got["count3"]), ([], got["count2"]))
        self.assertEqual(got["other"], [{}, {}])

    def test_boards_already_there_are_left_alone(self):
        got = run(SHOWN)
        self.assertEqual(got, {"sent": [{}, {}, {}], "dms": []})

    def test_channel_or_bot_is_missing(self):
        got = run(MISSING, table())
        self.assertEqual(got["one"][0], ["ルール"])
        self.assertIn("チャンネルがないので出していないもの：認証、招待、クーポン、bsreコード、チュートリアル、チケットパネル、bsre、ガチバ、トロ", got["one"][1][0])
        self.assertEqual(got["sent"], [{}, {}])
        self.assertIn("新しいサーバーに入っていません", got["dms"][0])


TWO_SERVERS = r'''
async def go():
    old.join("常連"); moved_in = new.join("常連", "VIP")              # 前と新しいサーバーの両方にいる人
    result["guild"] = main._customer_guild(42).id
    result["tier"] = main.loyalty_tier_of(42)["label"]
    told = []
    async def loyalty_dm(member, tier): told.append(tier["label"])
    main.send_loyalty_dm = loyalty_dm
    # 引っ越し用のBotが、前と同じロールを付け直した → お祝いは送らない
    before = Member(new); after = Member(new, new.roles[0])
    await main.on_loyalty_role_added(before, after)
    result["again"] = list(told)
    # 前のサーバーでは持っていなかったロールを付けた → 送る
    await main.on_loyalty_role_added(Member(new, new.roles[0]), moved_in)
    result["up"] = list(told)
asyncio.run(go())
done()
'''


MOVED = r"""
from types import SimpleNamespace as N
discord.Member = Member                       # スタッフかどうかを、偽物の人でも見られるように
ROLES = {1569062644919566336: "オーナー", 1571087140886937672: "従業員", 1571024474927800362: "購入者", 1575153786266325062: "無言チケット"}
for g in (new, old):
    g.roles = [Role(main.id_in(g.id, main.moved(i)), name, g) for i, name in ROLES.items()]
    g.roles += [Role(g.id + n, name, g) for n, name in enumerate(("常連", "VIP", "bsre購入者"), 1)]
def put(guild, i, *names):
    m = guild.members[i] = Member(guild, *[r for r in guild.roles if r.name in names])
    m.id = i
    return m
def later(value=None):
    async def call(*a, **k): return value
    return call
calls = []
def record(name, *keys):
    async def call(*a, **k): calls.append([name, *[a[i].id for i in keys]])
    return call

async def go():
    # スタッフ・警告を出さない人・罰ロール
    result["staff"] = [main.is_staff(put(g, 50, name)) for g in (new, old) for name in ("オーナー", "従業員", "購入者")]
    result["exempt"] = [main.has_warn_exempt_role(put(g, 51, "購入者")) for g in (new, old)]
    for g in (new, old):
        m = put(g, 52); m.add_roles = later(); m.add_roles = lambda role, reason, g=g: record("罰", 0)(role)
        await main.punish_no_order(g, 52, "test")
    # チケットを見られる人：もう片方のサーバーのロールは、さがしに行かない
    for g in (new, old):
        result.setdefault("access", []).append([t.id for t in await main.ticket_extra_access_targets(g)])
    # 常連・VIP：どちらかで持っていれば効く（強いほう）
    put(old, 60, "VIP"); put(new, 60, "常連"); put(old, 61, "常連"); put(info, 62, "VIP")
    result["tier"] = [(main.loyalty_tier_of(i) or {}).get("label") for i in (60, 61, 62)]
    result["guild"] = [getattr(main._customer_guild(i), "id", None) for i in (60, 61, 62)]
    # bsre購入者へのお知らせ：両方のサーバーの人に、1回ずつ
    put(old, 70, "bsre購入者"); put(new, 70, "bsre購入者"); put(old, 71, "bsre購入者")
    result["buyers"] = [[m.id, m.guild.id] for m in main.bsre_buyers()]
    # 案内のリンクは、出したサーバーのチャンネル
    result["links"] = [[link in json.dumps(main.AUTO_BOARDS["ガチバ"][1](g.id).to_components()) for link in
                        (f"{g.id}/{main.id_in(g.id, main.PRICE_BOARD_TICKET_CHANNEL_ID)}" for g in (new, old))] for g in (new, old)]
    # 招待：前のサーバーから来た人は、招待に数えない
    main.refresh_invite_uses = later({"code": 1})
    main.invite_uses[new.id] = {"code": 0}
    main.invite_store.add_link("code", 999, new.id, 1)
    put(old, 80)
    for i in (80, 81):
        await main.track_invited_member(put(new, i))
    result["invited"] = [main.invite_store.referral_of(i) is not None for i in (80, 81)]
    # リンク禁止：どちらのサーバーでも止める。情報用サーバーでは何もしない
    main.ensure_link_block_rule = record("ルール", 0)
    main.post_link_block_check = later()
    await main.setup_link_block_rule()
    main.handle_link_block_hit = record("止めた", 0)
    for g in (new, old, info):
        g.fetch_automod_rules = later([N(name=main.LINK_BLOCK_RULE_NAME, id=g.id + 9)])
        message = N(guild=g, author=put(g, 90), channel=g.channels[main.AUTO_BOARDS["認証"][0]], content="https://t.me/x", delete=later())
        await main.on_link_block_message(message)
    for g, rule in ((new, new.id + 9), (old, old.id + 9), (old, new.id + 9)):
        await main.on_link_block_automod(N(
            action=N(type=discord.AutoModRuleActionType.block_message), guild=g, guild_id=g.id, rule_id=rule, member=g.members[90],
            channel_id=1, content="x", matched_content="x", matched_keyword="x"))
    # 実績：どちらに書いても数えて、両方の名前の数字を合わせる
    rooms = {i: N(id=i, name="【🏆】実績-10") for i in main.JISSEKI_CHANNEL_IDS}
    for room in rooms.values():
        room.edit = lambda name, reason, room=room: later()(setattr(room, "name", name))
    main.bot.wait_until_ready, main.bot.get_channel = later(), rooms.get
    for n, room in enumerate(rooms.values()):
        post = N(id=n + 1, channel=room, author=put(new, 91), type=discord.MessageType.default)
        if main.jisseki_counted(post): main.jisseki_add(post.id)
    await main._jisseki_rename_loop()
    result["jisseki"] = [room.name for room in rooms.values()]
asyncio.run(go())
result["calls"] = calls
done()
"""
NUKE = r"""
from types import SimpleNamespace as N
import anti_nuke
COPY_BOT = 1571822760760442930
def guard():
    g = anti_nuke.AntiNuke(N(user=N(id=1), get_guild=main.bot.get_guild, dispatch=lambda *a: None), 1)
    g.did = []
    async def save_now(guild, force): g.did.append(["保存", guild.id]); g.snapshots[guild.id] = {"enabled": True}
    async def notify(text): g.did.append(["DM", "新しいRSGY" in text])
    async def handle_attack(guild, actor, count): g.did.append(["荒らし", actor.id])
    g.save_now, g.notify, g.handle_attack = save_now, notify, handle_attack
    return g
anti_nuke._permission_warnings = lambda guild: []
async def go():
    for name, snapshots in {"有効": {OLD_GUILD: {"enabled": True}}, "無効": {OLD_GUILD: {"enabled": False}}, "なし": {},
                            "新しいほうで止めた": {OLD_GUILD: {"enabled": True}, NEW_GUILD: {"enabled": False}}}.items():
        g = guard(); g.snapshots.update(snapshots)
        await g.carry_over(main.RSGY_GUILD_ID, main.HOME_GUILD_ID); await g.carry_over(main.RSGY_GUILD_ID, main.HOME_GUILD_ID)
        result[name] = g.did
    for name, reason in {"コピー": "サーバーの引っ越し", "ほかの操作": None}.items():
        g = guard(); g.snapshots[NEW_GUILD] = {"enabled": True}
        for n in range(8):
            await g.on_audit_log_entry_create(N(guild=new, action=anti_nuke.A.webhook_create, user_id=COPY_BOT, reason=reason,
                                                user=N(id=COPY_BOT, bot=True), target=None, _target_id=n))
        await asyncio.sleep(0)
        result[name] = g.did
asyncio.run(go())
done()
"""


class TwoServersTests(unittest.TestCase):
    """お客様が移り終わるまでは、Bot が前と新しいサーバーの両方にいる。切り替えても、どちらも今までどおり動く。"""

    def test_before_the_switch(self):
        self.assertEqual(run(TWO_SERVERS), {"guild": OLD_GUILD, "tier": "常連", "again": [], "up": ["VIP"]})

    def test_after_the_switch(self):
        self.assertEqual(run(TWO_SERVERS, table()), {"guild": NEW_GUILD, "tier": "VIP", "again": [], "up": ["VIP"]})

    def test_both_servers_keep_working(self):
        got = run(MOVED, table())
        self.assertEqual(got["staff"], [True, True, False] * 2)
        self.assertEqual(got["exempt"], [True, True])
        self.assertEqual(got["access"], [[NEW[1571087140886937672]], [1571087140886937672]])
        self.assertEqual(got["tier"], ["VIP", "常連", None])
        self.assertEqual(got["guild"], [NEW_GUILD, OLD_GUILD, None])
        self.assertEqual(got["buyers"], [[70, NEW_GUILD], [71, OLD_GUILD]])
        self.assertEqual(got["links"], [[True, False], [False, True]])
        self.assertEqual(got["invited"], [False, True])
        self.assertEqual(got["jisseki"], ["【🏆】実績-12"] * 2)
        self.assertEqual(got["calls"], [
            ["罰", NEW[1575153786266325062]], ["罰", 1575153786266325062],
            ["ルール", NEW_GUILD], ["ルール", OLD_GUILD],
            ["止めた", NEW_GUILD], ["止めた", OLD_GUILD],   # 書き込みを見つけたとき
            ["止めた", NEW_GUILD], ["止めた", OLD_GUILD],   # AutoMod が止めたとき
        ])

    def test_nuke_guard_moves_too(self):
        got = run(NUKE, table())
        self.assertEqual(got["有効"], [["保存", NEW_GUILD], ["DM", True]])   # 1回だけ
        for name in ("無効", "なし", "新しいほうで止めた", "コピー"):
            self.assertEqual(got[name], [], name)
        self.assertEqual(got["ほかの操作"], [["荒らし", 1571822760760442930]])


if __name__ == "__main__":
    unittest.main()
