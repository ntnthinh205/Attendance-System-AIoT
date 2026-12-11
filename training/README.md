# Train a face embedder for ESP32-S3

This offline tool trains a face embedder with ArcFace loss and exports a 512-value embedding. The default `large` backbone uses wider layers, depthwise residual blocks, and a larger embedding projection. The trainer uses horizontal flips, dropout, and a cosine learning-rate schedule for this backbone. The output targets ESP32-S3 and ESP-DL 3.3.14 with the firmware’s 112×112 BGR input and output L2 normalization contract.

## Provide the dataset

Collect one face per image with permission to use the images for training. Use pseudonymous IDs, several separate capture sessions per person, and a range of lighting, angles, and expressions representative of the attendance camera. Include unenrolled people in validation and test to measure false acceptance. Keep employee enrollment captures separate. Session boundaries matter more than the number of near-identical frames.

Place **five-point-aligned 112×112** JPEG or PNG crops under `training/data/` or supply another local path. The script expects the aligned crops as input. If you only have raw camera photos, keep the same folder structure and share the path for a separate alignment pass. Align eyes, nose, and mouth corners to the [firmware landmark template](../esp32s3-firmware/managed_components/espressif__esp-dl/vision/recognition/dl_feat_image_preprocessor.cpp). A square resize alone does not align a face.

```text
training/data/
  train/person_001/session_01/001.png
  train/person_001/session_01/002.png
  train/person_002/session_02/001.png
  train/person_002/session_02/002.png
  validation/person_001/session_03/001.png
  validation/unknown_001/session_04/001.png
  test/person_001/session_05/001.png
  test/unknown_002/session_06/001.png
  enrollment/person_001/session_07/001.png
```

Each training identity needs at least two images and there must be at least two training identities. The trainer uses `train/` for learning and samples it to estimate INT8 activation ranges. Keep a dataset record with source, permission or license, and split procedure. The script rejects byte-identical duplicates within and between the splits it reads. Keep re-encoded copies and adjacent frames from the same video together as well.

For recognition evaluation, populate `enrollment/` with one crop per enrolled identity, between 2 and 50 identities. Use the same identity directory names across splits. `validation/` must include enrolled and unenrolled identities. Each epoch is scored on enrolled rank-1 identification, with the first best checkpoint selected for export. The INT8 simulator evaluates that checkpoint as a cosine matcher with a score threshold and a runner-up margin. It chooses the operating point on Validation by giving equal weight to correct acceptance of enrolled identities and correct rejection of unenrolled identities. The report gives both outcomes and their sample counts. Omitting `enrollment/` exports the last epoch without recognition metrics.

Reserve `test/` for final scoring. After deciding on the configuration, add `--evaluate-test` to report Test metrics using the operating point chosen on Validation. Test also needs both enrolled and unenrolled identities. These host-side results help compare candidates before the on-device acceptance run.

## Prepare a Roboflow Folder export

For a classification export with `train/<label>`, `valid/<label>`, and `test/<label>` directories, run `prepare_roboflow.py` first. It uses YuNet to find five landmarks, aligns one face per crop to the firmware template, and logs aggregate rejection counts in `preparation.json`. It groups Roboflow augmentations by source filename and preserves the supplied split. Capture-session independence still depends on how the export was made. Keep original files and prepared crops private.

With the training environment below, install `opencv-python-headless==4.13.0.92` and download [YuNet 2023mar](https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx) from OpenCV Zoo. The model used for verification had SHA-256 `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`.

```bash
training/.venv/bin/python training/prepare_roboflow.py \
  --source training/data --model /path/to/face_detection_yunet_2023mar.onnx \
  --output training/runs/roboflow-aligned
training/.venv/bin/python training/train.py \
  --data training/runs/roboflow-aligned --output training/runs/roboflow-s3
```

## Train and export

Use a separate Python environment. The verified CPU setup uses Python 3.12 and PyTorch 2.7.1. The pinned ESP-PPQ release requires Python 3.11 or 3.12. For GPU training, use a CUDA build of PyTorch supported by your system and pass `--device cuda`. Quantization runs on CPU.

```bash
python3.12 -m venv training/.venv
training/.venv/bin/python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
training/.venv/bin/python -m pip install -r training/requirements.txt
training/.venv/bin/python training/train.py --data training/data --output training/runs/first
training/.venv/bin/python -m pip install opencv-python-headless==4.13.0.92
training/.venv/bin/python -m unittest discover -s training -v
```

Use a new output directory for each run. The files are `backbone.pt` (for fine-tuning), `face_embedding.onnx`, the INT8 `face_embedding.espdl`, and `model.json` with the parameter count, checkpoint epoch, model version, and experimental metrics when available. To compare against the original trainable backbone, copy `config.toml`, set `architecture = "legacy"`, and pass it with `--config`. Older configs without an architecture key select `legacy`. `--checkpoint` accepts trusted PyTorch weights for the selected architecture. Record the checkpoint source and license if you use one. Keep data and runs private.

## Pilot results

Both models trained for 20 epochs on the same 370 aligned crops from 12 identities. One source group per enrolled identity was reserved for enrollment, and four identities were omitted from training. The ESP-PPQ simulator scored the original Test split after each model's operating point was selected on Validation. The source groups identify Roboflow source images, so independent camera sessions remain unverified.

| Backbone | Trainable parameters | Test known accuracy | Test unknown false accepts |
| --- | ---: | ---: | ---: |
| Legacy custom trainer | 44,296 | 13/30 (43.3%) | 1/8 (12.5%) |
| Large | 4,134,384 | 16/30 (53.3%) | 1/8 (12.5%) |

This pilot compared the two custom backbones. Measuring against the bundled `MBF_S8_V1` and meeting the SRS accuracy, latency, and resource requirements still require device testing.

## Verify deployment

`face_embedding.espdl` is the single-model artifact. Select it and its SHA-256 in `esp32s3-firmware/face_model.json` and rebuild for the ESP32-S3. Use evaluation mode for on-board tests. Attendance cutover requires a complete matching gallery from newly enrolled templates, including a valid Manager template. Preserve archived samples and provision the model and gallery together. See the [firmware setup guide](../docs/SETUP.md#switch-the-face-embedding-model).

Compare output on a known crop between host and board. Calibrate the cosine threshold and runner-up margin on the quantized model using separate validation captures of enrolled and unenrolled people. Lock them before final testing. Verify accuracy and false acceptance on the device, then measure latency and memory with the existing partition map, 50 templates, full queue, HTTPS, and the UI running.

The trainer and export support U001, F01, N07, C04–C05 and SRS §§4.1.4–4.1.5 (printed pp. 36–37). Automated tests cover training, export, input/output shape, and separate Validation and Test scoring in the ESP-PPQ simulator. Deployment and acceptance still require C01–C02, C10–C11 and C18, including AT02 for recognition and latency (N04/N06/N07) and AT05 for resources and endurance (N01/N06). See the [SRS](../web/Report.pdf) and [Espressif quantization guide](https://docs.espressif.com/projects/esp-dl/en/latest/tutorials/how_to_quantize_model.html).
