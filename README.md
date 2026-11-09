# AIoT Attendance System

An ESP32 camera recognizes people **on the device**, uploads recognition events
to a Python API, and a Django website displays attendance observations from
PostgreSQL. The USB viewer displays camera/quality/recognition feedback.

**New to the project?** Start with the [brief codebase overview](docs/PROJECT_OVERVIEW.md),
then [configure and run it](docs/SETUP.md). The [detailed code guide](docs/CODEBASE.md)
explains module ownership and data flow. See [the refactor map](docs/REFACTOR.md)
for old/new file locations and the design patterns used.

Current implementation and rollout evidence, including the remaining live upload
problem, are recorded in [the verification report](docs/VERIFICATION.md) and
[the evidence ledger](docs/PIPELINE_PROGRESS.md).

## Daily commands

Run from the repository root. Keep existing `.env`, device configuration, face
samples, accounts and database records.

```bash
docker compose --env-file .env up -d --wait postgres
./run-local.sh manage migrate
./run-local.sh manage check
```

Configure [HTTPS](docs/HTTPS.md), import the existing identities once, explicitly
bootstrap the initial Manager/account and export the canonical gallery before
building firmware. Then use separate terminals:

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh retention
./run-local.sh viewer --port /dev/ttyACM0
```

- Website: <https://127.0.0.1:8000/login/> — an active account linked to an Employee; domain role controls access.
- Device API docs: <https://127.0.0.1:8766/docs> — device token from private config.
- USB camera viewer: <http://127.0.0.1:8765/> — requires serial access to the board.
- Local Manager page: `http://<ESP32-LAN-IP>/` — requires a Manager face at the camera.

Install all runtime dependencies with `.venv/bin/python -m pip install -r requirements.txt`.
First-time configuration, firmware tooling, test commands and troubleshooting are
in [SETUP.md](docs/SETUP.md).

## Source ownership

| Folder/file | Responsibility |
|---|---|
| `esp32s3-test/main/` | Existing S3 development firmware: camera, AI, matching, queue and sync |
| `host/api/` | FastAPI routes, request validation and PostgreSQL event writes |
| `host/gallery/` | Legacy import validation and canonical binary snapshot format |
| `host/tls.py`, `host/web.py`, `host/dev_tls.py` | Direct HTTPS configuration, Django launch and development certificate generation |
| `host/viewer/` | Read-only USB viewer and its separate HTML page |
| `web/attendance/` | Live Django models, filters, summaries, pages and CSV |
| `web/frontend/` | Shared UI assets/templates and separate synthetic preview |
| `web/config/` | Common, live and demo Django configuration |
| `tests/` | Canonical Python/firmware contract tests |
| `docs/` | Beginner setup, architecture walkthrough and refactor record |
| `compose.yaml` / `run-local.sh` | Local database and consistent service commands |

Private data paths remain unchanged: root `.env`,
`esp32s3-test/edge_config.json`, and `esp32s3-test/faces.json`.
PostgreSQL owns Employee/Face Data, committed detections, attendance, corrections,
audit and accounts/sessions. `faces.json` is preserved for one-time import and
legacy compatibility; current firmware builds require an exported canonical V3
snapshot. The board matches locally and owns the employee-management interface.
Old script commands/imports under `esp32s3-test/` remain compatibility adapters.

## Requirements and current limits

[AGENTS.md](AGENTS.md) enforces [Report.pdf](web/Report.pdf), SRS v1.2.
Employee CRUD belongs to the local face-authenticated Manager workflow; canonical
Employee/Face Data belongs on the server. Refactoring does not move that ownership.

This remains an S3 **development target**, not classic ESP32-CAM acceptance.
Manager Mode/lifecycle, JPEG uploads, retention, roles, corrections/audit and HTTPS
have source implementations; current deployment and full verification remain
pending. Viewer enrollment stays blocked. No hardware accuracy, resource,
cross-network or endurance acceptance is claimed.
See the [SRS review](web/docs/SRS_REVIEW.md) for requirement references and gaps.

The previous detailed integration guide is retained as
[historical documentation](docs/LEGACY_INTEGRATION.md); use SETUP.md for current
commands and paths. The new canonical pipeline requires additive migrations,
explicit provisioning and a compatible application update; preserve NVS and
existing database records throughout rollout.
