"""認証のWebページ：Discordの「認証する」ボタンから開く、真ん中のボタンを長押しするだけのページ。

- リンクには、その人専用の印（ユーザーID・サーバーID・期限に署名したもの）を付ける。他人のリンクでは認証できない
- ページを開いたときに、端末の形（機種・OS・ブラウザ・画面・時間帯・言語など）を読む。許可はいらない
- ブラウザに見えない目印を残す（前からあればそれを使う）。同じブラウザならサブ垢でも同じ目印になる
- 長押しが終わったら、端末の形と目印をサーバーに送る。IPはサーバーの側で受け取ったときにわかる
Flask のルートは main.py が持ち、ここはページの中身と印の作り方・確かめ方だけを持つ。
"""

import base64
import hashlib
import hmac
import json
import time

TOKEN_TTL = 15 * 60   # リンクの期限（秒）
HOLD_MS = 2000        # 長押しの長さ（ミリ秒）


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(secret, user_id, guild_id, now=None, ttl=TOKEN_TTL):
    """その人専用のリンクに付ける印。"""
    expires = int((now or time.time()) + ttl)
    body = f"{int(user_id)}.{int(guild_id)}.{expires}".encode()
    sig = hmac.new(secret, body, hashlib.sha256).digest()[:16]
    return f"{_b64(body)}.{_b64(sig)}"


def check_token(secret, token, now=None):
    """印が正しく期限内なら (ユーザーID, サーバーID)、だめなら None。"""
    try:
        body_part, sig_part = (token or "").split(".", 1)
        body = _unb64(body_part)
        sig = _unb64(sig_part)
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(hmac.new(secret, body, hashlib.sha256).digest()[:16], sig):
        return None
    try:
        user_id, guild_id, expires = (int(x) for x in body.decode().split("."))
    except ValueError:
        return None
    if (now or time.time()) > expires:
        return None
    return user_id, guild_id


def client_ip(headers, remote_addr):
    """本当のIP。Renderなどの中継を通ると、X-Forwarded-For の先頭が本人のIP。"""
    forwarded = headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return remote_addr or ""


MESSAGES = {
    "ok": ("✅ 認証できました", "Discordに戻ってください。サーバーのチャンネルが見えるようになっています。"),
    "hold": ("⏳ 確認中です", "運営が確認しています。少しお待ちください。"),
    "banned": ("⛔ 認証できません", "このアカウントは利用できません。"),
    "no_member": ("⚠️ サーバーにいません", "先にサーバーに参加してから、もう一度ボタンを押してください。"),
    "expired": ("⌛ リンクの期限が切れました", "Discordに戻って、もう一度「認証する」を押してください。"),
    "error": ("⚠️ うまくいきませんでした", "少し待ってから、もう一度試してください。"),
}


def error_page(kind="expired"):
    title, text = MESSAGES.get(kind, MESSAGES["error"])
    return _page(f'<div class="result show"><div class="rt">{title}</div><div class="rx">{text}</div></div>', "")


