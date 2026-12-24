"""bsre のマイページ：印（bsre_page.py）と、サイト（verify_site/server.js）を本当に動かしての確かめ。

サイトの確かめは Node.js が入っているときだけ動く（手元のパソコンの中だけで動かす。外には出ない）。
"""
import base64
import hashlib
import http.client
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest

import bsre_page
import bsre_settings
import verify_web

SECRET = b"test-secret-for-site"
BOT_KEY = b"only-the-bot-knows-this"
USER = 1462791798891090084
NOW = 1_800_000_000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# テスト用の設定の表（本物の値は、このリポジトリにはない。オーナーが Discord から Bot に入れる）
FAKE_TABLE = {"name": "ためしの表", "where": "", "groups": [{"name": "まとまり", "rows": [["項目", "ためしの値"], ["スイッチ", True]]}]}
FAKE_SETS = {"dodge_weak": FAKE_TABLE, "dodge_strong": FAKE_TABLE}


class TokenTests(unittest.TestCase):
    def test_job_from_the_link_owner_is_accepted(self):
        expires = NOW + bsre_page.SESSION_TTL
        job = {"user_id": str(USER), "exp": expires, "proof": bsre_page.proof(BOT_KEY, USER, expires)}
        self.assertEqual(bsre_page.job_user(BOT_KEY, job, now=NOW), USER)

    def test_job_for_another_user_is_refused(self):
        expires = NOW + bsre_page.SESSION_TTL
        proof = bsre_page.proof(BOT_KEY, USER, expires)
        self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": str(USER + 1), "exp": expires, "proof": proof}, now=NOW))
        # 期限だけ先にのばしても通らない
        self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": str(USER), "exp": expires + 1, "proof": proof}, now=NOW))

    def test_expired_or_broken_job_is_refused(self):
        expires = NOW - 1
        proof = bsre_page.proof(BOT_KEY, USER, expires)
        self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": str(USER), "exp": expires, "proof": proof}, now=NOW))
        for job in (None, [], {}, {"user_id": "x", "exp": NOW + 9, "proof": "a"}, {"user_id": USER, "exp": NOW + 9},
                    {"user_id": USER, "exp": NOW + 9, "proof": "あ"}, {"user_id": -5, "exp": NOW + 9, "proof": ""}):
            self.assertIsNone(bsre_page.job_user(BOT_KEY, job, now=NOW))

    def test_site_key_alone_cannot_make_a_proof(self):
        # サイトと同じ鍵（SECRET）を知っていても、Bot の鍵がなければ、問い合わせの印は作れない
        expires = NOW + 100
        forged = bsre_page.proof(SECRET, USER, expires)
        self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": USER, "exp": expires, "proof": forged}, now=NOW))

    def test_link_token_holds_who_and_when(self):
        token = bsre_page.make_link_token(SECRET, BOT_KEY, USER, now=NOW)
        body = token.split(".")[0]
        user_id, link_expires, session_expires, proof = json.loads(verify_web._unb64(body))
        self.assertEqual((user_id, link_expires, session_expires), (str(USER), NOW + 15 * 60, NOW + 30 * 24 * 60 * 60))
        self.assertEqual(bsre_page.job_user(BOT_KEY, {"user_id": user_id, "exp": session_expires, "proof": proof}, now=NOW), USER)
        self.assertLess(len(f"https://rsgy-cgv19.puratya.com/bsre?t={token}"), 512)      # Discord のリンクボタンに入る長さ

    def test_link_token_is_not_a_verify_token(self):
        # マイページのリンクでは認証できない
        self.assertIsNone(verify_web.token_info(SECRET, bsre_page.make_link_token(SECRET, BOT_KEY, USER, now=NOW), now=NOW))


