"""bsre の設定（別売り）：売るもの・買った人にだけ出す中身・オーナーが書く文の読み取り・買った記録。

売り物の本物の値は、このリポジトリにはない（GitHub は公開なので。オーナーが Discord から Bot に入れる）。
ここで使う表は、全部テスト用の作りもの。
"""
import json
import os
import tempfile
import unittest

import bsre_settings
from device_log import CONFIG_STALE, DeviceLog

NOW = 1_800_000_000


def table(name, value):
    return {"name": name, "where": "", "groups": [{"name": "まとまり", "rows": [["項目", value], ["スイッチ", True]]}]}


WEAK, STRONG, AIM = table("弱の表", "弱の値"), table("強の表", "強の値"), table("エイムの表", "エイムの値")
TWO = {"dodge_weak": WEAK, "dodge_strong": STRONG}                    # Aimbot の中身が、まだ入っていないとき
ALL = {**TWO, "aimbot": AIM}


def owned(state):
    return [p["id"] for p in state["plans"] if p["owned"]]


class PlanTests(unittest.TestCase):
    def test_prices_are_the_owners(self):
        # りなの決め：弱い避け設定 1,000円・最強避け設定 3,500円・Aimbot＋Auto dodge（弱＋強）5,000円（一押し）
        self.assertEqual([(p["id"], p["price"], bool(p.get("pick"))) for p in bsre_settings.PLANS],
                         [("weak", 1000, False), ("strong", 3500, False), ("full", 5000, True)])
        self.assertEqual(len({p["id"] for p in bsre_settings.PLANS}), len(bsre_settings.PLANS))

    def test_every_set_has_a_name_for_the_owner(self):
        for plan in bsre_settings.PLANS:
            for key in plan["sets"]:
                self.assertIn(key, bsre_settings.SET_NAMES)

    def test_a_plan_waits_until_all_its_sets_exist(self):
        def ready(sets):
            return [p["id"] for p in bsre_settings.PLANS if bsre_settings.ready(p, sets)]
        self.assertEqual(ready({}), [])                                 # 中身が入っていなければ、何も売らない
        self.assertEqual(ready({"dodge_weak": WEAK}), ["weak"])
        self.assertEqual(ready(TWO), ["weak", "strong"])                # Aimbot の中身が届くまで、まとめたものは売らない
        self.assertEqual(ready(ALL), ["weak", "strong", "full"])

    def test_unknown_plan(self):
        self.assertIsNone(bsre_settings.plan("nope"))
        self.assertIsNone(bsre_settings.plan(None))

    def test_no_real_table_is_in_the_repository(self):
        # このファイル（bsre_settings.py）にある表は、見本だけ。値は「見本」しかない
        tables = [value for value in vars(bsre_settings).values() if isinstance(value, dict) and "groups" in value]
        self.assertEqual(tables, [bsre_settings.SAMPLE_TABLE])
        values = {row[1] for group in bsre_settings.SAMPLE_TABLE["groups"] for row in group["rows"] if not isinstance(row[1], bool)}
        self.assertEqual(values, {"見本"})
        self.assertFalse(hasattr(bsre_settings, "SETS"))


