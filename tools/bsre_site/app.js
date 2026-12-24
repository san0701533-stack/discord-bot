
// ═════════ 期限・コード・延長 ═════════
// 本番（LIVE）：このサイトの /bsre/api/… に聞く。サイトが Bot に聞いて、Bot が調べた本物の期限・コードが返る。
//   だれが開いたかは、Discord の「マイページ」から開いたときにブラウザがおぼえた印（クッキー）で分かる。ここでは何も送らなくてよい。
// 見本：決まった見本の数字を出す。送っても何も起きない。
// お客様の名前・機種など、外から来た文字は、必ず textContent で入れる（HTML として読ませない）。
const LIVE = /*LIVE*/false;
const SAMPLE = {status: 'ok', name: 'サンプル', period: 'ok', now: Math.floor(Date.now() / 1000), until: Math.floor(Date.now() / 1000) + 29 * 86400 + 5 * 3600,
  activated: true, device: 'iPhone 17', renewal: null, price: 8000, guide_price: 5000, term: '1ヶ月'};
const pause = ms => new Promise(r => setTimeout(r, ms));
async function ask(path, data) {                     // 答えは {status: …}。つながらないときは offline、印が切れていたら login
  if (!LIVE) { await pause(450); return data ? {status: 'sample'} : SAMPLE; }
  let res;
  try {
    res = await fetch('/bsre/api/' + path, data
      ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Bsre': '1'}, body: JSON.stringify(data), cache: 'no-store'}
      : {cache: 'no-store'});
  } catch (e) { return {status: 'offline'}; }
  let got = null;
  try { got = await res.json(); } catch (e) {}
  return got && typeof got.status === 'string' ? got : {status: res.status === 401 ? 'login' : 'error'};
}

