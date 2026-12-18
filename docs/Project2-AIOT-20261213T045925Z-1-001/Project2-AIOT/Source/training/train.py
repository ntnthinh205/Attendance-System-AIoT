"""Train a face embedding backbone and export its ESP32-S3 inference graph."""

import argparse
import hashlib
import json
import math
import os
import random
import struct
import tomllib
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset


INPUT_SHAPE = (1, 3, 112, 112)
DIMENSIONS = 512
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def scan_split(root, seen):
    samples = []
    labels = []
    for identity in sorted(path for path in root.iterdir() if path.is_dir()):
        sessions = sorted(path for path in identity.iterdir() if path.is_dir())
        images = [path for session in sessions for path in sorted(session.iterdir())
                  if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES]
        if not images:
            raise ValueError(f"Each identity in {root.name} needs images under an identity/session directory.")
        for path in images:
            digest = hashlib.sha256(path.read_bytes()).digest()
            if digest in seen:
                raise ValueError(f"Duplicate image detected in {root.name}; use unique captures across splits.")
            seen.add(digest)
        samples.extend((path, len(labels)) for path in images)
        labels.append(len(images))
    return samples, labels


class FaceCrops(Dataset):
    def __init__(self, samples):
        self.samples = samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        path, label = self.samples[index]
        with Image.open(path) as image:
            if image.size != INPUT_SHAPE[2:]:
                raise ValueError("Face crops must be five-point aligned and exactly 112×112 pixels.")
            rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
        # HumanFaceFeat swaps RGB to BGR and applies (pixel - 127.5) / 127.5.
        bgr = (rgb[:, :, ::-1] - 127.5) / 127.5
        return torch.from_numpy(bgr.transpose(2, 0, 1).copy()), label


def conv(in_channels, out_channels, kernel, stride=1, groups=1, padding=0):
    return nn.Sequential(
        nn.Conv2d(in_channels, out_channels, kernel, stride, padding, groups=groups, bias=False),
        nn.BatchNorm2d(out_channels),
        nn.ReLU(),
    )


class ResidualBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        hidden = 2 * channels
        self.layers = nn.Sequential(
            conv(channels, hidden, 1),
            conv(hidden, hidden, 3, groups=hidden, padding=1),
            nn.Conv2d(hidden, channels, 1, bias=False),
            nn.BatchNorm2d(channels),
        )

    def forward(self, inputs):
        return F.relu(inputs + self.layers(inputs))


def backbone(architecture="large"):
    if architecture == "large":
        layers = [conv(3, 24, 3, stride=2, padding=1)]
        for source, target, stride, blocks in ((24, 32, 2, 0), (32, 48, 2, 2),
                                               (48, 96, 2, 2), (96, 192, 1, 2)):
            layers.extend((conv(source, source, 3, stride, groups=source, padding=1),
                           conv(source, target, 1)))
            layers.extend(ResidualBlock(target) for _ in range(blocks))
        layers.extend((
            nn.Conv2d(192, 192, 7, groups=192, bias=False),
            nn.Conv2d(192, 1600, 1),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Conv2d(1600, 1600, 1),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Conv2d(1600, DIMENSIONS, 1),
            nn.Flatten(1),
        ))
        return nn.Sequential(*layers)
    if architecture != "legacy":
        raise ValueError(f"Unknown architecture {architecture!r}")
    layers = [conv(3, 16, 3, stride=2, padding=1)]
    for source, target, stride in ((16, 24, 2), (24, 32, 2), (32, 48, 2), (48, 64, 1)):
        layers.extend((conv(source, source, 3, stride, groups=source, padding=1), conv(source, target, 1)))
    layers.extend((nn.Conv2d(64, 64, 7, groups=64, bias=False), nn.Conv2d(64, DIMENSIONS, 1), nn.Flatten(1)))
    return nn.Sequential(*layers)


def arcface_logits(embeddings, class_weights, labels, scale, margin):
    cosine = F.linear(F.normalize(embeddings), F.normalize(class_weights)).clamp(-1 + 1e-7, 1 - 1e-7)
    target = cosine.gather(1, labels[:, None])
    shifted = target * math.cos(margin) - (1 - target.square()).sqrt() * math.sin(margin)
    shifted = torch.where(target > math.cos(math.pi - margin), shifted,
                          target - math.sin(math.pi - margin) * margin)
    return cosine.scatter(1, labels[:, None], shifted) * scale


@torch.inference_mode()
def score_queries(predict, enrollment, queries, device, batch_size=1):
    def embed(samples):
        vectors = torch.cat([predict(images.to(device)).float().cpu()
                             for images, _ in DataLoader(FaceCrops(samples), batch_size=batch_size)])
        norms = torch.linalg.vector_norm(vectors, dim=1, keepdim=True)
        if not torch.isfinite(norms).all() or (norms <= 0).any():
            raise ValueError("Evaluation requires finite, nonzero embeddings.")
        return vectors / norms

    similarities = (embed(queries) @ embed(enrollment).T).clamp(-1, 1)
    # Firmware breaks score ties by keeping the first gallery record.
    order = similarities.argsort(dim=1, descending=True, stable=True)
    best, runner_up = similarities.gather(1, order[:, :2]).unbind(dim=1)
    gallery_ids = [path.parents[1].name for path, _ in enrollment]
    query_ids = [path.parents[1].name for path, _ in queries]
    known = np.array([identity in gallery_ids for identity in query_ids])
    correct = np.array([gallery_ids[index] == identity for index, identity in zip(order[:, 0], query_ids)])
    return best.numpy(), (best - runner_up).numpy(), known, correct


