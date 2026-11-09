# AIoT Attendance System

An ESP32 camera recognizes people **on the device**, uploads recognition events
to a Python API, and a Django website displays attendance observations from
PostgreSQL. The USB viewer displays camera/quality/recognition feedback.

**New to the project?** Read [how the code connects](docs/CODEBASE.md), then
[configure and run it](docs/SETUP.md). See [the refactor map](docs/REFACTOR.md)
for old/new file locations and the design patterns used.

## Daily commands

Run from the repository root. Keep existing `.env`, device configuration, face
samples, accounts and database records.

```bash
docker compose --env-file .env up -d --wait postgres
./run-local.sh manage migrate
./run-local.sh manage check
```

Then use separate terminals, reusing services that are already running:

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh viewer --port /dev/ttyACM0
```

- Website: <http://127.0.0.1:8000/login/> — existing Django staff account.
- Device API docs: <http://127.0.0.1:8766/docs> — device token from private config.
- USB camera viewer: <http://127.0.0.1:8765/> — requires serial access to the board.

Install all runtime dependencies with `.venv/bin/python -m pip install -r requirements.txt`.
First-time configuration, firmware tooling, test commands and troubleshooting are
in [SETUP.md](docs/SETUP.md).

## Source ownership

| Folder/file | Responsibility |
|---|---|
| `esp32s3-test/main/` | Existing S3 development firmware: camera, AI, matching, queue and sync |
| `host/api/` | FastAPI routes, request validation and PostgreSQL event writes |
| `host/gallery/` | Legacy face JSON validation and binary snapshots for the board |
| `host/viewer/` | Read-only USB viewer and its separate HTML page |
| `web/attendance/` | Live Django models, filters, summaries, pages and CSV |
| `web/frontend/` | Shared UI assets/templates and separate synthetic preview |
| `web/config/` | Common, live and demo Django configuration |
| `tests/` | Canonical Python/firmware contract tests |
| `docs/` | Beginner setup, architecture walkthrough and refactor record |
| `compose.yaml` / `run-local.sh` | Local database and consistent service commands |

Private data paths remain unchanged: root `.env`,
`esp32s3-test/edge_config.json`, and `esp32s3-test/faces.json`.
PostgreSQL holds committed events and Django accounts/sessions. Face templates
still come from `faces.json`; the board matches against its own local snapshot.
Old script commands/imports under `esp32s3-test/` remain compatibility adapters.

## Requirements and current limits

[AGENTS.md](AGENTS.md) enforces [Report.pdf](web/Report.pdf), SRS v1.2.
Employee CRUD belongs to the local face-authenticated Manager workflow; canonical
Employee/Face Data belongs on the server. Refactoring does not move that ownership.

This remains an S3 **development target**, not classic ESP32-CAM acceptance.
Manager Mode/Employee lifecycle, detection images/retention, domain roles and
persistent corrections/audit remain incomplete. Viewer enrollment stays blocked.
See the [SRS review](web/docs/SRS_REVIEW.md) for requirement references and gaps.

The previous detailed integration guide is retained as
[historical documentation](docs/LEGACY_INTEGRATION.md); use SETUP.md for current
commands and paths. No firmware reflash or database migration is needed just for
the folder refactor.
