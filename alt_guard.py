"""サブ垢の見つけ方：認証したときのIP・端末の形・ブラウザの目印を覚えて、BANした人と見比べる。

Discord とのやり取り（報告・ボタン・BAN・ロール）は main.py が行い、ここは記録と見比べだけを持つ。
認証のWebページ（長押しのボタン）は、押されたら main.py の handle_verification に
(ユーザーID, IP, 端末の形, 目印) を渡す。

一致の強さ
- 目印が同じ       → 確実（同じブラウザ）
- 端末の形とIPが同じ → あやしい
- IPだけ同じ        → IPだけ（スマホの回線は大勢で同じIPを使うので、別人のこともある）
  IPv6 は後ろ半分がすぐ変わるので、前半分（/64。同じ回線・同じ家）が同じなら同じIPとみなす（ip_key）
- 端末の形だけ同じ   → 報告しない（同じ機種のiPhoneなどはほぼ同じになる）

保存の形（data/verify.json）
  users   : {ユーザーID: {"ips": [...], "fps": {端末の形のハッシュ: 端末の形}, "markers": [...],
                          "name", "first_at", "last_at"}}
  banned  : {ユーザーID: {"at", "ts", "reason", "name"}}
  ignored : {ユーザーID: [見比べなくてよいBANした人のID, ...]}   （運営が「無視」を押した組み合わせ）
  IP・端末の形はオーナーだけが見る（報告には「同じ」かどうかだけ出す）。ID はJSONのキーなので文字列。
"""

import hashlib
import ipaddress
import json
import logging
import os
import time

logger = logging.getLogger("SupportBot.AltGuard")

KEEP_PER_USER = 20   # 1人あたり覚えておくIP・目印・端末の形の数（古いものから忘れる）
# 端末の形のうち、同じ端末かどうか見比べるのに使うもの（Webページから受け取る名前）
FP_KEYS = ("os", "device", "browser", "screen", "dpr", "tz", "lang", "cores", "memory", "gpu", "canvas")

LEVEL_SURE = "確実"
LEVEL_LIKELY = "あやしい"
LEVEL_IP = "IPだけ"
LEVEL_ORDER = {LEVEL_SURE: 0, LEVEL_LIKELY: 1, LEVEL_IP: 2}


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def fp_hash(fp):
    """端末の形をまとめた短い印（同じ端末なら同じになる）。"""
    fp = fp or {}
    picked = {k: str(fp.get(k, "")) for k in FP_KEYS}
    raw = json.dumps(picked, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def describe_fp(fp):
    """報告に出す短い説明（例：iPhone・iOS 18・Safari・画面 393×852）。"""
    fp = fp or {}
    parts = [fp.get("device"), fp.get("os"), fp.get("browser")]
    if fp.get("screen"):
        parts.append(f"画面 {fp['screen']}")
    return "・".join(str(p) for p in parts if p) or "不明"


def _push(items, value):
    if value in items:
        items.remove(value)
    items.append(value)
    del items[:-KEEP_PER_USER]


def ip_key(ip):
    """見比べるときのIPの形。IPv4はそのまま、IPv6は前半分（/64）。"""
    try:
        addr = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        return str(ip)
    if addr.version == 6:
        if addr.ipv4_mapped:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


def shared_ips(ips_a, ips_b):
    """2人のIPのうち、同じとみなせるもの（両方の分）。"""
    keys = {ip_key(ip) for ip in ips_a} & {ip_key(ip) for ip in ips_b}
    return {ip for ip in list(ips_a) + list(ips_b) if ip_key(ip) in keys}


class AltGuard:
    def __init__(self, path, on_save=None):
        self.path = path
        self.on_save = on_save
        self._data = None

    # ---- 保存 ----
    def reset(self):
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
                logger.error("サブ垢の記録の読み込みに失敗しました: %s", error)
                self._data = {}
            if not isinstance(self._data, dict):
                self._data = {}
            for key in ("users", "banned", "ignored"):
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
            logger.error("サブ垢の記録の保存に失敗しました: %s", error)
            return
        if self.on_save:
            self.on_save()

    # ---- 認証したときの記録 ----
    def user(self, user_id):
        return self.data["users"].get(str(user_id))

    def record(self, user_id, ip=None, fp=None, marker=None, name=None):
        """認証したときのIP・端末の形・目印を覚える。"""
        entry = self.data["users"].setdefault(str(user_id), {"ips": [], "fps": {}, "markers": [], "first_at": _now()})
        if ip:
            _push(entry["ips"], str(ip))
        if fp:
            entry["fps"].pop(fp_hash(fp), None)
            entry["fps"][fp_hash(fp)] = {k: fp.get(k) for k in fp}
            while len(entry["fps"]) > KEEP_PER_USER:
                entry["fps"].pop(next(iter(entry["fps"])))
        if marker:
            _push(entry["markers"], str(marker))
        if name:
            entry["name"] = name
        entry["last_at"] = _now()
        self.save()
        return entry

    # ---- BANした人 ----
    def mark_banned(self, user_id, reason="", name=None):
        self.data["banned"][str(user_id)] = {"at": _now(), "ts": int(time.time()), "reason": reason or "", "name": name}
        self.save()

    def unmark_banned(self, user_id):
        if self.data["banned"].pop(str(user_id), None) is not None:
            self.save()

    def banned_info(self, user_id):
        return self.data["banned"].get(str(user_id))

    def is_banned(self, user_id):
        return str(user_id) in self.data["banned"]

    # ---- 見比べる ----
    def compare(self, user_id, other_id):
        """2人を見比べた結果 {"ip", "fp", "marker", "level"}。何も一致しなければ level は None。"""
        me, other = self.user(user_id) or {}, self.user(other_id) or {}
        same_ip = bool(shared_ips(me.get("ips", []), other.get("ips", [])))
        same_fp = bool(set(me.get("fps", {})) & set(other.get("fps", {})))
        same_marker = bool(set(me.get("markers", [])) & set(other.get("markers", [])))
        if same_marker:
            level = LEVEL_SURE
        elif same_fp and same_ip:
            level = LEVEL_LIKELY
        elif same_ip:
            level = LEVEL_IP
        else:
            level = None
        return {"ip": same_ip, "fp": same_fp, "marker": same_marker, "level": level}

    def matches(self, user_id):
        """この人と一致したBANした人を、強い順に [(BANした人のID, 見比べた結果)]。無視した組み合わせは除く。"""
        ignored = set(self.data["ignored"].get(str(user_id), []))
        found = []
        for banned_id in self.data["banned"]:
            if banned_id == str(user_id) or banned_id in ignored:
                continue
            result = self.compare(user_id, banned_id)
            if result["level"]:
                found.append((int(banned_id), result))
        found.sort(key=lambda item: LEVEL_ORDER[item[1]["level"]])
        return found

    def ignore(self, user_id, banned_id):
        """運営が「無視」を押した組み合わせは、もう報告しない。"""
        items = self.data["ignored"].setdefault(str(user_id), [])
        if str(banned_id) not in items:
            items.append(str(banned_id))
            self.save()