def metrics(scores, threshold, margin):
    best, gaps, known, correct = scores
    accepted = (best >= threshold) & (gaps >= margin)
    known_correct = int((accepted & correct).sum())
    unknown_accepted = int((accepted & ~known).sum())
    return {
        "known": int(known.sum()), "unknown": int((~known).sum()),
        "known_correct": known_correct, "unknown_accepted": unknown_accepted,
        "known_accuracy": known_correct / int(known.sum()),
        "unknown_false_accept_rate": unknown_accepted / int((~known).sum()),
    }


def calibrate(scores):
    best, _, known, correct = scores
    # Include the boundary at 1.0 and every distinct decision point on Validation.
    thresholds = np.unique(np.r_[-1.0, np.nextafter(best, np.float32(np.inf)), 1.0])
    thresholds = thresholds[thresholds <= 1.0]
    best_key = (-1.0,)
    for margin in np.linspace(0, 0.20, 11):
        eligible = (scores[1] >= margin)[:, None] & (best[:, None] >= thresholds)
        accuracy = eligible[correct].sum(axis=0) / known.sum()
        far = eligible[~known].mean(axis=0)
        index = np.lexsort((thresholds, -far, accuracy - far))[-1]
        key = (accuracy[index] - far[index], -far[index], thresholds[index], margin)
        if key > best_key:
            best_key = key
    _, _, threshold, margin = best_key
    return float(threshold), float(margin)


def train(model, loader, classes, settings, device, enrollment, validation):
    weights = nn.Parameter(torch.empty(classes, DIMENSIONS, device=device))
    nn.init.xavier_uniform_(weights)
    optimizer = torch.optim.AdamW([*model.parameters(), weights], lr=settings["learning_rate"])
    large = settings["architecture"] == "large"
    if large:
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=settings["epochs"])
    best_state = None
    best_accuracy = -1
    selected_epoch = settings["epochs"]
    for epoch in range(1, settings["epochs"] + 1):
        model.train()
        total_loss = 0.0
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            if large:
                flip = torch.rand(len(images), 1, 1, 1, device=device) < 0.5
                images = torch.where(flip, images.flip(-1), images)
            optimizer.zero_grad()
            logits = arcface_logits(model(images), weights, labels, settings["arcface_scale"], settings["arcface_margin"])
            loss = F.cross_entropy(logits, labels)
            if not torch.isfinite(loss):
                raise ValueError("Training diverged; no model was exported.")
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(labels)
        summary = f"Epoch {epoch}/{settings['epochs']} training loss {total_loss / len(loader.dataset):.4f}"
        if enrollment:
            _, _, known, correct = score_queries(model.eval(), enrollment, validation, device, loader.batch_size)
            accuracy = correct[known].mean()
            if accuracy > best_accuracy:
                best_accuracy = accuracy
                best_state = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
                selected_epoch = epoch
            summary += f" | validation known rank-1 {accuracy:.1%}"
        if large:
            schedule.step()
        print(summary, flush=True)
    if best_state is not None:
        model.load_state_dict(best_state)
    return selected_epoch


