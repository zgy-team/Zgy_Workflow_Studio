import json
import os
import tempfile
import unittest

from abc_hair_exporter.eta import ExportETA


class Clock:
    t = 0.
    def __call__(self):
        return self.t

    def tick(self, seconds):
        self.t += seconds


def event(stage, done=None, total=None, detail=""):
    return dict(stage=stage, done=done, total=total, detail=detail)


class ETATest(unittest.TestCase):
    def test_sample_progress_and_stall(self):
        c = Clock()
        eta = ExportETA(clock=c)
        self.assertIn("待估算", eta.update(event("ABC", 0, 100)))
        c.tick(2)
        self.assertIn("18秒", eta.update(event("ABC", 10, 100, "帧 10")))
        c.tick(1)
        self.assertIn("14秒", eta.update(event("ABC", 20, 100, "帧 20")))
        c.tick(12)
        self.assertIn("等待进度", eta.update(event("ABC", 20, 100, "帧 20")))
        self.assertIn("采样完成", eta.update(event("ABC", 100, 100)))

    def test_opaque_and_subphase_reset(self):
        c = Clock()
        eta = ExportETA(clock=c)
        self.assertIn("暂无法估算", eta.update(event("Hair 烘焙")))
        eta.update(event("预热", 0, 20, "属性"))
        c.tick(2)
        self.assertIn("剩余", eta.update(event("预热", 10, 20, "属性")))
        self.assertIn("待估算", eta.update(event("预热", 0, 20, "关键帧")))
        c.tick(1)
        self.assertIn("1秒", eta.update(event("预热", 10, 20, "关键帧")))
        self.assertIn("待估算", eta.update(event("预热", 1, 20, "关键帧")))

    def test_history_reuse_scoped_to_profile_and_success(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "eta.json")
            c = Clock()
            eta = ExportETA(path, "scene A", c)
            eta.update(event("检查"))
            c.tick(10)
            eta.update(event("ABC", 0, 100))
            c.tick(20)
            eta.update(event("ABC", 100, 100))
            eta.update(event("ZIP"))
            c.tick(3)
            eta.finish()
            first = ExportETA(path, "scene A", Clock())
            self.assertIn("33秒", first.update(event("检查")))
            with open(path, encoding="utf-8") as s:
                data = s.read()
            self.assertNotIn("scene A", data)
            other = ExportETA(path, "scene B", Clock())
            self.assertIn("暂无法估算", other.update(event("检查")))
            other.finish(False)
            with open(path, encoding="utf-8") as s:
                self.assertEqual(s.read(), data)
            first.clock.tick(12)
            self.assertIn("超过历史", first.update(event("检查")))

    def test_invalid_counts_and_corrupt_history(self):
        c = Clock()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "eta.json")
            with open(path, "w") as s:
                s.write("invalid json")
            eta = ExportETA(path, "x", c)
            for done, total in ((-1, 2), (3, 2), (True, 2), (2, 0), (1.2, 2)):
                self.assertIn("暂无法估算", eta.update(event("ABC", done, total)))
            eta.finish(False)
            self.assertEqual(eta.update(event("ABC")), "已结束")

if __name__ == "__main__":
    unittest.main()
