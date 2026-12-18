# How the project works

This guide describes the canonical V3 source implementation. See
[PIPELINE_PROGRESS.md](PIPELINE_PROGRESS.md) for what has actually been deployed
and verified. The authority is `web/Report.pdf`, SRS v1.3, protected by `AGENTS.md`.
ESP32-S3 is the SRS v1.3 board. Physical acceptance measurements are pending.

## Components and connections

| Component | Where it runs | Responsibility | Connection |
|---|---|---|---|
| Firmware | ESP32-S3 | Capture, quality, embedding, identity matching, presence, pending queue | Wi-Fi HTTPS to device API; USB diagnostics |
| Device attendance and Manager page | Served by ESP32 at `/` and `/admin` on the LAN | Live camera and attendance feedback; Edge face or Server-verified Manager authentication and employee management | Private LAN HTTP to the board; account password goes directly from browser to Server HTTPS |
| Device API | Server computer | Validate uploads, canonical gallery, Manager authority and identity transactions | HTTPS 8766; PostgreSQL |
| Attendance website | Server computer | Employee self-service, Manager history/corrections/audit/CSV | HTTPS 8000; same PostgreSQL |
| Image deadline worker | Server computer | Delete expired private images while retaining metadata | Same PostgreSQL and private image directory |
| USB viewer | Computer connected to board | Live camera and diagnostics at `/`. Loopback `/admin` relays to the Edge. Optional Manager demo uses sample data | USB, private LAN to ESP32, and browser loopback HTTP 8765 |
| PostgreSQL | Docker on server computer in supplied setup | Canonical identities/templates, detections, attendance, accounts, corrections and audit | Host loopback 55432 to container 5432 |

The laptop may host all computer-side components. The device page serves its
own on-demand JPEG preview. The optional USB viewer neither performs recognition
nor holds the authoritative gallery.
It owns one USB serial reader and shares its latest-frame MJPEG stream with preview clients and the optional demo.
The ESP32 never connects directly to PostgreSQL. A browser does not run the model.
The local-admin bootstrap creates a non-staff account with a LocalAdmin grant and
no Employee record. The API checks the grant independently of the attendance roster.

```mermaid
flowchart LR
    Camera --> AI[ESP32 quality, embedding and matching]
    Cache[ESP32 verified gallery] --> AI
    AI --> Presence[Presence state and PSRAM JPEG queue]
    Presence -->|HTTPS multipart detection| API[FastAPI device API]
    API -->|Private JPEG, commit then ACK| Media[Private images]
    API --> DB[(Canonical PostgreSQL)]
    DB -->|Publish V3 snapshot| API
    API -->|HTTPS gallery| Cache
    Local[Local Manager browser] -->|LAN, face or HTTPS account login| Edge[ESP32 Manager state]
    Edge -->|HTTPS session and employee transaction| API
    Web[Employee and Manager website] -->|Read records, atomic corrections and audit| DB
    Browser[Web browser] -->|HTTPS| Web
    Worker[Image deadline worker] --> DB
    Worker -->|Delete by capture deadline| Media
    Camera -->|USB camera and status| Viewer[Read-only viewer]
```

## Main folders and files

