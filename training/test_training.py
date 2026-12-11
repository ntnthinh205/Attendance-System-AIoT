import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import onnx
from PIL import Image

from train import FaceCrops, backbone, calibrate, metrics, scan_split


class TrainingTest(unittest.TestCase):
    def test_synthetic_training_and_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rng = np.random.default_rng(42)
            for split, identities in (("train", ("a", "b")), ("enrollment", ("a", "b")),
                                      ("validation", ("a", "c")), ("test", ("b", "c"))):
                for identity in identities:
                    session = root / split / identity / f"{split}-session"
                    session.mkdir(parents=True)
                    for index in range(1 if split == "enrollment" else 2):
                        pixels = rng.integers(0, 256, (112, 112, 3), dtype=np.uint8)
                        Image.fromarray(pixels).save(session / f"{index}.png")
            config = root / "config.toml"
            config.write_text(Path(__file__).with_name("config.toml").read_text().replace("epochs = 20", "epochs = 1"))
            output = root / "synthetic"
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("train.py")), "--data", str(root),
                 "--output", str(output), "--config", str(config), "--device", "cpu", "--evaluate-test"],
                env={**os.environ, "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2"},
                capture_output=True, text=True, check=False, timeout=180,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Epoch 1/1", result.stdout)
            metadata = json.loads((output / "model.json").read_text())
            self.assertEqual(metadata["dimensions"], 512)
            self.assertEqual(metadata["calibration_images"], 4)
            self.assertEqual(metadata["target"], "esp32s3")
            self.assertGreater(metadata["parameters"], 10 * sum(p.numel() for p in backbone("legacy").parameters()))
            self.assertEqual(metadata["selected_epoch"], 1)
            self.assertEqual(metadata["evaluation"]["gallery_size"], 2)
            self.assertEqual(metadata["evaluation"]["validation"]["known"], 2)
            self.assertEqual(metadata["evaluation"]["test"]["unknown"], 2)
            self.assertEqual((output / "face_embedding.espdl").read_bytes()[:4], b"EDL2")
            model = onnx.load(output / "face_embedding.onnx")
            onnx.checker.check_model(model)
            self.assertEqual([dim.dim_value for dim in model.graph.output[0].type.tensor_type.shape.dim], [1, 512])

    def test_calibration_accounts_for_margin_and_misidentification(self):
        scores = (
            np.array([0.8, 0.85, 0.9, 0.7], dtype=np.float32),
            np.array([0.15, 0.10, 0.01, 0.05], dtype=np.float32),
            np.array([True, True, False, False]),
            np.array([True, False, False, False]),
        )
        threshold, margin = calibrate(scores)
        outcome = metrics(scores, threshold, margin)
        self.assertGreater(margin, 0.01)
        self.assertEqual(outcome["known_accuracy"], 0.5)
        self.assertEqual(outcome["unknown_false_accept_rate"], 0.0)

    def test_preprocessing_and_duplicate_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for split in ("train", "validation"):
                image = root / split / "a" / "session" / "crop.png"
                image.parent.mkdir(parents=True)
                Image.new("RGB", (112, 112), (255, 127, 0)).save(image)
            seen = set()
            samples, _ = scan_split(root / "train", seen)
            tensor, _ = FaceCrops(samples)[0]
            np.testing.assert_allclose(tensor[:, 0, 0].numpy(), [-1, -1 / 255, 1])
            with self.assertRaisesRegex(ValueError, "Duplicate image"):
                scan_split(root / "validation", seen)


if __name__ == "__main__":
    unittest.main()
