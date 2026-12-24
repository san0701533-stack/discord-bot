
// ═════════ 期限・コードの状態・延長／設定（別売り） ═════════
// コードの有効化は、ここからはできない（Discord の「bsreコード」のチャンネルの「コードを送る」だけ）。ここでは、有効化済みかを見せるだけ
// 本番（LIVE）：このサイトの /bsre/api/… に聞く。サイトが Bot に聞いて、Bot が調べた本物の期限・コードが返る。
//   だれが開いたかは、Discord の「マイページ」から開いたときにブラウザがおぼえた印（クッキー）で分かる。ここでは何も送らなくてよい。
// 見本：決まった見本の数字を出す。送っても何も起きない。
// お客様の名前・機種など、外から来た文字は、必ず textContent で入れる（HTML として読ませない）。
const LIVE = /*LIVE*/false;
// 設定（configs）の見本は、作るとき（build.py）に入れる：売っているもの（名前・値段・一言）は本物、表の値は見本。本番用には何も入れない
const SAMPLE = {status: 'ok', name: 'サンプル', period: 'ok', now: Math.floor(Date.now() / 1000), until: Math.floor(Date.now() / 1000) + 29 * 86400 + 5 * 3600,
  activated: true, device: 'iPhone 17', renewal: null, price: 8000, guide_price: 2000, guide_free: false, guide_word: 'bsre 入れ直し', term: '1ヶ月', configs: /*CONFIGS*/null};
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
const EXT_MSG = {
  bad_url: 'PayPay受け取りリンクの形が違うようです。https://pay.paypay.ne.jp/... のリンクを、そのまま貼り付けてください。',
  none: 'こちらで買った bsre が見つかりませんでした。' + TICKET,
  forever: 'お客様の bsre は期限がないので、延長はいりません。',
  regear: '今、期限を確かめられませんでした。少し待ってから、もう一度お試しください。',
  dm: 'PayPayリンクを担当に送れませんでした。少し時間をおいて、もう一度お試しください。だめなときは、' + TICKET,
  off: '今は、ここから延長を受け付けていません。' + TICKET,
  slow: '時間がかかっています。少し待ってから、このページを開き直してください。申し込みができていれば、「もう受け付けています」と出ます。',
};