def verify_page(token, brand="RSGY"):
    """長押しのページ。"""
    body = f"""
<div class="brand">{brand}</div>
<div class="title">認証</div>
<div class="lead">真ん中のボタンを<b>長押し</b>してください</div>
<div class="wrap" id="wrap">
  <svg class="ring" viewBox="0 0 120 120"><circle class="bg" cx="60" cy="60" r="54"/><circle class="fg" id="fg" cx="60" cy="60" r="54"/></svg>
  <button class="hold" id="hold" type="button"><span id="label">長押し</span></button>
</div>
<div class="hint" id="hint">押したまま、まるが一周するまで待ってください</div>
<div class="result" id="result"><div class="rt" id="rt"></div><div class="rx" id="rx"></div></div>
"""
    script = """
const TOKEN = __TOKEN__;
const HOLD = __HOLD__;
const MSG = __MSG__;
const fg = document.getElementById('fg'), btn = document.getElementById('hold');
const LEN = 2 * Math.PI * 54;
fg.style.strokeDasharray = LEN; fg.style.strokeDashoffset = LEN;
let start = 0, raf = 0, done = false, fpPromise = collect();

function hash(text) {           // 文字の並びを短い印にする（FNV-1a）
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(16).padStart(8, '0');
}
function marker() {             // ブラウザに残す目印（前からあればそれを使う）
  let m = null;
  try { m = localStorage.getItem('rsgy_m'); } catch (e) {}
  if (!m) { const c = document.cookie.match(/(?:^|; )rsgy_m=([^;]+)/); if (c) m = c[1]; }
  if (!m) m = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now());
  try { localStorage.setItem('rsgy_m', m); } catch (e) {}
  document.cookie = 'rsgy_m=' + m + '; max-age=' + (60 * 60 * 24 * 400) + '; path=/; SameSite=Lax; Secure';
  return m;
}
async function collect() {      // 端末の形（許可はいらないものだけ）
  const ua = navigator.userAgent; let device = '', os = '', browser = '';
  const touchMac = navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
  if (/iPhone/.test(ua)) device = 'iPhone';
  else if (/iPad/.test(ua) || touchMac) device = 'iPad';
  else if (/Android/.test(ua)) device = 'Android';
  else if (/Windows/.test(ua)) device = 'Windows PC';
  else if (/Mac OS X/.test(ua)) device = 'Mac';
  else if (/Linux/.test(ua)) device = 'Linux PC';
  let m = ua.match(/OS (\\d+)[_.](\\d+)/);
  if (m && /iPhone|iPad/.test(ua)) os = 'iOS ' + m[1] + '.' + m[2];
  else if ((m = ua.match(/Android (\\d+(?:\\.\\d+)?)/))) os = 'Android ' + m[1];
  else if (/Windows/.test(ua)) os = 'Windows';
  else if (/Mac OS X/.test(ua)) os = touchMac ? 'iPadOS' : 'macOS';
  if (/Discord/.test(ua)) browser = 'Discordのアプリ内';
  else if (/EdgA?\\//.test(ua)) browser = 'Edge';
  else if (/OPR\\//.test(ua)) browser = 'Opera';
  else if (/SamsungBrowser/.test(ua)) browser = 'Samsung Internet';
  else if (/Line\\//.test(ua)) browser = 'LINEのアプリ内';
  else if (/CriOS|Chrome\\//.test(ua)) browser = 'Chrome';
  else if (/FxiOS|Firefox\\//.test(ua)) browser = 'Firefox';
  else if (/Safari\\//.test(ua)) browser = 'Safari';
  try {
    if (navigator.userAgentData && navigator.userAgentData.getHighEntropyValues) {
      const h = await navigator.userAgentData.getHighEntropyValues(['model', 'platformVersion']);
      if (h.model) device += ' ' + h.model;
      if (/Windows/.test(ua) && h.platformVersion) os = 'Windows ' + (parseInt(h.platformVersion) >= 13 ? '11' : '10');
    }
  } catch (e) {}
  let gpu = '';
  try {
    const gl = document.createElement('canvas').getContext('webgl');
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    if (ext) gpu = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
  } catch (e) {}
  let canvas = '';
  try {
    const c = document.createElement('canvas'); c.width = 240; c.height = 60;
    const x = c.getContext('2d');
    x.textBaseline = 'top'; x.font = '16px Arial'; x.fillStyle = '#f60'; x.fillRect(100, 1, 62, 20);
    x.fillStyle = '#069'; x.fillText('RSGY 認証 😀 1.0', 2, 15);
    x.fillStyle = 'rgba(102,204,0,0.7)'; x.fillText('RSGY 認証 😀 1.0', 4, 17);
    canvas = hash(c.toDataURL());
  } catch (e) {}
  return {
    device, os, browser,
    screen: screen.width + 'x' + screen.height,
    dpr: String(window.devicePixelRatio || ''),
    tz: Intl.DateTimeFormat().resolvedOptions().timeZone || '',
    lang: navigator.language || '',
    cores: String(navigator.hardwareConcurrency || ''),
    memory: String(navigator.deviceMemory || ''),
    gpu, canvas, ua,
  };
}
function show(kind) {
  const [t, x] = MSG[kind] || MSG.error;
  document.getElementById('rt').textContent = t;
  document.getElementById('rx').textContent = x;
  document.getElementById('result').classList.add('show');
  document.getElementById('wrap').classList.add('gone');
  document.getElementById('hint').classList.add('gone');
  document.querySelector('.lead').classList.add('gone');
}
async function finish() {
  done = true; btn.classList.add('ok'); document.getElementById('label').textContent = '送信中…';
  let kind = 'error';
  try {
    const fp = await fpPromise;
    const res = await fetch('/verify/done', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                             body: JSON.stringify({t: TOKEN, fp, marker: marker()})});
    kind = (await res.json()).status || 'error';
  } catch (e) {}
  show(kind);
}
function tick(now) {
  const p = Math.min(1, (now - start) / HOLD);
  fg.style.strokeDashoffset = LEN * (1 - p);
  if (p >= 1) { finish(); return; }
  raf = requestAnimationFrame(tick);
}
function down(e) {
  if (done) return; e.preventDefault();
  start = performance.now(); btn.classList.add('on'); raf = requestAnimationFrame(tick);
}
function up() {
  if (done) return; cancelAnimationFrame(raf); btn.classList.remove('on');
  fg.style.transition = 'stroke-dashoffset .25s'; fg.style.strokeDashoffset = LEN;
  setTimeout(() => { fg.style.transition = ''; }, 260);
}
btn.addEventListener('pointerdown', down);
['pointerup', 'pointerleave', 'pointercancel'].forEach(n => btn.addEventListener(n, up));
btn.addEventListener('contextmenu', e => e.preventDefault());
"""
    script = (script.replace("__TOKEN__", json.dumps(token))
              .replace("__HOLD__", str(HOLD_MS))
              .replace("__MSG__", json.dumps(MESSAGES, ensure_ascii=False)))
    return _page(body, script)


