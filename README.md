# AIoT Attendance System

The Edge recognizes faces locally and sends detections to a Python API. PostgreSQL
holds canonical employee data and attendance. Staff use the Django website for
attendance, corrections and export. Managers manage employees through the
device’s face-authenticated local page.

## First setup

1. Install Python 3.12+ and Docker Compose. From the repository root, create a
   virtual environment and install the requirements.

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

2. If this is a fresh installation, create `.env` and the device configuration
   from their examples. Configure HTTPS and trust the project CA on the intended
   clients. See [setup](docs/SETUP.md) and [HTTPS](docs/HTTPS.md).
3. Start PostgreSQL and apply migrations.

   ```bash
   docker compose --env-file .env up -d --wait postgres
   ./run-local.sh manage migrate
   ./run-local.sh manage check
   ```

4. Follow the [one-time enrollment and Manager setup](docs/SETUP.md#4-start-the-database-and-apply-schema-changes).
   To build the device firmware, install the [ESP-IDF 6.1 tools for ESP32-S3](docs/SETUP.md#6-build-the-esp32-s3-firmware),
   export the canonical gallery, then run `./run-local.sh firmware build`.
   Keep the existing gallery and private settings when updating an installation.

## Run

Start PostgreSQL as above. Use separate terminals for these commands.

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh retention
./run-local.sh viewer --port /dev/ttyACM0
```

Open [website sign-in](https://127.0.0.1:8000/login/) with a linked account.
The USB viewer runs at [127.0.0.1:8765](http://127.0.0.1:8765/) when needed.
Open the device’s private LAN address to enter local Manager Mode.

The repository maintains a single firmware project, [ESP32-S3](esp32s3-firmware/).
The approved [requirements](web/Report.pdf) designate ESP32-S3 as the
acceptance board. Physical acceptance measurements are pending.
See the [acceptance plan](docs/ACCEPTANCE_PLAN.md), [verification record](docs/VERIFICATION.md)
and [code map](docs/CODEBASE.md).

For review, open the [screen gallery](docs/ui-review/index.html) and the
[SRS workflow diagrams](docs/srs-screen-review/index.html#flows).
