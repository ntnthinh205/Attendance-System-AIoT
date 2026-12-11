import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV is required for Roboflow preparation")
class PrepareRoboflowTest(unittest.TestCase):
    def test_firmware_landmark_order(self):
        from prepare_roboflow import LANDMARKS, align

        rng = np.random.default_rng(42)
        image = rng.integers(0, 256, (112, 112, 3), dtype=np.uint8)
        points = LANDMARKS[[0, 3, 2, 1, 4]]
        np.testing.assert_array_equal(align(image, points), image)

    def test_duplicate_origin_cannot_cross_splits(self):
        from prepare_roboflow import scan

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for split in ("train", "valid", "test"):
                (root / split / "person").mkdir(parents=True)
            (root / "train/person/photo_jpg.rf.a.jpg").touch()
            (root / "valid/person/photo_jpg.rf.b.jpg").touch()
            with self.assertRaisesRegex(ValueError, "different splits"):
                scan(root)