// ページの中で切りかえて出すもの（k＝期限のページ、s＝設定のページ）。それぞれ、はじめの1つが「いつもの形」
const PANES = {k: ['k-main', 'k-stop', 'f-ext'], s: ['s-main', 's-stop', 'f-cfg', 's-view']};
const shown = {k: 'k-main', s: 's-main'};
let me = null, meAt = 0, asking = false, sending = false, note = null;   // note＝期限の下に出す一言（[文, 種類]）
function pane(id, again) {                           // ページの中で、出すものを切りかえる
  const group = Object.keys(PANES).find(g => PANES[g].includes(id));
  shown[group] = id;
  for (const p of PANES[group]) { const e = $(p); e.hidden = p !== id; e.classList.toggle('swap', p === id && !!again); }
  if (again) $('content').scrollTop = 0;
}
// 出せないときの文：[大きい文, 小さい文, 「もう一度読み込む」を出すか]
const stopText = d => d.status === 'login' && navigator.cookieEnabled === false ? STOP_COOKIE : STOP[d.status] || STOP_OTHER;
// 残りの時間は、Bot の時計で数える（スマホの時計がずれていても、合うように）
const leftNow = d => d.until - (d.now ? d.now + (Date.now() - meAt) / 1000 : Date.now() / 1000);
function paint() {
  $('user').textContent = me && me.name ? me.name + ' さん' : '';
  paintKigen(); paintSettei();
}
function paintKigen() {
  const d = me, inForm = shown.k === 'f-ext';
  if (d && d.status !== 'ok') {
    const [big, small, retry] = stopText(d);
    $('k-stop-t').textContent = big; $('k-stop-s').textContent = small; $('k-reload').hidden = !retry;
    if (shown.k !== 'k-stop') pane('k-stop', inForm);
    return;
  }
  if (shown.k === 'k-stop') pane('k-main', true);
  const ext = $('k-go-ext'), hint = $('k-hint');
  if (!d) {                                          // 読み込んでいるあいだ
    for (const id of ['k-left', 'k-until', 'k-code']) put(id, mk('span', 'dim', '—'));
    ext.hidden = hint.hidden = false; ext.disabled = true; ext.classList.remove('main');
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
  ext.disabled = false;
  ext.hidden = d.period === 'forever' || !!d.renewal;
  hint.hidden = d.period === 'end';                  // 期限が切れているあいだは、コードを送っても使えないので、案内しない
  ext.classList.toggle('main', d.period === 'end' || d.period === 'soon');     // 期限が近い・切れているときだけ、目立たせる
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
  if (r.status === 'login' || r.status === 'closed') { me = r; paint(); return null; }      // もう使えない：そのページで知らせる
  return r;
}
const back = group => { pane(PANES[group][0], true); paint(); };

// ---- 期限を延ばす ----
// 入れ方の案内も付けるか。案内がずっと無料の人（一度払ってある）には選ばせない（Bot の側でも、案内の分はもらわない）
const withGuide = () => !(me && me.guide_free) && $('f-ext').querySelector('input[name=plan]:checked').value === '1';
function fillExt() {
  const d = me;
  if (!d || d.status !== 'ok') return;
  $('e-lead').textContent = `延長できるのは ${d.term} ${yen(d.price)} です。お支払いは PayPay です。`;
  const lines = d.period === 'end' ? [d.until ? `今の期限：${dayTime(d.until)} に切れています` : '今の期限：もう切れています',
                                       '期限が切れているので、延長したあと、bsre のアプリに出るコードを、Discord の「bsreコード」のチャンネルからもう一度送ってもらいます']
    : d.period === 'frozen' ? ['今の期限：止まっています（コードを有効化すると、進み始めます）']
    : [`今の期限：${dayTime(d.until)} まで`, `延長すると、今の期限から ${d.term} 延びます。コードは、送り直さなくて大丈夫です`];
  if (d.name) lines.unshift(`延長するのは、${d.name} さんの bsre です`);     // だれの分を払うのかを、送る前に見せる
  put('e-now', ...lines.flatMap((t, i) => i ? [mk('br'), t] : [t]));
  $('e-p0').textContent = yen(d.price); $('e-p1').textContent = yen(d.price + d.guide_price);
  $('e-plans').hidden = !!d.guide_free; $('e-free').hidden = !d.guide_free;
  $('e-once').textContent = `案内の ${yen(d.guide_price)} は、一度だけです。次からの入れ方の案内は、ずっと無料になります`;
  $('e-free').textContent = '入れ方の案内は、お支払い済みなので、ずっと無料です。' + (d.guide_word ? `必要なときは、サーバーでチケットを開いて「${d.guide_word}」と送ってください。` : '');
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
  if (r.status === 'pending') { note = null; back('k'); return load(true); }     // もう申し込んである
  if (r.status !== 'ok') return say('e-msg', EXT_MSG[r.status] || SEND_MSG[r.status] || SEND_OTHER, r.status === 'sample' ? '' : 'warn');
  note = [`bsre の延長（${yen(r.amount)}）の PayPayリンクを受け付けました。今、担当のスタッフが受け取りを確かめています。お客様がすることはありません。確認できたら延長して、DM でお知らせします。`, 'good'];
  back('k'); load(true);
});

