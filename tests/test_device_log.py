import os
import tempfile
import unittest

from device_log import DAY, DeviceLog, notice_stage

NOW = 1_800_000_000


class DeviceLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "data", "devices.json")
        self.saved = 0
        self.log = DeviceLog(self.path, on_save=self._saved)

    def tearDown(self):
        self.dir.cleanup()

    def _saved(self):
        self.saved += 1

    def test_one_model_change_is_normal(self):
        self.log.record(1, "iPhone 18", "b", before="iPhone 17", before_id="a", before_at=NOW - DAY, now=NOW)
        self.assertEqual(self.log.models(1), ["iPhone 17", "iPhone 18"])
        self.assertEqual(self.log.codes_since(1, 7 * DAY, NOW), 1)      # REGeared から写した1件は数えない
        self.assertEqual(self.log.model_changes_since(1, 30 * DAY, NOW), 1)
        self.assertEqual(self.log.warnings(1, "b", NOW), [])

    def test_going_back_and_forth_is_warned(self):
        for i, device in enumerate(("iPhone 17", "iPhone 18", "iPhone 17")):
            self.log.record(1, device, str(i), now=NOW + i)
        self.assertEqual(len(self.log.warnings(1, "2", NOW + 3)), 1)
        self.assertEqual(self.log.warnings(1, "2", NOW + 31 * DAY), [])  # 古いものは数えない

    def test_many_codes_and_shared_device(self):
        for i in range(5):
            self.log.record(1, "iPhone 17", f"d{i}", now=NOW + i)
        self.assertIn("5回", self.log.warnings(1, "d4", NOW + 5)[0])
        self.log.record(2, "iPhone 17", "d4", now=NOW + 6)
        self.assertEqual(self.log.shared_with(2, "d4"), ["1"])
        self.assertIn("<@1>", self.log.warnings(2, "d4", NOW + 6)[0])
        self.assertEqual(self.log.shared_with(3, None), [])

    def test_saved_and_reloaded(self):
        self.log.record(1, "iPhone 17", "a", now=NOW)
        self.assertEqual(self.saved, 1)
        self.assertEqual(DeviceLog(self.path).models(1), ["iPhone 17"])

    def test_posts_and_forum_are_kept(self):
        self.assertEqual(self.log.post(1), {})
        self.log.set_post(1, {"thread": 10})
        self.log.set_forum_id(99)
        self.log.record(2, "iPhone 17", "a", now=NOW)
        again = DeviceLog(self.path)
        self.assertEqual((again.post(1), again.forum_id(), again.user_ids()), ({"thread": 10}, 99, {1, 2}))

    def test_notice_stage_by_time_left(self):
        until = NOW + 10 * DAY
        self.assertIsNone(notice_stage(until, NOW))                       # まだ先
        self.assertEqual(notice_stage(until, until - 5 * DAY), "5d")
        self.assertEqual(notice_stage(until, until - 3 * DAY - 1), "5d")
        self.assertEqual(notice_stage(until, until - 3 * DAY), "3d")
        self.assertEqual(notice_stage(until, until - DAY - 1), "3d")
        self.assertEqual(notice_stage(until, until - DAY), "1d")
        self.assertEqual(notice_stage(until, until), "end")
        self.assertEqual(notice_stage(until, until + DAY), "end")
        self.assertIsNone(notice_stage(until, until + 3 * DAY))           # ずっと前に切れた人には送らない
        self.assertIsNone(notice_stage(None, NOW))                        # 期限なし
        self.assertIsNone(notice_stage(until, until - DAY, active=False)) # 期限の前に止められたもの
        self.assertEqual(notice_stage(until, until + 60, active=False), "end")

    def test_each_notice_is_sent_once(self):
        until = NOW + 10 * DAY
        self.assertIsNone(self.log.notice_due(1, until, NOW))
        self.assertEqual(self.log.notice_due(1, until, until - 4 * DAY), "5d")
        self.log.mark_notice(1, until, "5d")
        self.assertIsNone(self.log.notice_due(1, until, until - 4 * DAY))
        self.assertEqual(self.log.notice_due(1, until, until - 2 * DAY), "3d")
        self.log.mark_notice(1, until, "3d")
        self.assertIsNone(self.log.notice_due(1, until, until - 2 * DAY))
        self.assertEqual(self.log.notice_due(1, until, until - 3600), "1d")
        self.log.mark_notice(1, until, "1d")
        self.assertIsNone(self.log.notice_due(1, until, until - 60))
        self.assertEqual(self.log.notice_due(1, until, until + 60), "end")
        self.log.mark_notice(1, until, "end")
        self.assertIsNone(DeviceLog(self.path).notice_due(1, until, until + 120))   # 再起動しても、もう送らない

    def test_late_start_skips_earlier_notices(self):
        until = NOW + DAY // 2                       # Bot を入れたとき、もう1日を切っていた
        self.assertEqual(self.log.notice_due(1, until, NOW), "1d")
        self.log.mark_notice(1, until, "1d")
        self.assertIsNone(self.log.notice_due(1, until, NOW + 60))        # 3日前のものを、あとから送らない

    def test_renewal_starts_notices_again(self):
        until = NOW + DAY
        self.log.mark_notice(1, until, "1d")
        longer = until + 30 * DAY                    # 延長して期限が変わった
        self.assertIsNone(self.log.notice_due(1, longer, NOW))
        self.assertEqual(self.log.notice_due(1, longer, longer - 4 * DAY), "5d")
        self.assertEqual(self.log.user_ids(), set())                      # お知らせの記録だけの人は、名簿の人には数えない


    def test_renewals_are_kept_and_found(self):
        self.assertEqual(self.log.open_renewal(1, NOW), (None, None))
        self.log.save_renewal("a", {"user_id": 1, "status": "link_sent", "sent_at": NOW})
        key, record = self.log.open_renewal(1, NOW + 60)
        self.assertEqual((key, record["status"]), ("a", "link_sent"))
        record["status"] = "paid"                                         # 写しを変えても、保存するまで記録は変わらない
        self.assertEqual(self.log.renewal("a")["status"], "link_sent")
        self.assertEqual(self.log.open_renewal(2, NOW), (None, None))     # ほかの人のものは出さない
        self.assertEqual(self.log.open_renewal(1, NOW + 4 * DAY), (None, None))   # 確認されないまま3日：もう一度申し込める
        self.log.save_renewal("a", record)
        self.assertEqual(self.log.open_renewal(1, NOW + 30 * DAY)[0], "a")        # 入金を確認したものは、延長するまで残る
        record["status"] = "done"
        self.log.save_renewal("a", record)
        self.assertEqual(self.log.open_renewal(1, NOW), (None, None))
        self.assertEqual(DeviceLog(self.path).renewal("a")["status"], "done")
        self.assertIsNone(self.log.renewal("zzz"))

    def test_guide_pass(self):
        self.assertIsNone(self.log.guide_pass(1))
        self.log.save_renewal("a", {"user_id": 1, "guide": True, "status": "link_sent", "sent_at": NOW})
        self.assertIsNone(self.log.guide_pass(1))                         # まだ入金を確認していない
        self.log.save_renewal("a", {"user_id": 1, "guide": True, "status": "done", "sent_at": NOW, "paid_at": NOW})
        self.assertEqual(self.log.guide_pass(1), {"at": NOW, "how": "延長"})   # 前に案内つきで延長した人
        self.assertIsNone(self.log.guide_pass(2))
        self.log.set_guide_pass(2, "手で付けた", NOW)
        self.assertEqual(DeviceLog(self.path).guide_pass(2), {"at": NOW, "how": "手で付けた"})
        for user in (1, 2):
            self.log.set_guide_pass(user, None)
            self.assertIsNone(DeviceLog(self.path).guide_pass(user))      # 外したら、延長の記録があっても付かない
        self.assertEqual(self.log.user_ids(), set())


if __name__ == "__main__":
    unittest.main()
