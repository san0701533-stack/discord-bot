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
  res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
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

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  try {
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
      return res.end(`${BRAND} verify: ${SECRET ? 'ready' : 'VERIFY_SECRET がありません'} / bot: ${Date.now() - lastBotSeen < 90000 ? 'つながっています' : 'まだ来ていません'}`);
    }
    res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
  } catch (e) {
    console.error(e);
    if (!res.headersSent) json(res, 500, { status: 'error' });
  }
});

server.listen(PORT, () => {
  console.log(`認証ページ :${PORT}` + (SECRET ? '' : '（VERIFY_SECRET がありません。Bot と同じ文字を入れてください）'));
});