def export(model, calibration, output):
    os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
    from esp_ppq.api import espdl_quantize_onnx
    from esp_ppq.parser.espdl.helper import Model, printable_type

    model = model.cpu().eval()
    onnx_path = output / "face_embedding.onnx"
    torch.onnx.export(model, torch.zeros(INPUT_SHAPE), onnx_path, input_names=["face"],
                      output_names=["embedding"], opset_version=13, dynamo=False)
    model_path = output / "face_embedding.espdl"
    quantized = espdl_quantize_onnx(
        onnx_import_file=str(onnx_path), espdl_export_file=str(model_path),
        calib_dataloader=calibration, calib_steps=len(calibration), input_shape=list(INPUT_SHAPE),
        target="esp32s3", quant_type="w8a8", device="cpu", collate_fn=lambda batch: batch[0],
        export_config=False, export_test_values=False,
    )
    artifact = model_path.read_bytes()
    if len(artifact) < 16 or struct.unpack_from("<4sII", artifact) != (b"EDL2", 0, len(artifact) - 16):
        raise ValueError("Exporter did not produce an unencrypted ESP-DL 2 model.")
    graph = Model.Model.GetRootAs(artifact, 16).Graph()
    if graph.InputLength() != 1 or graph.OutputLength() != 1:
        raise ValueError("Firmware requires one model input and one embedding output.")
    model_input, model_output = graph.Input(0), graph.Output(0)
    if (printable_type(model_input.ValueInfoType()) != "INT8, 1x112x112x3" or
            printable_type(model_output.ValueInfoType()) != "INT8, 1x512" or
            model_input.ExponentsLength() != 1 or model_output.ExponentsLength() != 1):
        raise ValueError("Firmware requires quantized NHWC face input and a 512-value embedding output.")
    return model_path, quantized


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Directory with train/ and validation/ face crops")
    parser.add_argument("--output", type=Path, required=True, help="New directory for this run")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.toml"))
    parser.add_argument("--checkpoint", type=Path, help="Optional trusted weights for this backbone")
    parser.add_argument("--evaluate-test", action="store_true", help="Score test/ with the validation operating point")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()
    settings = tomllib.loads(args.config.read_text(encoding="utf-8"))
    # Configs from previous runs predate the architecture setting.
    settings.setdefault("architecture", "legacy")
    if settings["architecture"] not in ("large", "legacy"):
        parser.error("architecture must be large or legacy")
    if min(settings["epochs"], settings["batch_size"], settings["calibration_images"]) < 1:
        parser.error("epochs, batch_size, and calibration_images must be positive")
    if not all((args.data / name).is_dir() for name in ("train", "validation")):
        parser.error("Provide train/ and validation/ directories with identity/session/image files.")

    seen = set()
    samples, counts = scan_split(args.data / "train", seen)
    validation, _ = scan_split(args.data / "validation", seen)
    if len(counts) < 2 or min(counts) < 2 or not validation:
        parser.error("Need at least two training identities with two images each and a separate validation split.")
    enrollment = []
    test = []
    if (args.data / "enrollment").is_dir():
        enrollment, enrollment_counts = scan_split(args.data / "enrollment", seen)
        if not 2 <= len(enrollment) <= 50 or any(count != 1 for count in enrollment_counts):
            parser.error("enrollment/ must contain 2 to 50 identities with exactly one crop each.")
        if args.evaluate_test:
            if not (args.data / "test").is_dir():
                parser.error("--evaluate-test requires test/.")
            test, _ = scan_split(args.data / "test", seen)
        enrolled_ids = {path.parents[1].name for path, _ in enrollment}
        for split, probes in [("validation", validation)] + ([("test", test)] if args.evaluate_test else []):
            probe_ids = {path.parents[1].name for path, _ in probes}
            if not probe_ids & enrolled_ids or not probe_ids - enrolled_ids:
                parser.error(f"{split}/ needs crops from both enrolled and unenrolled identities.")
    elif args.evaluate_test:
        parser.error("--evaluate-test requires enrollment/.")
    torch.manual_seed(settings["seed"])
    model = backbone(settings["architecture"]).to(args.device)
    parameters = sum(parameter.numel() for parameter in model.parameters())
    print(f"{settings['architecture']} backbone | {parameters:,} parameters", flush=True)
    checkpoint_hash = None
    if args.checkpoint:
        model.load_state_dict(torch.load(args.checkpoint, map_location="cpu", weights_only=True))
        checkpoint_hash = hashlib.sha256(args.checkpoint.read_bytes()).hexdigest()
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    loader = DataLoader(FaceCrops(samples), batch_size=settings["batch_size"], shuffle=True)
    selected_epoch = train(model, loader, len(counts), settings, args.device, enrollment, validation)
    torch.save(model.cpu().state_dict(), args.output / "backbone.pt")

    selected = random.Random(settings["seed"]).sample(samples, min(len(samples), settings["calibration_images"]))
    calibration = DataLoader(FaceCrops(selected), batch_size=1)
    artifact, quantized = export(model, calibration, args.output)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    metadata = {
        "model_version": f"custom_{digest[:24]}", "espdl_sha256": digest,
        "checkpoint_sha256": checkpoint_hash, "dimensions": DIMENSIONS,
        "target": "esp32s3", "quantization": "w8a8", "input_shape_nchw": INPUT_SHAPE,
        "input": "five-point aligned BGR, (pixel - 127.5) / 127.5",
        "matching": "L2-normalized output, cosine, device threshold and margin pending",
        "training_images": len(samples), "training_identities": len(counts),
        "calibration_images": len(selected), "settings": settings,
        "parameters": parameters, "selected_epoch": selected_epoch,
        "espdl_bytes": artifact.stat().st_size,
    }
    if enrollment:
        from esp_ppq.executor.torch import TorchExecutor

        executor = TorchExecutor(graph=quantized, device="cpu")

        def predict(images):
            return executor.forward(images)[0]

        validation_scores = score_queries(predict, enrollment, validation, "cpu")
        threshold, margin = calibrate(validation_scores)
        metadata["evaluation"] = {
            "runtime": "ESP-PPQ CPU INT8 simulation",
            "gallery_size": len(enrollment), "threshold": threshold, "margin": margin,
            "validation": metrics(validation_scores, threshold, margin),
        }
        if test:
            test_scores = score_queries(predict, enrollment, test, "cpu")
            metadata["evaluation"]["test"] = metrics(test_scores, threshold, margin)
    (args.output / "model.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {artifact}")


if __name__ == "__main__":
    main()
