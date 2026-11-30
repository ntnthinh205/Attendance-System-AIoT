# Edge recognition and server synchronization — S3 development target

Tài liệu này ghi lại giao thức V2 của giai đoạn phát triển. Cách cài đặt,
đồng bộ và vận hành Quản lý hiện tại nằm trong [SETUP.md](../docs/SETUP.md)
và [giao thức Quản lý](../docs/LOCAL_MANAGER_PROTOCOL.md).

The historical filenames contain `hybrid`, but recognition no longer switches to
server/laptop inference. SRS C02 requires detection, embedding and identity matching
on the Edge, online and offline. See [the SRS review](../web/docs/SRS_REVIEW.md)
for requirements, compatibility and remaining gaps.

## Components

- `face_embedding.cpp`: MSRMNP face detection, quality gate, MBF_S8_V1 512-dimensional
  embedding. Exactly one accepted face is required.
- `hybrid_match.h`: single-template cosine matching and presence state machine.
- `hybrid_recognition.cpp`: board matching/event capture plus a separate HTTP sync
  task. HTTP never runs in the inference task.
- `../host/gallery/snapshot.py`: server builds a V2 gallery from the latest stored sample per
  identity, preserving archived enrollment samples on disk.
- `../host/api/`: authenticated gallery distribution and PostgreSQL event ingestion.
- `../host/viewer/`: read-only USB preview/quality/results; no laptop recognition
  and no enrollment writes.

## Gallery

At most 50 identities, one active MBF template each, 512 float32 values. Header
`<8s64sffI` contains `MBF512V2`, lowercase SHA-256 revision, threshold, margin,
and record count. Each `<64s320s512f` record contains a terminated ID/name and
vector. Maximum binary size: 121,684 bytes, below the 128 KiB payload budget.
Revision hashes the bytes beginning at offset 72: threshold, margin, count and
records. Firmware validates structure, unique identities, finite unit vectors,
version and actual SHA-256 before commit/swap. It retains the old gallery on failure.

V1 caches are incompatible; rebuild server/firmware together. Cache initialization
never erases NVS. Without a valid V2 cache the board uses its embedded V2 gallery.
With connectivity, it checks for updates every 30 seconds. Synchronize against
the canonical server before testing offline with newly rebuilt firmware.

`faces.json` is still the server gallery file, not a complete Employee lifecycle
implementation. Canonical roles/accounts/activity history and the face-authenticated
local Manager workflow remain missing. `/enroll` is blocked; do not replace it
with a web Employee CRUD screen or edit production identity files as a workaround.

## Events

- One valid recognized/Unknown event per continuous presence.
- At least two seconds of observed **no face** rearms presence; an identity change
  also rearms. Multiple faces/bad quality do not establish absence.
- Unknown has `result=unknown`, empty `employee_id`, and never contributes to attendance.
- Without synchronized calendar time, results report `event_status=clock_unready`;
  new events are not saved with invented timestamps.
- New events are limited to 20 pending and 512 metadata bytes each. Full/write
  failure reports `storage_error`; an unsuccessful save can be retried.
- **Remaining C06 gap:** events are still metadata-only in NVS. The SRS requires
  20 corresponding JPEG/metadata records in a bounded PSRAM queue. No image
  capture/retention or full queue compliance is claimed.
- Legacy pending events are loaded unchanged, including queues larger than 20.
  No records are truncated. A matching ACK removes only the first queued event,
  and persistence failure restores it. Sync attempts run every two seconds.
- IDs combine device MAC, boot nonce and sequence. Retry retains its original
  ID/payload. API ACK follows database commit; changed content under an existing
  ID returns 409. Unsynced legacy events remain explicit and excluded from attendance.
- Old `source=server` events and optional `event_type` remain readable historical
  data, not instructions to perform server recognition or classify attendance on Edge.

## Run and verify

Follow [root setup](../README.md) for `.env`, PostgreSQL, Python dependencies and
migrations. Apply migration 0003 before starting the revised API; do not reset the DB.

```sh
./run-local.sh api
./run-local.sh web
./run-local.sh viewer --port /dev/ttyACM0
./run-local.sh firmware build
```

Run each long-lived service in its own terminal. The launcher selects the sole installed IDF Python environment; set
`IDF_PYTHON_ENV_PATH` explicitly when several matching environments exist. Stop the viewer before flashing;
no flashing/erase is performed by `build`. Preserve pending NVS records.

| Endpoint | Behavior |
|---|---|
| `GET /health` | Process health; no evidence of board connectivity |
| `GET /v1/gallery` | Authenticated V2 binary snapshot |
| `POST /v1/events` | Validated event storage; `{"ack":"event_id"}` only after commit |
| `POST /v1/recognize` | Authenticated 410; recognition belongs to the Edge |

Swagger is at `http://127.0.0.1:8766/docs`. The viewer uses port 8765 and Django
uses 8000. Local development HTTP does not satisfy SRS N15/C17; deployment must
use certificate-verified HTTPS. Never disable certificate validation.

Tests use synthetic faces and temporary data. PostgreSQL tests require a migrated
**test** database in `TEST_DATABASE_URL`; do not point tests at real attendance.

```sh
.venv/bin/python -m unittest discover -s tests -v
./run-local.sh manage test attendance
```

Quality thresholds in `face_quality.json` still require calibration on the actual
camera/installation. Landmark geometry is a 2D pose heuristic, not a measurement
of physical distance, liveness, blur or exposure. Physical ESP32-S3 tests verify
quality, memory, latency and endurance.
