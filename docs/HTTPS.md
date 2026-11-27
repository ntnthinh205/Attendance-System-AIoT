# Verified HTTPS setup

Requirements: N15, C17, AT10–AT11 (SRS pp. 32, 35). Both the device API and
attendance website use direct TLS in their existing Uvicorn processes. There is
no additional proxy or recognition service. This source configuration is not
evidence of a successful deployed TLS handshake; verify the complete path after
rollout. The retained S3 remains a development board.

Use an existing publicly trusted server certificate for Internet deployment.
For this laptop's development network, reserve a stable address in the router,
then create a development CA and certificate with that address in its SAN:

```bash
.venv/bin/python -m host.dev_tls --host YOUR_STABLE_LAN_IP
```

The helper requires OpenSSL, includes localhost/127.0.0.1, refuses to overwrite an
existing directory, keeps private keys under ignored `var/tls/`, and does not
install trust on your computer. Repeat `--host` to include a stable DNS name.
Keep `ca.key` and `server.key` private. Distribute only `ca.crt` to clients you
control. Certificates expire (90-day server, 365-day CA); renew before expiry,
preserve the existing CA deliberately, and update the board if changing its CA.

Add these values to the existing root `.env`, preserving database credentials,
device binding and Django secret:

```dotenv
TLS_CERT_FILE=var/tls/server.crt
TLS_KEY_FILE=var/tls/server.key
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,YOUR_STABLE_LAN_IP
```

In private `esp32s3-firmware/edge_config.json`, preserve Wi-Fi credentials/token and
locked matching policy; update only the connection settings:

```json
"server_url": "https://YOUR_STABLE_LAN_IP:8766",
"server_ca_path": "../var/tls/ca.crt",
"allow_http_development": false
```

`server_ca_path` is relative to the private configuration file. Leave it empty
for a certificate chaining to the ESP-IDF public root bundle. Only public CA
certificates are embedded; never use a private key file. The firmware verifies
the certificate chain and URL hostname/IP, with redirects disabled. Using a
different IP requires a certificate containing that IP and a rebuilt board URL.
On cold boot the device starts SNTP when Wi-Fi gets an IP. Provide network access
to `pool.ntp.org` so the firmware can verify certificate validity dates before
its first HTTPS request. Until it has a usable clock, the camera can recognize
faces and shows that it cannot save new events. Existing events stay pending.

After applying the canonical migrations/provisioning and exporting the gallery,
build the updated firmware and run each program in a separate terminal:

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh retention
```

The website binds loopback by default. To access it from the LAN, explicitly use
`./run-local.sh web --host 0.0.0.0` and include that address in allowed hosts and
the certificate. Uvicorn does not trust client proxy headers. HTTPS launch sets
secure session/CSRF cookies and Django's HTTPS redirect. Built-in static serving
exposes application assets only; private detection images still require the
Manager-authorized view. The retention process must run alongside the services.

For verification use the CA explicitly, without an insecure bypass:

```bash
curl --cacert var/tls/ca.crt https://127.0.0.1:8766/health
curl --cacert var/tls/ca.crt -I https://127.0.0.1:8000/login/
```

Import `ca.crt` into your browser/OS trust store if you choose to trust this
development CA, then open `https://127.0.0.1:8000/login/`. Do not click through a
certificate error as acceptance evidence. Hostname mismatch and untrusted/expired
certificates must fail. A publicly trusted deployment avoids distributing a
private development CA. LAN-only verification does not prove the SRS cross-network
Internet acceptance scenario.

An explicit HTTP development run is available with `--allow-http` only when both
TLS variables are unset. HTTP firmware builds additionally require
`allow_http_development: true`. These switches never disable TLS validation for
HTTPS. HTTP runs, the read-only USB viewer and the private LAN local-control page
must not be presented as Edge–Server/Web HTTPS acceptance.