class RenewTests(unittest.TestCase):
    """見られる期限は、ページを開くたびにのびる（使い続けている人は切れない）。"""
    DAY = 24 * 60 * 60

    def test_fresh_session_is_left_alone(self):
        # さっき開いたばかり（まだ1日たっていない）なら、のばさない
        self.assertIsNone(bsre_page.renewed_session(BOT_KEY, USER, NOW + 30 * self.DAY, now=NOW))
        self.assertIsNone(bsre_page.renewed_session(BOT_KEY, USER, NOW + 29 * self.DAY + 60, now=NOW))

    def test_older_session_gets_thirty_more_days(self):
        for left in (29 * self.DAY - 1, 10 * self.DAY, 60):          # 1日より前に開いた・もうすぐ切れる
            got = bsre_page.renewed_session(BOT_KEY, USER, NOW + left, now=NOW)
            self.assertEqual(got["exp"], NOW + 30 * self.DAY)
            # のばした分は、その人のものとして Bot が受け付ける
            self.assertEqual(bsre_page.job_user(BOT_KEY, {"user_id": str(USER), **got}, now=NOW + 29 * self.DAY), USER)
            self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": str(USER + 1), **got}, now=NOW))

    def test_someone_who_keeps_opening_never_runs_out(self):
        # 20日おきに開く人：ずっと使える。31日あけた人：切れる（Discord の「マイページ」からもう一度）
        expires, now = NOW + 30 * self.DAY, NOW
        for _ in range(12):
            now += 20 * self.DAY
            self.assertEqual(bsre_page.job_user(BOT_KEY, {"user_id": USER, "exp": expires, "proof": bsre_page.proof(BOT_KEY, USER, expires)}, now=now), USER)
            expires = bsre_page.renewed_session(BOT_KEY, USER, expires, now=now)["exp"]
        now += 31 * self.DAY
        self.assertIsNone(bsre_page.job_user(BOT_KEY, {"user_id": USER, "exp": expires, "proof": bsre_page.proof(BOT_KEY, USER, expires)}, now=now))


class PayloadTests(unittest.TestCase):
    def payload(self, period, until=NOW + 86400, activated=True, device="iPhone 17", **more):
        return bsre_page.status_payload(period, until, activated, device, price=8000, guide_price=2000, term="1ヶ月", now=NOW, **more)

    def test_active(self):
        got = self.payload("ok", name="りな", renewal="link_sent")
        self.assertEqual(got, {"status": "ok", "name": "りな", "period": "ok", "now": NOW, "until": NOW + 86400,
                               "activated": True, "device": "iPhone 17", "renewal": "link_sent",
                               "price": 8000, "guide_price": 2000, "term": "1ヶ月",
                               "guide_free": False, "guide_word": ""})

    def test_guide_already_paid_for(self):
        # 入れ方の案内を一度払ってある人：ページは「案内も付ける」を出さない（言葉は、チケットで送ってもらうもの）
        got = self.payload("ok", guide_free=True, guide_word="bsre 入れ直し")
        self.assertEqual((got["guide_free"], got["guide_word"]), (True, "bsre 入れ直し"))

    def test_frozen_shows_no_date_and_asks_for_the_code(self):
        got = self.payload("frozen")
        self.assertIsNone(got["until"])
        self.assertFalse(got["activated"])
        self.assertIsNone(got["device"])

    def test_forever_shows_no_date(self):
        self.assertIsNone(self.payload("forever", until=None)["until"])

    def test_expired_keeps_the_date(self):
        self.assertEqual(self.payload("end", until=NOW - 5)["until"], NOW - 5)

    def test_unknown_renewal_state_is_dropped(self):
        self.assertIsNone(self.payload("ok", renewal="done")["renewal"])
        self.assertEqual(self.payload("ok", renewal="paid")["renewal"], "paid")

    def test_no_device_name_when_not_activated(self):
        self.assertIsNone(self.payload("ok", activated=False, device="iPhone 17")["device"])


def load_build():
    spec = importlib.util.spec_from_file_location("bsre_site_build", os.path.join(ROOT, "tools", "bsre_site", "build.py"))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    return build


class BuildTests(unittest.TestCase):
    def test_live_page_is_built_from_the_sources(self):
        # tools/bsre_site の元のファイルを直したら、build.py で verify_site/bsre.html を作り直す
        build = load_build()
        with open(os.path.join(ROOT, "verify_site", "bsre.html"), encoding="utf-8") as f:
            self.assertEqual(f.read(), build.build(True), "python3 tools/bsre_site/build.py で作り直してください")
        sample = build.build(False)
        self.assertIn("const LIVE = false", sample)
        self.assertIn("見本用のメモ", sample)

    def test_paid_settings_are_in_no_page(self):
        # 売り物の設定の表は、買った人に Bot が返すだけ。だれでも開けるページ（本番・見本）には入れない
        # （本物の値は、このリポジトリにもない。オーナーが Discord から Bot に入れる）
        build = load_build()
        live, sample = build.build(True), build.build(False)
        self.assertIn("configs: null", live)
        self.assertNotIn('"groups":', live)                 # 本番のページには、表そのものが入っていない
        self.assertNotIn('"rows":', live)
        self.assertIn('"groups":', sample)                  # （見本には、見本の表が入っている）
        self.assertNotIn("/*CONFIGS*/", live + sample)
        # 売っているものの名前・値段は、見本には出す（本番は Bot の答えで出すので、ページには入れない）
        for plan in bsre_settings.PLANS:
            self.assertIn(plan["name"], sample)
            self.assertNotIn(plan["name"], live)
        # 見本の表の値は「見本」だけ
        self.assertEqual(build.sample_values(), {"見本"})
        self.assertIn('["確率","見本"]', sample)

    def test_page_would_not_be_built_with_a_real_value_in_it(self):
        build = load_build()
        real = bsre_settings.sample_state
        try:        # まちがえて、見本に本物の表を入れてしまったら、作るときに止まる
            bsre_settings.sample_state = lambda: bsre_settings.state({"dodge_strong": FAKE_TABLE}, ["strong"])
            with self.assertRaises(AssertionError):
                build.build(False)
        finally:
            bsre_settings.sample_state = real
        build.build(False)


