# Codebase overview

This is a face-recognition attendance system. The ESP32 recognizes people, a
FastAPI backend receives its events, PostgreSQL stores the records, and Django
serves the attendance website. The server programs can all run on your laptop.

This describes the code's responsibilities. For verified runtime results and the
remaining ESP32 HTTPS upload problem, read [VERIFICATION.md](VERIFICATION.md).
Requirements come from [Report.pdf](../web/Report.pdf) and [AGENTS.md](../AGENTS.md).
ESP32-S3 is the acceptance board under SRS v1.3.

## How the components connect

```mermaid
flowchart LR
    Camera --> Edge[ESP32: quality checks and face recognition]
    Edge -->|Wi-Fi HTTPS: JPEG and metadata| API[FastAPI backend]
    API -->|Commit detection and attendance| DB[(PostgreSQL)]
    API -->|Store JPEG| Images[Private image files]
    DB --> Web[Django website]
    Web -->|HTTPS: HTML pages| Browser[Web browser]
    API -->|ACK after commit| Edge
    API -->|Versioned face gallery| Edge
    Local[Local Manager page] -->|Face-authenticated operations| Edge
    Edge -->|HTTPS: employee changes| API
    Edge -->|Native USB: camera and diagnostics| Viewer[Read-only USB viewer]
```

PostgreSQL owns the authoritative employee and face-template records. The ESP32
keeps a verified local copy, called a **gallery**, for matching even when offline.
An **embedding** is the numerical face representation used for that comparison.
An **ACK** confirms that the server committed the event; only then does the board
remove it from its pending queue.

## Main folders

| Folder | Purpose |
|---|---|
| `esp32s3-firmware/main/` | Firmware running on the board: camera, AI, local Manager page and uploads. |
| `host/api/` | FastAPI backend: device authentication, upload validation and database transactions. |
| `host/gallery/` | Face-gallery format/checksums and preserved legacy import helpers. |
| `host/viewer/` | Computer-side USB camera/diagnostic viewer; its page is separate from the attendance website. |
| `web/attendance/` | Live Django attendance models, permissions, pages, correction workflows and CSV export. |
| `web/frontend/` | Website templates, CSS/JavaScript and a separate synthetic preview. Django renders the live frontend; there is no separate frontend build/server. |
| `web/config/` | Django settings and URL routing, with separate live and preview configurations. |
| `tests/`, `esp32s3-firmware/tests/` | Host contract tests and native C++ firmware checks. Django tests also live in `web/attendance/`. |
| `docs/` | Setup, detailed code map, protocols and verification evidence. |
| `var/` | Ignored private images, certificates and backups, outside version control. |

`.venv/`, `.tools/` and `esp32s3-firmware/build/` contain installed tools or generated
artifacts. Start with the source folders above when reading or changing code.
Old Python scripts such as `esp32s3-firmware/hybrid_server.py` forward to `host/` for
compatibility; they are not additional backend implementations.

## Important files

| File | What it does |
|---|---|
| `run-local.sh` | Loads `.env` and starts the selected service or firmware command. |
| `compose.yaml` | Runs PostgreSQL with a persistent Docker volume. |
| `esp32s3-firmware/main/app_main.c` | Firmware entry point; starts recognition/synchronization and the camera. |
| `esp32s3-firmware/main/face_embedding.cpp`, `face_quality.h` | Detect/check a face and calculate its embedding on the board. |
| `esp32s3-firmware/main/hybrid_match.h` | Matches the local gallery and controls when continuous presence may produce another event. |
| `esp32s3-firmware/main/hybrid_recognition.cpp`, `detection_queue.h` | Keep pending JPEG/events, synchronize time/gallery and upload independently of inference. |
| `esp32s3-firmware/main/local_manager.cpp`, `local_manager.html` | Local face authentication and employee-management interface; attendance pauses during Manager Mode. |
| `host/api/app.py`, `schemas.py` | Define API routes, device authorization, request limits and payload validation. |
| `host/api/detections.py`, `manager.py`, `gallery.py` | Persist detections, perform authorized employee transactions and publish gallery snapshots. |
| `host/web.py`, `host/tls.py` | Launch Django and share direct HTTPS configuration with the API. |
| `web/attendance/models.py`, `web/attendance/migrations/` | Define and evolve the shared PostgreSQL schema. |
| `web/attendance/views.py`, `permissions.py`, `forms.py` | Handle website requests, enforce domain roles and validate forms. |
| `web/attendance/services.py` | Apply attendance corrections and their audit records in one transaction. |
| `web/attendance/selectors.py`, `exports.py` | Prepare attendance rows/statuses and export the same effective values as CSV. |
| `web/attendance/retention.py` | Delete expired private images while keeping detection/history metadata. |
| `web/config/urls_live.py` | Map live website URLs to Django views. |

Private configuration stays in `.env` and `esp32s3-firmware/edge_config.json`.
The preserved `faces.json` supports initial import/legacy compatibility;
PostgreSQL is the current canonical source. Detection JPEGs live in private files;
their hashes, paths and expiry metadata live in PostgreSQL.

## Read the code in this order

1. `run-local.sh`: see which program each command launches.
2. Firmware `app_main.c` → `camera_stream.c` → `face_embedding.cpp` →
   `hybrid_recognition.cpp`: follow a frame into an uploaded event.
3. `host/api/app.py` → `schemas.py` → `detections.py`: follow the HTTP request
   through validation, private-image storage, database commit and ACK.
4. `web/attendance/models.py`: distinguish a raw **Event** from daily
   **Attendance**, a requested **Correction**, and its **AuditHistory**.
5. `web/config/urls_live.py` → attendance `views.py` → `selectors.py` → templates:
   follow a browser request into a rendered page.

Employee add/edit/delete belongs to the ESP32's local Manager workflow, opened
by Edge face match or HTTPS-verified Manager account login, and commits to the server. The website handles attendance and
corrections. The USB viewer is read-only. These boundaries preserve C02 and
C10–C12 of the SRS; account staff flags do not establish the Manager role.

The code uses small application factories, validation boundaries, transactional
services and state machines. FreeRTOS queues separate camera/inference from
network work. These divisions let you change one responsibility without copying
business rules into several programs.

Continue with [SETUP.md](SETUP.md) to run the project, or
[CODEBASE.md](CODEBASE.md) for the detailed architecture and data locations.
