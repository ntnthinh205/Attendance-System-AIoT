# How the project works

Start here if you have not worked with this project before. The project records
when a person is observed by an ESP32 camera, stores those events on a computer,
and displays daily attendance observations on a website.

The authoritative requirements are `web/Report.pdf`, SRS v1.2. `AGENTS.md` protects
the architecture. `web/docs/SRS_REVIEW.md` lists missing requirements; a folder
refactor does not implement or waive them.

## 1. Three programs and one database

| Component | Runs on | Main job | Default connection |
|---|---|---|---|
| Firmware | ESP32-S3 development board | Capture, face quality, embedding, identity matching, queue | USB to viewer; Wi-Fi to API |
| Device API | Your server computer | Distribute gallery; validate and store uploaded events | TCP 8766 |
| USB viewer | Computer physically connected to board | Display live camera, quality and board results | TCP 8765, loopback by default |
| Django website | Your server computer | Login, event history, daily min/max/status and CSV | TCP 8000, loopback by default |
| PostgreSQL | Docker on your server computer in the supplied setup | Persist events and Django accounts/sessions | Host 127.0.0.1:55432 → container 5432 |

In local development, the server computer and the USB computer can be the same
laptop. Recognition still happens on the board. A USB cable does not make the
laptop the recognizer, and opening the website does not run the camera model.

```mermaid
flowchart LR
    Camera[Camera] --> AI[ESP32: quality, detection and embedding]
    AI --> Match[ESP32: match against local gallery]
    Match --> Queue[ESP32: presence event queue]
    Queue -->|Wi-Fi: POST /v1/events| API[host/api: FastAPI]
    API -->|Commit, then ACK| DB[(PostgreSQL: hybrid_events)]
    Web[web/attendance: Django] -->|Read the same database| DB
    Browser[Manager browser: history, daily summary, CSV] --> Web
    Faces[Server faces.json] --> Gallery[host/gallery: versioned binary snapshot]
    Gallery --> API
    API -->|Wi-Fi: GET /v1/gallery| Match
    Camera -->|USB: camera frames| Viewer[host/viewer: read-only viewer]
    Match -->|USB: face/result messages| Viewer
```

The diagram describes the **current implementation**, which uploads event
metadata only. The SRS also requires detection JPEGs, their retention, full domain
roles, corrections and audit. Those features remain incomplete.

## 2. Folder map

```text
Attendance-System-AIoT/
├── AGENTS.md                    Architecture and preservation rules
├── README.md                    Short entry point and daily commands
├── run-local.sh                 Loads .env and starts one selected program
├── compose.yaml                 Local PostgreSQL container and durable volume
├── requirements.txt             Host + website runtime dependencies
├── requirements-dev.txt         Existing test dependencies
├── .env.example                 Public template for local database/web settings
├── docs/
│   ├── SETUP.md                 Configure, run, verify and troubleshoot
│   ├── CODEBASE.md              This guide
│   └── REFACTOR.md              Old/new paths, patterns and compatibility
├── host/                        Python code that runs on the computer
│   ├── paths.py                 Shared absolute locations for existing data files
│   ├── api/
│   │   ├── __main__.py          python -m host.api
│   │   ├── cli.py               Read CLI/config and start Uvicorn
│   │   ├── app.py               FastAPI factory, auth, limits and routes
│   │   ├── schemas.py           Request/ACK validation with Pydantic
│   │   └── storage.py           PostgreSQL transaction and retry handling
│   ├── gallery/
│   │   ├── database.py          Validate/read legacy face JSON; setup/test utilities
│   │   └── snapshot.py          Produce the MBF512V2 binary for the board
│   └── viewer/
│       ├── __main__.py          python -m host.viewer
│       ├── app.py               Serial reader and read-only HTTP server
│       └── index.html           Viewer markup, styling and browser JavaScript
├── esp32s3-test/                 Existing ESP-IDF S3 project; build paths retained
│   ├── main/                    Firmware C/C++ and component CMake configuration
│   ├── tools/prepare_hybrid.py  Build-time gallery/private-header generator
│   ├── tests/                   Native C++ checks and legacy test discovery adapter
│   ├── sdkconfig                Current S3 build configuration
│   ├── partitions.csv           Existing S3 flash layout
│   ├── face_quality.json        Camera/pose quality thresholds
│   ├── edge_config.example.json Public device configuration template
│   ├── hybrid_server.py         Old API command/import compatibility adapter
│   ├── camera_viewer.py         Old viewer command/import compatibility adapter
│   ├── face_database.py         Old import compatibility adapter
│   └── hybrid_gallery.py        Old import compatibility adapter
├── web/                         Conventional Django project
│   ├── Report.pdf               Approved requirements baseline
│   ├── manage.py                Django management command entry point
│   ├── config/
│   │   ├── base.py              Common UI/middleware settings; no secrets/database
│   │   ├── settings.py          Real PostgreSQL/auth configuration
│   │   ├── preview_settings.py  Isolated synthetic UI demo configuration
│   │   ├── urls_live.py         Real website routes
│   │   └── urls.py              Synthetic preview routes
│   ├── attendance/
│   │   ├── models.py           Persistent Event schema
│   │   ├── migrations/         Ordered schema changes; never edit applied migrations
│   │   ├── forms.py            Shared date/identity filter validation
│   │   ├── selectors.py        Queries, local-date min/max and status rules
│   │   ├── exports.py          CSV rendering and formula escaping
│   │   ├── views.py            Authentication, permissions and HTTP responses
│   │   ├── templates/          Live login/history/attendance HTML
│   │   └── tests.py            PostgreSQL/API/web integration tests
│   ├── frontend/               Shared UI assets/templates + separate preview adapter
│   └── docs/                   Detailed specifications and SRS gap review
└── tests/                      Canonical Python and firmware-contract regression tests
```

