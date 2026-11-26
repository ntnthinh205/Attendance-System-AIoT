> Archived pre-refactor guide. Use [SETUP.md](SETUP.md) for current commands and
> [CODEBASE.md](CODEBASE.md) for source locations. Relative paths in the historical
> text below were originally relative to the repository root.

# Attendance-System-AIoT

`web/Report.pdf` (SRS v1.2) is the requirements baseline. Read [AGENTS.md](../AGENTS.md)
and the [SRS review](../web/docs/SRS_REVIEW.md) before changing architecture.
Employee CRUD belongs to the local, face-authenticated Manager interface; the
server owns canonical Employee/Face Data. The website manages attendance.
Current S3 firmware is a development target, not classic ESP32-CAM acceptance.

The corrected code matches faces on the board, uses one active template/person,
records recognized/Unknown presence events, and provides live summaries and CSV.
Manager Mode/Employee lifecycle, detection images/retention, corrections/audit,
and full domain roles remain missing requirements, not approved scope reductions.
Viewer enrollment is blocked until Manager Mode is implemented. Run Django
migrations and rebuild firmware together for the new `MBF512V2` gallery contract.

ESP32 firmware and the FastAPI device server are in [`esp32s3-firmware/`](../esp32s3-firmware/README.md).
The Django website is in [`web/`](../web/README.md).

## PostgreSQL integration test

The current ESP32 firmware can upload recognized and Unknown events to FastAPI on port 8766.
FastAPI commits them to PostgreSQL; the Django manager pages read the same database on port 8000.
Legacy event uploads remain compatible; the gallery format is now `MBF512V2`.
`faces.json` remains the server gallery source pending canonical Employee/Face Data migration.

The firmware must already target the computer running FastAPI. Changing `edge_config.json`
on disk does not update an already flashed board; rebuild/flash if its embedded address is different.

### Local commands

`run-local.sh` loads the root `.env` automatically, including `DJANGO_SECRET_KEY` and `DATABASE_URL`.
After the first-time setup below, start each service in its own terminal:

```sh
./run-local.sh api
./run-local.sh web
./run-local.sh viewer --port /dev/ttyACM0
```

If a service is already running on this laptop, use it rather than starting another copy.

Management commands work the same way: `./run-local.sh manage createsuperuser`,
`./run-local.sh manage migrate`, and `./run-local.sh manage check`.
Keep an existing manager account rather than creating or resetting it again.

The website reads this laptop's PostgreSQL database. The viewer is read-only.
FastAPI reads `esp32s3-firmware/faces.json` on every gallery request; it does not recognize faces.
An enrollment or event stored by a server on another computer is not automatically copied here.

### 1. Start the database and install dependencies

Run from the repository root. Requires Python 3.12+, Docker, and Docker Compose.

```sh
cp .env.example .env  # Only on first setup; preserve an existing .env.
# Edit .env: choose a database password and a random DJANGO_SECRET_KEY.
# Generate a secret with: python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
# Keep POSTGRES_PASSWORD and the password in DATABASE_URL consistent.
set -a
. ./.env
set +a
docker compose up -d --wait postgres
python3 -m venv .venv
.venv/bin/python -m pip install -r esp32s3-firmware/requirements.txt -r web/requirements.txt
.venv/bin/python web/manage.py migrate
.venv/bin/python web/manage.py createsuperuser
```

PostgreSQL binds only to `127.0.0.1:55432`. Its data is kept in a named Docker volume.
If that port is occupied, change both `POSTGRES_PORT` and the port in `DATABASE_URL`.
`docker compose down` preserves data; **do not use `down -v` unless you intend to delete it**.
Existing SQLite files and `faces.json` are left untouched; old SQLite records are not automatically imported.

### 2. Start the device server

In a terminal at the repository root:

```sh
set -a
. ./.env
set +a
.venv/bin/python esp32s3-firmware/hybrid_server.py
```

Use `esp32s3-firmware/edge_config.json` with the same `api_token` already embedded in the ESP32.
If it does not exist, copy `esp32s3-firmware/edge_config.example.json` and configure it first.
The firmware's `server_url` must point to this computer's LAN address on port 8766.
Changing the embedded URL/token requires rebuilding and flashing; changing database storage does not.
Swagger is available at <http://127.0.0.1:8766/docs>.

### 3. Start the website

In another terminal at the repository root:

```sh
set -a
. ./.env
set +a
.venv/bin/python web/manage.py runserver 127.0.0.1:8000
```

Open <http://127.0.0.1:8000/login/> with the superuser created above.
These pages currently require a real active Django staff account; the preview credentials do not apply.
Staff access is an integration guard, not the required Employee/Manager domain role model.

- `/manager/` and `/manager/attendance/`: first/last observed times and event count per identity/day.
- `/manager/detections/`: committed event IDs, device, identity, score, source, capture time, and receipt time.
- Use **Làm mới** after the ESP32 uploads. No browser push service is needed for this test.

