# ESP32-S3 face recognition firmware

OV3660 → MSRMNP_S8_V1 detection → quality gate → MBF_S8_V1 embedding →
**on-board cosine matching** → presence event → server synchronization.

SRS v1.3 designates ESP32-S3 as the acceptance board. Hardware benchmarks
require measurements on the physical device.
See [SRS review](../web/docs/SRS_REVIEW.md), [project rules](../AGENTS.md) and
[recognition/synchronization guide](HYBRID.md).

## Computer-side code moved

The implementations now live in `../host/api/`, `../host/gallery/` and
`../host/viewer/`. Python scripts in this directory are compatibility adapters;
existing commands still work. See [the codebase guide](../docs/CODEBASE.md) and
[setup instructions](../docs/SETUP.md). The firmware project/data/build paths
remain here intentionally; no partition, protocol or private data was moved.

## Files

- `main/app_main.c`: starts recognition and camera capture.
- `main/camera_stream.c`: camera configuration, JPEG capture, USB preview.
- `main/face_embedding.cpp`: detection, quality and embedding worker.
- `main/hybrid_match.h`: gallery format, matching and presence rules.
- `main/hybrid_recognition.cpp`: matching/event worker and independent network task.
- `../host/gallery/snapshot.py`: one active template per person in a checked V2 binary.
- `../host/api/`: gallery distribution and committed/idempotent event storage.
- `../host/viewer/`: read-only browser preview over USB.
- `../host/gallery/database.py`: legacy JSON loading/enrollment utilities for setup/tests;
  not a replacement for the missing authorized Employee lifecycle.
- `partitions.csv`: the project’s ESP32-S3 flash map.

## Run

Use the [root setup and commands](../README.md). Viewer defaults to
`http://127.0.0.1:8765`, serial port `/dev/ttyACM0`; override with `--port`.
LAN mode requires the generated Basic credentials and does not expose embeddings.
The viewer reconnects to USB automatically and hides stale/invalid results.
`GET /face` exposes diagnostic vectors only on loopback; `/status` omits vectors.

**Enrollment is unavailable until local face-authenticated Manager Mode is
implemented.** The former unprotected `POST /enroll` now returns 403. Employee
Add/Edit/Delete must remain local, authorized by a Manager face session, and
committed to the canonical server. Web login is not Manager Mode authorization.

For build, format migration, tests and limitations, use [HYBRID.md](HYBRID.md).
Existing face samples and pending events must not be deleted to upgrade firmware.
