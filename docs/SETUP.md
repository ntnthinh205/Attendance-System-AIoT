# Configure and run the project

All commands below start at the repository root. The same commands apply after
the refactor; old Python script entry points also remain supported.

## 1. Existing setup or first setup?

If this laptop already has `.env`, `.venv/`, `esp32s3-test/edge_config.json`,
`faces.json` and database records, **keep them**. Do not copy example files over
existing files, regenerate working device tokens, reset an account or delete a
Docker volume just to restart the project.

For a new computer you need Python 3.12+, Python venv support, Docker with Compose,
and access to your existing face/config data when appropriate. Firmware builds
add ESP-IDF 6.1 and its S3 tools. Native regression tests need a C++17 compiler.

```bash
cd /path/to/Attendance-System-AIoT
python3 -m venv .venv                 # First setup only
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env                 # Only if .env does not already exist
```

On this laptop the repository is `/home/quyen/Code/Attendance-System-AIoT`.

## 2. Database and website configuration

Edit the root `.env`. This is the structure, not a command to replace existing
working credentials:

```dotenv
POSTGRES_DB=attendance
POSTGRES_USER=attendance
POSTGRES_PASSWORD=YOUR_DATABASE_PASSWORD
POSTGRES_PORT=55432
DATABASE_URL=postgresql://attendance:YOUR_DATABASE_PASSWORD@127.0.0.1:55432/attendance
DJANGO_SECRET_KEY=YOUR_RANDOM_DJANGO_SECRET
DJANGO_DEBUG=1
```

Generate a secret for a **new** environment with:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

The password in `DATABASE_URL` must match the initialized database. Use URL
encoding if the password has URL-reserved characters. Changing
`POSTGRES_PASSWORD` does not reset the password in an existing PostgreSQL volume.
If you change the published port, update both `POSTGRES_PORT` and `DATABASE_URL`.

`run-local.sh` loads `.env` automatically. Django reads `DATABASE_URL` and
`DJANGO_SECRET_KEY`; FastAPI uses the same `DATABASE_URL`. Docker publishes its
PostgreSQL port on loopback and stores records in a named persistent volume.

## 3. Device/API configuration

On first setup only, copy `esp32s3-test/edge_config.example.json` to
`esp32s3-test/edge_config.json`. Edit that private file:

```json
{
  "wifi_ssid": "YOUR_2.4_GHZ_WIFI",
  "wifi_password": "YOUR_WIFI_PASSWORD",
  "server_url": "http://YOUR_COMPUTER_LAN_IP:8766",
  "api_token": "YOUR_SHARED_DEVICE_API_TOKEN",
  "threshold": 0.5,
  "match_margin": 0.05
}
```

Use `hostname -I` to inspect the computer's addresses and select the LAN address
reachable by the board, not a Docker bridge address. The board cannot reach your
laptop through `localhost`. An IP change after switching Wi-Fi can break event
uploads even while USB preview and local recognition continue working.

Keep the existing token when reconnecting an already flashed board. For a new
installation, generate a random token and use the same value for server and build.
The Wi-Fi/URL/token are **embedded during firmware build**: editing JSON alone
does not change a running board. Rebuild/reflash when those settings change.

Only the device-facing `server_url` uses the computer's LAN address. PostgreSQL's
`127.0.0.1:55432`, the local website/viewer addresses, and the API's `0.0.0.0`
listener serve different purposes; do not replace them with the LAN IP. The
private JSON is the single source for the URL embedded by the firmware generator.
To keep that URL stable across reconnects, reserve the computer's LAN address in
the router's DHCP configuration, or update/rebuild/reflash after an address change.

The HTTP example is for the current LAN development setup. SRS acceptance and
deployment require certificate-verified HTTPS for device/server/web. Do not
disable certificate verification. Keep the local control/viewer off the Internet.

Do not create fake identity records or overwrite `faces.json`. Existing registered
templates are read from this file. Enrollment is unavailable until the required
face-authenticated local Manager Mode is implemented.

## 4. Start the database and apply schema changes

```bash
docker compose --env-file .env up -d --wait postgres
./run-local.sh manage migrate
./run-local.sh manage check
```

Keep an existing account. If this is a new database with no manager login:

```bash
./run-local.sh manage createsuperuser
```

The current live site requires an active Django staff/superuser account. This is
an integration guard, not the complete Employee/Manager role implementation.

## 5. Start each program in its own terminal

Reuse an already running instance. Check `ss -ltnp` if a port is occupied; do not
kill unrelated processes or change ports blindly.

Terminal 1 — device API, required for gallery updates and event uploads:

```bash
./run-local.sh api
```

Terminal 2 — real-data website:

```bash
./run-local.sh web
```

Terminal 3 — USB viewer, when a board is physically connected:

```bash
.venv/bin/python -m serial.tools.list_ports
./run-local.sh viewer --port /dev/ttyACM0
```

Use the actual serial port. If Ubuntu denies access, grant your account access to
that **specific device**, then let the viewer reconnect:

```bash
sudo setfacl -m u:"$USER":rw /dev/ttyACM0
```

