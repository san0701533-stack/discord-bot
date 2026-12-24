// RSGY 認証ページ（MWS の Web に置く Node.js のサイト）
//
// 流れ：
//   1. お客様が Discord の「認証する」→ Bot が出した専用リンク（/verify?t=...）を開く
//   2. ここがページを出す（名前・アイコンはリンクの印の中に入っている。印は Bot と同じ鍵で確かめる）
//   3. 長押しが終わると、ページが /verify/done に端末の形と目印を送る。IP はここで受け取る
//   4. Bot は /api/jobs を見に来て（返事が来るまで最大25秒待つ形）、受け取った認証を調べて /api/result に答える
//   5. ここがその答え（認証OK・確認中など）をページに返す
//
// Bot の側から見に来るので、Bot に外から入る入口はいらない。
// 必要なもの：VERIFY_SECRET（Bot と同じ文字。環境変数か、このフォルダの secret.txt）
//
// 同じサイトで、bsre のマイページ（/bsre）も出す。下の「bsre のマイページ」を見てください。
// bsre.html を置いていなければ、マイページだけが出ない（認証は今までどおり動く）。
// 追加のパッケージはいらない（Node.js だけで動く）。

const http = require('http');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const DIR = __dirname;
const PORT = Number(process.env.PORT || process.env.SERVER_PORT || 3000);
const SECRET = (process.env.VERIFY_SECRET || readOr('secret.txt', '')).trim();
const BRAND = process.env.BRAND || 'RSGY';
const HOLD_MS = 2000;
const ANSWER_WAIT = 30 * 1000;   // ページが Bot の答えを待つ長さ
const POLL_WAIT = 25 * 1000;     // Bot が見に来たとき、新しい認証を待つ長さ
// 本当の IP の読み方（main.py・verify_web.py と同じ考え方）
// MWS の Web は Cloudflare を通るので、Cloudflare が付ける CF-Connecting-IP を使う（お客様が書き換えられない）。
// それがないときだけ X-Forwarded-For を見る
const IP_HEADER = (process.env.VERIFY_IP_HEADER || 'cf-connecting-ip').toLowerCase();
const PROXY_HOPS = Math.max(1, Number(process.env.VERIFY_PROXY_HOPS || 1));

function readOr(name, fallback) {
  try { return fs.readFileSync(path.join(DIR, name), 'utf8'); } catch (e) { return fallback; }
}
// ページの中身。ファイルを上書きしたら、サイトを再起動しなくても次に開いたときから新しいものを出す
const _files = {};
function fresh(name, parse) {
  const file = path.join(DIR, name);
  let stat = null;
  try { stat = fs.statSync(file); } catch (e) {}
  const key = stat ? stat.mtimeMs + ':' + stat.size : 'none';
  const old = _files[name];
  if (old && old.key === key) return old.value;
  let value = old ? old.value : null;
  try { value = stat ? parse(fs.readFileSync(file)) : null; } catch (e) { console.error(name + ' を読めません', e.message); }
  _files[name] = { key, value };
  return value;
}
const template = () => fresh('page.html', b => b.toString('utf8'));
const messages = () => fresh('messages.json', b => JSON.parse(b.toString('utf8')));
const logoBytes = () => fresh('logo.jpg', b => b);
// 今出しているページの版（ヘッダー X-Page-Version で見られる。入れ替わったかの確認用）
const pageVersion = () => crypto.createHash('sha256').update(template() || '').digest('hex').slice(0, 8);
if (!template() || !messages()) { console.error('page.html か messages.json がありません: ' + DIR); process.exit(1); }

