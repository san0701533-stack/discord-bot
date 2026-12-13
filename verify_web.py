"""認証のWebページ：Discordの「認証する」ボタンから開く、ボタンを長押しするだけのページ。

- リンクには、その人専用の印（ユーザーID・サーバーID・期限に署名したもの）を付ける。他人のリンクでは認証できない
- ページを開いたときに、端末の形（機種・OS・ブラウザ・画面・時間帯・言語など）を読む。許可はいらない
- ブラウザに見えない目印を残す（前からあればそれを使う）。同じブラウザならサブ垢でも同じ目印になる
- 長押しが終わったら、端末の形と目印をサーバーに送る。IPはサーバーの側で受け取ったときにわかる
- 見た目：上が景色（夜明け前の海に立つ朱色の鳥居）、下が黒いシート（名前・案内・長押しするボタン）。長押しするとボタンの左から緑が伸びて日が昇っていき、認証できると日が昇りきる（景色は、出せる端末では本物の3Dで描き、出せない・重い端末では絵になる）。効果音つき（右上のボタンで消せる）
ページの中身（verify_site/page.html・messages.json）は、MWSのWebに置く Node.js のサイト（verify_site/server.js）と共通。
このファイルは、印の作り方・確かめ方・IPの読み方と、Python側でページを出すとき（Render など、Botと同じところで出すとき）の組み立てを持つ。
"""

import base64
import hashlib
import hmac
import html
import ipaddress
import json
import os
import time

TOKEN_TTL = 15 * 60   # リンクの期限（秒）
HOLD_MS = 2000        # 長押しの長さ（ミリ秒）
SITE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_site")


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(secret, user_id, guild_id, now=None, ttl=TOKEN_TTL, name=None, avatar=None):
    """その人専用のリンクに付ける印。ページに出す名前とアイコンも入れておく（別のサイトでもわかるように）。"""
    expires = int((now or time.time()) + ttl)
    body = json.dumps([str(int(user_id)), str(int(guild_id)), expires, (name or "")[:40], (avatar or "")[:200]],
                      ensure_ascii=False, separators=(",", ":")).encode()
    sig = hmac.new(secret, body, hashlib.sha256).digest()[:16]
    return f"{_b64(body)}.{_b64(sig)}"


def token_info(secret, token, now=None):
    """印が正しく期限内なら {"user_id", "guild_id", "name", "avatar"}、だめなら None。"""
    try:
        body_part, sig_part = (token or "").split(".", 1)
        body = _unb64(body_part)
        sig = _unb64(sig_part)
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(hmac.new(secret, body, hashlib.sha256).digest()[:16], sig):
        return None
    try:
        user_id, guild_id, expires, name, avatar = json.loads(body.decode())
        user_id, guild_id, expires = int(user_id), int(guild_id), int(expires)
    except (ValueError, TypeError):
        return None
    if (now or time.time()) > expires:
        return None
    return {"user_id": user_id, "guild_id": guild_id, "name": name or None, "avatar": avatar or None}


def check_token(secret, token, now=None):
    """印が正しく期限内なら (ユーザーID, サーバーID)、だめなら None。"""
    info = token_info(secret, token, now)
    return (info["user_id"], info["guild_id"]) if info else None


def _is_internal(addr):
    try:
        ip = ipaddress.ip_address((addr or "").strip())
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def client_ip(headers, remote_addr, ip_header=None, proxy_hops=1):
    """本当のIP。荒らしが自分で X-Forwarded-For を付けてもごまかせないようにする。
    - ip_header を決めてあれば（例：CF-Connecting-IP）、そのヘッダーを使う
    - 中継（ロードバランサーなど）を通ってきたとき（直接の相手が内部のアドレス）だけ X-Forwarded-For を見て、
      中継が付け足した右から proxy_hops 番目を本人のIPにする（左側は本人が好きに書けるので使わない）
    - 中継がなければ、直接の相手のアドレスがそのままIP
    """
    if ip_header:
        value = (headers.get(ip_header) or "").split(",")[0].strip()
        if value:
            return value
    forwarded = [part.strip() for part in (headers.get("X-Forwarded-For") or "").split(",") if part.strip()]
    if forwarded and _is_internal(remote_addr):
        return forwarded[-min(max(1, proxy_hops), len(forwarded))]
    return remote_addr or ""


def _read(name):
    with open(os.path.join(SITE_DIR, name), encoding="utf-8") as f:
        return f.read()


MESSAGES = {k: tuple(v) for k, v in json.loads(_read("messages.json")).items()}
_TEMPLATE = _read("page.html")


def error_page(kind="expired", brand="RSGY", logo_url=None):
    return _render(token=None, brand=brand, name=None, avatar_url=None, logo_url=logo_url, initial=kind)


def verify_page(token, brand="RSGY", name=None, avatar_url=None, logo_url=None):
    """長押しのページ。name・avatar_url があれば「〇〇 さん」とアイコンを出す。"""
    return _render(token=token, brand=brand, name=name, avatar_url=avatar_url, logo_url=logo_url, initial=None)


def _render(token, brand, name, avatar_url, logo_url, initial):
    who = ""
    if name:
        avatar = f'<img class="av" src="{html.escape(avatar_url)}" alt="" onerror="this.outerHTML=\'<div class=&quot;av ph&quot;></div>\'">' if avatar_url else '<div class="av ph"></div>'
        who = f'<div class="who">{avatar}<div><div class="nm">{html.escape(name)} さん</div><div class="sm">本人の確認をします</div></div></div>'
    logo = f'<img class="logo" src="{html.escape(logo_url)}" alt="">' if logo_url else '<div class="logo ph"></div>'
    page = (_TEMPLATE
            .replace("__BRAND__", html.escape(brand))
            .replace("__LOGO__", logo)
            .replace("__WHO__", who)
            .replace("__TOKEN__", json.dumps(token))
            .replace("__HOLD__", str(HOLD_MS))
            .replace("__INITIAL__", json.dumps(initial))
            .replace("__MSG__", json.dumps(MESSAGES, ensure_ascii=False)))
    return page
