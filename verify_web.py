"""認証のWebページ：Discordの「認証する」ボタンから開く、真ん中のボタンを長押しするだけのページ。

- リンクには、その人専用の印（ユーザーID・サーバーID・期限に署名したもの）を付ける。他人のリンクでは認証できない
- ページを開いたときに、端末の形（機種・OS・ブラウザ・画面・時間帯・言語など）を読む。許可はいらない
- ブラウザに見えない目印を残す（前からあればそれを使う）。同じブラウザならサブ垢でも同じ目印になる
- 長押しが終わったら、端末の形と目印をサーバーに送る。IPはサーバーの側で受け取ったときにわかる
- 見た目：黒と金。後ろに金の粒でできた3Dの球がゆっくり回り、長押しすると速く回って縮み、終わるとはじける
Flask のルートは main.py が持ち、ここはページの中身と印の作り方・確かめ方・IPの読み方だけを持つ。
"""

import base64
import hashlib
import hmac
import html
import ipaddress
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


MESSAGES = {
    "ok": ("認証できました", "Discordに戻ってください。サーバーのチャンネルが見えるようになっています。"),
    "hold": ("確認しています", "運営が確認しています。終わるまで少しお待ちください。"),
    "banned": ("認証できません", "このアカウントは利用できません。"),
    "no_member": ("サーバーにいません", "先にサーバーに参加してから、もう一度「認証する」を押してください。"),
    "expired": ("リンクの期限が切れました", "Discordに戻って、もう一度「認証する」を押してください。"),
    "error": ("うまくいきませんでした", "少し待ってから、もう一度試してください。"),
}


def error_page(kind="expired", brand="RSGY", logo_url=None):
    return _render(token=None, brand=brand, name=None, avatar_url=None, logo_url=logo_url, initial=kind)


def verify_page(token, brand="RSGY", name=None, avatar_url=None, logo_url=None):
    """長押しのページ。name・avatar_url があれば「〇〇 さん」とアイコンを出す。"""
    return _render(token=token, brand=brand, name=name, avatar_url=avatar_url, logo_url=logo_url, initial=None)


def _render(token, brand, name, avatar_url, logo_url, initial):
    who = ""
    if name:
        avatar = f'<img class="av" src="{html.escape(avatar_url)}" alt="">' if avatar_url else '<div class="av ph"></div>'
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