class StateTests(unittest.TestCase):
    def test_nothing_bought_means_no_content(self):
        state = bsre_settings.state(TWO, [])
        self.assertEqual((owned(state), state["content"], state["pending"], state["have"]), ([], {}, None, []))
        self.assertEqual([p["name"] for p in state["plans"]], [p["name"] for p in bsre_settings.PLANS])
        self.assertTrue(all(p["text"] and p["price"] > 0 for p in state["plans"]))
        self.assertNotIn("の値", json.dumps(state, ensure_ascii=False))

    def test_only_what_was_bought_is_returned(self):
        state = bsre_settings.state(TWO, ["weak"])
        self.assertEqual((owned(state), state["content"]), (["weak"], {"dodge_weak": WEAK}))
        self.assertNotIn("強の値", json.dumps(state, ensure_ascii=False))     # 買っていない「最強」の値は入らない
        state = bsre_settings.state(TWO, ["strong"])
        self.assertEqual((owned(state), state["content"]), (["strong"], {"dodge_strong": STRONG}))
        self.assertNotIn("弱の値", json.dumps(state, ensure_ascii=False))

    def test_the_bundle_covers_the_single_ones(self):
        state = bsre_settings.state(ALL, ["full"])
        self.assertEqual(state["content"], ALL)
        self.assertEqual(owned(state), ["weak", "strong", "full"])
        # 1つずつ両方買っても、まとめたもの（Aimbot 入り）を買ったことにはならない
        state = bsre_settings.state(ALL, ["weak", "strong"])
        self.assertEqual(owned(state), ["weak", "strong"])
        self.assertNotIn("aimbot", state["content"])

    def test_pending_and_unknown_ids(self):
        self.assertEqual(bsre_settings.state(TWO, [], "strong")["pending"], "strong")
        self.assertIsNone(bsre_settings.state(TWO, [], "nope")["pending"])
        self.assertEqual(bsre_settings.state(TWO, ["nope", None])["content"], {})

    def test_bought_but_the_table_is_gone(self):
        # 買ってあるのに、中身が Bot に入っていない（消えた）：「買ってある」のまま。表だけ出ない。新しくは売らない
        state = bsre_settings.state({"dodge_strong": STRONG}, ["weak"])
        weak = state["plans"][0]
        self.assertEqual((weak["owned"], weak["ready"], state["content"]), (True, False, {}))
        self.assertEqual(bsre_settings.missing(state), ["dodge_weak"])
        self.assertEqual(state["set_names"]["dodge_weak"], bsre_settings.SET_NAMES["dodge_weak"])
        self.assertEqual(bsre_settings.missing(bsre_settings.state(TWO, ["weak"])), [])
        self.assertEqual(bsre_settings.missing(bsre_settings.state({}, [])), [])     # 買っていない人には、関係ない

    def test_sample_has_only_sample_values(self):
        sample = bsre_settings.sample_state()
        self.assertEqual(owned(sample), [bsre_settings.PLANS[0]["id"]])
        self.assertEqual([p["ready"] for p in sample["plans"]], [True, True, False])
        shown = {str(row[1]) for item in sample["content"].values() for g in item["groups"] for row in g["rows"]
                 if not isinstance(row[1], bool)}
        self.assertEqual(shown, {"見本"})
        for item in sample["content"].values():
            self.assertIn("見本", item["name"])


TEXT = """名前：ためしの表
場所：メニューの **ここ** を開いて、下のとおりに合わせてください。

【まとまり1】
えらぶもの：あれ
※押して、出てきた中から選びます
つよさ：50 %
スイッチA：ON
スイッチB：off

【まとまり2】
はば: 0 – 5 ms
スイッチC：ＯＦＦ
"""


