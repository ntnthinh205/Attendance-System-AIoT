"""Align a local Roboflow Folder export for the ESP32-S3 embedding trainer."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np


SPLITS = {"train": "train", "valid": "validation", "test": "test"}
SUFFIXES = {".jpg", ".jpeg", ".png"}
# Firmware order is eye, mouth corner, nose, eye, mouth corner.
LANDMARKS = np.array([[38.2946, 51.6963], [41.5493, 92.3655], [56.0252, 71.7366],
                      [73.5318, 51.5014], [70.7299, 92.2041]], dtype=np.float32)


def align(image, landmarks):
    source = landmarks[[0, 3, 2, 1, 4]]
    transform, _ = cv2.estimateAffinePartial2D(source, LANDMARKS, method=cv2.LMEDS)
    if transform is None or not np.isfinite(transform).all():
        return None
    residual = cv2.transform(source[None], transform)[0] - LANDMARKS
    if (np.linalg.norm(residual, axis=1) > 12).any():
        return None
    return cv2.warpAffine(image, transform, (112, 112), flags=cv2.INTER_LINEAR)


def aligned_crop(image, detector):
    height, width = image.shape[:2]
    scale = 224 / max(height, width)
    resized = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))))
    h, w = resized.shape[:2]
    x, y = (320 - w) // 2, (320 - h) // 2
    canvas = np.zeros((320, 320, 3), dtype=np.uint8)
    canvas[y:y+h, x:x+w] = resized
    _, faces = detector.detect(canvas)
    if faces is None or len(faces) != 1:
        return None, "no_face" if faces is None or len(faces) == 0 else "multiple_faces"
    points = (faces[0, 4:14].reshape(5, 2) - np.array([x, y])) / np.array([w / width, h / height])
    crop = align(image, points.astype(np.float32))
    return crop, "invalid_alignment" if crop is None else "aligned"


def scan(source):
    samples = []
    origins = {}
    labels = set()
    for input_split, split in SPLITS.items():
        classes = sorted(path for path in (source / input_split).iterdir() if path.is_dir())
        for directory in classes:
            label = directory.name
            labels.add(label)
            for path in sorted(directory.iterdir()):
                if not path.is_file() or path.suffix.lower() not in SUFFIXES:
                    continue
                origin = path.name.split(".rf.", 1)[0] if ".rf." in path.name else path.stem
                if origins.setdefault(origin, (split, label)) != (split, label):
                    raise ValueError("A source image appears in different splits or under different identities.")
                samples.append((split, label, origin, path))
    if not samples:
        raise ValueError("No images found in the Roboflow export.")
    ids = {label: f"person_{index:03d}" for index, label in enumerate(sorted(labels), 1)}
    return samples, ids


def repeated(seen, data, identity):
    digest = hashlib.sha256(data).digest()
    existing = seen.get(digest)
    if existing is None:
        seen[digest] = identity
        return False
    if existing != identity:
        raise ValueError("Identical images appear in different splits or under different identities.")
    return True


def prepare(source, model, output):
    samples, ids = scan(source)
    detector = cv2.FaceDetectorYN.create(str(model), "", (320, 320), 0.8)
    output.mkdir(parents=True, exist_ok=False)
    counts = {split: Counter() for split in SPLITS.values()}
    retained = {split: set() for split in SPLITS.values()}
    source_groups = {split: set() for split in SPLITS.values()}
    raw, processed = {}, {}
    for split, label, origin, path in samples:
        counts[split]["input"] += 1
        original = path.read_bytes()
        if repeated(raw, original, (split, label)):
            counts[split]["duplicate"] += 1
            continue
        image = cv2.imdecode(np.frombuffer(original, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            counts[split]["unreadable"] += 1
            continue
        crop, status = aligned_crop(image, detector)
        if crop is not None and repeated(processed, crop.tobytes(), (split, label)):
            counts[split]["duplicate"] += 1
            continue
        counts[split][status] += 1
        if crop is None:
            continue
        retained[split].add(label)
        group = hashlib.sha256(origin.encode()).hexdigest()[:16]
        source_groups[split].add(group)
        destination = output / split / ids[label] / group
        destination.mkdir(parents=True, exist_ok=True)
        stem = hashlib.sha256(original).hexdigest()
        if not cv2.imwrite(str(destination / f"{stem}.png"), crop):
            raise OSError("Could not save an aligned crop.")
    summary = {split: {**counts[split], "identities": len(retained[split]), "source_groups": len(source_groups[split])}
               for split in counts}
    report = {"aligner": "YuNet 2023mar", "aligner_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
              "confidence": 0.8, "splits": summary}
    (output / "preparation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True, help="OpenCV Zoo YuNet 2023mar ONNX model")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    print(json.dumps(prepare(args.source, args.model, args.output), indent=2))
