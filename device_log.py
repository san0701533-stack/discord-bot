"""bsre を使えるようにした端末の記録（貸し借り・転売さがし）。data/bsre_devices.json。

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
