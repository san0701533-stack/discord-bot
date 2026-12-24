"""REGeared のリセラー API（bsre 本体を、お客様の代わりに買って届ける）。

キーは環境変数 REGEAR_API_KEY（REGeared の Mini App → Reseller → API access で作ったもの）。
権限：顧客・バウチャーとチャージ・購入と更新・端末の有効化は「書き込み」、プロダクト・ビルドとダウンロードは「読み取り」。

流れ（main.py の _regear_buy・_regear_activate）：
  お客様のアカウント（Discord のユーザーIDを目印にする。名前を変えても同じ人）→ りなのスターからお客様に入れる
  → bsre を買う → ダウンロードのリンク → お客様がアプリのコードを送る → その端末で使えるようにする
スターを買う（りなの仕入れ用のスターを増やす）ことは API ではできない。りなが Mini App でチャージする。
"""
import asyncio
import os

import aiohttp

BASE_URL = "https://api.regear.cc/api/reseller/v1"
BSRE_NAME = "BSRE"


class RegearError(Exception):
    """REGeared が断った・つながらなかった。code は REGeared のエラーの名前（つながらないときは "network"）。"""

    def __init__(self, code, message="", status=0, details=None):
        super().__init__(f"{code}（{status}）{message}")
        self.code = code
        self.status = status
        self.details = details or {}


def api_key():
    return (os.getenv("REGEAR_API_KEY") or "").strip()


def enabled():
    return bool(api_key())


def external_id(user_id):
    """お客様の目印。Discord のユーザーIDは名前を変えても変わらない。"""
    return f"discord-{int(user_id)}"


async def _call(method, path, *, json=None, idem=None, params=None):
    headers = {"Authorization": f"Bearer {api_key()}"}
    if idem:
        headers["Idempotency-Key"] = idem
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.request(method, BASE_URL + path, json=json, params=params, headers=headers) as resp:
                try:
                    body = await resp.json(content_type=None)
                except ValueError:
                    body = None
                status = resp.status
    except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError, OSError) as error:
        raise RegearError("network", repr(error)) from error
    if not isinstance(body, dict):
        raise RegearError("bad_response", "", status)
    if not body.get("ok"):
        details = {k: v for k, v in body.items() if k not in ("ok", "error", "message")}
        raise RegearError(str(body.get("error") or "error"), str(body.get("message") or ""), status, details)
    return body.get("data") or {}


async def me():
    return await _call("GET", "/me")


async def star_balance():
    """りなの仕入れ用のスター。"""
    try:
        return int(((await me()).get("balances") or {}).get("star_balance") or 0)
    except (TypeError, ValueError) as error:
        raise RegearError("bad_response", "残高が読めません") from error


async def bsre_plan(cycle_name="monthly"):
    """bsre の商品のIDと、その期間の番号・スターの数。"""
    items = (await _call("GET", "/catalog/items")).get("items") or []
    for item in items:
        if str(item.get("name", "")).upper() == BSRE_NAME:
            cycles = item.get("billing_cycle") or []
            if cycle_name not in cycles:
                raise RegearError("cycle_missing", f"bsre に {cycle_name} がありません")
            index = cycles.index(cycle_name)
            try:
                plan = {"item_id": str(item["id"]), "cycle": index, "stars": int(item["price"][index])}
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise RegearError("bad_response", "bsre の値段が読めません") from error
            if plan["stars"] <= 0:
                raise RegearError("bad_response", "bsre の値段が読めません")
            return plan
    raise RegearError("item_missing", "bsre が売られていません")


async def find_customer(user_id):
    """そのお客様のアカウント（こちらで買ったことがなければ None。作らない）。"""
    try:
        return _customer(await _call("GET", f"/customers/by-external-id/{external_id(user_id)}"))
    except RegearError as error:
        if error.code != "customer_not_found":
            raise
        return None