// ---- 印（verify_web.make_token と同じ形） ----
function unb64(s) { return Buffer.from(s.replace(/-/g, '+').replace(/_/g, '/'), 'base64'); }
function tokenInfo(token) {
  if (!SECRET || typeof token !== 'string' || token.length > 1000) return null;
  const dot = token.indexOf('.');
  if (dot < 1) return null;
  let body, sig;
  try { body = unb64(token.slice(0, dot)); sig = unb64(token.slice(dot + 1)); } catch (e) { return null; }
  const want = crypto.createHmac('sha256', SECRET).update(body).digest().subarray(0, 16);
  if (sig.length !== want.length || !crypto.timingSafeEqual(sig, want)) return null;
  let parts;
  try { parts = JSON.parse(body.toString('utf8')); } catch (e) { return null; }
  if (!Array.isArray(parts) || parts.length < 5) return null;
  const [userId, guildId, expires, name, avatar] = parts;
  if (!/^\d+$/.test(String(userId)) || !/^\d+$/.test(String(guildId))) return null;
  if (Date.now() / 1000 > Number(expires)) return null;
  return { userId: String(userId), guildId: String(guildId), name: name || null, avatar: avatar || null };
}

// ---- IP ----
function isInternal(addr) {
  const a = String(addr || '').replace(/^::ffff:/, '');
  return /^(10\.|127\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)/.test(a) || a === '::1' ||
         /^f[cd][0-9a-f]{2}:/i.test(a) || /^fe80:/i.test(a);
}
function clientIp(req) {
  if (IP_HEADER) {
    const v = String(req.headers[IP_HEADER] || '').split(',')[0].trim();
    if (v) return v;
  }
  const remote = String(req.socket.remoteAddress || '').replace(/^::ffff:/, '');
  const fwd = String(req.headers['x-forwarded-for'] || '').split(',').map(s => s.trim()).filter(Boolean);
  if (fwd.length && isInternal(remote)) return fwd[fwd.length - Math.min(PROXY_HOPS, fwd.length)];
  return remote;
}

// ---- ページ ----
function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;' }[c]));
}
function render(token, name, avatar, initial) {
  let who = '';
  if (name) {
    const av = avatar && /^https:\/\/(cdn|media)\.discordapp\.(com|net)\//.test(avatar)
      ? `<img class="av" src="${esc(avatar)}" alt="" onerror="this.outerHTML='<div class=&quot;av ph&quot;></div>'">` : '<div class="av ph"></div>';
    who = `<div class="who">${av}<div><div class="nm">${esc(name)} さん</div><div class="sm">本人の確認をします</div></div></div>`;
  }
  const logo = logoBytes() ? '<img class="logo" src="/verify/logo.jpg" alt="">' : '<div class="logo ph"></div>';
  return template()
    .split('__BRAND__').join(esc(BRAND))
    .split('__LOGO__').join(logo)
    .split('__WHO__').join(who)
    .split('__TOKEN__').join(JSON.stringify(token))
    .split('__HOLD__').join(String(HOLD_MS))
    .split('__INITIAL__').join(JSON.stringify(initial))
    .split('__MSG__').join(JSON.stringify(messages()));
}
const PAGE_HEADERS = {
  'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
  'X-Frame-Options': 'DENY', 'X-Content-Type-Options': 'nosniff',
};

// ---- Bot とのやり取り ----
const queue = [];              // まだ Bot に渡していない認証
const waiting = new Map();     // id → ページへの返事（Bot の答えを待っている）
let botWaiters = [];           // 新しい認証を待っている Bot の問い合わせ
let lastBotSeen = 0;

function keyOk(req) {
  const got = Buffer.from(String(req.headers['x-verify-key'] || ''));
  const want = Buffer.from(SECRET);
  return SECRET && got.length === want.length && crypto.timingSafeEqual(got, want);
}
function takeJobs() {
  return queue.splice(0, queue.length).filter(j => waiting.has(j.id));
}
function wakeBot() {
  const list = botWaiters; botWaiters = [];
  for (const w of list) { clearTimeout(w.timer); w.send(takeJobs()); }
}

// 同じ IP から 1分に10回まで
const hits = new Map();
function tooMany(ip) {
  const now = Date.now();
  const list = (hits.get(ip) || []).filter(t => now - t < 60000);
  list.push(now); hits.set(ip, list);
  return list.length > 10;
}
setInterval(() => {
  const now = Date.now();
  for (const [ip, list] of hits) if (!list.some(t => now - t < 60000)) hits.delete(ip);
}, 60000).unref();

