"""bsre のマイページ（Web）：だれが開いたかを確かめる印と、ページに出す中身。

流れ：
  Discord の「マイページ」→ Bot がその人専用のリンクを出す（/bsre?t=印。15分で切れる）
  → サイト（verify_site/server.js）が印を確かめて、そのブラウザにおぼえさせる（クッキー。30日）
  → ページが期限などを聞く → サイトが Bot に聞く（Bot が /api/bsre/jobs を見に来る）
  → Bot が REGeared で調べて答える（main.py の bsre_site_job）
ページでできるのは、期限・コードが有効化済みかを見ることと、延長の申し込みだけ。
コードの有効化は Discord の「コードを送る」だけでする（りなの決め）ので、Web からは受け付けない。

おぼえている長さ（見られる期限）は30日。ただし、ページを開くたびに Bot がそこから30日後までのばす（renewed_session）ので、
使い続けている人は切れない。30日まるまる開かなかった人だけ、Discord の「マイページ」からもう一度開く。
のばすかどうかを決めるのは Bot（下の2つ目の印は Bot にしか作れないので、サイトだけでは のばせない）。

印は2つ重ねる：
  ・サイトと Bot が同じ鍵（VERIFY_SECRET）で確かめる印 … リンクが本物で、15分以内か
  ・Bot だけが持つ鍵で作る印（proof）… サイトから来た問い合わせが、本当に Bot がリンクを出した人のものか
    （サイトの鍵がもれても、リンクを開いていないお客様には なりすませない）
認証のリンク（verify_web.make_token）とは別の印なので、認証のリンクでマイページは開けない（逆も同じ）。
"""
import base64
import hashlib
import hmac
import json
import time

LINK_TTL = 15 * 60              # リンクの期限（秒）
SESSION_TTL = 30 * 24 * 60 * 60     # リンクを開いたあと、同じブラウザで見られる長さ（秒）。開くたびに、ここまでのびる
RENEW_AFTER = 24 * 60 * 60      # 見られる期限をのばすのは、前にのばしてから これだけ たってから（開くたびにクッキーを書き換えないように）
LINK_PREFIX = b"bsre-link:"     # verify_site/server.js と同じ字


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def proof(bot_key, user_id, session_expires):
    """Bot だけが作れる印（この人が、この時刻までマイページを使ってよい）。"""
    text = f"bsre-page:{int(user_id)}:{int(session_expires)}".encode()
    return _b64(hmac.new(bot_key, text, hashlib.sha256).digest()[:16])


def make_link_token(secret, bot_key, user_id, now=None, link_ttl=LINK_TTL, session_ttl=SESSION_TTL):
    """その人専用のリンクに付ける印。[ユーザーID, リンクの期限, 見られる期限, Bot の印] に、サイトと同じ鍵で署名する。"""
    now = now or time.time()
    session_expires = int(now + session_ttl)
    parts = [str(int(user_id)), int(now + link_ttl), session_expires, proof(bot_key, user_id, session_expires)]
    body = _b64(json.dumps(parts, separators=(",", ":")).encode())
    sig = hmac.new(secret, LINK_PREFIX + body.encode(), hashlib.sha256).digest()[:16]
    return f"{body}.{_b64(sig)}"


def job_user(bot_key, job, now=None):
    """サイトから届いた問い合わせが、Bot がリンクを出した人のもので、期限内なら、その人のユーザーID。だめなら None。"""
    try:
        user_id, expires = int(job.get("user_id")), int(job.get("exp"))
    except (AttributeError, TypeError, ValueError):
        return None
    if user_id <= 0 or (now or time.time()) > expires:
        return None
    if not hmac.compare_digest(proof(bot_key, user_id, expires).encode(), str(job.get("proof") or "").encode()):
        return None
    return user_id


def renewed_session(bot_key, user_id, expires, now=None, session_ttl=SESSION_TTL, renew_after=RENEW_AFTER):
    """ページを開いた人の「見られる期限」を、今から session_ttl 後までのばす（使い続けている人が切れないように）。
    のばすときは {"exp": 新しい期限, "proof": その印}（サイトがクッキーを付け直す）。前にのばしてから間がないときは None。"""
    now = now or time.time()
    if expires - now > session_ttl - renew_after:
        return None
    new_expires = int(now + session_ttl)
    return {"exp": new_expires, "proof": proof(bot_key, user_id, new_expires)}


def status_payload(period, until, activated, device, *, name=None, renewal=None, price=0, guide_price=0, term="",
                   guide_free=False, guide_word="", now=None):
    """ページに出す、このお客様の bsre の今の状態。
    period は main.bsre_period_state の答え（ok・soon・end・frozen・forever）。
    ・guide_free は、入れ方の案内がずっと無料の人（一度払ってある）。延長の画面で「案内も付ける」を出さない
    ・guide_word は、入れ方の案内がほしいときに、チケットで送ってもらう言葉
    ・期限が止まっているとき（frozen）・期限なし（forever）は、日にちを出さない
    ・期限が止まっているあいだは、コードを送るまで使えないので、「まだ有効化していません」として出す
    ・now は Bot の時計（ページは、これで残りの時間を数える。スマホの時計がずれていても合うように）"""
    activated = bool(activated) and period != "frozen"
    return {
        "status": "ok", "name": name, "period": period, "now": int(now or time.time()),
        "until": until if period in ("ok", "soon", "end") else None,
        "activated": activated, "device": (device or None) if activated else None,
        "renewal": renewal if renewal in ("link_sent", "paid") else None,
        "price": int(price), "guide_price": int(guide_price), "term": term,
        "guide_free": bool(guide_free), "guide_word": guide_word,
    }