_TEMPLATE = r'''<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="robots" content="noindex"><meta name="theme-color" content="#0b0a08">
<title>__BRAND__ · 認証</title>
<style>
:root{--gold:#e8cf9a;--gold2:#c9a96e;--gold3:#8a6d3b;--bg:#0b0a08;--ok:#7fe0a0;--warn:#f3c26b;--bad:#ff7b7b}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;margin:0;padding:0}
html,body{height:100%;background:var(--bg);overflow:hidden}
body{color:#efe9df;font-family:-apple-system,BlinkMacSystemFont,'Hiragino Sans','Noto Sans JP','Noto Sans CJK JP',sans-serif;
-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
#bg{position:fixed;inset:0;width:100%;height:100%;display:block}
.vignette{position:fixed;inset:0;pointer-events:none;background:radial-gradient(ellipse at 50% 45%,transparent 35%,rgba(0,0,0,.75) 100%)}
.grain{position:fixed;inset:-50%;pointer-events:none;opacity:.05;animation:grain 1.2s steps(6) infinite;
background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>")}
@keyframes grain{0%{transform:translate(0,0)}25%{transform:translate(-3%,2%)}50%{transform:translate(2%,-3%)}75%{transform:translate(-2%,-1%)}100%{transform:translate(0,0)}}
.ui{position:relative;z-index:2;height:100%;display:flex;flex-direction:column;align-items:center;
padding:max(22px,env(safe-area-inset-top)) 22px max(22px,env(safe-area-inset-bottom))}
.top{display:flex;align-items:center;gap:12px;opacity:0;animation:rise .9s .1s cubic-bezier(.2,.8,.2,1) forwards}
.logo{width:38px;height:38px;border-radius:50%;object-fit:cover;border:1px solid rgba(232,207,154,.5);box-shadow:0 0 22px rgba(232,207,154,.25)}
.logo.ph{background:linear-gradient(145deg,var(--gold),var(--gold3))}
.brand{font-weight:800;letter-spacing:.42em;font-size:15px;color:var(--gold)}
.kick{font-size:9.5px;letter-spacing:.38em;color:#a89a80;margin-top:2px}
.who{margin-top:22px;display:flex;align-items:center;gap:12px;padding:10px 16px 10px 10px;border-radius:999px;
background:rgba(255,255,255,.04);border:1px solid rgba(232,207,154,.18);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
opacity:0;animation:rise .9s .25s cubic-bezier(.2,.8,.2,1) forwards}
.av{width:38px;height:38px;border-radius:50%;object-fit:cover;background:#2a241b}
.nm{font-weight:700;font-size:15px}.sm{font-size:11.5px;color:#a99f8e;margin-top:1px}
.steps{display:flex;gap:6px;margin-top:16px;opacity:0;animation:rise .9s .35s cubic-bezier(.2,.8,.2,1) forwards}
.st{font-size:11px;padding:5px 10px;border-radius:999px;border:1px solid rgba(232,207,154,.18);color:#9d927f;background:rgba(0,0,0,.25);transition:all .4s}
.st.on{color:#1b1610;background:var(--gold);border-color:var(--gold);font-weight:700}
.st.done{color:var(--gold);border-color:rgba(232,207,154,.55)}
.stage{flex:1;position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;width:100%}
.title{font-size:30px;font-weight:900;letter-spacing:.04em;text-shadow:0 2px 30px rgba(232,207,154,.25);opacity:0;animation:rise .9s .45s cubic-bezier(.2,.8,.2,1) forwards}
.lead{font-size:14px;color:#b9ad99;margin:8px 0 30px;opacity:0;animation:rise .9s .55s cubic-bezier(.2,.8,.2,1) forwards}
.lead b{color:var(--gold)}
.holdwrap{position:relative;width:236px;height:236px;perspective:700px;opacity:0;animation:pop 1s .6s cubic-bezier(.2,1.4,.3,1) forwards}
.ring{position:absolute;inset:0;transform:rotate(-90deg)}
.ring circle{fill:none}.ring .track{stroke:rgba(232,207,154,.12);stroke-width:3}
.ring .prog{stroke:url(#g);stroke-width:5;stroke-linecap:round;filter:drop-shadow(0 0 8px rgba(232,207,154,.8))}
.ring .ticks{stroke:rgba(232,207,154,.28);stroke-width:8;stroke-dasharray:1.2 9.4}
.coin{position:absolute;inset:30px;border-radius:50%;border:none;cursor:pointer;touch-action:none;outline:none;
transform-style:preserve-3d;transition:transform .25s cubic-bezier(.2,.8,.2,1),box-shadow .3s;
background:radial-gradient(circle at 32% 26%,#fff3d1 0%,#e9cf98 18%,#c9a35f 52%,#8e6a33 100%);
box-shadow:0 18px 50px rgba(201,169,110,.38),0 0 0 1px rgba(255,240,200,.25) inset,0 -10px 24px rgba(80,55,20,.55) inset,0 10px 20px rgba(255,250,230,.35) inset}
.coin::before{content:"";position:absolute;inset:10px;border-radius:50%;border:1.5px solid rgba(90,64,26,.45);
box-shadow:0 1px 0 rgba(255,245,215,.5)}
.coin::after{content:"";position:absolute;inset:0;border-radius:50%;pointer-events:none;
background:linear-gradient(115deg,transparent 30%,rgba(255,255,255,.55) 45%,transparent 60%);background-size:250% 250%;
animation:shine 3.2s ease-in-out infinite;mix-blend-mode:soft-light}
@keyframes shine{0%{background-position:150% 0}60%,100%{background-position:-60% 0}}
.coin .face{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#2b2010;
transform:translateZ(18px)}
.coin .ic{width:42px;height:42px;margin-bottom:4px;opacity:.85}
.coin .lb{font-size:19px;font-weight:900;letter-spacing:.08em;text-shadow:0 1px 0 rgba(255,245,215,.6)}
.coin .pc{font-size:12px;font-weight:800;margin-top:2px;opacity:.7;font-variant-numeric:tabular-nums}
.coin.press{box-shadow:0 6px 24px rgba(201,169,110,.55),0 0 60px rgba(232,207,154,.5),0 -6px 18px rgba(80,55,20,.6) inset,0 6px 14px rgba(255,250,230,.3) inset}
.coin.shake{animation:shake .45s}
@keyframes shake{20%{transform:translateX(-9px)}40%{transform:translateX(8px)}60%{transform:translateX(-5px)}80%{transform:translateX(3px)}}
.pulse{position:absolute;inset:30px;border-radius:50%;border:1.5px solid rgba(232,207,154,.5);animation:pulse 2.4s ease-out infinite;pointer-events:none}
.pulse.b{animation-delay:1.2s}
@keyframes pulse{0%{transform:scale(1);opacity:.7}100%{transform:scale(1.55);opacity:0}}
.hint{margin-top:28px;font-size:12.5px;color:#9b907d;min-height:18px;transition:color .3s;opacity:0;animation:rise .9s .8s forwards;text-align:center}
.hint.warn{color:var(--warn)}
.foot{font-size:10.5px;color:#6f675a;letter-spacing:.12em;display:flex;align-items:center;gap:6px;opacity:0;animation:rise .9s 1s forwards}
.foot svg{width:11px;height:11px}
.result{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 6px;
opacity:0;pointer-events:none;transition:opacity .6s .2s}
.result.show{opacity:1;pointer-events:auto}
.badge{width:118px;height:118px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin-bottom:26px;
background:radial-gradient(circle at 35% 30%,rgba(255,255,255,.14),rgba(255,255,255,.02));border:1.5px solid currentColor;
box-shadow:0 0 50px currentColor,0 0 0 10px rgba(255,255,255,.02);transform:scale(.6);transition:transform .8s cubic-bezier(.2,1.5,.3,1)}
.result.show .badge{transform:scale(1)}
.badge svg{width:56px;height:56px}
.badge path{fill:none;stroke:currentColor;stroke-width:5;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:80;stroke-dashoffset:80}
.result.show .badge path{animation:draw .8s .55s cubic-bezier(.6,0,.2,1) forwards}
@keyframes draw{to{stroke-dashoffset:0}}
.k-ok{color:var(--ok)}.k-hold{color:var(--warn)}.k-bad{color:var(--bad)}
.rt{font-size:clamp(19px,5.6vw,26px);font-weight:900;color:#f6f0e4;margin-bottom:12px}
.rx{font-size:14px;line-height:1.8;color:#b8ad9a;max-width:320px}
.back{margin-top:30px;font-size:13px;color:#1b1610;background:var(--gold);padding:12px 26px;border-radius:999px;font-weight:800;text-decoration:none;
box-shadow:0 8px 30px rgba(232,207,154,.35)}
.hide{opacity:0!important;transform:scale(.92);pointer-events:none;transition:opacity .45s,transform .45s}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes pop{from{opacity:0;transform:scale(.6)}to{opacity:1;transform:none}}
@media (max-height:640px){.holdwrap{width:200px;height:200px}.coin,.pulse{inset:26px}.title{font-size:25px}.lead{margin-bottom:20px}}
@media (prefers-reduced-motion:reduce){*{animation-duration:.01s!important;animation-delay:0s!important}}
</style></head><body>
<canvas id="bg"></canvas><div class="vignette"></div><div class="grain"></div>
<div class="ui">
  <div class="top">__LOGO__<div><div class="brand">__BRAND__</div><div class="kick">SECURE VERIFICATION</div></div></div>
  __WHO__
  <div class="steps" id="steps"><div class="st done">① Discord</div><div class="st on" id="s2">② 長押し</div><div class="st" id="s3">③ 完了</div></div>
  <div class="stage" id="stage">
    <div id="main">
      <div style="text-align:center"><div class="title">認証</div><div class="lead">真ん中のボタンを<b>長押し</b>してください</div></div>
      <div class="holdwrap" id="wrap">
        <div class="pulse"></div><div class="pulse b"></div>
        <svg class="ring" viewBox="0 0 236 236">
          <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff1cc"/><stop offset=".5" stop-color="#e8cf9a"/><stop offset="1" stop-color="#b88a45"/></linearGradient></defs>
          <circle class="ticks" cx="118" cy="118" r="112"/>
          <circle class="track" cx="118" cy="118" r="102"/>
          <circle class="prog" id="prog" cx="118" cy="118" r="102"/>
        </svg>
        <button class="coin" id="coin" type="button" aria-label="長押しで認証">
          <div class="face">
            <svg class="ic" viewBox="0 0 48 48" fill="none" stroke="#3a2a12" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
              <path d="M24 5c-5 4-11 6-17 6 0 15 6 26 17 32 11-6 17-17 17-32-6 0-12-2-17-6z"/><path d="M17 24.5l5 5 9.5-10"/></svg>
            <div class="lb" id="lb">長押し</div><div class="pc" id="pc">HOLD</div>
          </div>
        </button>
      </div>
      <div class="hint" id="hint">押したまま、まるが一周するまで待ってください</div>
    </div>
    <div class="result" id="result">
      <div class="badge" id="badge"><svg viewBox="0 0 56 56"><path id="mark" d=""/></svg></div>
      <div class="rt" id="rt"></div><div class="rx" id="rx"></div>
      <a class="back" id="back" href="discord://-/channels/@me" style="display:none">Discordに戻る</a>
    </div>
  </div>
  <div class="foot"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>PROTECTED BY __BRAND__</div>
</div>
<script>
const TOKEN = __TOKEN__, HOLD = __HOLD__, MSG = __MSG__, INITIAL = __INITIAL__;
const $ = id => document.getElementById(id);
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- 後ろの3D：金の粒でできた球と輪 ---------- */
const cv = $('bg'), cx = cv.getContext('2d');
let W, H, DPR, cxp, cyp;
const N = innerWidth < 500 ? 620 : 900, pts = [];
for (let i = 0; i < N; i++) {                    // 球の上に均等に並べる（フィボナッチ）
  const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963;
  pts.push({x: Math.cos(th) * r, y, z: Math.sin(th) * r, s: Math.random(), vx: 0, vy: 0, vz: 0});
}
const RING = 180, ring = [];
for (let i = 0; i < RING; i++) { const a = i / RING * Math.PI * 2; ring.push({a, j: Math.random()}); }
const dust = Array.from({length: 70}, () => ({x: Math.random(), y: Math.random(), z: Math.random(), v: .2 + Math.random() * .8}));
function size() {
  DPR = Math.min(2, devicePixelRatio || 1); W = innerWidth; H = innerHeight;
  cv.width = W * DPR; cv.height = H * DPR; cx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const r = $('wrap').getBoundingClientRect(); cxp = r.left + r.width / 2; cyp = r.top + r.height / 2;
  if (!r.width) { cxp = W / 2; cyp = H * .52; }
}
addEventListener('resize', size);
let rotY = 0, rotX = -.35, energy = 0, target = 0, burst = 0, tint = [232, 207, 154], tiltX = 0, tiltY = 0, last = performance.now();
function draw(now) {
  const dt = Math.min(50, now - last) / 1000; last = now;
  energy += (target - energy) * Math.min(1, dt * 6);
  rotY += dt * (.25 + energy * 2.6); rotX += (-.35 + tiltY * .25 - rotX) * dt * 2;
  cx.clearRect(0, 0, W, H);
  const R = Math.min(W, H) * (.36 - energy * .07) + burst * 4;
  const cy = Math.cos(rotY), sy = Math.sin(rotY), cxr = Math.cos(rotX), sxr = Math.sin(rotX);
  const g = cx.createRadialGradient(cxp, cyp, 0, cxp, cyp, R * 1.6);         // 中心の光
  g.addColorStop(0, `rgba(${tint},${.16 + energy * .25})`); g.addColorStop(1, 'rgba(0,0,0,0)');
  cx.fillStyle = g; cx.fillRect(0, 0, W, H);
  for (const d of dust) {                          // 舞っている粉
    d.y -= dt * d.v * .03 * (1 + energy * 4); if (d.y < -.05) { d.y = 1.05; d.x = Math.random(); }
    cx.fillStyle = `rgba(${tint},${.08 + d.z * .25})`; cx.beginPath(); cx.arc(d.x * W, d.y * H, .6 + d.z * 1.4, 0, 7); cx.fill();
  }
  const list = [];
  for (const p of pts) {
    if (burst) { p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; p.vx *= .985; p.vy *= .985; p.vz *= .985; }
    let x = p.x * cy - p.z * sy, z = p.x * sy + p.z * cy, y = p.y;
    const y2 = y * cxr - z * sxr; z = y * sxr + z * cxr; y = y2;
    const wob = 1 + Math.sin(now / 600 + p.s * 12) * .015 * (1 + energy * 3);
    if (z < -2.2) continue;                        // はじけてカメラの後ろに来た粒は描かない
    const f = 2.6 / (2.6 + z); list.push([cxp + x * R * f * wob, cyp + y * R * f * wob, z, p.s]);
  }
  for (const r of ring) {                         // 斜めの輪
    const a = r.a + rotY * .6, rr = 1.32 + Math.sin(r.a * 6 + now / 900) * .015;
    let x = Math.cos(a) * rr, z = Math.sin(a) * rr, y = 0;
    const t = .45; const y1 = y * Math.cos(t) - z * Math.sin(t); z = y * Math.sin(t) + z * Math.cos(t); y = y1;
    const y2 = y * cxr - z * sxr; z = y * sxr + z * cxr; y = y2;
    const f = 2.6 / (2.6 + z); list.push([cxp + x * R * f, cyp + y * R * f, z, r.j, 1]);
  }
  list.sort((a, b) => b[2] - a[2]);
  const fade = burst ? Math.max(0, 1 - burst / 2.2) : 1;
  for (const [x, y, z, s, isRing] of list) {
    const depth = Math.max(0, Math.min(1.4, (1 - z) / 2));   // 手前ほど大きく明るく
    const a = Math.min(1, (.15 + depth * .85) * (isRing ? .55 : 1) * fade);
    const rad = Math.max(.2, (isRing ? .7 : .8) + depth * (1.6 + energy * 1.2) + (s > .97 ? 1.2 : 0));
    if (a <= 0.01) continue;
    cx.fillStyle = `rgba(${tint},${a})`; cx.beginPath(); cx.arc(x, y, rad, 0, 7); cx.fill();
  }
  if (burst) burst += dt;
  requestAnimationFrame(draw);
}
function explode(rgb) {
  tint = rgb; burst = .001; target = 0;
  for (const p of pts) { const k = 2.2 + Math.random() * 3.5; p.vx = p.x * k; p.vy = p.y * k; p.vz = p.z * k; }
}

/* ---------- 端末の形・目印（許可はいらないものだけ） ---------- */
function hash(text) { let h = 0x811c9dc5; for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); }
function marker() {
  let m = null;
  try { m = localStorage.getItem('rsgy_m'); } catch (e) {}
  if (!m) { const c = document.cookie.match(/(?:^|; )rsgy_m=([^;]+)/); if (c) m = c[1]; }
  if (!m) m = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now());
  try { localStorage.setItem('rsgy_m', m); } catch (e) {}
  document.cookie = 'rsgy_m=' + m + '; max-age=' + (60 * 60 * 24 * 400) + '; path=/; SameSite=Lax; Secure';
  return m;
}
async function collect() {
  const ua = navigator.userAgent; let device = '', os = '', browser = '';
  const touchMac = navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
  if (/iPhone/.test(ua)) device = 'iPhone';
  else if (/iPad/.test(ua) || touchMac) device = 'iPad';
  else if (/Android/.test(ua)) device = 'Android';
  else if (/Windows/.test(ua)) device = 'Windows PC';
  else if (/Mac OS X/.test(ua)) device = 'Mac';
  else if (/Linux/.test(ua)) device = 'Linux PC';
  let m = ua.match(/OS (\d+)[_.](\d+)/);
  if (m && /iPhone|iPad/.test(ua)) os = 'iOS ' + m[1] + '.' + m[2];
  else if ((m = ua.match(/Android (\d+(?:\.\d+)?)/))) os = 'Android ' + m[1];
  else if (/Windows/.test(ua)) os = 'Windows';
  else if (/Mac OS X/.test(ua)) os = touchMac ? 'iPadOS' : 'macOS';
  if (/Discord/.test(ua)) browser = 'Discordのアプリ内';
  else if (/EdgA?\//.test(ua)) browser = 'Edge';
  else if (/OPR\//.test(ua)) browser = 'Opera';
  else if (/SamsungBrowser/.test(ua)) browser = 'Samsung Internet';
  else if (/Line\//.test(ua)) browser = 'LINEのアプリ内';
  else if (/CriOS|Chrome\//.test(ua)) browser = 'Chrome';
  else if (/FxiOS|Firefox\//.test(ua)) browser = 'Firefox';
  else if (/Safari\//.test(ua)) browser = 'Safari';
  try {
    if (navigator.userAgentData && navigator.userAgentData.getHighEntropyValues) {
      const h = await navigator.userAgentData.getHighEntropyValues(['model', 'platformVersion']);
      if (h.model) device += ' ' + h.model;
      if (/Windows/.test(ua) && h.platformVersion) os = 'Windows ' + (parseInt(h.platformVersion) >= 13 ? '11' : '10');
    }
  } catch (e) {}
  let gpu = '';
  try { const gl = document.createElement('canvas').getContext('webgl'); const ext = gl && gl.getExtension('WEBGL_debug_renderer_info'); if (ext) gpu = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL); } catch (e) {}
  let canvas = '';
  try {
    const c = document.createElement('canvas'); c.width = 240; c.height = 60; const x = c.getContext('2d');
    x.textBaseline = 'top'; x.font = '16px Arial'; x.fillStyle = '#f60'; x.fillRect(100, 1, 62, 20);
    x.fillStyle = '#069'; x.fillText('RSGY 認証 😀 1.0', 2, 15); x.fillStyle = 'rgba(102,204,0,0.7)'; x.fillText('RSGY 認証 😀 1.0', 4, 17);
    canvas = hash(c.toDataURL());
  } catch (e) {}
  return {device, os, browser, screen: screen.width + 'x' + screen.height, dpr: String(devicePixelRatio || ''),
          tz: Intl.DateTimeFormat().resolvedOptions().timeZone || '', lang: navigator.language || '',
          cores: String(navigator.hardwareConcurrency || ''), memory: String(navigator.deviceMemory || ''), gpu, canvas, ua};
}

/* ---------- 長押し ---------- */
const coin = $('coin'), prog = $('prog'), LEN = 2 * Math.PI * 102;
prog.style.strokeDasharray = LEN; prog.style.strokeDashoffset = LEN;
let start = 0, raf = 0, done = false, holding = false, fpPromise = TOKEN ? collect() : null;
const buzz = p => { try { navigator.vibrate && navigator.vibrate(p); } catch (e) {} };
function setP(p) {
  prog.style.strokeDashoffset = LEN * (1 - p);
  $('pc').textContent = Math.floor(p * 100) + '%';
  target = p;
}
function tick(now) {
  const p = Math.min(1, (now - start) / HOLD);
  setP(p);
  $('lb').textContent = p < .35 ? '読み取り中' : p < .75 ? '確認中' : 'もう少し';
  if (p >= 1) { finish(); return; }
  raf = requestAnimationFrame(tick);
}
function down(e) {
  if (done || !TOKEN) return; e.preventDefault();
  try { coin.setPointerCapture && e.pointerId !== undefined && coin.setPointerCapture(e.pointerId); } catch (x) {}
  holding = true; start = performance.now(); coin.classList.add('press'); coin.classList.remove('shake');
  $('hint').classList.remove('warn'); $('hint').textContent = 'そのまま押し続けてください';
  buzz(15); raf = requestAnimationFrame(tick);
}
function up() {
  if (done || !holding) return; holding = false; cancelAnimationFrame(raf); coin.classList.remove('press');
  prog.style.transition = 'stroke-dashoffset .35s'; setP(0); $('lb').textContent = '長押し'; $('pc').textContent = 'HOLD';
  setTimeout(() => { prog.style.transition = ''; }, 360);
  void coin.offsetWidth; coin.classList.add('shake');
  $('hint').classList.add('warn'); $('hint').textContent = 'まるが一周するまで、指を離さないでください';
  buzz([20, 40, 20]);
}
coin.addEventListener('pointerdown', down);
['pointerup', 'pointercancel', 'lostpointercapture'].forEach(n => coin.addEventListener(n, up));
coin.addEventListener('contextmenu', e => e.preventDefault());
addEventListener('keydown', e => { if ((e.code === 'Space' || e.code === 'Enter') && !e.repeat) down(e); });
addEventListener('keyup', e => { if (e.code === 'Space' || e.code === 'Enter') up(); });
addEventListener('pointermove', e => {           // ボタンが指の方に少し傾く
  if (done) return;
  const r = coin.getBoundingClientRect();
  tiltX = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / 160));
  tiltY = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / 160));
  coin.style.transform = `rotateY(${tiltX * 14}deg) rotateX(${-tiltY * 14}deg)` + (holding ? ' scale(.95)' : '');
});

const MARKS = {
  ok: ['k-ok', 'M14 29l9 9 19-20', [127, 224, 160]],
  hold: ['k-hold', 'M28 14v15l9 6', [243, 194, 107]],
  banned: ['k-bad', 'M18 18l20 20M38 18L18 38', [255, 123, 123]],
  no_member: ['k-hold', 'M28 15v16M28 39v1', [243, 194, 107]],
  expired: ['k-hold', 'M28 14v15l9 6', [243, 194, 107]],
  error: ['k-bad', 'M28 15v16M28 39v1', [255, 123, 123]],
};
function show(kind) {
  const [cls, d, rgb] = MARKS[kind] || MARKS.error, [t, x] = MSG[kind] || MSG.error;
  $('badge').className = 'badge ' + cls; $('mark').setAttribute('d', d);
  $('rt').textContent = t; $('rx').textContent = x;
  $('back').style.display = kind === 'ok' ? 'inline-block' : 'none';
  $('main').classList.add('hide'); $('result').classList.add('show');
  $('s2').className = 'st done'; $('s3').className = kind === 'ok' ? 'st on' : 'st';
  explode(rgb);
}
async function finish() {
  done = true; holding = false; coin.classList.remove('press'); $('lb').textContent = '送信中'; $('pc').textContent = '';
  buzz([30, 60, 90]);
  let kind = 'error';
  try {
    const fp = await fpPromise;
    const res = await fetch('/verify/done', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                             body: JSON.stringify({t: TOKEN, fp, marker: marker()})});
    kind = (await res.json()).status || 'error';
  } catch (e) {}
  show(kind);
}
size(); requestAnimationFrame(draw);
if (INITIAL) setTimeout(() => show(INITIAL), 300);
</script></body></html>'''
