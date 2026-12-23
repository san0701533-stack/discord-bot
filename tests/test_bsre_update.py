"""bsre の新しいファイルが出たかの見分け。python -m unittest discover -s tests -v"""
import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from device_log import DeviceLog
from regear_api import release_files, same_release

PRODUCT = {"files": [
    {"platform": "android", "major": 70, "version": 888, "variant": None, "download_url": "https://x/a"},
    {"platform": "ios", "major": 70, "version": 888, "variant": "signed", "download_url": "https://x/s"},
    {"platform": "ios", "major": 70, "version": 888, "variant": "unsigned", "download_url": "https://x/u"},
]}


class UpdateTests(unittest.TestCase):
    def test_release_files_uses_unsigned_ios(self):
        self.assertEqual(release_files(PRODUCT), {"ios": {"version": "v70.888", "url": "https://x/u"},
                                                  "android": {"version": "v70.888", "url": "https://x/a"}})
        self.assertEqual(release_files({}), {})

    def test_same_release(self):
        old = release_files(PRODUCT)
        for item in old.values():
            item["etag"] = "1"
        self.assertTrue(same_release(old, copy.deepcopy(old)))
        self.assertFalse(same_release(None, old))
        for field, value in (("url", "https://x/new"), ("version", "v71.1"), ("etag", "2")):
            new = copy.deepcopy(old)
            new["ios"][field] = value
            self.assertFalse(same_release(old, new), field)
        new = copy.deepcopy(old)
        new["ios"]["etag"] = ""                     # 印が取れなかっただけのときは、新しいとみなさない
        self.assertTrue(same_release(old, new))
        self.assertFalse(same_release(old, {"ios": old["ios"]}))

    def test_state_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "d.json")
            log = DeviceLog(path)
            state = log.update_state()
            state["seen"] = release_files(PRODUCT)
            self.assertEqual(log.update_state(), {})
            log.save_update_state(state)
            self.assertEqual(DeviceLog(path).update_state(), state)
            self.assertEqual(log.user_ids(), set())


if __name__ == "__main__":
    unittest.main()