Private/generated directories are deliberately excluded from this source tree:
`.env`, `.venv/`, `.tools/`, `esp32s3-test/edge_config.json`,
`esp32s3-test/faces.json`, `esp32s3-test/build/`, and `managed_components/`.
The refactor keeps these at their existing locations.

## 3. Follow one face through the system

1. `esp32s3-test/main/app_main.c` starts recognition and camera capture.
2. `camera_stream.c` captures 320×240 JPEGs, sends frames to the AI task and sends
   a preview over USB. `face_embedding.cpp` detects exactly one acceptable face
   and generates a 512-number MBF embedding. `face_quality.h` holds quality rules.
3. `hybrid_match.h` compares the embedding against the board's local gallery.
   Its presence state permits one event per continuous presence; two seconds of
   no-face observations or a valid identity change permit another event.
4. `hybrid_recognition.cpp` saves a recognized/Unknown event when its clock is
   ready. An independent network task uploads pending events and downloads gallery
   snapshots. The laptop/server does not perform the recognition operation.
5. `host/api/schemas.py` validates an upload. `app.py` checks its device Bearer
   token and body limits. `storage.py` preserves its canonical payload and writes
   `hybrid_events` in PostgreSQL. ACK is returned only after the transaction commits.
   Same ID/same content is a retry; changed content under that ID is a conflict.
6. `web/attendance/models.py` maps the same table into Django. `selectors.py`
   groups recognized events by capture date in `Asia/Ho_Chi_Minh`, calculates
   min/max and labels, and excludes Unknown/unsynced events from attendance.
   `views.py` serves the page; `exports.py` renders the same observations as CSV.

In parallel, `host/viewer/app.py` reads USB `@CAMERA`, `@FACE` and `@MATCH`
messages. The browser HTML displays them and hides stale/invalid results. A saved
event on the device and a committed/ACKed event on the server are different states.

## 4. Where data lives

| Data | Current location | Read/write responsibility |
|---|---|---|
| Database credentials / Django secret | Root `.env` | Launcher loads them; never commit or log |
| Device Wi-Fi / API token / API URL | `esp32s3-test/edge_config.json` | API reads token; build embeds device settings |
| Server face templates | `esp32s3-test/faces.json` | Gallery code reads and validates; not currently in PostgreSQL |
| Board gallery | Embedded firmware plus valid cached snapshot | Board validates/checksums and replaces snapshot after successful commit |
| Pending events | Legacy NVS metadata queue on board | Device retries until matching server ACK; JPEG/PSRAM queue still missing |
| Committed events | PostgreSQL table `hybrid_events` | FastAPI writes; Django reads |
| Web accounts/sessions | PostgreSQL Django auth/session tables | Django handles authentication |
| Preview records | Synthetic fixtures and ephemeral preview sessions | Preview only; never live attendance |

`host/paths.py` anchors private face/device paths to the repository directory,
so running an old script from another working directory does not create a new
face database somewhere else. Moving code has not moved or migrated your data.

## 5. Patterns used, and where to make changes

These are small existing boundaries made explicit, not a new framework:

- **Application factory:** `host/api/app.py:create_app` creates a configured API
  without opening PostgreSQL during import. Tests can create isolated applications.
- **Boundary validation:** `schemas.py` and Django `forms.py` reject invalid input
  before storage/querying; raw legacy event fields remain preserved for retry checks.
- **Transactional persistence:** `storage.py` owns SQL and commit-before-ACK. It is
  a small concrete module, without repository interfaces or generic base classes.
- **Model/view/template and query separation:** Django models own schema,
  selectors own read rules, forms own validation, views own authorization/HTTP,
  and templates/exports own presentation. Web and CSV share one set of summaries.
- **Producer/consumer and state machine:** existing FreeRTOS queues separate
  camera/AI/network work; the firmware presence state controls duplicate events.
- **Compatibility adapters:** the short old Python files forward to `host/`.
  They contain no second implementation or fallback recognition path.

Change a camera pin or model? Start in firmware. Change API validation? Start in
`host/api/schemas.py`. Change persistence? Read `storage.py` and Django migrations
together. Change attendance rules? Start in `selectors.py`, then test page and CSV.
Change viewer wording? Edit `host/viewer/index.html`. Change website appearance?
Use `web/frontend/static/` and the relevant Django templates.

Employee Add/Edit/Delete must ultimately belong to the **local face-authenticated
Manager workflow**, with canonical data committed on the server. Do not add those
operations to the website or enable unguarded viewer enrollment to fill this gap.