def _page(body, script):
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="robots" content="noindex"><title>認証</title>
<style>
*{{box-sizing:border-box;-webkit-tap-highlight-color:transparent}}
body{{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;
background:radial-gradient(circle at 50% 30%,#2a2520,#141210 70%);color:#eee;
font-family:-apple-system,BlinkMacSystemFont,'Hiragino Sans','Noto Sans JP','Noto Sans CJK JP',sans-serif;
-webkit-user-select:none;user-select:none;padding:24px}}
.brand{{letter-spacing:.5em;color:#c9a96e;font-size:13px;margin-bottom:6px}}
.title{{font-size:28px;font-weight:800;margin-bottom:8px}}
.lead{{color:#bbb;font-size:15px;margin-bottom:36px}}.lead b{{color:#e8cf9a}}
.wrap{{position:relative;width:220px;height:220px}}
.ring{{position:absolute;inset:0;transform:rotate(-90deg)}}
.ring circle{{fill:none;stroke-width:6}}.ring .bg{{stroke:#3a342c}}.ring .fg{{stroke:#e8cf9a;stroke-linecap:round}}
.hold{{position:absolute;inset:22px;border-radius:50%;border:none;cursor:pointer;touch-action:none;
background:linear-gradient(145deg,#d9bb80,#a8874f);color:#1b1610;font-size:22px;font-weight:800;
box-shadow:0 10px 40px rgba(201,169,110,.35),inset 0 2px 0 rgba(255,255,255,.35);transition:transform .15s}}
.hold.on{{transform:scale(.94)}}.hold.ok{{background:linear-gradient(145deg,#8fd19e,#4f9a5f)}}
.hint{{color:#888;font-size:13px;margin-top:28px}}
.gone{{display:none}}
.result{{display:none;text-align:center;margin-top:8px}}.result.show{{display:block}}
.rt{{font-size:24px;font-weight:800;margin-bottom:10px}}.rx{{color:#bbb;font-size:15px;line-height:1.6}}
</style></head><body>{body}<script>{script}</script></body></html>"""