| Path | What to change here |
|---|---|
| `AGENTS.md`, `web/Report.pdf` | Architecture rules and requirements baseline; never silently override |
| `run-local.sh`, `.env` | Consistent launch and private database/TLS/device configuration |
| `compose.yaml` | PostgreSQL service and durable named volume |
| `host/paths.py` | Stable absolute private-data paths |
| `host/api/app.py`, `cli.py`, `schemas.py` | API construction, authorization, bounded HTTP input and validated contracts |
| `host/api/detections.py` | JPEG detection transaction, idempotency and automatic attendance min/max |
| `host/api/gallery.py` | Publish complete canonical snapshots under roster lock |
| `host/api/manager.py` | Device-bound Manager sessions and canonical identity/account changes |
| `host/api/storage.py` | Explicit old metadata-only event compatibility; never invent missing images/times |
| `host/gallery/snapshot.py` | V3 binary format/checksum/policy/versions; legacy V2 compatibility |
| `host/gallery/database.py` | Legacy file validation/import helpers; never a recognition server fallback |
| `host/media.py` | Bounded JPEG validation, safe private paths and durable writes |
| `host/tls.py`, `host/web.py`, `host/dev_tls.py` | Shared HTTPS settings, Django ASGI launch and development certificates |
| `host/viewer/app.py`, `index.html`, `manager-demo.js` | USB diagnostics and optional browser-only Manager simulation |
| `esp32s3-firmware/main/app_main.c`, `camera_stream.c` | Firmware startup, camera and USB transport |
| `esp32s3-firmware/main/face_embedding.cpp`, `face_quality.h` | On-device single-face quality gate and MBF embedding |
| `esp32s3-firmware/main/hybrid_match.h` | Canonical gallery contract, matching and continuous-presence state |
| `esp32s3-firmware/main/detection_queue.h` | Fixed 20-record PSRAM metadata/JPEG queue; exact ACK removal |
| `esp32s3-firmware/main/hybrid_recognition.cpp` | Capture-time records, independent network task, synchronization and telemetry |
| `esp32s3-firmware/main/local_manager.*` | Device local page, fresh capture/session state, attendance pause and employee workflow |
| `esp32s3-firmware/tools/prepare_hybrid.py` | Validate exported gallery/private config and generate build headers |
| `esp32s3-firmware/face_quality.json` | Quality thresholds; provisional until measured Validation calibration |
| `web/attendance/models.py`, `migrations/` | Shared canonical schema and additive schema changes |
| `web/attendance/identity.py`, `management/commands/` | Explicit deployment import/bootstrap/export and image-expiry commands |
| `web/attendance/permissions.py`, `forms.py` | Active domain-role checks and user-input validation |
| `web/attendance/services.py` | Transactional correction submission, approval/rejection and direct edits with audit |
| `web/attendance/selectors.py`, `exports.py` | Canonical effective attendance/status rows shared by HTML and CSV |
| `web/attendance/views.py`, `templates/` | Authorized website routes and live HTML |
| `web/attendance/retention.py` | Capture-based image expiry, orphan cleanup and retry-safe deletion |
| `web/config/base.py`, `settings.py`, `urls_live.py` | Shared presentation settings and real PostgreSQL/auth routes |
| `web/config/preview_settings.py`, `urls.py`, `web/frontend/` | Isolated synthetic preview plus reusable templates/assets |
| `tests/`, `esp32s3-firmware/tests/`, `web/attendance/test*.py` | Host contracts, native firmware behavior and PostgreSQL/web integration checks |
| `docs/SETUP.md`, `HTTPS.md`, `LOCAL_MANAGER_PROTOCOL.md` | Operational setup, TLS and local Manager protocol |

Old Python scripts under `esp32s3-firmware/` are small compatibility adapters. New host
logic belongs in `host/`; firmware paths remain stable for ESP-IDF and the existing
partition map. Do not move private files just because code was reorganized.

## Follow a detection

1. The camera timestamps a 320×240 JPEG. The AI task decodes it, requires one clear
   face, checks pose/size/exposure/sharpness, and embeds it with MBF_S8_V1.
2. The board compares that vector with its verified local gallery, online or
   offline. Manager authentication/enrollment uses this same AI without creating
   attendance. Mode transitions reject frames captured during those modes.
3. Presence permits one event per continuous identity. Two seconds of actual
   no-face observations or a valid identity change rearms it. Invalid/multiple
   faces neither create records nor count as absence. After saving a recognized
   check-in, the device pauses attendance scanning for three seconds. Frames
   captured during that pause do not count toward the no-face interval.
   The local page and USB viewer show the saved person's name, animate the
   confirmation, and count down the remainder of the scan pause (N20).
   The display follows the saved Detection ID even if a newer camera result
   arrives before the browser polls. Upload feedback uses the device's
   `syncing_events` telemetry for its progress animation and the matching
   Detection ID acknowledgement for server confirmation.
4. If capture time is ready and the bounded queue has space, the board stores the
   original JPEG and metadata once with a stable Detection ID. Queue-full/clock/
   image-size errors are explicit; older pending entries remain intact.
