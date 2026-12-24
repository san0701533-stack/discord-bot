"""Bot が出す画像が、GitHub のアドレスに頼っていないこと（リポジトリを非公開にしても、画像が消えないように）。
python -m unittest discover -s tests -v"""
import glob
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# main.py は読み込むと Bot を起動するので、別のプロセスで、起動だけ止めて読み込む
SCRIPT = r'''
import asyncio, json, os, sys
os.environ.update(DISCORD_TOKEN="dummy.token.value", PORT="0", VERIFY_SECRET="test", VERIFY_SITE_URL="https://site.test/")
os.environ.pop("RSGY_LOGO_URL", None)
from discord.ext import commands
commands.Bot.run = lambda *a, **k: None
sys.path.insert(0, sys.argv[1])
import discord, main


class Role:
    def __init__(self, i, name): self.id, self.name, self.mention = i, name, f"<@&{i}>"
class Guild:
    id = 1; name = "RSGY"; roles = [Role(11, "常連"), Role(12, "VIP")]
    def get_role(self, i): return next((r for r in self.roles if r.id == i), None)
class User:
    id = 42; display_name = "ためし"; roles = []; guild = Guild(); mention = "<@42>"


def media(view):
    out = []
    for item in view.walk_children():
        if isinstance(item, discord.ui.Thumbnail):
            out.append(item.media.url)
        elif isinstance(item, discord.ui.MediaGallery):
            out += [i.media.url for i in item.items]
    return out


BUILD = {
    "invite": (lambda: main.render_invite_board(1), None),
    "coupon_panel": (lambda: main.render_coupon_panel(1), None),
    "coupon_view": (lambda: main.render_coupon_view(User()), None),
    "loyalty": (lambda: main.render_loyalty_board(Guild()), main.loyalty_card_files),
}


async def run():
    result = {"logo": main.RSGY_LOGO_URL, "views": {}}
    for name, (build, files) in BUILD.items():
        sent = []
        async def send(view, attached):
            sent.append({"media": media(view), "files": [f.filename for f in attached],
                         "bytes": [len(f.fp.read()) for f in attached]})
        await main.send_icon_view(send, build, files)
        # Discord がアイコンつきの形を受け取らなかったとき（400）
        tries = []
        async def refuse(view, attached):
            tries.append({"media": media(view), "files": [f.filename for f in attached]})
            if len(tries) == 1:
                raise discord.HTTPException(type("R", (), {"status": 400, "reason": "Bad Request"})(), "x")
        await main.send_icon_view(refuse, build, files)
        # ほかの失敗（Discord の不調など）は、そのまま上に伝える
        other = []
        async def broken(view, attached):
            other.append(1)
            raise discord.HTTPException(type("R", (), {"status": 503, "reason": "x"})(), "x")
        try:
            await main.send_icon_view(broken, build, files)
            raised = False
        except discord.HTTPException:
            raised = True
        result["views"][name] = {"sent": sent, "refused": tries, "other": [len(other), raised]}
    print("RESULT" + json.dumps(result, ensure_ascii=False))

asyncio.run(run())
'''


class NoGithubAddressTests(unittest.TestCase):
    def test_no_image_comes_from_github(self):
        # 動かすときに読むファイルに、GitHub のアドレス（raw.githubusercontent.com/… など）がない
        files = [*glob.glob(os.path.join(ROOT, "*.py")), *glob.glob(os.path.join(ROOT, "verify_site", "*.js")),
                 *glob.glob(os.path.join(ROOT, "verify_site", "*.html"))]
        self.assertTrue(files)
        for path in files:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertIsNone(re.search(r"githubusercontent\.com/|github\.com/san0701533|github\.io/", text), path)

    def test_icons_exist(self):
        with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as f:
            used = set(re.findall(r'_icon_section\((?:[^()]|\([^()]*\))*?"(\w+)",?\s*\)', f.read()))
        self.assertGreaterEqual(len(used), 5)
        for icon in used:
            self.assertTrue(os.path.exists(os.path.join(ROOT, "assets", "icons", f"{icon}.png")), icon)


class ViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([sys.executable, "-c", SCRIPT, ROOT], capture_output=True, text=True, timeout=120)
        lines = [line for line in done.stdout.split("\n") if line.startswith("RESULT")]
        assert lines, done.stderr[-2000:]
        cls.result = json.loads(lines[-1][len("RESULT"):])

    def test_logo_comes_from_the_site(self):
        self.assertEqual(self.result["logo"], "https://site.test/verify/logo.jpg")

    def test_every_icon_is_attached(self):
        want = {"invite": 3, "coupon_panel": 1, "coupon_view": 2, "loyalty": 1}
        for name, got in self.result["views"].items():
            sent = got["sent"]
            self.assertEqual(len(sent), 1, name)
            attached = [u[len("attachment://"):] for u in sent[0]["media"] if u.startswith("attachment://")]
            icons = [a for a in attached if a.startswith("icon_")]
            self.assertEqual(len(icons), want[name], name)
            self.assertEqual(sorted(attached), sorted(sent[0]["files"]), name)      # 使う画像と、付ける画像が同じ
            self.assertTrue(all(size > 0 for size in sent[0]["bytes"]), name)
            # ほかの画像は、認証のサイトのロゴだけ
            other = [u for u in sent[0]["media"] if not u.startswith("attachment://")]
            self.assertEqual(other, ["https://site.test/verify/logo.jpg"], name)

    def test_sends_again_without_icons_when_discord_refuses(self):
        for name, got in self.result["views"].items():
            first, second = got["refused"]
            self.assertTrue(any(f.startswith("icon_") for f in first["files"]), name)
            self.assertFalse(any("icon_" in u for u in second["media"]), name)       # 2回目は、アイコンなし
            self.assertFalse(any(f.startswith("icon_") for f in second["files"]), name)
            self.assertEqual([f for f in first["files"] if not f.startswith("icon_")], second["files"], name)   # ほかのファイルは付けたまま

    def test_other_errors_are_not_retried(self):
        for name, got in self.result["views"].items():
            self.assertEqual(got["other"], [1, True], name)


if __name__ == "__main__":
    unittest.main()
