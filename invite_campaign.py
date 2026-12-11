"""招待キャンペーン：誰の招待で入ったか・クーポン・割引の記録と計算。

Discord とのやり取り（招待の数え方・画面・DM）は main.py が行い、ここは記録と計算だけを持つ。

決まりごと
- 招待された人：初めての注文（代行・チート）が NEW_MEMBER_DISCOUNT 円引き
- 招待した人：買ってくれた友達の人数が MILESTONES の人数に届くたびに、割引クーポンを1枚（達成型）
- 数えるのは、招待した友達の初めての注文（代行・チート）だけ。同じ友達が何回買っても1人
- クーポンは1回の注文で1枚まで。代行・チートの両方に使える
- 常連・VIPのロールの割引（誰が持っているかは main.py が見る）も、ここで金額に当てる。
  ロールの割引・クーポン・初回割引は重ねて使える（どれも元の金額から引く）

保存の形（data/invites.json）
  links     : {招待コード: {"user_id", "guild_id", "channel_id", "created"}}
  referrals : {参加した人のID: {"inviter_id", "code", "guild_id", "joined_at", "manual",
                               "discount_order", "discount_used_at", "bought_at", "bought_order"}}
  coupons   : {持ち主のID: [{"id", "percent", "milestone", "reason", "created", "order_id", "used_at"}]}
  purchases : {お客様のID: [入金を確認した注文ID（代行・チート）]}（常連・VIPのロールを自動で付けるために数える）
  purchases_seeded : purchases を、これを入れる前の注文の記録から数え終えたか
  ID はJSONのキーになるので文字列で持つ。
"""

import json
import logging
import os
import secrets
import time

logger = logging.getLogger("SupportBot.Invite")

NEW_MEMBER_DISCOUNT = 150
# (絵文字, 買ってくれた友達の人数, その人数に届いたときにもらえるクーポンの割引%)
MILESTONES = [("👤", 1, 5), ("👥", 3, 10), ("⭐", 5, 15), ("💎", 15, 20), ("👑", 30, 50)]
# 割引・クーポンが使える区分、招待した人の「買ってくれた友達」に数える区分
DISCOUNT_CATEGORIES = ("boost", "cheat")


def apply_discount(base, discount):
    """元の金額に割引を当てた金額。割引がなければそのまま。"""
    if base is None or not discount:
        return base
    total = (base - loyalty_off(base, discount) - coupon_off(base, discount)
             - int(discount.get("referral") or 0))
    return max(total, 0)


def loyalty_off(base, discount):
    """常連・VIPのロールで引く金額（円未満は切り捨て）。"""
    percent = int((discount or {}).get("loyalty_percent") or 0)
    return base * percent // 100 if base else 0


def coupon_off(base, discount):
    """クーポンで引く金額（円未満は切り捨て）。"""
    percent = int((discount or {}).get("coupon_percent") or 0)
    return base * percent // 100 if base else 0


def has_discount(discount):
    return bool(discount and (discount.get("referral") or discount.get("coupon_id")
                              or discount.get("loyalty_percent")))


def next_milestone(count):
    """count 人の次に届く目標 (人数, 割引%)。もう全部届いていれば None。"""
    for _, need, percent in MILESTONES:
        if count < need:
            return need, percent
    return None