Device permissions may need to be granted again after unplug/replug. Only one
program should own the USB port; stop the viewer before flashing or monitoring.

| Open | Purpose |
|---|---|
| http://127.0.0.1:8000/login/ | Log in with your real Django account |
| http://127.0.0.1:8000/manager/detections/ | Committed recognized/Unknown event history |
| http://127.0.0.1:8000/manager/attendance/ | Daily observations, status labels and CSV |
| http://127.0.0.1:8766/health | API process health; not proof of board connectivity |
| http://127.0.0.1:8766/docs | Device API documentation; Authorize with the private API token |
| http://127.0.0.1:8765/ | Read-only camera/quality/board-result viewer |

`./run-local.sh api` uses `python -m host.api`. `viewer` uses
`python -m host.viewer`. The launcher loads environment settings first, so prefer
it over direct Python commands when running real services.

## 6. Build the retained S3 development firmware

Skip installing tools if `.tools/esp-idf/` and the matching Python/tool environment
already exist. First-time installation from the repository root:

```bash
mkdir -p .tools
git clone --depth 1 --branch v6.1 --recurse-submodules --shallow-submodules \
  https://github.com/espressif/esp-idf.git .tools/esp-idf
IDF_TOOLS_PATH="$PWD/.tools/espressif" .tools/esp-idf/install.sh esp32s3
```

Build without connecting or flashing a board:

```bash
./run-local.sh firmware build
```

The launcher activates the sole installed IDF 6.1 Python environment when one
exists, even if your ordinary shell uses a different Python. If you have several
IDF environments, explicitly set `IDF_PYTHON_ENV_PATH` to the intended one.

The build invokes `esp32s3-test/tools/prepare_hybrid.py`, which imports
`host/gallery/` to generate the embedded gallery and private settings under the
build directory. Configuration/private face files remain at their original paths.

For the **existing S3 board with this project's partition layout**, stop the viewer
and update the application only:

```bash
./run-local.sh firmware -p /dev/ttyACM0 app-flash
./run-local.sh viewer --port /dev/ttyACM0
```

Do not erase flash, alter the partition map or discard pending events. Application
flashing assumes the compatible layout is already present. This firmware is not
a classic ESP32-CAM image, and its S3 build is not baseline hardware acceptance.
The current folder refactor changes no wire format and requires no firmware
reflash by itself.

## 7. Verify the complete path

1. Check that API health returns 200 and the website login loads.
2. Open the viewer. Increasing frame count/fresh images verify USB capture.
3. Present an already enrolled face. Recognition should report the Edge source;
   no laptop/server recognition fallback exists.
4. `clock_unready` means the board must synchronize its calendar clock before a
   new event can be saved. A local match alone is not a saved attendance event.
5. A saved event enters the device queue. When connectivity works, the queue
   drains after server ACKs. Refresh detection history to verify the committed ID.
6. Recognized events with valid capture time contribute to daily min/max. Unknown
   and legacy unsynced events stay in history and do not generate attendance.

Recognition uses the ESP32's gallery; the API's `faces.json` may contain newer
data until the board applies a snapshot. USB camera preview can work even if the
device API address, Wi-Fi or token is wrong.

## 8. Tests and demo mode

Install existing development dependencies if needed:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
./run-local.sh manage test attendance
.venv/bin/python web/manage.py test frontend --settings=config.preview_settings
./run-local.sh manage makemigrations --check --dry-run
```

Django attendance tests use a separate test database. The configured DB user needs
permission to create it. The standalone API PostgreSQL test is skipped unless
`TEST_DATABASE_URL` names a migrated test database; it uses a temporary schema.
Do not reset production records to make a test pass. The old discovery command
under `esp32s3-test/tests` forwards to the canonical `tests/` suite.

For a synthetic website preview without a database or board:

```bash
.venv/bin/python web/manage.py runserver 127.0.0.1:8001 --settings=config.preview_settings
```

Open port 8001. Preview credentials are `manager` or `employee`, password
`demo-attendance`. Preview changes are synthetic and do not become live records.

## 9. Stop and troubleshoot

Press Ctrl+C in each service terminal. `docker compose stop postgres` stops the
database without deleting its volume. Never use `docker compose down -v` unless
you intend to delete the database data.

| Symptom | Check |
|---|---|
| API exits at startup | Start PostgreSQL, verify `DATABASE_URL`, run migrations |
| Viewer opens but no frames | Actual port, USB permission, cable, another serial owner |
| Frames work but no uploaded events | Embedded server IP/token, Wi-Fi, clock readiness, pending queue |
| Website empty | Same database? Capture-date filter? API committed the event? Unknown/unsynced? |
| Gallery unavailable | Face file validity and compatible MBF512V2 data; never delete samples to hide an error |
| Login fails | Real Django staff account for live mode; demo credentials only in preview |
| IDF environment missing | Install tools or select the existing matching `IDF_PYTHON_ENV_PATH` |

Current functionality and missing Musts are listed in `web/docs/SRS_REVIEW.md`.