Dates/times use `Asia/Ho_Chi_Minh`; attendance groups by capture time, including late uploads.
An unsynced/null capture time is stored and displayed separately, never replaced by server receipt time
or included in attendance totals. Unknown identities are retained under their original ID for inspection.
The revised firmware queues recognized and Unknown presence events, but does not yet upload images.
Unknown never contributes to attendance. Quality feedback remains available in the USB viewer;
its former unauthenticated enrollment endpoint now returns 403.
If firmware supplies `event_type: check_in` or `check_out`, it is validated, stored, and displayed
as Vào/Ra in event history. Older events without the field remain valid. Daily first/last times
remain observations, not a replacement for a complete shift/correction workflow.

### Prepare firmware before connecting the board

This project locks ESP-IDF 6.1. Build tools can live in the ignored `.tools/` directory;
the ESP32 does not need to be connected for installation or building:

```sh
mkdir -p .tools
git clone --depth 1 --branch v6.1 --recurse-submodules --shallow-submodules \
  https://github.com/espressif/esp-idf.git .tools/esp-idf
IDF_TOOLS_PATH="$PWD/.tools/espressif" .tools/esp-idf/install.sh esp32s3
(
  export IDF_TOOLS_PATH="$PWD/.tools/espressif"
  . .tools/esp-idf/export.sh
  python -m pip install 'ninja>=1.11,<2'
)
./run-local.sh firmware build
```

Skip cloning/installing if these tools are already prepared. The build reads Wi-Fi, API token,
and `server_url` from `esp32s3-firmware/edge_config.json` and includes the local face gallery.
Keep generated binaries/private headers out of Git: they contain credentials and face templates.

When the board is connected, stop the camera viewer first. If it runs in the background,
find its PID with `pgrep -af '[c]amera_viewer.py'` and stop only that viewer process.
Then list serial ports and flash only the application:

```sh
.venv/bin/python -m serial.tools.list_ports
sudo setfacl -m u:"$USER":rw /dev/ttyACM0  # Ubuntu: only if serial access is denied.
./run-local.sh firmware -p /dev/ttyACM0 app-flash
./run-local.sh viewer --port /dev/ttyACM0
```

Use the actual port if it differs. `app-flash` leaves the partition table and NVS outside
the application partition intact; do not run erase-flash. This build uses the corrected
presence rule: one event until at least two seconds of no-face observations, or a valid identity change.
It does not recreate changes made only in firmware/source on another computer.
New events require a synchronized calendar clock. Recognition continues if the clock is unavailable,
but the viewer reports that event capture is not ready. For the physical test,
wait for a saved event and a drained queue, then refresh
`/manager/detections/` and `/manager/attendance/` in this laptop's website.

### 4. Test without a board

With the FastAPI server running and `.env` loaded, send a clearly labeled synthetic event.
This writes a real test row; use a separate database if you need to keep real attendance clean.

```sh
.venv/bin/python - <<'PY'
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.request import Request, urlopen
import uuid

config = json.loads(Path('esp32s3-firmware/edge_config.json').read_text())
event = {
    'event_id': 'manual-test-' + uuid.uuid4().hex,
    'device_id': 'manual-test', 'employee_id': 'manual-test-person',
    'gallery_revision': 'manual-test', 'source': 'edge', 'similarity': 0.91,
    'timestamp': int(datetime.now(timezone.utc).timestamp()),
    'time_quality': 'system_clock', 'uptime_ms': 12345,
}
request = Request('http://127.0.0.1:8766/v1/events', data=json.dumps(event).encode(),
    headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + config['api_token']})
with urlopen(request, timeout=10) as response:
    print(response.status, response.read().decode())
PY
```

Confirm the ACK matches the event ID, then refresh the manager pages.
For a real-board test, present one enrolled face until the viewer shows a saved event,
wait for the device queue to drain, and check its event ID on the website.
Re-uploading the same payload returns the same ACK without another row; changed content under that ID returns 409.
Database errors return 503 without ACK, so the ESP32 retains its queued event.

### Automated checks

These tests use a separate Django test database and a temporary PostgreSQL schema.
The configured PostgreSQL user must have permission to create test databases.

```sh
.venv/bin/python -m pip install -r esp32s3-firmware/requirements-dev.txt -r web/requirements-dev.txt
.venv/bin/python web/manage.py check
.venv/bin/python web/manage.py makemigrations --check --dry-run
.venv/bin/python web/manage.py test attendance
PYTHONPATH=esp32s3-firmware TEST_DATABASE_URL="$DATABASE_URL" .venv/bin/python -m unittest discover -s esp32s3-firmware/tests -v
.venv/bin/python web/manage.py test frontend --settings=config.preview_settings
```

The complete documented backend (Employee lifecycle, corrections, audit, image retention, device-scoped
credentials and production deployment) is still pending. This integration provides durable event ingestion
and authenticated event inspection, observed-time summaries and CSV, without mixing live records
with the sample-data preview. See the SRS review for the full list of missing Musts.