async def ensure_customer(user_id, display_name):
    """そのお客様のアカウント（なければ作る）。"""
    ext = external_id(user_id)
    found = await find_customer(user_id)
    if found:
        return found
    # 同じ目印（external_id）では2つ作れないので、二重に作られることはない
    for name in ((display_name or "").strip()[:64] or ext, ext):
        try:
            return _customer(await _call("POST", "/customers", json={"display_name": name, "external_id": ext,
                                                                      "note": "Discord"}))
        except RegearError as error:
            if error.code == "external_id_taken":      # 同時に作られていた
                return _customer(await _call("GET", f"/customers/by-external-id/{ext}"))
            if error.code != "invalid_display_name" or name == ext:
                raise                                   # 名前が使えない字だけのときは、目印を名前にして作り直す


async def customer_user_ids():
    """こちらのお客様として REGeared にいる人の Discord のユーザーID（Bot の注文を通さずに買った分も入る）。"""
    ids, cursor = set(), None
    for _ in range(50):                                 # 1回100人まで。多くても5000人で止める
        params = {"limit": "100"}
        if cursor:
            params["cursor"] = cursor
        data = await _call("GET", "/customers", params=params)
        for customer in data.get("customers") or []:
            ext = str(customer.get("external_id") or "")
            if ext.startswith("discord-") and ext[8:].isdigit() and customer.get("status") != "unlinked":
                ids.add(int(ext[8:]))
        cursor = data.get("next_cursor")
        if not cursor:
            break
    return ids


def _customer(data):
    customer = data.get("customer")
    if not isinstance(customer, dict) or not customer.get("id"):
        raise RegearError("bad_response", "お客様のアカウントが読めません")
    return customer


def spendable(customer):
    """そのお客様が買い物に使えるスター。"""
    try:
        return max(0, int((((customer.get("account") or {}).get("balances") or {}).get("spendable")) or 0))
    except (TypeError, ValueError):
        return 0


async def topup(customer_id, stars, note, idem):
    return await _call("POST", f"/customers/{customer_id}/topup", json={"stars": int(stars), "note": note[:64]}, idem=idem)


async def purchase(customer_id, item_id, cycle, idem):
    return await _call("POST", f"/customers/{customer_id}/purchases",
                       json={"item_id": item_id, "cycle": int(cycle)}, idem=idem)


async def product(customer_id, product_id):
    data = await _call("GET", f"/customers/{customer_id}/products/{product_id}")
    inner = data.get("product")
    return inner if isinstance(inner, dict) else data


async def bsre_marks(customer_id):
    """そのお客様が持っている bsre の「しるし」（{プロダクトのID: 払った時刻と期限}）。
    買う前に控えておくと、あとで比べて「買えたかどうか」が分かる（買うと、増えるか、時刻・期限が変わる）。"""
    products = (await _call("GET", f"/customers/{customer_id}/products")).get("products") or []
    marks = {}
    for item in products:
        name = str(((item.get("item") or {}).get("name")) or "").upper()
        if name == BSRE_NAME and item.get("id") and item.get("is_active"):
            marks[item["id"]] = f"{item.get('last_paid_at')}|{item.get('next_payment_at')}"
    return marks


async def owned_bsre(customer_id):
    """そのお客様の bsre。(今使えるもの, 買ったことがあるか) を返す。
    使えるものが2つ以上あれば、期限がいちばん先のもの（ずっと使えるものがあればそれ）。なければ None。"""
    products = (await _call("GET", f"/customers/{customer_id}/products")).get("products") or []
    mine = [p for p in products
            if str(((p.get("item") or {}).get("name")) or "").upper() == BSRE_NAME and p.get("id")]
    active = [p for p in mine if p.get("is_active")]
    best = max(active, key=lambda p: (not p.get("next_payment_at"), str(p.get("next_payment_at") or "")), default=None)
    return best, bool(mine)


async def newest_bsre(customer_id):
    """そのお客様の bsre のうち、今使えるもの（なければ、いちばん新しい期限切れのもの）。買ったことがなければ None。"""
    products = (await _call("GET", f"/customers/{customer_id}/products")).get("products") or []
    mine = [p for p in products
            if str(((p.get("item") or {}).get("name")) or "").upper() == BSRE_NAME and p.get("id")]
    return max(mine, key=lambda p: (bool(p.get("is_active")), bool(p.get("is_active")) and not p.get("next_payment_at"),
                                    str(p.get("next_payment_at") or p.get("last_paid_at") or "")), default=None)


