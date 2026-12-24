"""bsre を使えるようにした端末の記録（貸し借り・転売さがし）と、期限のお知らせ・延長の申し込み・設定の購入の記録、
売り物の設定の中身（オーナーが Discord から入れる表）。data/bsre_devices.json。

お客様ごとに「いつ・どの機種で使えるようにしたか」を残し、あやしい動きを言葉にして返す。
端末の番号（device_id）は、同じiPhoneでもアプリを入れ直すと変わることがあるので、
番号が変わっただけでは「あやしい」としない。
"""
import json
import logging
import os
import time

logger = logging.getLogger("SupportBot")

KEEP = 50                    # 1人につき残す件数
DAY = 24 * 60 * 60
MODEL_CHANGES_30D = 2        # 30日にこの回数以上、機種が変わったらあやしい
CODES_7D = 5                 # 7日にこの回数以上コードを送ったらあやしい

# 期限のお知らせ（お客様のDM）。早い順。同じ期限について、それぞれ1回だけ送る
NOTICE_STAGES = ("5d", "3d", "1d", "end")
NOTICE_BEFORE = (("1d", DAY), ("3d", 3 * DAY), ("5d", 5 * DAY))   # 期限まで、この時間を切ったら送る（近い順）
RENEWAL_STALE = 3 * DAY      # 延長のリンクを送ったまま、この時間たっても確認されなければ、もう一度申し込める
RENEWALS_KEEP = 200          # 終わった延長の記録を残す件数
CONFIG_STALE = 3 * DAY       # 設定の PayPayリンクを送ったまま、この時間たっても確認されなければ、もう一度申し込める
CONFIGS_KEEP = 200           # 取り消した設定の申し込みの記録を残す件数（買った記録は、消さない）
NOTICE_END_WINDOW = 2 * DAY  # 切れてからこの時間までなら「切れました」を送る（ずっと前に切れた人には、今さら送らない）


def notice_stage(until, now, active=True):
    """今、どのお知らせの時期か（"5d"・"3d"・"1d"・"end"）。まだ先・ずっと前に切れた・期限なしは None。"""
    if not until:
        return None
    left = until - now
    if left <= 0:
        return "end" if -left < NOTICE_END_WINDOW else None
    if not active:                  # 期限の前に止められたもの（返金・BAN など）には送らない
        return None
    return next((stage for stage, within in NOTICE_BEFORE if left <= within), None)