class FeatureTests(unittest.TestCase):
    """機能のページ：features.json の一覧が、そのままページに入る。"""

    @classmethod
    def setUpClass(cls):
        cls.build = load_build()
        with open(os.path.join(ROOT, "tools", "bsre_site", "features.json"), encoding="utf-8") as f:
            cls.data = json.load(f)
        cls.html = cls.build.features_html()

    def test_list_is_complete_and_well_formed(self):
        cats, grouped, total, asof = self.build.load_features()
        feats = self.data["features"]
        self.assertEqual(total, len(feats))
        self.assertGreaterEqual(total, 40)                                  # 一覧をまちがって消したら気づけるように
        self.assertEqual(sum(len(v) for v in grouped.values()), total)      # どの機能も、どれか1つの種類に入る
        self.assertEqual([key for key, _ in cats], list(grouped))
        for f in feats:
            self.assertTrue(f["ja"].endswith("。"), f["name"])               # 説明は「です・ます」の文
            self.assertNotRegex(f["ja"], "タップ|クリック", f["name"])        # 動作は「押す」

    def test_every_feature_is_on_the_page(self):
        page = self.html
        self.assertEqual(page.count('class="fr"'), len(self.data["features"]))
        self.assertIn(f'<b class="n">{len(self.data["features"])}</b>', page)
        numbers = re.findall(r'<span class="no" aria-hidden="true">(\d+)</span>', page)
        self.assertEqual(numbers, [f"{n:02d}" for n in range(1, len(numbers) + 1)])      # 番号は上から順
        for f in self.data["features"]:
            self.assertIn(f"<h4>{f['name']}</h4><p>{f['ja']}</p>", page)
        for key, label in self.data["categories"]:
            self.assertEqual(page.count(f'data-cat="{key}"'), 2, key)        # バーのボタンと、一覧のまとまり
            self.assertIn(f'<span class="e">{key}</span><span class="j">{label}</span>', page)
        # 見本にも本番にも、同じ一覧が入る
        self.assertIn(page, self.build.build(True))
        self.assertIn(page, self.build.build(False))

    def test_supplier_is_named_nowhere_in_the_page(self):
        # 仕入れ先の名前は、ページの見える所にも、中（スクリプトの中の名前）にも入れない
        for sample in (False, True):
            self.assertNotRegex(self.build.build(sample).lower(), "regear|telegram", sample)

    def test_only_what_customers_should_see(self):
        page = self.html
        for f in self.data["features"]:
            self.assertNotIn(f["en"], page, f["name"])                       # 元の英語の説明は出さない
        self.assertNotRegex(page, r">(VIDEO|PICTURE)<")                      # 動画・写真の印は出さない（ページに動画・写真がないので）
        self.assertNotRegex(page.lower(), "regear|telegram|t\\.me")         # 仕入れ先の名前は出さない
        self.assertNotIn(self.data["note"], self.build.build(True))
        self.assertIn('<span class="risk">RISKY<small>リスクあり</small></span>', page)    # リスクのある機能には、日本語でも印を付ける
        self.assertNotIn("<script", page)

    def test_broken_list_stops_the_build(self):
        build, real = self.build, self.build.HERE
        for change in (lambda d: d["features"].append(dict(d["features"][0])),                      # 同じ名前が2つ
                       lambda d: d["features"][0].update(tags=["NOWHERE"]),                           # 知らない種類
                       lambda d: d["features"][0].update(ja=" "),                                     # 説明がない
                       lambda d: d["categories"].append(["EMPTY", "からっぽ"])):                       # 機能が1つもない種類
            with tempfile.TemporaryDirectory() as folder:
                for name in os.listdir(real):
                    if os.path.isfile(os.path.join(real, name)):
                        shutil.copy(os.path.join(real, name), folder)
                data = json.loads(json.dumps(self.data))
                change(data)
                with open(os.path.join(folder, "features.json"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
                build.HERE = type(real)(folder)
                try:
                    with self.assertRaises(AssertionError):
                        build.features_html()
                finally:
                    build.HERE = real


class Site:
    """verify_site/server.js を、空いているポートで動かす（folder を渡すと、そのフォルダのコピーで動かす）。"""

    def __init__(self, folder=None):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {**os.environ, "PORT": str(self.port), "VERIFY_SECRET": SECRET.decode()}
        self.process = subprocess.Popen(["node", os.path.join(folder or os.path.join(ROOT, "verify_site"), "server.js")], env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                if self.call("GET", "/")[0] == 200:
                    return
            except OSError:
                time.sleep(0.05)
        self.stop()
        raise RuntimeError("サイトが起動しませんでした")

    def stop(self):
        self.process.terminate()
        self.process.wait(timeout=5)

    def call(self, method, path, body=None, headers=None, timeout=40):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            data = None if body is None else json.dumps(body).encode()
            conn.request(method, path, body=data, headers={**({"Content-Type": "application/json"} if data else {}), **(headers or {})})
            resp = conn.getresponse()
            return resp.status, dict(resp.getheaders()), resp.read()
        finally:
            conn.close()

    def login(self, user=USER, **kwargs):
        """リンクを開いて、サイトがブラウザにおぼえさせる印（クッキー）をもらう。もらえなければ None。"""
        status, headers, _ = self.call("GET", f"/bsre?t={bsre_page.make_link_token(SECRET, BOT_KEY, user, **kwargs)}")
        assert (status, headers["Location"]) == (302, "/bsre"), (status, headers)
        return headers.get("Set-Cookie")

    def cookie(self, user=USER):
        return {"Cookie": self.login(user).split(";")[0]}


BOT = {"X-Verify-Key": SECRET.decode()}
needs_node = unittest.skipUnless(shutil.which("node"), "Node.js がないので、サイトの確かめは飛ばします")


@needs_node
class SiteTests(unittest.TestCase):
    """verify_site/server.js を本当に動かして、リンク → クッキー → Bot への問い合わせ、を通しで確かめる。"""

    @classmethod
    def setUpClass(cls):
        cls.site = Site()
        cls.call, cls.login, cls.cookie = cls.site.call, cls.site.login, cls.site.cookie

    @classmethod
    def tearDownClass(cls):
        cls.site.stop()

    def get(self, path, headers=None):
        return self.call("GET", path, headers=headers)

    def bot_answers(self, answer):
        """にせの Bot：問い合わせを1件取りに行って、answer（問い合わせを受け取って答えを返す関数）で答える。受け取った問い合わせを返す。"""
        seen = []

        def run():
            _, _, raw = self.call("GET", "/api/bsre/jobs", headers=BOT)
            for job in json.loads(raw)["jobs"]:
                seen.append(job)
                self.call("POST", "/api/bsre/result", {"id": job["id"], "data": answer(job)}, BOT)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        time.sleep(0.2)         # Bot が待っている所に、ページからの問い合わせが来る
        return seen, thread

    def test_page_is_served_with_a_script_rule(self):
        status, headers, raw = self.get("/bsre")
        self.assertEqual(status, 200)
        html = raw.decode()
        script = re.search(r"<script>([\s\S]*?)</script>", html).group(1)
        want = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{want}'", headers["Content-Security-Policy"])
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Page-Version"], hashlib.sha256(raw).hexdigest()[:8])
        self.assertIn("const LIVE = true", html)
        self.assertNotIn("見本用のメモ", html)

    def test_link_gives_a_cookie_and_hides_the_token(self):
        cookie = self.login()
        self.assertTrue(cookie.startswith("__Host-bsre_s="))     # ほかのサイトからは入れられない名前
        for word in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/;"):
            self.assertIn(word, cookie)
        self.assertNotIn("Domain", cookie)
        age = int(re.search(r"Max-Age=(\d+)", cookie).group(1))
        self.assertTrue(bsre_page.SESSION_TTL - 60 < age <= bsre_page.SESSION_TTL)       # 30日

    def test_bad_links_give_no_cookie(self):
        self.assertIsNone(self.login(now=time.time() - 16 * 60))                       # 15分をすぎたリンク
        good = bsre_page.make_link_token(SECRET, BOT_KEY, USER)
        body, sig = good.split(".")
        other = bsre_page.make_link_token(SECRET, BOT_KEY, USER + 1).split(".")[0]
        wrong_key = bsre_page.make_link_token(b"someone-else", BOT_KEY, USER)
        verify = verify_web.make_token(SECRET, USER, 1)                                 # 認証のリンクでは開けない
        for token in (f"{other}.{sig}", body, f"{body}.", "x.y", wrong_key, verify, "a" * 700):
            status, headers, _ = self.get(f"/bsre?t={token}")
            self.assertEqual(status, 302)
            self.assertNotIn("Set-Cookie", headers)

    def test_api_needs_the_cookie(self):
        self.assertEqual(self.get("/bsre/api/me")[0], 401)
        token = bsre_page.make_link_token(SECRET, BOT_KEY, USER)
        for value in (token, "x.y", ""):       # リンクの印そのものは、クッキーとしては使えない
            status, _, raw = self.get("/bsre/api/me", {"Cookie": f"__Host-bsre_s={value}"})
            self.assertEqual((status, json.loads(raw)), (401, {"status": "login"}))
        status, _, _ = self.call("POST", "/bsre/api/extend", {"url": "https://pay.paypay.ne.jp/abc"}, {"X-Bsre": "1"})
        self.assertEqual(status, 401)

    def test_me_goes_to_the_bot_with_a_proof_only_the_bot_can_check(self):
        cookie = self.cookie(USER + 7)
        # ユーザーIDは、数字のままだと JavaScript で下の桁がずれるので、いつも文字で受け渡しする
        seen, thread = self.bot_answers(lambda job: {"status": "ok", "name": "お客様", "who": str(bsre_page.job_user(BOT_KEY, job))})
        status, _, raw = self.get("/bsre/api/me", {**cookie, "Sec-Fetch-Site": "same-origin"})
        thread.join(5)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), {"status": "ok", "name": "お客様", "who": str(USER + 7)})
        self.assertEqual(seen[0]["kind"], "me")
        self.assertEqual(seen[0]["user_id"], str(USER + 7))
        # すぐあとにもう一度聞いても、Bot には聞き直さない（少しの間おぼえている）
        status, _, raw = self.get("/bsre/api/me", cookie)
        self.assertEqual((status, json.loads(raw)["who"]), (200, str(USER + 7)))

    def test_bot_can_extend_the_session(self):
        # ページを開くたびに、Bot が「見られる期限」をのばす：サイトはクッキーを付け直して、ページには渡さない
        user, short = USER + 11, 5 * 24 * 3600
        first = self.login(user, session_ttl=short).split(";")[0]                 # あと5日で切れる
        new_exp = int(time.time()) + bsre_page.SESSION_TTL
        fresh = {"exp": new_exp, "proof": bsre_page.proof(BOT_KEY, user, new_exp)}
        seen, thread = self.bot_answers(lambda job: {"status": "ok", "name": "お客様", "session": fresh})
        status, headers, raw = self.get("/bsre/api/me", {"Cookie": first})
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "ok", "name": "お客様"}))
        self.assertLess(seen[0]["exp"], time.time() + short + 5)
        cookie = headers["Set-Cookie"]
        self.assertTrue(cookie.startswith("__Host-bsre_s=") and "HttpOnly" in cookie and "Secure" in cookie)
        age = int(re.search(r"Max-Age=(\d+)", cookie).group(1))
        self.assertTrue(bsre_page.SESSION_TTL - 60 < age <= bsre_page.SESSION_TTL)
        # すぐあとの分（サイトがおぼえている答え）には、付け直しはない
        self.assertNotIn("Set-Cookie", self.get("/bsre/api/me", {"Cookie": first})[1])
        # 新しいクッキーで聞くと、Bot には新しい期限と印が届く
        seen, thread = self.bot_answers(lambda job: {"status": "ok"})
        self.call("POST", "/bsre/api/extend", {"url": "https://pay.paypay.ne.jp/abc"}, {"Cookie": cookie.split(";")[0], "X-Bsre": "1"})
        thread.join(5)
        self.assertEqual((seen[0]["exp"], bsre_page.job_user(BOT_KEY, seen[0])), (new_exp, user))

    def test_broken_extension_from_the_bot_is_dropped(self):
        user = USER + 12
        cookie = self.cookie(user)
        past = int(time.time()) - 10
        for n, bad in enumerate(({"exp": past, "proof": "x"}, {"exp": "soon", "proof": "x"}, {"exp": int(time.time()) + 99}, "yes", ["a"], {"exp": 1e30, "proof": "x"})):
            seen, thread = self.bot_answers(lambda job, bad=bad: {"status": "busy", "session": bad})       # busy は、サイトがおぼえない答え
            status, headers, raw = self.get("/bsre/api/me", cookie)
            thread.join(5)
            self.assertEqual((status, json.loads(raw)), (200, {"status": "busy"}), n)
            self.assertNotIn("Set-Cookie", headers, n)
        # 延長の答えに付いていても、使わない（期限をのばすのは「今の状態」を聞いたときだけ）
        new_exp = int(time.time()) + 1000
        _, thread = self.bot_answers(lambda job: {"status": "ok", "session": {"exp": new_exp, "proof": bsre_page.proof(BOT_KEY, user, new_exp)}})
        status, headers, raw = self.call("POST", "/bsre/api/extend", {"url": "https://pay.paypay.ne.jp/abc"}, {**cookie, "X-Bsre": "1"})
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "ok"}))
        self.assertNotIn("Set-Cookie", headers)

    def test_only_our_page_may_call(self):
        cookie = self.cookie(USER + 8)
        self.assertEqual(self.call("POST", "/bsre/api/extend", {"url": "https://pay.paypay.ne.jp/abc"}, cookie)[0], 403)        # 目印のヘッダーなし
        for site in ("cross-site", "same-site", "none"):       # ほかのサイト・同じ会社の別のサイトから
            self.assertEqual(self.call("POST", "/bsre/api/extend", {"url": "https://pay.paypay.ne.jp/abc"}, {**cookie, "X-Bsre": "1", "Sec-Fetch-Site": site})[0], 403)
            self.assertEqual(self.get("/bsre/api/me", {**cookie, "Sec-Fetch-Site": site})[0], 403)

    def test_extend_reaches_the_bot(self):
        cookie = {**self.cookie(USER + 9), "X-Bsre": "1", "Sec-Fetch-Site": "same-origin"}
        seen, thread = self.bot_answers(lambda job: {"status": "ok", "amount": 13000})
        status, _, raw = self.call("POST", "/bsre/api/extend", {"guide": True, "url": "  https://pay.paypay.ne.jp/abc  ", "amount": 1}, cookie)
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "ok", "amount": 13000}))
        self.assertEqual((seen[0]["kind"], seen[0]["guide"], seen[0]["url"]), ("extend", True, "https://pay.paypay.ne.jp/abc"))
        self.assertEqual(bsre_page.job_user(BOT_KEY, seen[0]), USER + 9)
        self.assertNotIn("amount", seen[0])          # 金額は Bot が決める（ページからは受け取らない）

    def test_config_reaches_the_bot(self):
        # 設定の申し込み：どれを買うか（plan）とリンクだけが Bot に届く。値段・買ったことにする印は、ページからは受け取らない
        cookie = {**self.cookie(USER + 14), "X-Bsre": "1", "Sec-Fetch-Site": "same-origin"}
        seen, thread = self.bot_answers(lambda job: {"status": "ok", "amount": 3500, "name": "最強避け設定"})
        status, _, raw = self.call("POST", "/bsre/api/config",
                                   {"plan": "strong", "url": "  https://pay.paypay.ne.jp/abc  ", "amount": 1, "status": "paid", "owned": True}, cookie)
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "ok", "amount": 3500, "name": "最強避け設定"}))
        self.assertEqual((seen[0]["kind"], seen[0]["plan"], seen[0]["url"]), ("config", "strong", "https://pay.paypay.ne.jp/abc"))
        self.assertEqual(bsre_page.job_user(BOT_KEY, seen[0]), USER + 14)
        for key in ("amount", "status", "owned", "guide"):
            self.assertNotIn(key, seen[0])
        # 形のおかしい plan は、文字にして短くしてから渡す（Bot が「そんな設定はない」と答える）
        seen, thread = self.bot_answers(lambda job: {"status": "bad_plan"})
        self.call("POST", "/bsre/api/config", {"plan": {"a": "x" * 500}, "url": 5}, cookie)
        thread.join(5)
        self.assertTrue(isinstance(seen[0]["plan"], str) and len(seen[0]["plan"]) <= 40)
        self.assertEqual(seen[0]["url"], "5")

    def test_config_needs_the_cookie_and_our_page(self):
        body = {"plan": "weak", "url": "https://pay.paypay.ne.jp/abc"}
        self.assertEqual(self.call("POST", "/bsre/api/config", body, {"X-Bsre": "1"})[0], 401)               # 印がない
        cookie = self.cookie(USER + 15)
        self.assertEqual(self.call("POST", "/bsre/api/config", body, cookie)[0], 403)                        # ページの目印がない
        self.assertEqual(self.call("POST", "/bsre/api/config", body, {**cookie, "X-Bsre": "1", "Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.call("GET", "/bsre/api/config", headers=cookie)[0], 404)                       # 送るだけの入口

    def test_bought_settings_come_only_through_the_bot(self):
        # 買った設定の表は、Bot が「今の状態」の答えに入れたときだけ、その人のページに届く
        mine = bsre_settings.state(FAKE_SETS, ["weak"])
        cookie = self.cookie(USER + 16)
        seen, thread = self.bot_answers(lambda job: {"status": "ok", "name": "a", "configs": mine})
        status, _, raw = self.get("/bsre/api/me", cookie)
        thread.join(5)
        got = json.loads(raw)
        self.assertEqual((status, got["configs"]["content"]), (200, json.loads(json.dumps(mine["content"]))))
        self.assertEqual(seen[0]["kind"], "me")
        # ほかの人が聞いても、その人の分として Bot に聞き直す（前の人の答えを使い回さない）
        other = self.cookie(USER + 17)
        seen, thread = self.bot_answers(lambda job: {"status": "none", "name": "b", "configs": bsre_settings.state(FAKE_SETS, [])})
        status, _, raw = self.get("/bsre/api/me", other)
        thread.join(5)
        self.assertEqual(bsre_page.job_user(BOT_KEY, seen[0]), USER + 17)
        self.assertEqual(json.loads(raw)["configs"]["content"], {})
        self.assertNotIn("ためしの値", raw.decode())

    def test_waiting_state_is_asked_again_every_time(self):
        # 確認を待っている申し込みがあるあいだは、サイトは答えをおぼえない（確認されたら、次に聞いたときすぐ変わるように）
        cookie = self.cookie(USER + 18)
        waiting = bsre_settings.state(FAKE_SETS, [], "weak")
        for answer in ({"status": "ok", "configs": waiting}, {"status": "ok", "configs": bsre_settings.state(FAKE_SETS, ["weak"])}):
            seen, thread = self.bot_answers(lambda job, answer=answer: answer)
            status, _, raw = self.get("/bsre/api/me", cookie)
            thread.join(5)
            self.assertEqual((status, len(seen), json.loads(raw)["configs"]["pending"]), (200, 1, answer["configs"]["pending"]))
        # 待っているものがなくなったら、少しのあいだ（10秒）おぼえる：続けて聞いても、Bot には届かない
        status, _, raw = self.get("/bsre/api/me", cookie)
        self.assertEqual((status, list(json.loads(raw)["configs"]["content"])), (200, ["dodge_weak"]))
        # 延長の確認を待っているあいだも、おぼえない
        other = self.cookie(USER + 19)
        for _ in range(2):
            seen, thread = self.bot_answers(lambda job: {"status": "ok", "renewal": "link_sent"})
            self.assertEqual(self.get("/bsre/api/me", other)[0], 200)
            thread.join(5)
            self.assertEqual(len(seen), 1)

    def test_settings_state_alone_can_be_asked(self):
        # お支払いの確認を待っているあいだ、ページが少しおきに聞く軽い入口。毎回 Bot に聞く（おぼえない）
        cookie = self.cookie(USER + 20)
        for pending in ("weak", None):
            seen, thread = self.bot_answers(lambda job, pending=pending: {"status": "ok", "configs": bsre_settings.state(FAKE_SETS, [], pending)})
            status, headers, raw = self.get("/bsre/api/configs", cookie)
            thread.join(5)
            self.assertEqual((status, seen[0]["kind"], json.loads(raw)["configs"]["pending"]), (200, "configs", pending))
            self.assertEqual(bsre_page.job_user(BOT_KEY, seen[0]), USER + 20)
            self.assertNotIn("Set-Cookie", headers)
        self.assertEqual(self.get("/bsre/api/configs")[0], 401)                                   # 印がない
        self.assertEqual(self.get("/bsre/api/configs", {**cookie, "Sec-Fetch-Site": "cross-site"})[0], 403)

    def test_code_cannot_be_sent_from_the_web(self):
        # コードの有効化は Discord だけ（りなの決め）。マイページを開ける人でも、サイトからはコードを送れない
        cookie = {**self.cookie(USER + 13), "X-Bsre": "1", "Sec-Fetch-Site": "same-origin"}
        for path in ("/bsre/api/activate", "/bsre/api/activate/", "/bsre/api/code", "/bsre/api/recode"):
            for body in ({"code": "ABCD"}, {"code": "https://t.me/x?start=YWN0OkFCQ0Q"}):
                self.assertEqual(self.call("POST", path, body, cookie)[0], 404, path)
        # 延長の入口にコードを混ぜても、Bot には延長の申し込みとしてだけ届く（コードは渡さない）
        seen, thread = self.bot_answers(lambda job: {"status": "bad_url"})
        self.call("POST", "/bsre/api/extend", {"url": "x", "code": "ABCD", "kind": "activate"}, cookie)
        thread.join(5)
        self.assertEqual([job["kind"] for job in seen], ["extend"])      # 上の404の分は、Bot に1件も届いていない
        self.assertNotIn("code", seen[0])
        # ページにも、コードを送る所はない
        html = self.get("/bsre")[2].decode()
        for word in ("/bsre/api/activate", "'activate'", "c-code", "f-code", "k-go-code", "<textarea"):
            self.assertNotIn(word, html)
        self.assertIn("コードを送る", html)             # Discord の「コードを送る」への案内はある

    def test_broken_answer_from_the_bot_becomes_an_error(self):
        cookie = {**self.cookie(USER + 10), "X-Bsre": "1"}
        _, thread = self.bot_answers(lambda job: ["not", "an", "object"])
        status, _, raw = self.call("POST", "/bsre/api/extend", {"url": "x"}, cookie)
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "error"}))

    def test_bot_endpoints_need_the_key(self):
        self.assertEqual(self.get("/api/bsre/jobs")[0], 403)
        self.assertEqual(self.call("POST", "/api/bsre/result", {"id": "x", "data": {"status": "ok"}}, {"X-Verify-Key": "nope"})[0], 403)

    def test_bot_can_ask_without_waiting(self):
        # Bot が起動したとき：つながるかを、待たずにすぐ確かめられる
        started = time.time()
        status, _, raw = self.call("GET", "/api/bsre/jobs?wait=0", headers=BOT)
        self.assertEqual((status, json.loads(raw)), (200, {"jobs": []}))
        self.assertLess(time.time() - started, 3)

    def test_unreadable_address_does_not_stop_the_site(self):
        with socket.create_connection(("127.0.0.1", self.site.port), timeout=5) as s:
            s.sendall(b"GET // HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            self.assertIn(b"400", s.recv(200))
        self.assertEqual(self.get("/")[0], 200)

    def test_verification_still_works(self):
        token = verify_web.make_token(SECRET, USER, 5, name="りな")
        status, _, raw = self.get(f"/verify?t={token}")
        self.assertEqual(status, 200)
        self.assertIn("りな さん", raw.decode())
        self.assertEqual(self.get("/verify?t=" + bsre_page.make_link_token(SECRET, BOT_KEY, USER))[0], 400)   # マイページのリンクでは認証できない
        seen = []

        def bot():
            _, _, raw = self.call("GET", "/api/jobs", headers=BOT)
            for job in json.loads(raw)["jobs"]:
                seen.append(job)
                self.call("POST", "/api/result", {"id": job["id"], "status": "ok"}, BOT)

        thread = threading.Thread(target=bot, daemon=True)
        thread.start()
        time.sleep(0.2)
        status, _, raw = self.call("POST", "/verify/done", {"t": token, "fp": {"ua": "x"}, "marker": "m"})
        thread.join(5)
        self.assertEqual((status, json.loads(raw)), (200, {"status": "ok"}))
        self.assertEqual((seen[0]["user_id"], seen[0]["guild_id"], seen[0]["marker"]), (str(USER), "5", "m"))


@needs_node
class SiteWithoutBotTests(unittest.TestCase):
    """Bot が一度も来ていないサイト：待たせずに「今は読み込めません」と返す。"""

    def test_me_says_the_bot_is_away(self):
        site = Site()
        try:
            status, _, raw = site.call("GET", "/bsre/api/me", headers=site.cookie())
            self.assertEqual((status, json.loads(raw)), (503, {"status": "bot"}))
        finally:
            site.stop()


@needs_node
class SiteWithoutPageTests(unittest.TestCase):
    """server.js だけ新しくして、bsre.html をまだ置いていないサイト：マイページだけが出ない。認証は今までどおり動く。"""

    def test_only_the_page_is_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("server.js", "page.html", "messages.json", "logo.jpg"):
                shutil.copy(os.path.join(ROOT, "verify_site", name), folder)
            site = Site(folder)
            try:
                self.assertEqual(site.call("GET", "/bsre")[0], 404)
                self.assertEqual(site.call("GET", "/api/bsre/jobs?wait=0", headers=BOT)[0], 404)     # Bot は「まだ入っていない」と分かる
                self.assertEqual(site.call("GET", "/verify?t=" + verify_web.make_token(SECRET, USER, 5))[0], 200)
                # あとから bsre.html を置けば、サイトを再起動しなくても出る
                shutil.copy(os.path.join(ROOT, "verify_site", "bsre.html"), folder)
                self.assertEqual(site.call("GET", "/bsre")[0], 200)
                self.assertEqual(site.call("GET", "/api/bsre/jobs?wait=0", headers=BOT)[0], 200)
            finally:
                site.stop()


if __name__ == "__main__":
    unittest.main()