const two = n => String(n).padStart(2, '0'), yen = n => '¥' + Number(n).toLocaleString('ja-JP');
const dayTime = ts => { const d = new Date(ts * 1000); return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${d.getHours()}:${two(d.getMinutes())}`; };
const leftParts = sec => sec >= 86400 ? [Math.floor(sec / 86400), '日'] : sec >= 3600 ? [Math.floor(sec / 3600), '時間'] : [Math.max(1, Math.floor(sec / 60)), '分'];
const mk = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const put = (id, ...kids) => { const e = $(id); e.textContent = ''; e.append(...kids); };
const say = (id, text, kind) => { const e = $(id); e.textContent = text || ''; e.className = 'msg' + (kind ? ' ' + kind : ''); };

// 期限が出せないとき：[大きい文, 小さい文, 「もう一度読み込む」を出すか]
const STOP = {
  login: ['リンクの期限が切れています。', 'Discord の「bsreコード」のチャンネルで「マイページ」を押して、もう一度開いてください。', false],
  none: ['RSGY で bsre 本体を買った記録が見つかりませんでした。', '買ったはずのときや、別の Discord のアカウントで買ったときは、サーバーでチケットを開いてお知らせください。', false],
  closed: ['このページは、今は使えません。', 'RSGY のサーバーで bsre を買った方だけが使えます。使えるはずのときは、サーバーでチケットを開いてお知らせください。', false],
};
const STOP_OTHER = ['今、読み込めませんでした。', '少し待ってから、もう一度お試しください。', true];
// ブラウザが Cookie を止めていると、だれが開いたかをおぼえられないので、何度リンクを開いても見られない
const STOP_COOKIE = ['このブラウザでは開けませんでした。', 'ブラウザの設定で Cookie（クッキー）が止められています。使えるようにしてから、Discord の「マイページ」をもう一度押してください。', false];
const RENEWAL = {
  link_sent: '延長の PayPayリンクは、もう受け付けています。受け取りの確認をお待ちください。',
  paid: '延長のお支払いは、もう確認できています。今、延長の手続きをしています。終わったら DM でお知らせします。',
};
const TICKET = 'サーバーでチケットを開いて「bsre 延長」とお知らせください。';
const SEND_MSG = {busy: '少し時間をおいてから、もう一度お試しください。', sample: '見本なので、ここではまだ動きません。'};
const SEND_OTHER = '今、送れませんでした。少し待ってから、もう一度お試しください。';
const CODE_MSG = {
  bad_code: 'うまく読み取れませんでした。bsre のアプリの「ログイン失敗」の画面で「コピー」を押してから、そのまま貼り付けてください。',
  not_found: 'そのコードが見つかりませんでした。コードが新しくなっているかもしれません。bsre のアプリを開き直して、「ログイン失敗」の画面で「コピー」を押してから、もう一度貼り付けてください。',
  expired: 'bsre の期限が切れています。続けて使いたいときは、「期限を延ばす」から延長してください。',
  none: 'RSGY で bsre 本体を買った記録が見つかりませんでした。買ったはずのときは、サーバーでチケットを開いてお知らせください。',
  failed: '今、うまく使えるようにできませんでした。少し待ってから、もう一度お試しください。何回やってもだめなときは、サーバーでチケットを開いてお知らせください。',
  slow: '時間がかかっています。少し待ってから、bsre のアプリを開き直してみてください。まだ「ログイン失敗」と出るときは、もう一度コードを送ってください。',
};
const EXT_MSG = {
  bad_url: 'PayPay受け取りリンクの形が違うようです。https://pay.paypay.ne.jp/... のリンクを、そのまま貼り付けてください。',
  none: 'こちらで買った bsre が見つかりませんでした。' + TICKET,
  forever: 'お客様の bsre は期限がないので、延長はいりません。',
  regear: '今、期限を確かめられませんでした。少し待ってから、もう一度お試しください。',
  dm: 'PayPayリンクを担当に送れませんでした。少し時間をおいて、もう一度お試しください。だめなときは、' + TICKET,
  off: '今は、ここから延長を受け付けていません。' + TICKET,
  slow: '時間がかかっています。少し待ってから、このページを開き直してください。申し込みができていれば、「もう受け付けています」と出ます。',
};

const PANES = ['k-main', 'k-stop', 'f-code', 'f-ext'];
let me = null, meAt = 0, asking = false, sending = false, shown = 'k-main', note = null;   // note＝期限の下に出す一言（[文, 種類]）
function pane(id, again) {                           // 期限のページの中で、出すものを切りかえる
  shown = id;
  for (const p of PANES) { const e = $(p); e.hidden = p !== id; e.classList.toggle('swap', p === id && !!again); }
  if (again) $('content').scrollTop = 0;
}
// 残りの時間は、Bot の時計で数える（スマホの時計がずれていても、合うように）
const leftNow = d => d.until - (d.now ? d.now + (Date.now() - meAt) / 1000 : Date.now() / 1000);
function paint() {
  const d = me, inForm = shown === 'f-code' || shown === 'f-ext';
  $('user').textContent = d && d.name ? d.name + ' さん' : '';
  if (d && d.status !== 'ok') {
    const [big, small, retry] = d.status === 'login' && navigator.cookieEnabled === false ? STOP_COOKIE : STOP[d.status] || STOP_OTHER;
    $('k-stop-t').textContent = big; $('k-stop-s').textContent = small; $('k-reload').hidden = !retry;
    if (shown !== 'k-stop') pane('k-stop', inForm);
    return;
  }
  if (shown === 'k-stop') pane('k-main', true);
  const code = $('k-go-code'), ext = $('k-go-ext');
  if (!d) {                                          // 読み込んでいるあいだ
    for (const id of ['k-left', 'k-until', 'k-code']) put(id, mk('span', 'dim', '—'));
    code.hidden = ext.hidden = false; code.disabled = ext.disabled = true; ext.classList.remove('main');
    return say('k-note', '読み込んでいます');
  }
  if (d.period === 'end') {
    put('k-left', '切れています');
    put('k-until', d.until ? dayTime(d.until) + ' に切れました' : mk('span', 'dim', '—'));
    put('k-code', mk('span', 'dim', '期限が切れているので、今は使えません'));
  } else {
    if (d.period === 'frozen') { put('k-left', '止まっています', mk('small', '', 'コードを有効化すると、進み始めます')); put('k-until', mk('span', 'dim', '—')); }
    else if (d.period === 'forever' || !d.until) { put('k-left', '期限なし'); put('k-until', 'ずっと使えます'); }
    else { const [n, unit] = leftParts(Math.max(0, leftNow(d))); put('k-left', mk('span', 'n', n), unit); put('k-until', dayTime(d.until) + ' まで'); }
    if (d.activated) put('k-code', mk('i', 'dot'), '有効化済み', ...(d.device ? [mk('small', '', d.device)] : []));
    else put('k-code', mk('i', 'dot off'), 'まだ有効化していません');
  }
  code.disabled = ext.disabled = false;
  code.hidden = d.period === 'end';                  // 期限が切れているあいだは、コードを送っても使えない
  ext.hidden = d.period === 'forever' || !!d.renewal;
  ext.classList.toggle('main', code.hidden);
  if (note) say('k-note', note[0], note[1]); else say('k-note', RENEWAL[d.renewal] || '');
}
async function load(force) {
  // さっき聞いたばかりなら、聞き直さない（期限が出ているときは1分、出せなかったときは5秒）
  if (asking || (!force && me && Date.now() - meAt < (me.status === 'ok' ? 60000 : 5000))) return;
  asking = true;
  if (!me || me.status !== 'ok') { me = null; paint(); }    // 前に出した期限があれば、読み込んでいるあいだも出したままにする
  const d = await ask('me');
  asking = false; me = d; meAt = Date.now(); paint();
  showLogin();
}
// リンクが切れているときは、最初の画面のままだと何も分からないので、期限のページを開いて知らせる
function showLogin() { if (me && me.status === 'login' && body.classList.contains('home') && location.hash.length <= 1) location.hash = '#kigen'; }

// フォームを送る（送っているあいだは、ボタンを押せなくする）。答えを返す
async function send(form, path, data) {
  if (sending) return null;
  sending = true;
  const buttons = [...form.querySelectorAll('button')], main = form.querySelector('[type=submit]'), label = main.textContent;
  buttons.forEach(b => { b.disabled = true; }); main.textContent = '送っています';
  const r = await ask(path, data);
  buttons.forEach(b => { b.disabled = false; }); main.textContent = label; sending = false;
  if (r.status === 'login' || r.status === 'closed') { me = r; paint(); return null; }      // もう使えない：期限のページで知らせる
  return r;
}
const back = () => { pane('k-main', true); paint(); };

// ---- コードを有効化する ----
$('k-go-code').addEventListener('click', () => { $('c-code').value = ''; say('c-msg'); pane('f-code', true); });
$('f-code').addEventListener('submit', async e => {
  e.preventDefault();
  const code = $('c-code').value.trim();
  if (!code) return say('c-msg', 'bsre のアプリの「ログイン失敗」の画面で「コピー」を押してから、上の四角に貼り付けてください。', 'warn');
  say('c-msg');
  const r = await send(e.currentTarget, 'activate', {code});
  if (!r) return;
  if (r.status !== 'ok') return say('c-msg', CODE_MSG[r.status] || SEND_MSG[r.status] || SEND_OTHER, r.status === 'sample' ? '' : 'warn');
  note = ['bsre が使えるようになりました' + (r.device ? `（${r.device}）` : '') + '。bsre のアプリを一度閉じて、開き直してください。', 'good'];
  back(); load(true);
});

// ---- 期限を延ばす ----
const withGuide = () => $('f-ext').querySelector('input[name=plan]:checked').value === '1';
function fillExt() {
  const d = me;
  if (!d || d.status !== 'ok') return;
  $('e-lead').textContent = `延長できるのは ${d.term} ${yen(d.price)} です。お支払いは PayPay です。`;
  const lines = d.period === 'end' ? [d.until ? `今の期限：${dayTime(d.until)} に切れています` : '今の期限：もう切れています',
                                       '期限が切れているので、延長したあと、bsre のアプリに出るコードをもう一度送ってもらいます']
    : d.period === 'frozen' ? ['今の期限：止まっています（コードを有効化すると、進み始めます）']
    : [`今の期限：${dayTime(d.until)} まで`, `延長すると、今の期限から ${d.term} 延びます。コードは、送り直さなくて大丈夫です`];
  if (d.name) lines.unshift(`延長するのは、${d.name} さんの bsre です`);     // だれの分を払うのかを、送る前に見せる
  put('e-now', ...lines.flatMap((t, i) => i ? [mk('br'), t] : [t]));
  $('e-p0').textContent = yen(d.price); $('e-p1').textContent = yen(d.price + d.guide_price);
  $('e-url-l').textContent = `PayPay受け取りリンク（${(d.price + (withGuide() ? d.guide_price : 0)).toLocaleString('ja-JP')}円）`;
}
$('k-go-ext').addEventListener('click', () => { $('f-ext').reset(); say('e-msg'); fillExt(); pane('f-ext', true); });
$('f-ext').addEventListener('change', fillExt);
$('f-ext').addEventListener('submit', async e => {
  e.preventDefault();
  const url = $('e-url').value.trim();
  if (!/https?:\/\/pay\.paypay\.ne\.jp\/[A-Za-z0-9_-]+/i.test(url)) return say('e-msg', EXT_MSG.bad_url, 'warn');
  say('e-msg');
  const r = await send(e.currentTarget, 'extend', {guide: withGuide(), url});
  if (!r) return;
  if (r.status === 'pending') { note = null; back(); return load(true); }     // もう申し込んである
  if (r.status !== 'ok') return say('e-msg', EXT_MSG[r.status] || SEND_MSG[r.status] || SEND_OTHER, r.status === 'sample' ? '' : 'warn');
  note = [`bsre の延長（${yen(r.amount)}）の PayPayリンクを受け付けました。今、担当のスタッフが受け取りを確かめています。お客様がすることはありません。確認できたら延長して、DM でお知らせします。`, 'good'];
  back(); load(true);
});

document.querySelectorAll('[data-cancel]').forEach(b => b.addEventListener('click', back));
$('k-reload').addEventListener('click', () => load(true));
document.querySelectorAll('[data-demo]').forEach(b => b.addEventListener('click', () => {      // 見本だけにあるボタン
  b.closest('.view').querySelector('.msg').textContent = '見本なので、ここではまだ動きません。';
}));
addEventListener('hashchange', () => {
  if (location.hash === '#kigen') return load();     // 開くたびに、古くなっていれば聞き直す
  setTimeout(() => { if (location.hash !== '#kigen' && !sending) { note = null; if (shown !== 'k-stop') pane('k-main'); paint(); } }, 450);   // 閉じたら、はじめの形に戻しておく
});
document.addEventListener('visibilitychange', () => { if (!document.hidden && location.hash === '#kigen') load(); });
document.addEventListener('rsgy-home', showLogin);

// ═════════ 機能のページ：種類でしぼる ═════════
// 一覧そのものは、作るとき（build.py）に features.json から入れてある。ここは、上のバーで種類を選んだときの切りかえだけ
(() => {
  const rail = $('f-rail'), list = $('f-list'), content = $('content'), mark = $('f-mark'), view = $('p-kino');
  const inner = rail.firstElementChild, buttons = [...rail.querySelectorAll('.rc')], groups = [...list.querySelectorAll('.fg')];
  // バーが上に付く所までの、スクロールの量（バーのすぐ上に置いた目印 mark の下の端）
  const stickAt = () => mark.getBoundingClientRect().bottom - content.getBoundingClientRect().top + content.scrollTop;
  let waiting = false;
  const check = () => { waiting = false; rail.classList.toggle('stuck', !view.hidden && content.scrollTop >= stickAt() - .5); };
  content.addEventListener('scroll', () => { if (!waiting) { waiting = true; requestAnimationFrame(check); } }, { passive: true });
  rail.addEventListener('click', e => {
    const btn = e.target.closest('.rc');
    if (!btn || btn.classList.contains('on')) return;
    buttons.forEach(b => { const on = b === btn; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
    groups.forEach(g => { g.hidden = !!btn.dataset.cat && g.dataset.cat !== btn.dataset.cat; });
    list.classList.toggle('one', !!btn.dataset.cat);
    // 下まで読んでいたら、一覧の頭（バーが上に付いた所）まで戻す。まだそこまで行っていなければ、動かさない
    const top = Math.ceil(stickAt());
    if (content.scrollTop > top) content.scrollTop = top;
    list.classList.remove('swap'); void list.offsetWidth; list.classList.add('swap');
    inner.scrollTo({ left: btn.offsetLeft - (inner.clientWidth - btn.offsetWidth) / 2, behavior: reduce ? 'auto' : 'smooth' });
  });
  // マウスの画面では、バーの上でホイールを回すと横に流れる（指でなぞれないので）
  inner.addEventListener('wheel', e => {
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || inner.scrollWidth <= inner.clientWidth) return;
    inner.scrollLeft += e.deltaY; e.preventDefault();
  }, { passive: false });
})();

// ═════════ はじめる ═════════
paint();
play();
requestAnimationFrame(frame);
load(true);