class DeviceLog:
    def __init__(self, path, on_save=None):
        self.path = path
        self.on_save = on_save
        self._data = None

    def reset(self):
        """ファイルから読み直す（バックアップから戻したあと）。"""
        self._data = None

    def _users(self):
        if self._data is None:
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
            self._data = data if isinstance(data, dict) else {}
        return self._data.setdefault("users", {})

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as error:
            logger.error("bsre の端末の記録の保存に失敗しました: %s", error)
            return
        if self.on_save:
            self.on_save()

    def user_ids(self):
        """記録がある人・フォーラムに投稿がある人。"""
        return {int(uid) for uid in (*self._users(), *self._data.get("posts", {})) if str(uid).isdigit()}

    def post(self, user_id):
        """フォーラムの、このお客様の投稿（{"thread": ID, "text": 今の概要, …}）。まだなら {}。"""
        self._users()
        return dict(self._data.get("posts", {}).get(str(user_id), {}))

    def set_post(self, user_id, post):
        self._users()
        self._data.setdefault("posts", {})[str(user_id)] = post
        self._save()

    def forum_id(self):
        self._users()
        return self._data.get("forum")

    def set_forum_id(self, forum_id):
        self._users()
        self._data["forum"] = forum_id
        self._save()

    def notice_due(self, user_id, until, now=None, active=True):
        """今このお客様に送るお知らせ（"5d"・"3d"・"1d"・"end"）。もう送った・送る時期でないなら None。
        until（期限）が変わったら（延長・買い直し）、また最初から送る。"""
        stage = notice_stage(until, now or time.time(), active)
        if stage is None:
            return None
        self._users()
        saved = self._data.get("notices", {}).get(str(user_id), {})
        sent = saved.get("sent", []) if saved.get("until") == until else []
        if any(NOTICE_STAGES.index(s) >= NOTICE_STAGES.index(stage) for s in sent if s in NOTICE_STAGES):
            return None
        return stage

    def mark_notice(self, user_id, until, stage):
        """お知らせを送った（送ろうとした）と残す。それより前の時期のものも、もう送らない。"""
        self._users()
        done = list(NOTICE_STAGES[:NOTICE_STAGES.index(stage) + 1])
        self._data.setdefault("notices", {})[str(user_id)] = {"until": until, "sent": done}
        self._save()

    # ---- 延長の申し込み（{番号: {"user_id", "status": link_sent / paid / done / cancelled, "guide", "amount", …}}）----
    def renewal(self, renewal_id):
        self._users()
        found = self._data.get("renewals", {}).get(str(renewal_id))
        return json.loads(json.dumps(found)) if found else None      # 写しを返す（保存するまで、記録は変わらない）

    def save_renewal(self, renewal_id, record):
        self._users()
        renewals = self._data.setdefault("renewals", {})
        renewals[str(renewal_id)] = record
        done = sorted((k for k, r in renewals.items() if r.get("status") in ("done", "cancelled")),
                      key=lambda k: renewals[k].get("sent_at") or 0)
        for key in done[:-RENEWALS_KEEP]:           # 終わったものは、新しい RENEWALS_KEEP 件だけ残す
            renewals.pop(key, None)
        self._save()

    # ---- 入れ方の案内が「ずっと無料」の人（一度お支払いした人。{ユーザーID: {"at", "how"}}。外した人は None を残す）----
    def guide_pass(self, user_id):
        """ずっと無料の人なら {"at": 時刻, "how": どうやって付いたか}。ちがえば None。"""
        self._users()
        passes = self._data.get("guide_passes", {})
        if str(user_id) in passes:
            return passes[str(user_id)]
        for record in self._data.get("renewals", {}).values():      # この仕組みの前に、案内つきで延長した人
            if record.get("user_id") == user_id and record.get("guide") and record.get("status") in ("paid", "done"):
                return {"at": record.get("paid_at"), "how": "延長"}
        return None

    def set_guide_pass(self, user_id, how, now=None):
        """how が None なら外す。"""
        self._users()
        self._data.setdefault("guide_passes", {})[str(user_id)] = (
            {"at": now or time.time(), "how": how} if how else None)
        self._save()

    # ---- bsre のアップデートのお知らせ（{"seen": 知らせたファイル, "pending": 見つけたばかりのファイル, "draft": 下書き}）----
    def update_state(self):
        self._users()
        return json.loads(json.dumps(self._data.get("update", {})))      # 写しを返す

    def save_update_state(self, state):
        self._users()
        self._data["update"] = state
        self._save()

    def open_renewal(self, user_id, now=None):
        """このお客様の、まだ終わっていない延長の申し込み（(番号, 記録)。なければ (None, None)）。
        リンクを送ったまま RENEWAL_STALE をすぎたものは、もう数えない（もう一度申し込める）。"""
        now = now or time.time()
        self._users()
        for key, record in self._data.get("renewals", {}).items():
            if record.get("user_id") != user_id:
                continue
            if record.get("status") == "paid" or (
                    record.get("status") == "link_sent" and now - (record.get("sent_at") or 0) < RENEWAL_STALE):
                return key, json.loads(json.dumps(record))
        return None, None

    # ---- 設定の購入（{番号: {"user_id", "plan", "name", "amount", "status": link_sent / paid / cancelled, …}}）----
    # 「買った」（paid）の記録が、その設定を見られる印になる。なので、買った記録は消さない
    def config(self, config_id):
        self._users()
        found = self._data.get("configs", {}).get(str(config_id))
        return json.loads(json.dumps(found)) if found else None      # 写しを返す（保存するまで、記録は変わらない）

    def save_config(self, config_id, record):
        self._users()
        configs = self._data.setdefault("configs", {})
        configs[str(config_id)] = record
        gone = sorted((k for k, r in configs.items() if r.get("status") == "cancelled"),
                      key=lambda k: configs[k].get("sent_at") or 0)
        for key in gone[:-CONFIGS_KEEP]:            # 取り消したものは、新しい CONFIGS_KEEP 件だけ残す
            configs.pop(key, None)
        self._save()

    def open_config(self, user_id, now=None):
        """このお客様の、受け取りの確認を待っている設定の申し込み（(番号, 記録)。なければ (None, None)）。
        リンクを送ったまま CONFIG_STALE をすぎたものは、もう数えない（もう一度申し込める）。"""
        now = now or time.time()
        self._users()
        for key, record in self._data.get("configs", {}).items():
            if (record.get("user_id") == user_id and record.get("status") == "link_sent"
                    and now - (record.get("sent_at") or 0) < CONFIG_STALE):
                return key, json.loads(json.dumps(record))
        return None, None

    def paid_configs(self, user_id):
        """このお客様が買った設定（bsre_settings.PLANS の id）。買った順。"""
        self._users()
        records = sorted((r for r in self._data.get("configs", {}).values()
                          if r.get("user_id") == user_id and r.get("status") == "paid"),
                         key=lambda r: r.get("paid_at") or 0)
        return list(dict.fromkeys(r.get("plan") for r in records if r.get("plan")))

    # ---- 売り物の設定の中身（{中身の名前: 表}。表の形は bsre_settings.py）----
    # オーナーが Discord から入れる。リポジトリには置かない（GitHub は公開なので）。ここと、りなのDMのバックアップにだけある
    def config_sets(self):
        self._users()
        return json.loads(json.dumps(self._data.get("config_sets", {})))     # 写しを返す

    def save_config_set(self, key, table):
        """中身を1つ入れる（table が None なら消す）。"""
        self._users()
        sets = self._data.setdefault("config_sets", {})
        if table is None:
            sets.pop(str(key), None)
        else:
            sets[str(key)] = table
        self._save()

    def history(self, user_id):
        """古い順。[{"at": 時刻, "device": 機種, "id": 端末の番号}, ...]"""
        return self._users().get(str(user_id), [])

    def record(self, user_id, device, device_id, *, before=None, before_id=None, before_at=None, now=None):
        """使えるようにした端末を残す。before は REGeared に残っていた前の端末（記録が1つもないときだけ、はじめの1件にする）。"""
        now = now or time.time()
        log = self._users().setdefault(str(user_id), [])
        if not log and before:
            log.append({"at": before_at or now, "device": before, "id": before_id, "seed": True})
        log.append({"at": now, "device": device, "id": device_id})
        del log[:-KEEP]
        self._save()

    def models(self, user_id):
        """今までに使った機種（はじめて使った順）。"""
        return list(dict.fromkeys(e["device"] for e in self.history(user_id)))

    def codes_since(self, user_id, seconds, now=None):
        """この期間にコードを送って使えるようにした回数。"""
        since = (now or time.time()) - seconds
        return sum(1 for e in self.history(user_id) if e["at"] >= since and not e.get("seed"))

    def model_changes_since(self, user_id, seconds, now=None):
        since = (now or time.time()) - seconds
        log = self.history(user_id)
        return sum(1 for a, b in zip(log, log[1:]) if b["at"] >= since and a["device"] != b["device"])

    def shared_with(self, user_id, device_id):
        """同じ端末を使ったことがある、ほかのお客様。"""
        if not device_id:
            return []
        return [uid for uid, log in self._users().items()
                if uid != str(user_id) and any(e.get("id") == device_id for e in log)]

    def warnings(self, user_id, device_id, now=None):
        found = []
        changes = self.model_changes_since(user_id, 30 * DAY, now)
        if changes >= MODEL_CHANGES_30D:
            found.append(f"30日で機種が {changes}回 変わっています")
        codes = self.codes_since(user_id, 7 * DAY, now)
        if codes >= CODES_7D:
            found.append(f"7日でコードを {codes}回 有効化しています")
        others = self.shared_with(user_id, device_id)
        if others:
            found.append("同じ端末を、ほかのお客様も使っています：" + "、".join(f"<@{u}>（ID: {u}）" for u in others[:5]))
        return found