function json(res, code, data) {
  res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
  res.end(JSON.stringify(data));
}
function readBody(req, limit = 20000) {
  return new Promise((resolve, reject) => {
    let size = 0; const chunks = [];
    req.on('data', c => { size += c.length; if (size > limit) { reject(new Error('too big')); req.destroy(); } else chunks.push(c); });
    req.on('end', () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); } catch (e) { resolve({}); } });
    req.on('error', reject);
  });
}
function cleanFp(fp) {
  const out = {};
  if (!fp || typeof fp !== 'object' || Array.isArray(fp)) return out;
  for (const [k, v] of Object.entries(fp).slice(0, 20)) out[String(k).slice(0, 20)] = String(v).slice(0, 200);
  return out;
}

// ════════ bsre のマイページ（/bsre）════════
// 流れ：
//   1. お客様が Discord の「マイページ」→ Bot が出した専用リンク（/bsre?t=...。15分で切れる）を開く
//   2. ここが印を確かめて、そのブラウザに「だれか」をおぼえさせる（クッキー。30日）。アドレスから印を消して /bsre に移す
//   3. ページ（bsre.html）が /bsre/api/me などに聞く → ここが Bot に聞く（Bot が /api/bsre/jobs を見に来る）→ 答えをページに返す
// ページでできるのは、期限・コードの状態を見ること、延長の申し込み、設定（別売り）の申し込みと、買った設定を見ること。
// コードの有効化は Discord だけでする（ここには入口を作らない）。
// 買った設定の中身は、ページ（bsre.html）には入っていない。買った人が聞いたときだけ、Bot が答えの中に入れて返す。
// 認証（/verify）とは、印も、Bot とのやり取りの入口も別にしてある（片方だけ新しくしても、もう片方はこわれない）。
// お客様の期限などは、ここには置かない（聞かれるたびに Bot が REGeared で調べる）。
// おぼえている長さ（見られる期限）は、ページを開くたびに Bot がのばす（使い続けている人は切れない。下の takeSession）。
// 名前の頭の「__Host-」は、ブラウザの決まり：このサイトだけが、https で、付けたり変えたりできるクッキーになる
// （同じ puratya.com の下の、ほかの人のサイトから、にせのクッキーを入れられない）
const BSRE_COOKIE = '__Host-bsre_s';
const BSRE_WAIT = 28 * 1000;     // ページが Bot の答えを待つ長さ
const BSRE_CACHE = 10 * 1000;    // 同じ人の期限は、この間は Bot に聞き直さない（開き直しを続けても、Bot が忙しくならないように）