// ═════════ 設定のページ：売っている設定・買う・買った設定の表 ═════════
// 売っているもの（名前・値段・一言）と、買った分の表は、Bot の答え（me.configs）で来る。
// 買っていない設定の表は、ここ（ページ）には来ない。なので、ページの中をのぞいても、買っていない設定は見られない
// configs：plans（売るもの）／pending（確認を待っている申し込み）／have（買ってある中身の名前）／set_names（中身の題名）／content（買った分の表）
const CFG_MSG = {
  bad_url: EXT_MSG.bad_url,
  owned: 'この設定は、もう買ってあります。設定の一覧に戻ると、表を見られます。',
  not_ready: 'この設定は、まだ準備中です。',
  bad_plan: 'この設定は、今は申し込めません。ページを開き直してください。',
  dm: 'PayPayリンクを担当に送れませんでした。少し時間をおいて、もう一度お試しください。だめなときは、サーバーでチケットを開いて「bsre 設定」とお知らせください。',
  slow: '時間がかかっています。少し待ってから、このページを開き直してください。申し込みができていれば、「受け取りの確認を待っています」と出ます。',
};
let cfgNote = null, cfgPlan = null;                  // 一覧の下に出す一言（[文, 種類]）／今、買おうとしている・見ている設定（id）
const cfgOf = id => me && me.configs ? me.configs.plans.find(p => p.id === id) : null;
// 「**太字**」の入った文を、文字のまま入れる（HTML としては読ませない）
const rich = text => String(text).split('**').map((t, i) => i % 2 ? mk('b', '', t) : t);
function planRow(p, c) {
  const row = mk('article', 'sp'), head = mk('div', 'sn');
  if (p.pick) row.append(mk('span', 'pk', '一押し'));
  head.append(mk('h3', '', p.name), mk('span', 'pr', yen(p.price)));
  row.append(head, mk('p', '', p.text));
  const button = (text, key) => { const b = mk('button', 'b', text); b.type = 'button'; b.dataset[key] = p.id; return b; };
  if (p.owned) { const st = mk('p', 'st have'); st.append(mk('i', 'dot'), '購入済み'); row.append(st, button('設定を見る', 'see')); }
  else if (!p.ready) row.append(mk('p', 'st', '準備中です'));
  else if (c.pending === p.id) row.append(mk('p', 'st', '受け取りの確認を待っています'));
  else if (!c.pending) row.append(button('買う', 'buy'));
  return row;
}
function paintSettei() {
  const d = me, c = d && d.configs, deep = shown.s === 'f-cfg' || shown.s === 's-view';
  if (d && !c) {                                     // 設定の状態が来ていない：リンク切れ・もう使えない・読み込めない
    // 期限は出せているのに設定だけ来ないのは、Bot がまだ前の版のとき
    const [big, small, retry] = d.status === 'ok' || d.status === 'none' ? ['準備中です。', '', false] : stopText(d);
    $('s-stop-t').textContent = big; $('s-stop-s').textContent = small; $('s-reload').hidden = !retry;
    if (shown.s !== 's-stop') pane('s-stop', deep);
    return;
  }
  if (shown.s === 's-stop') pane('s-main', true);
  if (!d) { $('s-list').textContent = ''; return say('s-note', '読み込んでいます'); }
  put('s-list', ...c.plans.map(p => planRow(p, c)));
  const waiting = cfgOf(c.pending);
  if (cfgNote) say('s-note', cfgNote[0], cfgNote[1]);
  else say('s-note', waiting ? `「${waiting.name}」の PayPayリンクは、もう受け付けています。受け取りの確認をお待ちください。確認できるまで、ほかの設定は申し込めません。` : '');
  // 開いている画面の設定が、もう買えない・見られない形に変わっていたら、一覧に戻す
  const p = cfgOf(cfgPlan);
  if (shown.s === 'f-cfg' && !sending && (!p || p.owned || !p.ready || c.pending)) pane('s-main', true);
  if (shown.s === 's-view' && (!p || !p.owned)) pane('s-main', true);
}
function fillCfg(p) {
  const c = me.configs, have = p.sets.filter(key => (c.have || []).includes(key)).map(key => setName(c, key));
  $('g-name').textContent = p.name;
  put('g-price', mk('span', 'n', yen(p.price)));
  const lines = [p.text];
  if (me.name) lines.push(`買った設定は、${me.name} さんのマイページに出ます`);     // だれの分を払うのかを、送る前に見せる
  if (have.length) lines.push(`この中の「${have.join('」「')}」は、もう買ってあります。値段は変わりません`);
  put('g-now', ...lines.flatMap((t, i) => i ? [mk('br'), t] : [t]));
  $('g-url-l').textContent = `PayPay受け取りリンク（${Number(p.price).toLocaleString('ja-JP')}円）`;
}
// 中身の題名（表が来ていれば、表に書いてある題名）
const setName = (c, key) => c.content[key] ? c.content[key].name : (c.set_names || {})[key] || '設定';
function fillView(p) {
  const c = me.configs;
  $('s-legend').hidden = !p.sets.some(key => c.content[key]);     // 表が1つも出ないときは、表の見方も出さない
  put('s-sets', ...p.sets.map(key => {
    const s = c.content[key], box = mk('section', 'sv');
    if (!s) {                                        // 買ってあるのに、表がまだ Bot に入っていない
      box.append(mk('h3', 'ft', setName(c, key)), mk('p', 'fine', 'この設定の表は、今準備しています。少し待ってから、このページを開き直してください。'));
      return box;
    }
    box.append(mk('h3', 'ft', s.name));
    if (s.where) { const where = mk('p', 'fine'); where.append(...rich(s.where)); box.append(where); }
    for (const g of s.groups) {
      const rows = mk('dl');
      for (const [label, value, hint] of g.rows) {
        const row = mk('div', 'sr'), dt = mk('dt', '', label), dd = mk('dd', value === false ? 'off' : '');
        if (hint) dt.append(mk('small', '', hint));
        if (typeof value === 'boolean') dd.append(mk('i', value ? 'dot' : 'dot off'), value ? 'ON' : 'OFF'); else dd.textContent = String(value);
        row.append(dt, dd); rows.append(row);
      }
      box.append(mk('h4', 'sg', g.name), rows);
    }
    return box;
  }));
}
// 設定の今の状態だけを聞き直す（軽い。Bot が自分の記録を見るだけ）。お支払いの確認を待っているあいだに使う
let cfgAsking = false;
async function loadCfg() {
  if (cfgAsking || asking || sending || !me || !me.configs) return;
  cfgAsking = true;
  const r = await ask('configs');
  cfgAsking = false;
  if (!me || !me.configs || sending) return;
  if (r.status === 'login' || r.status === 'closed') { me = r; return paint(); }      // もう使えない
  if (r.status !== 'ok' || !r.configs) return;                                         // 聞けなかった：次のときに、また聞く
  const was = cfgOf(me.configs.pending);
  me.configs = r.configs;
  const now = was && cfgOf(was.id);
  if (now && !r.configs.pending) {                   // 待っていた申し込みが、確認された・取り消された
    cfgNote = now.owned ? [`「${now.name}」のお支払いを確認しました。下の「設定を見る」を押すと、設定の表が出ます。`, 'good']
      : [`「${now.name}」の申し込みは、取り消されました。くわしくは、Discord の DM を見てください。`, 'warn'];
  }
  paint();
}
const cfgWaiting = () => !document.hidden && location.hash === '#settei' && !!(me && me.configs && me.configs.pending);
setInterval(() => { if (cfgWaiting()) loadCfg(); }, 15000);