def activated_device(product_data):
    """そのプロダクトを今使えるようにしてある端末（{"name": "iPhone 15", "device_id": …}）。まだなら {}。"""
    for device in product_data.get("devices") or []:
        if device.get("activated"):
            return device
    return {}


def bought_since(before, after):
    """控え（before）と今（after）を比べて、新しく買えた（か延びた）bsre のID。なければ None。"""
    for product_id, mark in after.items():
        if before.get(product_id) != mark:
            return product_id
    return None


def ios_downloads(product_data):
    """そのプロダクトの iPhone 用のファイル（署名なしを先に）。[(名前, リンク), ...]"""
    files = [f for f in (product_data.get("files") or [])
             if f.get("platform") == "ios" and f.get("download_url")]
    files.sort(key=lambda f: 0 if f.get("variant") == "unsigned" else 1)
    return [(f.get("file_name") or f.get("variant") or "ipa", f["download_url"]) for f in files]


def release_files(product_data):
    """お知らせに使う、今の bsre のファイル（{"ios": {"version", "url"}, "android": {…}}。iPhone は署名なしを使う）。"""
    found = {}
    for platform in ("ios", "android"):
        files = [f for f in (product_data.get("files") or []) if f.get("platform") == platform and f.get("download_url")]
        files.sort(key=lambda f: 0 if f.get("variant") in (None, "unsigned") else 1)
        if files:
            numbers = [str(n) for n in (files[0].get("major"), files[0].get("version")) if n is not None]
            found[platform] = {"version": "v" + ".".join(numbers) if numbers else "", "url": files[0]["download_url"]}
    return found


def same_release(a, b):
    """同じファイルか。リンク・バージョンが同じでも、中身の印（etag）が両方分かっていて違えば、差し替わっている。"""
    if not a or not b or a.keys() != b.keys():
        return False
    for platform, old in a.items():
        new = b[platform]
        if (old["version"], old["url"]) != (new["version"], new["url"]):
            return False
        if old.get("etag") and new.get("etag") and old["etag"] != new["etag"]:
            return False
    return True


async def _etag(url):
    """ファイルの中身の印（ダウンロードはしない）。分からなければ ""。"""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.head(url, allow_redirects=True) as resp:
                return resp.headers.get("ETag", "") if resp.status == 200 else ""
    except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError, OSError):
        return ""


async def current_release():
    """今配られている bsre のファイル（release_files に etag を足したもの）。
    ファイルは bsre を持っているお客様からしか見られないので、使える bsre がある人を1人さがす。だれもいなければ {}。"""
    for user_id in sorted(await customer_user_ids()):
        customer = await find_customer(user_id)
        product_data = (await owned_bsre(customer["id"]))[0] if customer else None
        files = release_files(product_data or {})
        if files:
            for item in files.values():
                item["etag"] = await _etag(item["url"])
            return files
    return {}


async def ready_builds(customer_id):
    """作られたファイル（お客様ごとに作る商品のとき）。できているもののリンク。"""
    builds = (await _call("GET", f"/customers/{customer_id}/files", params={"all": "true"})).get("builds") or []
    found = []
    for build in builds:
        if str(build.get("item_name", "")).upper() != BSRE_NAME:
            continue
        for f in build.get("files") or []:
            if f.get("platform") == "ios" and f.get("status") == "ready" and f.get("download_url"):
                found.append((f.get("file_name") or "ipa", f["download_url"]))
    return found


async def lookup_code(customer_id, code):
    return await _call("GET", f"/customers/{customer_id}/activation/{code}")


async def activate(customer_id, code, product_id, slot=0):
    return await _call("POST", f"/customers/{customer_id}/activation/{code}/activate",
                       json={"product_id": product_id, "slot": int(slot)})