class TextTests(unittest.TestCase):
    """オーナーが Discord のフォームに書く文 ⇔ 表。"""

    def test_text_becomes_a_table(self):
        got, error = bsre_settings.parse(TEXT)
        self.assertIsNone(error)
        self.assertEqual(got, {
            "name": "ためしの表", "where": "メニューの **ここ** を開いて、下のとおりに合わせてください。",
            "groups": [
                {"name": "まとまり1", "rows": [["えらぶもの", "あれ", "押して、出てきた中から選びます"], ["つよさ", "50 %"],
                                            ["スイッチA", True], ["スイッチB", False]]},
                {"name": "まとまり2", "rows": [["はば", "0 – 5 ms"], ["スイッチC", False]]},
            ]})
        self.assertTrue(bsre_settings.valid(got))
        self.assertEqual(bsre_settings.row_count(got), 6)

    def test_text_and_table_go_back_and_forth(self):
        got, _ = bsre_settings.parse(TEXT)
        again, error = bsre_settings.parse(bsre_settings.to_text(got))
        self.assertEqual((again, error), (got, None))
        self.assertEqual(bsre_settings.parse(bsre_settings.to_text(bsre_settings.SAMPLE_TABLE))[0], bsre_settings.SAMPLE_TABLE)

    def test_name_can_be_left_out_when_there_is_a_default(self):
        got, error = bsre_settings.parse("【a】\n項目：1", "きまった題名")
        self.assertEqual((got["name"], got["where"], error), ("きまった題名", "", None))
        self.assertIn("名前：", bsre_settings.parse("【a】\n項目：1")[1])

    def test_a_row_may_be_called_name_inside_a_group(self):
        got, error = bsre_settings.parse("名前：題名\n【a】\n名前：なかの値\n場所：ここ")
        self.assertEqual((got["name"], got["groups"][0]["rows"], error), ("題名", [["名前", "なかの値"], ["場所", "ここ"]], None))

    def test_what_cannot_be_read_is_told_with_the_line(self):
        for text, part in (
            ("名前：a\n【g】\nこれは読めない", "3行目"),
            ("名前：a\n項目：1", "まとまりの名前"),
            ("名前：a\n【g】\n※先に一言", "すぐ下"),
            ("名前：a\n【g】\n項目：1\n※一言\n※もう一言", "1つまで"),
            ("名前：a\n【】\n項目：1", "【】"),
            ("名前：a\n【g】", "1つもありません"),
            ("名前：a\n【g】\n項目：1\n【空】", "「空」"),
            ("名前：a\n【g】\n項目：", "読めませんでした"),
            ("名前：a\n【g】\n" + "あ" * 41 + "：1", "長すぎます"),
            ("名前：a\n【g】\n項目：" + "1" * 61, "長すぎます"),
            ("", "1つもありません"),
            ("あ" * (bsre_settings.TEXT_MAX + 1), "長すぎます"),
            ("名前：a\n【g】\n" + "\n".join(f"項目{i}：1" for i in range(bsre_settings.ROWS_MAX + 1)), "多すぎます"),
        ):
            got, error = bsre_settings.parse(text)
            self.assertIsNone(got, text[:30])
            self.assertIn(part, error, text[:30])

    def test_broken_records_are_not_shown(self):
        good = bsre_settings.parse(TEXT)[0]
        self.assertTrue(bsre_settings.valid(good))
        for broken in (None, {}, [], "x", {"name": "a", "groups": []}, {"name": "", "groups": good["groups"]},
                       {"name": "a", "groups": [{"name": "g", "rows": []}]},
                       {"name": "a", "groups": [{"name": "g", "rows": [["only"]]}]},
                       {"name": "a", "groups": [{"name": "g", "rows": [["a", 5]]}]},
                       {"name": "a", "groups": [{"name": "g", "rows": [["a", "b", 3]]}]},
                       {"name": "a", "where": 3, "groups": good["groups"]}):
            self.assertFalse(bsre_settings.valid(broken), broken)


class ConfigLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "data", "devices.json")
        self.saved = 0
        self.log = DeviceLog(self.path, on_save=self._saved)

    def tearDown(self):
        self.dir.cleanup()

    def _saved(self):
        self.saved += 1

    def record(self, user, plan, status, at=NOW, **more):
        return {"user_id": user, "plan": plan, "name": plan, "amount": 1000, "status": status, "sent_at": at, **more}

    def test_waiting_application_is_found_until_it_gets_stale(self):
        self.assertEqual(self.log.open_config(1, NOW), (None, None))
        self.log.save_config("a", self.record(1, "weak", "link_sent"))
        self.assertEqual(self.saved, 1)
        key, found = self.log.open_config(1, NOW + 60)
        self.assertEqual((key, found["plan"]), ("a", "weak"))
        self.assertEqual(self.log.open_config(2, NOW + 60), (None, None))            # ほかの人の分は出ない
        self.assertEqual(self.log.open_config(1, NOW + CONFIG_STALE + 1), (None, None))   # 3日確認されなければ、もう一度申し込める
        self.assertEqual(self.log.paid_configs(1), [])                                # 送っただけでは、買ったことにならない

    def test_paid_is_what_unlocks(self):
        self.log.save_config("a", self.record(1, "strong", "paid", paid_at=NOW + 5))
        self.log.save_config("b", self.record(1, "weak", "paid", paid_at=NOW + 1))
        self.log.save_config("c", self.record(1, "full", "cancelled"))
        self.log.save_config("d", self.record(2, "full", "paid", paid_at=NOW))
        self.assertEqual(self.log.paid_configs(1), ["weak", "strong"])               # 買った順。取り消したものは入らない
        self.assertEqual(self.log.paid_configs(2), ["full"])
        self.assertEqual(self.log.open_config(1, NOW), (None, None))                 # 買ったあとは、待っている申し込みではない

    def test_record_is_a_copy_and_survives_a_restart(self):
        self.log.save_config("a", self.record(1, "weak", "link_sent"))
        got = self.log.config("a")
        got["status"] = "paid"                                                       # 保存するまでは、記録は変わらない
        self.assertEqual(self.log.config("a")["status"], "link_sent")
        self.assertIsNone(self.log.config("zz"))
        again = DeviceLog(self.path)
        self.assertEqual(again.config("a")["plan"], "weak")
        self.assertEqual(again.open_config(1, NOW)[0], "a")

    def test_paid_records_are_never_dropped(self):
        self.log.save_config("p", self.record(1, "weak", "paid", at=NOW - 10**6, paid_at=NOW - 10**6))
        for i in range(260):
            self.log.save_config(f"x{i}", self.record(9, "weak", "cancelled", at=NOW + i))
        self.assertEqual(self.log.paid_configs(1), ["weak"])                         # 古くても、買った記録は残る
        self.assertIsNone(self.log.config("x0"))                                     # 取り消したものは、新しい200件だけ
        self.assertIsNotNone(self.log.config("x259"))

    def test_other_records_are_untouched(self):
        self.log.record(1, "iPhone 17", "a", now=NOW)
        self.log.save_renewal("r", {"user_id": 1, "status": "link_sent", "sent_at": NOW})
        self.log.save_config("a", self.record(1, "weak", "paid", paid_at=NOW))
        self.log.save_config_set("dodge_weak", WEAK)
        again = DeviceLog(self.path)
        self.assertEqual(again.models(1), ["iPhone 17"])
        self.assertEqual(again.open_renewal(1, NOW)[0], "r")
        self.assertEqual(again.paid_configs(1), ["weak"])
        self.assertEqual(again.config_sets(), {"dodge_weak": WEAK})

    def test_tables_the_owner_put_in_are_kept(self):
        self.assertEqual(self.log.config_sets(), {})
        self.log.save_config_set("dodge_weak", WEAK)
        self.log.save_config_set("dodge_strong", STRONG)
        self.assertEqual(self.saved, 2)                                              # 入れるたびに、バックアップに回る
        got = self.log.config_sets()
        got["dodge_weak"]["name"] = "書きかえ"                                        # 写しなので、記録は変わらない
        self.assertEqual(self.log.config_sets(), TWO)
        self.assertEqual(DeviceLog(self.path).config_sets(), TWO)                    # 再起動しても残る
        self.log.save_config_set("dodge_weak", table("直した表", "直した値"))         # 入れ直すと、置きかわる
        self.assertEqual(self.log.config_sets()["dodge_weak"]["name"], "直した表")
        self.log.save_config_set("dodge_strong", None)                               # None で消す
        self.assertEqual(list(self.log.config_sets()), ["dodge_weak"])
        self.log.save_config_set("nope", None)                                       # ないものを消しても、何も起きない


if __name__ == "__main__":
    unittest.main()