function b64(data) { return Buffer.from(data).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
// ページの中に書いてある <script> だけを動かす決まり（ほかから入りこんだ命令は動かない・ほかのサイトにデータを送れない）
function cspFor(html) {
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
    .map(m => `'sha256-${crypto.createHash('sha256').update(m[1].replace(/\r\n?/g, '\n'), 'utf8').digest('base64')}'`);
  return [
    "default-src 'none'", `script-src ${scripts.join(' ') || "'none'"}`,
    "style-src 'unsafe-inline' https://fonts.googleapis.com", 'font-src https://fonts.gstatic.com',
    "connect-src 'self'", "img-src 'self' data:", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'",
  ].join('; ');
}
const bsrePage = () => fresh('bsre.html', b => {
  const html = b.toString('utf8');
  return { html, csp: cspFor(html), version: crypto.createHash('sha256').update(html).digest('hex').slice(0, 8) };
});

// ---- 印（bsre_page.py と同じ形：「中身.署名」。署名は、種類の名前＋中身に付ける） ----
function mac(kind, body) { return crypto.createHmac('sha256', SECRET).update(kind + body).digest().subarray(0, 16); }
function signedParts(kind, token) {
  if (!SECRET || typeof token !== 'string' || token.length > 600) return null;
  const dot = token.indexOf('.');
  if (dot < 1) return null;
  const sig = unb64(token.slice(dot + 1)), want = mac(kind, token.slice(0, dot));
  if (sig.length !== want.length || !crypto.timingSafeEqual(sig, want)) return null;
  try {
    const parts = JSON.parse(unb64(token.slice(0, dot)).toString('utf8'));
    return Array.isArray(parts) ? parts : null;
  } catch (e) { return null; }
}
const isId = v => /^\d{5,20}$/.test(String(v));
// Bot が出したリンクの印：[ユーザーID, リンクの期限, 見られる期限, Bot だけが作れる印]
function bsreLink(token) {
  const p = signedParts('bsre-link:', token);
  if (!p || p.length < 4 || !isId(p[0]) || typeof p[3] !== 'string' || p[3].length > 64) return null;
  const now = Date.now() / 1000;
  if (!(Number(p[1]) > now) || !(Number(p[2]) > now)) return null;
  return { userId: String(p[0]), exp: Number(p[2]), proof: p[3] };
}
// ブラウザにおぼえさせる印（クッキー）：[ユーザーID, 見られる期限, Bot だけが作れる印]。リンクの印とは種類を変えてある
// （切れたリンクを、あとからクッキーとして使うことはできない）
function bsreCookieValue(who) {
  const body = b64(JSON.stringify([who.userId, who.exp, who.proof]));
  return body + '.' + b64(mac('bsre-session:', body));
}
function bsreCookie(who) {      // Set-Cookie に入れる文。見られる期限（who.exp）まで、ブラウザがおぼえる
  return `${BSRE_COOKIE}=${bsreCookieValue(who)}; Max-Age=${Math.floor(who.exp - Date.now() / 1000)}; Path=/; HttpOnly; Secure; SameSite=Lax`;
}
// Bot は、今の状態（me）の答えに session（新しい「見られる期限」と、その印）を付けてくることがある。
// ページを開くたびに期限をのばして、使い続けている人が切れないようにするため。
// のばすかどうかを決めるのは Bot（印は Bot にしか作れない）。ここでは答えから取り外して（ページには渡さない）、形だけ確かめる
function takeSession(answer) {
  const s = answer.session;
  delete answer.session;
  if (!s || typeof s !== 'object' || typeof s.proof !== 'string' || !s.proof || s.proof.length > 64) return null;
  const exp = Number(s.exp);
  return Number.isSafeInteger(exp) && exp > Date.now() / 1000 ? { exp, proof: s.proof } : null;
}
function cookieOf(req, name) {
  for (const part of String(req.headers.cookie || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return null;
}
function bsreSession(req) {
  const p = signedParts('bsre-session:', cookieOf(req, BSRE_COOKIE));
  if (!p || p.length < 3 || !isId(p[0]) || !(Number(p[1]) > Date.now() / 1000)) return null;
  return { userId: String(p[0]), exp: Number(p[1]), proof: String(p[2]) };
}

// ---- Bot とのやり取り（認証とは別の列） ----
const bsreQueue = [];             // まだ Bot に渡していない問い合わせ
const bsreWaiting = new Map();    // id → ページへの返事（Bot の答えを待っている）
let bsreBotWaiters = [];          // 新しい問い合わせを待っている Bot
let lastBsreBotSeen = 0;
const bsreCache = new Map();      // ユーザーID → { at, data }（少し前に聞いた期限）
const bsreAsking = new Map();     // ユーザーID → 今 Bot に聞いている最中の期限

function takeBsreJobs() {
  const jobs = bsreQueue.splice(0, bsreQueue.length).filter(j => bsreWaiting.has(j.id));
  for (const j of jobs) bsreWaiting.get(j.id).taken = true;
  return jobs;
}
function wakeBsreBot() {
  const list = bsreBotWaiters; bsreBotWaiters = [];
  for (const w of list) { clearTimeout(w.timer); w.send(takeBsreJobs()); }
}
// Bot に聞いて、答えを待つ。{ code: 返事の番号, data: ページに返すもの, session: Bot がのばした「見られる期限」（あれば） }
function bsreAsk(who, kind, extra) {
  if (Date.now() - lastBsreBotSeen > 90 * 1000) return Promise.resolve({ code: 503, data: { status: 'bot' } });   // Bot が止まっている
  const job = { id: crypto.randomBytes(12).toString('hex'), kind, user_id: who.userId, exp: who.exp, proof: who.proof, ...extra };
  return new Promise(resolve => {
    const entry = { taken: false };
    const timer = setTimeout(() => {
      bsreWaiting.delete(job.id);
      // Bot がまだ受け取っていなければ、何も起きていない。受け取ったあとなら、まだ途中かもしれない（slow）
      resolve(entry.taken ? { code: 200, data: { status: 'slow' } } : { code: 503, data: { status: 'bot' } });
    }, BSRE_WAIT);
    entry.done = (data, session) => { clearTimeout(timer); bsreWaiting.delete(job.id); resolve({ code: 200, data, session }); };
    bsreWaiting.set(job.id, entry);
    bsreQueue.push(job); wakeBsreBot();
  });
}
function bsreMe(who) {
  const hit = bsreCache.get(who.userId);
  if (hit && Date.now() - hit.at < BSRE_CACHE) return Promise.resolve({ code: 200, data: hit.data });
  let asking = bsreAsking.get(who.userId);
  if (!asking) {
    asking = bsreAsk(who, 'me', {}).then(r => {
      bsreAsking.delete(who.userId);
      // 確認を待っている申し込み（延長・設定）があるあいだは、おぼえない（確認されたら、次に聞いたときすぐ変わるように）
      const waiting = !!r.data.renewal || !!(r.data.configs && r.data.configs.pending);
      if (r.code === 200 && (r.data.status === 'ok' || r.data.status === 'none') && !waiting) bsreCache.set(who.userId, { at: Date.now(), data: r.data });
      return r;
    });
    bsreAsking.set(who.userId, asking);
  }
  return asking;
}
setInterval(() => {
  const now = Date.now();
  for (const [id, hit] of bsreCache) if (now - hit.at > BSRE_CACHE) bsreCache.delete(id);
}, 60000).unref();
// 同じ人から、1分に max 回まで
function limited(key, max) {
  const now = Date.now();
  const list = (hits.get(key) || []).filter(t => now - t < 60000);
  list.push(now); hits.set(key, list);
  return list.length > max;
}
// このページからの呼び出しだけ受け付ける（ほかのサイトから、お客様のブラウザを使って勝手に呼ばせない）。
// ブラウザが付ける Sec-Fetch-Site が「同じサイトから」でなければ断る（古いブラウザは付けないので、ないときは通す）。
// 送る操作（POST）は、ページが付ける目印のヘッダーも見る（ほかのサイトからは、このヘッダーを付けて送れない）
function fromOurPage(req) {
  const site = req.headers['sec-fetch-site'];
  return (!site || site === 'same-origin') && (req.method !== 'POST' || req.headers['x-bsre'] === '1');
}

async function bsreRoute(req, res, url) {
  const p = url.pathname.replace(/\/+$/, '');
  if ((req.method === 'GET' || req.method === 'HEAD') && p === '/bsre') {
    const page = bsrePage();
    if (!page) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('準備中です'); }
    const t = url.searchParams.get('t');
    if (t) {
      // 印が正しければおぼえて、印のないアドレスに移す（アドレスや履歴に、印を残さない）。
      // 切れたリンクのときは何もしない（前におぼえた分がまだ使えれば、そのまま見られる）
      const who = bsreLink(t);
      const headers = { Location: '/bsre', 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' };
      if (who) headers['Set-Cookie'] = bsreCookie(who);
      res.writeHead(302, headers); return res.end();
    }
    res.writeHead(200, { ...PAGE_HEADERS, 'Content-Security-Policy': page.csp, 'X-Robots-Tag': 'noindex, nofollow', 'X-Page-Version': page.version });
    return res.end(page.html);
  }
  if (p.startsWith('/bsre/api/')) {
    if (!fromOurPage(req)) return json(res, 403, { status: 'error' });
    const who = bsreSession(req);
    if (!who) return json(res, 401, { status: 'login' });
    if (req.method === 'GET' && p === '/bsre/api/me') {
      if (limited('me:' + who.userId, 40)) return json(res, 429, { status: 'busy' });
      const r = await bsreMe(who);
      if (r.session) res.setHeader('Set-Cookie', bsreCookie({ userId: who.userId, ...r.session }));    // 見られる期限がのびた
      return json(res, r.code, r.data);
    }
    // 設定（別売り）の今の状態だけを聞く。お支払いの確認を待っているあいだ、ページが少しおきに聞く。
    // Bot は自分の記録を見るだけで答えられるので（REGeared には聞かない）、おぼえずに、毎回 Bot に聞く
    if (req.method === 'GET' && p === '/bsre/api/configs') {
      if (limited('cfgs:' + who.userId, 20)) return json(res, 429, { status: 'busy' });
      const r = await bsreAsk(who, 'configs', {});
      return json(res, r.code, r.data);
    }
    // ここから送れるのは、延長の申し込みと、設定の申し込みだけ（どちらも、PayPayリンクが担当に届くだけ。値段は Bot が決める）。
    // コードの有効化は、Discord の「bsreコード」のチャンネルだけでする
    // （有効化する所は1つにする。リンクを人に渡されても、その人はコードを送れない）
    if (req.method === 'POST' && (p === '/bsre/api/extend' || p === '/bsre/api/config')) {
      const data = await readBody(req);
      const url = String(data.url || '').trim().slice(0, 300);
      let r;
      if (p === '/bsre/api/extend') {
        if (limited('ext:' + who.userId, 5)) return json(res, 429, { status: 'busy' });
        r = await bsreAsk(who, 'extend', { guide: data.guide === true, url });
      } else {
        if (limited('cfg:' + who.userId, 5)) return json(res, 429, { status: 'busy' });
        r = await bsreAsk(who, 'config', { plan: String(data.plan || '').slice(0, 40), url });
      }
      bsreCache.delete(who.userId);     // 申し込みの状態が変わったかもしれないので、次は Bot に聞き直す
      return json(res, r.code, r.data);
    }
  }
  res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
}

// Bot の側：問い合わせを取りに来る（/api/bsre/jobs）・答えを返す（/api/bsre/result）
// ページ（bsre.html）を置いていないあいだは 404 を返す（Bot は「まだ入っていない」と分かって、リンクを出さない）
async function bsreBotRoute(req, res, url) {
  if (!keyOk(req)) return json(res, 403, { error: 'key' });
  if (!bsrePage()) return json(res, 404, { error: 'no page' });
  if (req.method === 'GET' && url.pathname === '/api/bsre/jobs') {
    lastBsreBotSeen = Date.now();
    const jobs = takeBsreJobs();
    // ?wait=0 は、待たずにすぐ返す（Bot が起動したとき、つながるかをすぐ確かめるため）
    if (jobs.length || url.searchParams.get('wait') === '0') return json(res, 200, { jobs });
    const w = { send: list => json(res, 200, { jobs: list }) };
    w.timer = setTimeout(() => { bsreBotWaiters = bsreBotWaiters.filter(x => x !== w); w.send([]); }, POLL_WAIT);
    bsreBotWaiters.push(w);
    res.on('close', () => { clearTimeout(w.timer); bsreBotWaiters = bsreBotWaiters.filter(x => x !== w); });
    return;
  }
  if (req.method === 'POST' && url.pathname === '/api/bsre/result') {
    lastBsreBotSeen = Date.now();
    const data = await readBody(req, 200000);     // 買った設定の中身が入るので、少し大きめまで受ける（Bot からしか来ない）
    const entry = bsreWaiting.get(String(data.id || ''));
    const answer = data.data && typeof data.data === 'object' && !Array.isArray(data.data) && typeof data.data.status === 'string'
      ? data.data : { status: 'error' };
    const session = takeSession(answer);
    if (entry) entry.done(answer, session);
    return json(res, 200, { ok: !!entry });
  }
  res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
}

const server = http.createServer(async (req, res) => {
  let url;
  try { url = new URL(req.url, 'http://x'); }      // 「//」のような読めないアドレスで、サイトごと止まらないように
  catch (e) { res.writeHead(400, { 'Content-Type': 'text/plain' }); return res.end('bad request'); }
  try {
    if (url.pathname === '/bsre' || url.pathname.startsWith('/bsre/')) return await bsreRoute(req, res, url);
    if (url.pathname.startsWith('/api/bsre/')) return await bsreBotRoute(req, res, url);
    if (req.method === 'GET' && url.pathname === '/verify') {
      const info = tokenInfo(url.searchParams.get('t') || '');
      if (!info) { res.writeHead(400, {...PAGE_HEADERS, 'X-Page-Version': pageVersion()}); return res.end(render(null, null, null, 'expired')); }
      res.writeHead(200, {...PAGE_HEADERS, 'X-Page-Version': pageVersion()});
      return res.end(render(url.searchParams.get('t'), info.name, info.avatar, null));
    }
    if (req.method === 'GET' && url.pathname === '/verify/logo.jpg' && logoBytes()) {
      res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Cache-Control': 'public, max-age=86400' });
      return res.end(logoBytes());
    }
    if (req.method === 'POST' && url.pathname === '/verify/done') {
      const ip = clientIp(req);
      if (tooMany(ip)) return json(res, 429, { status: 'error' });
      const data = await readBody(req);
      const info = tokenInfo(data.t);
      if (!info) return json(res, 400, { status: 'expired' });
      if (Date.now() - lastBotSeen > 90 * 1000) return json(res, 503, { status: 'error' });   // Bot が止まっている
      const job = {
        id: crypto.randomBytes(12).toString('hex'), user_id: info.userId, guild_id: info.guildId, ip,
        fp: cleanFp(data.fp), marker: String(data.marker || '').slice(0, 80) || null,
      };
      const answer = await new Promise(resolve => {
        const timer = setTimeout(() => { waiting.delete(job.id); resolve('error'); }, ANSWER_WAIT);
        waiting.set(job.id, s => { clearTimeout(timer); waiting.delete(job.id); resolve(s); });
        queue.push(job); wakeBot();
      });
      return json(res, 200, { status: answer });
    }
    if (req.method === 'GET' && url.pathname === '/api/jobs') {
      if (!keyOk(req)) return json(res, 403, { error: 'key' });
      lastBotSeen = Date.now();
      const jobs = takeJobs();
      if (jobs.length) return json(res, 200, { jobs });
      const w = { send: list => json(res, 200, { jobs: list }) };
      w.timer = setTimeout(() => { botWaiters = botWaiters.filter(x => x !== w); w.send([]); }, POLL_WAIT);
      botWaiters.push(w);
      res.on('close', () => { clearTimeout(w.timer); botWaiters = botWaiters.filter(x => x !== w); });
      return;
    }
    if (req.method === 'POST' && url.pathname === '/api/result') {
      if (!keyOk(req)) return json(res, 403, { error: 'key' });
      lastBotSeen = Date.now();
      const data = await readBody(req);
      const done = waiting.get(String(data.id || ''));
      if (done) done(messages()[data.status] ? data.status : 'error');
      return json(res, 200, { ok: !!done });
    }
    if (req.method === 'GET' && url.pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' });
      const page = bsrePage();
      return res.end(`${BRAND} verify: ${SECRET ? 'ready' : 'VERIFY_SECRET がありません'} / bot: ${Date.now() - lastBotSeen < 90000 ? 'つながっています' : 'まだ来ていません'}` +
                     ` / bsre: ${page ? page.version : 'ページがありません'}・bot: ${Date.now() - lastBsreBotSeen < 90000 ? 'つながっています' : 'まだ来ていません'}`);
    }
    res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
  } catch (e) {
    console.error(e);
    if (!res.headersSent) json(res, 500, { status: 'error' });
  }
});

// 思わぬエラーが1つ出ても、サイトごと止めない（記録だけして続ける）
process.on('unhandledRejection', e => console.error('unhandledRejection', e));

server.listen(PORT, () => {
  console.log(`認証ページ :${PORT}` + (SECRET ? '' : '（VERIFY_SECRET がありません。Bot と同じ文字を入れてください）'));
});