$('s-list').addEventListener('click', e => {
  const b = e.target.closest('button'), p = b && cfgOf(b.dataset.buy || b.dataset.see);
  if (!p) return;
  cfgPlan = p.id; cfgNote = null;
  if (b.dataset.see) { fillView(p); return pane('s-view', true); }
  $('f-cfg').reset(); say('g-msg'); fillCfg(p); pane('f-cfg', true);
});
$('f-cfg').addEventListener('submit', async e => {
  e.preventDefault();
  const url = $('g-url').value.trim(), p = cfgOf(cfgPlan);
  if (!p) return back('s');
  if (!/https?:\/\/pay\.paypay\.ne\.jp\/[A-Za-z0-9_-]+/i.test(url)) return say('g-msg', CFG_MSG.bad_url, 'warn');
  say('g-msg');
  const r = await send(e.currentTarget, 'config', {plan: p.id, url});
  if (!r) return;
  if (r.status === 'pending') { cfgNote = null; back('s'); return load(true); }     // もう申し込んである
  if (r.status !== 'ok') return say('g-msg', CFG_MSG[r.status] || SEND_MSG[r.status] || SEND_OTHER, r.status === 'sample' ? '' : 'warn');
  cfgNote = [`「${p.name}」（${yen(r.amount)}）の PayPayリンクを受け付けました。今、担当のスタッフが受け取りを確かめています。お客様がすることはありません。確認できたら、このページに設定の表が出ます。DM でもお知らせします。`, 'good'];
  back('s'); load(true);
});

document.querySelectorAll('[data-cancel]').forEach(b => b.addEventListener('click', () => back(b.closest('.view').id === 'p-settei' ? 's' : 'k')));
$('k-reload').addEventListener('click', () => load(true));
$('s-reload').addEventListener('click', () => load(true));
document.querySelectorAll('[data-demo]').forEach(b => b.addEventListener('click', () => {      // 見本だけにあるボタン
  b.closest('.view').querySelector('.msg').textContent = '見本なので、ここではまだ動きません。';
}));
const LIVE_VIEWS = ['#kigen', '#settei'];           // 開いているあいだ、Bot に今の状態を聞くページ
addEventListener('hashchange', () => {
  const now = location.hash;
  if (LIVE_VIEWS.includes(now)) load();             // 開くたびに、古くなっていれば聞き直す
  setTimeout(() => {                                 // 閉じたページは、はじめの形に戻しておく
    if (sending) return;
    if (location.hash !== '#kigen' && (note || shown.k === 'f-ext')) { note = null; if (shown.k !== 'k-stop') pane('k-main'); paint(); }
    if (location.hash !== '#settei' && (cfgNote || shown.s === 'f-cfg' || shown.s === 's-view')) { cfgNote = null; if (shown.s !== 's-stop') pane('s-main'); paint(); }
  }, 450);
});
// ほかのアプリから戻ってきたとき：Discord でコードを送ってきた・お支払いが確認されたあとかもしれないので、10秒より古ければ聞き直す
document.addEventListener('visibilitychange', () => { if (!document.hidden && LIVE_VIEWS.includes(location.hash)) load(Date.now() - meAt > 10000); });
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