5. An independent network task sends multipart metadata/JPEG over verified HTTPS.
   The API writes validated metadata to a private receipt journal before attempting
   the bounded database transaction. It writes the private image and commits the
   detection, plus attendance when the employee was active at capture.
6. Only the exact committed ACK removes the queue head. Same ID/content is a
   retry; changed content under that ID is a conflict. Unknown remains history,
   never attendance. Late uploads use capture date in UTC+07:00 and preserve
   approved effective times.
7. The website reads the same PostgreSQL records. Employees see only their own
   attendance and submit corrections. Managers see history/images, decide
   corrections, edit with atomic audit and export the same effective values.
8. Images expire 30 days after capture, including late uploads. The Manager-only
   image view refuses expired reads; the deadline worker deletes files and keeps
   detection/attendance/audit metadata.

## Employee management

PostgreSQL owns Employee and Face Data. The local ESP32 page owns the operational
interface and face authorization. Initial deployment explicitly imports existing
samples and maps a chosen enrolled Manager to a named account. Staff flags do not
establish a business role. The bootstrap can create a dedicated non-staff account
atomically; it cannot choose which person is the boss.

For operational changes, authenticate a fresh Manager face at the board or use
the HTTPS Server login form for an active independent local admin account, then capture
the employee face for enrollment. Profile edits save name and role with the
existing template under amendment A4. Deactivation requires confirmation of the exact employee/version in an active
Manager session. A session expires
locally and on the server after 10 minutes idle per authorized amendment A3; status polling does not renew it.
Offline CRUD cannot claim success. A database commit and an applied device cache
are distinct states, with separate retry feedback. Deactivation preserves history.
Operational employee and face-data changes go through the authenticated firmware
interface and Device API. The USB viewer serves a loopback-only `/admin` that
relays to the Edge. The Edge can also serve this workflow directly over the LAN.
Explicit exit returns to the attendance page on the same origin.

With `--test-manager`, the attendance screen shows a local confirmation for
a fresh single face. The separate `/manager-preview` route opens a loopback preview of the device
page. A fresh single face opens a browser-only session, and personnel edits
are local to that tab.
The ESP32 still uses its canonical gallery and records attendance through the
configured API and PostgreSQL. Production Manager controls continue to use the
device session and authorization. The preview exercises the interface for
U001/U002/U007 and F03/F04. C02, C10–C14, and N16 still apply to the live device.
[Manager test setup](SETUP.md#thu-che-do-quan-ly)

## Data locations

| Data | Location |
|---|---|
| Credentials and connection settings | Ignored root `.env` and `esp32s3-firmware/edge_config.json` |
| Preserved import samples | Ignored `esp32s3-firmware/faces.json`; not the new pipeline authority |
| Canonical employees/templates and history | PostgreSQL and its persistent Docker volume |
| Firmware initial gallery | Ignored `esp32s3-firmware/gallery_snapshot.bin`, exported from PostgreSQL |
| Applied board cache / old pending metadata | Existing NVS partition; never erase to resolve an update |
| New pending JPEG/metadata | PSRAM only, fixed 650-KiB payload; no power-loss recovery requirement |
| Private images and TLS material | Ignored `var/private-media/` and `var/tls/` |
| Rollout backup | Ignored `var/backups/`; keep access restricted |
| Preview data | Synthetic demo fixtures/sessions only |

## Patterns and maintenance

The API application factory isolates configuration and supports isolated tests.
Pydantic/forms validate trust boundaries. Small transaction modules own SQL and
commit-before-ACK; the shared gallery publisher lets identity and snapshot changes
commit together. Django separates models, permission checks, forms, selectors,
transactional services and presentation. Web/CSV share canonical row calculations.
FreeRTOS producer/consumer queues keep networking out of inference. Presence and
Manager modes are explicit state machines. Compatibility adapters prevent duplicate
implementations. No generic repository framework or extra queue service is needed.

Change each protocol at its producer, consumer, fixtures, tests and documentation.
Use additive migrations, preserve accounts/templates/history and pending records,
and verify failures as well as happy paths. Build/unit tests cannot establish
hardware accuracy, timing, resource, Internet or endurance acceptance; those need
recorded measurements on the baseline board.
