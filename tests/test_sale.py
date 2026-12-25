"""期間限定のセール（cheat_guide.SALE）の値段。python -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cheat_guide

START, UNTIL = 1798157820, 1798251480            # 2026年12月25日 9:17 〜 12月26日 11:18（日本時間）
SALE = {"start": START, "until": UNTIL, "products": {"bs": 4000}, "body": 7500}
BEFORE, DURING, AFTER = START - 3600, UNTIL - 3600, UNTIL + 3600

# main.py は読み込むと Bot を起動するので、別のプロセスで、起動だけ止めて読み込む
SCRIPT = r'''
import json, os, sys, time
os.environ.update(DISCORD_TOKEN="dummy.token.value", PORT="0", VERIFY_SECRET="test")
from discord.ext import commands
commands.Bot.run = lambda *a, **k: None
sys.path.insert(0, sys.argv[1])
import discord, main
main.cheat_guide.SALE = json.loads(sys.argv[2])
BEFORE, DURING, AFTER = json.loads(sys.argv[3])
real = time.time
clock = [None]
time.time = lambda: clock[0] or real()


def at(moment, what):
    clock[0] = moment
    try:
        return what()
    finally:
        clock[0] = None


def order(status="draft", product="bs", amount=None, **meta):
    answers = {"category": "cheat", "product": product, "device": "ios"}
    if amount:
        answers["amount"] = amount
    return {"order_id": "ABCD", "owner_id": 42, "status": status, "answers": answers, "meta": meta}


def texts(view):
    return "\n".join(i.content for i in view.walk_children() if isinstance(i, discord.ui.TextDisplay))


def kept(state, report_at, paid_at):
    """LTC：セール中などに報告 → あとで入金確認。残った金額と、売上に数える金額。"""
    at(report_at, lambda: main.keep_fixed_price(state))
    state["status"] = "paid"
    state["meta"]["paid_at"] = paid_at
    return [state["answers"]["amount"], at(AFTER, lambda: main.sale_record(state))["amount"]]


price = main.order_base_amount
result = {
    "draft": [at(t, lambda: price(order())) for t in (BEFORE, DURING, AFTER)],
    "other": [at(DURING, lambda: price(order(product=p))) for p in ("bscrack", "tale")],
    # 確定した時刻 → 今
    "unpaid": [at(now, lambda: price(order("payment_select", submitted_at=done)))
               for done, now in ((BEFORE, BEFORE), (BEFORE, DURING), (BEFORE, AFTER), (DURING, AFTER), (AFTER, AFTER))],
    # 払い終わった注文は、あとからセールになっても・終わっても変わらない
    "paid": [at(now, lambda: price(order("paid", amount=amount, submitted_at=when, paid_at=when)))
             for when, amount, now in ((BEFORE, None, DURING), (BEFORE, 5000, DURING), (DURING, 4000, AFTER), (DURING, None, AFTER))],
    "ltc": [kept(order("submitted", submitted_at=BEFORE), DURING, AFTER), kept(order("submitted", submitted_at=BEFORE), BEFORE, DURING),
            kept(order("submitted", submitted_at=DURING), AFTER, AFTER)],
    "discount": at(DURING, lambda: main.order_amount(order(discount={"loyalty": "vip", "loyalty_percent": 15}))),
    # 本体代
    "body": [at(now, lambda: main.body_amount(order("paid", submitted_at=done, body=body)))
             for done, body, now in ((BEFORE, {}, BEFORE), (BEFORE, {}, DURING), (BEFORE, {}, AFTER), (DURING, {}, AFTER),
                                     (BEFORE, {"asked_at": DURING}, AFTER), (BEFORE, {"amount": 8000}, DURING),
                                     (BEFORE, {"amount": 7500}, AFTER))],
    # 延長：代金＋入れ方の案内 ¥2,000（値段を変える前の記録も）
    "extend": [at(DURING, lambda: main.extend_amount(g)) for g in (False, True)] + [at(AFTER, lambda: main.extend_amount(g)) for g in (False, True)],
    "guide_part": [main._record_guide_price(r) for r in (
        {"guide": True, "amount": 9500, "body_price": 7500}, {"guide": True, "amount": 10000, "body_price": 8000},
        {"guide": True, "amount": 10000}, {"guide": True, "amount": 13000}, {"guide": False, "amount": 7500, "body_price": 7500})],
    "board": [at(t, lambda: texts(main.render_bsre_board(1))) for t in (BEFORE, DURING, AFTER)],
    "table": [at(t, main.price_table_text) for t in (BEFORE, DURING, AFTER)],
    "ai": [at(t, main._ai_sale_line) for t in (BEFORE, DURING, AFTER)],
    "extend_text": [at(t, main._extend_price_text) for t in (BEFORE, DURING, AFTER)],
}
print("RESULT" + json.dumps(result, ensure_ascii=False))
'''


class PriceTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(cheat_guide, "SALE", SALE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_on_sale(self):
        for moment, want in ((START - 1, False), (START, True), (UNTIL - 1, True), (UNTIL, False), (None, False)):
            self.assertEqual(cheat_guide.on_sale(moment), want, moment)
        self.assertTrue(cheat_guide.on_sale(None, DURING, AFTER))

    def test_prices(self):
        self.assertEqual([cheat_guide.product_price("bs", t) for t in (BEFORE, DURING, AFTER)], [5000, 4000, 5000])
        self.assertEqual([cheat_guide.product_price(k, DURING) for k in ("bscrack", "tale", "no")], [5000, 3000, None])
        self.assertEqual([cheat_guide.body_price(t) for t in (BEFORE, DURING, AFTER)], [8000, 7500, 8000])

    def test_no_sale(self):
        with mock.patch.object(cheat_guide, "SALE", None):
            self.assertFalse(cheat_guide.on_sale())
            self.assertEqual((cheat_guide.product_price("bs"), cheat_guide.body_price()), (5000, 8000))

    def test_menu_text(self):
        self.assertEqual(cheat_guide.sale_until_text(), "12月26日 11:18")
        with mock.patch.object(cheat_guide.time, "time", return_value=DURING):
            self.assertEqual(cheat_guide.product_description("bs"), "⏰セール中 ¥4,000（証明書込み）／オーナーいちおし・一番強い")
            self.assertEqual(cheat_guide.product_description("bscrack"), cheat_guide.PRODUCTS["bscrack"]["description"])
        with mock.patch.object(cheat_guide.time, "time", return_value=AFTER):
            for key, product in cheat_guide.PRODUCTS.items():
                self.assertEqual(cheat_guide.product_description(key), product["description"])
                self.assertIn(f"¥{product['price']:,}", product["description"])     # 説明の料金と、請求する料金が同じ


class OrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([sys.executable, "-c", SCRIPT, ROOT, json.dumps(SALE), json.dumps([BEFORE, DURING, AFTER])],
                              capture_output=True, text=True, timeout=120)
        lines = [line for line in done.stdout.split("\n") if line.startswith("RESULT")]
        assert lines, done.stderr[-2000:]
        cls.got = json.loads(lines[-1][len("RESULT"):])

    def test_order_price(self):
        self.assertEqual(self.got["draft"], [5000, 4000, 5000])
        self.assertEqual(self.got["other"], [5000, 3000])
        # 最後の2つ：セール中に確定した注文は、終わってから払っても ¥4,000。終わってから確定した注文は ¥5,000
        self.assertEqual(self.got["unpaid"], [5000, 4000, 5000, 4000, 5000])
        self.assertEqual(self.got["discount"], 3400)

    def test_paid_orders_do_not_change(self):
        self.assertEqual(self.got["paid"], [5000, 5000, 4000, 4000])
        self.assertEqual(self.got["ltc"], [[4000, 4000], [5000, 5000], [4000, 4000]])

    def test_body_and_extend(self):
        self.assertEqual(self.got["body"], [8000, 7500, 8000, 7500, 7500, 8000, 7500])
        self.assertEqual(self.got["extend"], [7500, 9500, 8000, 10000])
        self.assertEqual(self.got["guide_part"], [2000, 2000, 2000, 5000, 0])

    def test_texts(self):
        for name in ("board", "table", "extend_text"):
            before, during, after = self.got[name]
            self.assertEqual(before, after, name)
            self.assertNotIn("セール", before, name)
            self.assertIn("12月26日 11:18", during, name)      # 終わっても残る案内・DM に、いつまでかが書いてある
        self.assertIn("~~¥5,000~~ → ¥4,000", self.got["board"][1])
        self.assertIn("・bsre　~~¥5,000~~ **¥4,000**（証明書込み", self.got["table"][1])
        self.assertIn("・bsクラック　**¥5,000**（証明書込み）", self.got["table"][1])
        self.assertEqual((self.got["ai"][0], self.got["ai"][2]), ("", ""))
        self.assertIn("¥500引き", self.got["ai"][1])
        self.assertNotIn("7,500", self.got["ai"][1])           # AI は、本体の金額そのものは言わない


if __name__ == "__main__":
    unittest.main()
