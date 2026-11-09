# Current verification record

Recorded 10 November 2026 (Asia/Ho_Chi_Minh). Baseline: SRS v1.2 in
`web/Report.pdf` and `AGENTS.md`. This records measured checks, not a waiver of
missing acceptance gates. Synthetic inputs were used only in isolated tests.

## Automated results

| Check | Result and scope |
|---|---|
| Host/native suite | 23 passed; one PostgreSQL-specific test skipped in default discovery, then run separately and passed in a uniquely named migrated temporary database. 24 checks covered in total. |
| Django attendance suite | 31 passed in Django's isolated test database; live records untouched. |
| Preview frontend suite | 16 passed with isolated synthetic settings. |
| Django system/migration checks | No issues and no migration drift. |
| S3 firmware build | Passed with ESP-IDF 6.1 and existing target/partition map. Application image `0x5a4c70` bytes at the last connection-settings build; fits its 8-MiB application partition. This is flash size, not a peak-RAM benchmark. |

Relevant tests:

- `tests/test_canonical_gallery.py` and native `hybrid_match_check.cpp`: V3
  versions/roles, matching, integrity/model/shape rejection, presence rearming and
  50-template payload size (122,284 bytes, below 128 KiB).
- `detection_queue_check.cpp`: 20 full records, 650-KiB payload, oversize/full
  rejection preserving the head, exact ACK identity, retries and wraparound.
- `face_quality_check.cpp`: face/pose rejection plus blur, dark/overexposed and
  invalid pixel inputs. Physical thresholds remain provisional.
- `web/attendance/test_pipeline.py`: real PostgreSQL JPEG commit/readback,
  concurrent idempotency/conflicts, UTC+07:00 aggregation, late corrections,
  unknowns, input limits, database/disk failure, self-only access, private-image
  expiry and retry, incomplete-gallery rejection, Manager session/role/version
  checks, account/template transactions, deletion reauthentication/history,
  correction HTTP forms, optimistic versions and audit rollback.
- `test_identity.py`: preserved imports, explicit initial identity mapping,
  non-staff Manager account creation, weak-password rollback and constraints.
- `tests/test_tls.py`: missing/partial TLS configuration fails closed, trusted
  CA succeeds, untrusted CA and hostname mismatch fail; no verification bypass.
- `tests/test_viewer.py`: synthetic USB reconnects, read-only enrollment guard,
  rejection feedback and no face-vector responses.

Reproduction commands are in `SETUP.md`. The optional legacy PostgreSQL contract
requires `TEST_DATABASE_URL` pointing to a migrated **test** database; never point
it at production for convenience. The verification run created a uniquely named
temporary database, migrated it, ran the single contract, and removed only that
database afterward.

## Running server state

The existing PostgreSQL volume was restarted and retains its data. Additive
migrations 0001–0006 are installed. Canonical import preserves the two enrolled
identities and their original face file. Current live counts are 18 legacy events,
zero schema-V2 JPEG detections and zero canonical attendance rows. No synthetic
attendance was inserted into the live database to make the website look complete.

The API and website run at `https://127.0.0.1:8766` and
`https://127.0.0.1:8000`; both return 200 with `var/tls/ca.crt` explicitly trusted.
The image deadline worker is running. Private LAN connection settings and server
SAN were updated for the current network while preserving the existing CA and
API/database credentials. Reserve a stable address in the router; changing
networks still requires checking the URL, certificate SAN and firmware settings.
No system/browser trust store was modified automatically.

## Remaining live and hardware gates

1. Grant access to the connected serial device, identify the chip/MAC, and read
   its actual partition table. The detected USB adapter is a QinHeng serial bridge;
   its presence alone does not prove the attached chip or layout. Do not flash
   until the S3 identity and compatible existing layout are verified.
2. Flash **only the application** after preserving NVS/pending legacy records.
   No erase, target/partition migration or unrelated-board write is authorized by
   a successful build. Firmware has not been flashed in this continuation yet.
3. The user selected `quyennr` for the dedicated `boss` Manager. The private password prompt was cancelled/timed out, so no account was created.
   Complete password entry with the interactive bootstrap command; do not infer another role from staff flags.
   A cancelled/timed-out password prompt leaves the account unchanged.
4. Verify real clock synchronization, camera quality/matching, trusted Edge HTTPS,
   commit ACK and genuine JPEG/attendance display through authorized web login.
   Current old events and server health do not prove this path.
5. Exercise actual local Manager face login/enrollment/delete, 180-second idle
   expiry, mode-boundary frames, offline failure, cache-application retry, queue
   recovery and hardware timing. Verify real image-deadline scheduling as well as
   the deterministic deletion functions already tested.
6. Complete SRS Internet/WAN recovery, classic ESP32-CAM resource/latency tests,
   measured Validation calibration, 50-person/500-trial accuracy with Unknown
   trials, and endurance gates. An S3 build or synthetic test is not that evidence.

The complete pipeline goal remains unproven until the missing live/hardware
checks are satisfied. Automated green results must not be presented as full
acceptance.
