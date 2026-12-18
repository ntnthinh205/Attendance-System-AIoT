# Folder refactor record

## Purpose and scope

Separate computer-side Python services from the ESP-IDF project, separate HTTP,
validation and persistence responsibilities, and make setup/code navigation clear
for a new contributor. This is a behavior-preserving refactor of the existing
implementation, not a redesign of the approved SRS.

Relevant baseline: C02/C10–C12 (Edge recognition, data authority and local Manager
boundaries), C08–C09 (commit/ACK and retries), C14–C16 (time/history), N13–N19
(authorization/security/privacy), N20–N22 (feedback and maintainability).
`web/Report.pdf` and the architectural rules in `AGENTS.md` remain authoritative.

## Move map

| Previous implementation | Canonical location | Compatibility |
|---|---|---|
| `esp32s3-firmware/face_database.py` | `host/gallery/database.py` | Old module re-exports the same objects |
| `esp32s3-firmware/hybrid_gallery.py` | `host/gallery/snapshot.py` | Old format/constants/function imports remain supported |
| `esp32s3-firmware/hybrid_server.py` | `host/api/{cli,app,schemas,storage}.py` | Old command and `create_app`/schema imports still work |
| `esp32s3-firmware/camera_viewer.py` | `host/viewer/app.py` + `index.html` | Old command and viewer imports still work |
| Python tests in `esp32s3-firmware/tests/` | Root `tests/` | Old discovery command forwards to the canonical suite |
| Host requirements under firmware | `host/requirements*.txt` + root requirements | Old requirements files include the new ones |
| Live settings inheriting demo settings | `web/config/base.py` shared by two independent settings modules | Same live/demo commands and settings-module names |
| Filters and CSV mixed into `attendance/views.py` | `attendance/forms.py`, `exports.py`, existing `selectors.py` | Same routes, validation, permissions and CSV output |

`run-local.sh api/viewer` now uses Python package entry points; firmware CMake
tracks the new gallery sources and its generator imports them from the repository
root. The launcher selects the sole installed ESP-IDF 6.1 Python environment
instead of assuming the shell Python has the same version. Explicit
`IDF_PYTHON_ENV_PATH` remains supported.

## Deliberate preservation

- No change to face detection/embedding/matching, presence rules, firmware HTTP
  protocol, gallery binary layout, thresholds, partitions or event queue semantics.
- No change to PostgreSQL tables, migrations, original event payload comparison,
  commit-before-ACK, auth guards, website routes or private data paths.
- `.env`, existing records and accounts retain their storage locations.
  `edge_config.json`, `faces.json` and the gallery snapshot move with the firmware
  directory. `host/paths.py` defines their default paths.
- The S3 development project now lives in `esp32s3-firmware/`. Its target,
  partition map and private inputs carry forward. See [SETUP.md](SETUP.md) for
  moving an existing checkout and rebuilding after the path change.
- The viewer HTML is extracted from the existing Python literal without changing
  its bytes. Its HTTP behavior, serial reconnection and quality handling remain.
- No Manager Mode, Employee CRUD, image lifecycle, correction/audit workflow or
  production security feature is represented as implemented by moving files.

## Patterns made explicit

1. Application factory (`host/api/app.py`): configured/testable API construction.
2. Boundary schemas (`schemas.py`, Django forms): keep validation before storage.
3. Concrete transaction module (`storage.py`): SQL and durable ACK/retry semantics
   in one place, without a generic repository abstraction or extra framework.
4. Django model/view/template with selectors/export formatting: share attendance
   queries/rules, separate authorization and presentation.
5. Existing firmware producer/consumer tasks and presence state machine: preserve
   on-device responsibilities and asynchronous network work.
6. Thin compatibility adapters: one implementation while keeping old entry points.

## Verification

- 19 host/firmware-contract tests: existing 14 plus five entry-point/launcher
  regressions. Includes actual native C++ checks, PostgreSQL retry/conflict tests,
  fake-serial viewer behavior, legacy imports and old commands from another cwd.
- 11 live PostgreSQL/API/Django tests preserve page/CSV/filter/auth behavior.
- 16 preview frontend tests preserve isolated synthetic UI behavior.
- Django system/migration checks and S3 ESP-IDF build succeed. No schema migration
  is introduced by the folder refactor.
- Temporary-port smoke checks verify canonical service startup without replacing
  existing running services or creating synthetic live events.
- Private configuration/face-file hashes are compared before/after the refactor.

Hardware accuracy, timing, endurance, production HTTPS and missing baseline
workflows remain outside what these refactor checks prove. See
`web/docs/SRS_REVIEW.md` for the full gap list and `SETUP.md` for run instructions.