class InviteStore:
    def __init__(self, path, on_save=None):
        self.path = path
        self.on_save = on_save      # 保存したあとに呼ぶ（DMへのバックアップの予約など）
        self._data = None

    # ---- 読み書き ----

    def reset(self):
        """次に使うときにファイルから読み直す（バックアップから戻したあとなど）。"""
        self._data = None

    @property
    def data(self):
        if self._data is None:
            try:
                with open(self.path, encoding="utf-8") as f:
                    self._data = json.load(f)
            except FileNotFoundError:
                self._data = {}
            except (OSError, ValueError) as error:
                logger.error("招待の記録の読み込みに失敗しました: %s", error)
                self._data = {}
            for key in ("links", "referrals", "coupons", "purchases"):
                self._data.setdefault(key, {})
        return self._data

    def save(self):
        data = self.data
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as error:
            logger.error("招待の記録の保存に失敗しました: %s", error)
            return
        if self.on_save:
            self.on_save()

    # ---- 招待リンク ----

    def add_link(self, code, user_id, guild_id, channel_id):
        self.data["links"][code] = {
            "user_id": user_id, "guild_id": guild_id, "channel_id": channel_id, "created": time.time(),
        }
        self.save()

    def link_owner(self, code):
        """その招待コードを作った人のID（キャンペーンのリンクでなければ None）。"""
        info = self.data["links"].get(code)
        return info.get("user_id") if info else None

    def links_of(self, guild_id, user_id):
        return [code for code, info in self.data["links"].items()
                if info.get("guild_id") == guild_id and info.get("user_id") == user_id]

    # ---- 誰の招待で入ったか ----

    def referral_of(self, member_id):
        return self.data["referrals"].get(str(member_id))

    def add_referral(self, member_id, inviter_id, code, guild_id, *, manual=False):
        """参加した人を、招待した人に結び付ける。すでに結び付いていれば何もしない（False）。"""
        key = str(member_id)
        if key in self.data["referrals"] or member_id == inviter_id:
            return False
        self.data["referrals"][key] = {
            "inviter_id": inviter_id,
            "code": code,
            "guild_id": guild_id,
            "joined_at": time.time(),
            "manual": manual,
            "discount_order": None,
            "discount_used_at": None,
            "bought_at": None,
            "bought_order": None,
        }
        self.save()
        return True

    def invited_members(self, inviter_id):
        return {int(k): v for k, v in self.data["referrals"].items() if v.get("inviter_id") == inviter_id}

    def bought_count(self, inviter_id):
        return sum(1 for v in self.invited_members(inviter_id).values() if v.get("bought_at"))

    # ---- クーポン ----

    def coupons_of(self, user_id):
        return self.data["coupons"].get(str(user_id), [])

    def available_coupons(self, user_id, order_id=None):
        """まだ使っていないクーポン（ほかの注文で使う予定になっているものは除く）。割引の大きい順。"""
        coupons = [c for c in self.coupons_of(user_id)
                   if not c.get("used_at") and c.get("order_id") in (None, order_id)]
        return sorted(coupons, key=lambda c: (-c["percent"], c["created"]))

    def find_coupon(self, user_id, coupon_id):
        return next((c for c in self.coupons_of(user_id) if c["id"] == coupon_id), None)

    def grant_coupon(self, user_id, percent, *, milestone=None, reason=""):
        """クーポンを手で渡す（スタッフのコマンドなど）。"""
        coupon = self._new_coupon(user_id, int(percent), milestone, reason)
        self.save()
        return coupon

    def remove_coupon(self, user_id, coupon_id):
        coupons = self.coupons_of(user_id)
        kept = [c for c in coupons if c["id"] != coupon_id]
        if len(kept) == len(coupons):
            return False
        self.data["coupons"][str(user_id)] = kept
        self.save()
        return True

    # ---- 注文の割引 ----

    def referral_discount_available(self, owner_id, order_id=None):
        """招待された人の初回割引が、この注文で使えるか。"""
        ref = self.referral_of(owner_id)
        return bool(ref and not ref.get("bought_at") and not ref.get("discount_used_at")
                    and ref.get("discount_order") in (None, order_id))

    def discount_for(self, owner_id, order_id, category, coupon_id=None, loyalty=None):
        """この注文に当たる割引。何もなければ None。

        {"referral", "coupon_id", "coupon_percent", "loyalty", "loyalty_percent"}
        loyalty は、その人が持っている常連・VIPのロール（{"key", "percent"}。なければ None）。
        """
        if category not in DISCOUNT_CATEGORIES:
            return None
        discount = {"referral": 0, "coupon_id": None, "coupon_percent": None,
                    "loyalty": None, "loyalty_percent": None}
        if loyalty and loyalty.get("percent"):
            discount["loyalty"] = loyalty["key"]
            discount["loyalty_percent"] = int(loyalty["percent"])
        if self.referral_discount_available(owner_id, order_id):
            discount["referral"] = NEW_MEMBER_DISCOUNT
        if coupon_id:
            coupon = next((c for c in self.available_coupons(owner_id, order_id) if c["id"] == coupon_id), None)
            if coupon:
                discount["coupon_id"] = coupon["id"]
                discount["coupon_percent"] = coupon["percent"]
        return discount if has_discount(discount) else None

    def reserve(self, owner_id, order_id, discount):
        """注文を確定したときに、割引をその注文の分として押さえる。押さえられなければ False。"""
        if not has_discount(discount):
            return True
        if discount.get("referral") and not self.referral_discount_available(owner_id, order_id):
            return False
        coupon = None
        if discount.get("coupon_id"):
            coupon = next((c for c in self.available_coupons(owner_id, order_id)
                           if c["id"] == discount["coupon_id"]), None)
            if coupon is None:
                return False
        if discount.get("referral"):
            self.referral_of(owner_id)["discount_order"] = order_id
        if coupon:
            coupon["order_id"] = order_id
        self.save()
        return True

    def release(self, owner_id, order_id):
        """注文が取り消されたら、押さえていた割引を戻す（もう使ったものは戻さない）。"""
        changed = False
        ref = self.referral_of(owner_id)
        if ref and ref.get("discount_order") == order_id and not ref.get("discount_used_at"):
            ref["discount_order"] = None
            changed = True
        for coupon in self.coupons_of(owner_id):
            if coupon.get("order_id") == order_id and not coupon.get("used_at"):
                coupon["order_id"] = None
                changed = True
        if changed:
            self.save()
        return changed

    def reserved_orders(self, owner_id):
        """まだ使っていない割引（初回割引・クーポン）を押さえている注文IDの一覧。"""
        orders = set()
        ref = self.referral_of(owner_id)
        if ref and ref.get("discount_order") and not ref.get("discount_used_at"):
            orders.add(ref["discount_order"])
        for coupon in self.coupons_of(owner_id):
            if coupon.get("order_id") and not coupon.get("used_at"):
                orders.add(coupon["order_id"])
        return orders

    def on_paid(self, owner_id, order_id, category, discount):
        """入金を確認したとき。割引を使ったことにし、招待された人の初めての注文なら招待した人に数える。

        招待した人に数えたときは {"inviter_id", "count", "coupons"（届いた目標のクーポンの一覧）} を返す。
        """
        now = time.time()
        if discount:
            ref = self.referral_of(owner_id)
            if discount.get("referral") and ref:
                ref["discount_used_at"] = now
                ref["discount_order"] = order_id
            if discount.get("coupon_id"):
                coupon = self.find_coupon(owner_id, discount["coupon_id"])
                if coupon:
                    coupon["used_at"] = now
                    coupon["order_id"] = order_id

        credited = None
        ref = self.referral_of(owner_id)
        if ref and category in DISCOUNT_CATEGORIES and not ref.get("bought_at"):
            ref["bought_at"] = now
            ref["bought_order"] = order_id
            inviter_id = ref["inviter_id"]
            count = self.bought_count(inviter_id)
            got = {c.get("milestone") for c in self.coupons_of(inviter_id)}
            # 届いた目標のクーポン（まだ渡していない目標があれば、それもまとめて渡す）
            coupons = [self._new_coupon(inviter_id, percent, need, f"{need}人達成")
                       for _, need, percent in MILESTONES if count >= need and need not in got]
            credited = {"inviter_id": inviter_id, "count": count, "coupons": coupons}
        self.save()
        return credited

    def _new_coupon(self, user_id, percent, milestone, reason):
        coupon = {
            "id": secrets.token_hex(3).upper(),
            "percent": percent,
            "milestone": milestone,
            "reason": reason,
            "created": time.time(),
            "order_id": None,
            "used_at": None,
        }
        self.data["coupons"].setdefault(str(user_id), []).append(coupon)
        return coupon

    # ---- 買った回数（常連・VIPのロールを自動で付けるため） ----

    def purchase_count(self, user_id):
        return len(self.data["purchases"].get(str(user_id), []))

    def record_purchase(self, user_id, order_id, category):
        """入金を確認した注文を数える（代行・チートだけ。同じ注文は1回だけ）。数えたあとの回数を返す。"""
        if category not in DISCOUNT_CATEGORIES:
            return self.purchase_count(user_id)
        orders = self.data["purchases"].setdefault(str(user_id), [])
        if order_id not in orders:
            orders.append(order_id)
            self.save()
        return len(orders)

    def forget_purchase(self, user_id, order_id):
        """入金のあとで取り消された注文を、買った回数から外す（付けたロールはそのまま）。"""
        orders = self.data["purchases"].get(str(user_id), [])
        if order_id in orders:
            orders.remove(order_id)
            self.save()

    def seed_purchases(self, paid_orders):
        """これを入れる前に入金まで進んだ注文を、1回だけ数えに入れる。paid_orders は (お客様のID, 注文ID) の並び。"""
        if self.data.get("purchases_seeded"):
            return 0
        added = 0
        for user_id, order_id in paid_orders:
            orders = self.data["purchases"].setdefault(str(user_id), [])
            if order_id not in orders:
                orders.append(order_id)
                added += 1
        self.data["purchases_seeded"] = True
        self.save()
        return added

    # ---- まとめ（クーポンを見る画面などで使う） ----

    def summary(self, user_id):
        invited = self.invited_members(user_id)
        bought = sum(1 for v in invited.values() if v.get("bought_at"))
        return {
            "joined": len(invited),
            "bought": bought,
            "next": next_milestone(bought),
            "available": self.available_coupons(user_id),
            "used": [c for c in self.coupons_of(user_id) if c.get("used_at")],
            "referral": self.referral_of(user_id),
        }
