# Current verification record

## Acceptance software checks

- U007/F03/N16/C12, AT04. A failed request for a face-authentication challenge
  returns the local device to attendance after a login attempt, or to its
  Manager roster after a failed delete attempt with a usable session.
  The simulated 360 px browser test checks both recovery paths and retries.
  A physical device is needed to verify capture and attendance at mode boundaries.
- U007/N16/C12/C17, AT04. A physical ESP32-S3 test at 360 px opened the
  Manager authentication page from the USB viewer in the same browser tab.
  The page rendered fresh camera JPEGs, rejected requests without the bound
  cookie or local-control header, and stopped the preview on return to
  attendance. The browser fixture also covers the confirm and reauthentication
  screens with simulated recognition results.
- U007/N16/C12, AT04. Chromium at 360 px on the physical ESP32-S3 verified
  that exiting face authentication restores attendance and returns to the
  live USB camera in the same tab. The browser fixture verifies exit from an
  authenticated Manager session, failed exit, and direct entry to the board.
- The optional USB viewer Manager demo exercises the local UI for U002/U007/F03
  on loopback with sample data. Chromium at 360 px with fake USB telemetry
  verified one-face entry without an embedding or identity match,
  add/edit/deactivate, and isolation between tabs. The physical ESP32-S3 supplied
  fresh JPEGs and face-count telemetry; the demo does not count toward AT04.
- C12, AT04. The firmware serializes Manager Mode entry with local queue
  insertion. At exit, older frames stay ineligible. The simulated viewer
  checks that a paused frame cannot display a save confirmation after exit
  and that subsequent fresh saved results appear normally.
- AT01/AT07/AT10/AT14, F02 and N20. The USB viewer retains a save or
  failure outcome between same-identity serial frames and clears it on
  identity change. Synthetic serial and Chromium checks also cover invalid
  or stale input, immediate attendance pause, exact ACK and server rejection.
- C07/N20, AT07/AT14. The ESP32-S3 reports a full offline queue as a distinct
  save failure. The native queue test verifies capacity and record preservation,
  and the 320 px Chromium test verifies that the message persists between frames.
- N10/N22, AT10. The ESP32-S3 distinguishes hostname resolution failures and
  reported connection/header timeouts from TLS errors. The simulated camera
  viewer distinguishes TLS errors from ordinary retry status. Real-board fault
  injection and recovery remain pending.
- N12/N15/N20, C17, AT10/AT11. The S3 firmware enables mbedTLS certificate
  date checks and starts SNTP after Wi-Fi receives an IP. HTTPS requests
  wait for a usable clock. The 320 px browser test exercises the missing-clock
  warning and its transition to a saved event with simulated device input.
  Cold boot and expired-certificate rejection still need a physical-board run.
- C06/C07/C17/C18, AT05/AT07/AT10. USB logs from the running board reported
  `mbedtls_ssl_setup` error `-0x008D` (allocation failure before the handshake).
  The replacement build allocates mbedTLS buffers in PSRAM. On 30 November 2026,
  the live partition table matched the build, and an application-only flash at
  `0x10000` passed the written-data hash check. The user waived the RAM-only
  pending records before flashing. The board served the new Vietnamese local
  interface, streamed camera frames, received a Manager challenge over HTTPS
  and reported an ACK for legacy records with the queue at zero. A fresh
  JPEG upload and measured memory margins remain to be verified.
- AT08. Isolated PostgreSQL and private image storage exercised 100 identical
  retries after a committed response was discarded by the test. One original
  event, JPEG and attendance count remained. Conflicting JPEG contents and
  invalid metadata never returned a successful ACK.
- U004/F08–F09/N12/C14, AT09. The upload API and live attendance page
  verified separate UTC+07:00 dates across midnight, out-of-order arrivals,
  exact 08:30/17:30 boundaries, simultaneous late and early statuses, one
  observation, and absence only after shift end on a workday. Unknown stayed
  out of attendance, and the page identified checkout as estimated.
- AT12. Isolated Django routes executed 20 Manager decisions/edit attempts
  across five dates. Successful approvals and direct edits had before/after
  values, Manager, timestamp, source and reason. Rejections and injected audit
  failures preserved attendance. Late uploads preserved effective values and
  the original detection rows.
- U005/U009, F10, N13–N15, C17 and AT11. The Web and device API launchers
  ran over real loopback HTTPS with a temporary CA and migrated PostgreSQL
  test database. Both listeners rejected an untrusted CA and a hostname
  mismatch. The trusted client verified device API authorization and Web
  login, secure cookies, the role boundary, and password change. PostgreSQL
  stored a hash, the current session stayed active, and the earlier session
  lost access. TLS from the physical board and the target deployment still
  need verification.
- U006/F13, AT13. Live Django routes were tested against isolated PostgreSQL
  with a different date and employee outside the selected filters. The linked
  UTF-8 CSV contains the effective corrected times and both simultaneous
  status labels. The download link preserves the date range already shown
  when clicked after a month change. Tests also cover empty exports, invalid
  dates and access denial without a Manager role.
- N17–N18, AT14. An isolated `expire_images --watch` process listened for
  PostgreSQL upload notifications. It deleted a synthetic JPEG after its
  capture-based deadline, kept its detection metadata and returned HTTP 410
  on the Manager image route. An identical upload retry left the expired image
  deleted. The watcher also removed an old orphan and retained an older file
  still referenced by a valid detection. The installed retention service
  still needs verification in the target deployment.
- AT06/AT07. The ESP32-S3 build includes monotonic commit-ACK timing and
  backlog count at event creation. The native queue check covers both fields
  across rejection and wraparound. Timing and backlog limits still require
  the ESP32-S3 under the documented network and workload conditions.

On 27 November 2026, host/native (24), Django attendance (38), preview (16),
desktop/mobile Chromium web checks and simulated local device screens passed.
Django reported no migration drift. The ESP32-S3 build used 0x5a7200 bytes
of its configured 8 MiB app partition. These checks ran without a connected
board. The user deferred physical acceptance measurements.

## Acceptance evidence by test

The SRS v1.3 revision designates ESP32-S3. The user confirmed the system ran
successfully on it and deferred the physical tests until they reconnect it. The table records what is verified and what needs evidence for
final acceptance under the [acceptance plan](ACCEPTANCE_PLAN.md).

| Test | Evidence available | Remaining for final acceptance |
|---|---|---|
| AT01 | Native presence/quality tests and simulated viewer states | Real camera input, continuous presence and rearm |
| AT02 | Native matching and gallery tests | Locked model and measured recognition accuracy and latency on the approved board |
| AT03 | Isolated Manager API and simulated Add/Edit/Delete | Device capture, cache application and recovery after an interrupted update |
| AT04 | Isolated session/role checks and simulated mode transitions | Real face authentication, paused attendance, delete reauthentication and idle expiry |
| AT05 | S3 app partition fit and bounded queue tests | Approved board build, simultaneous workload resource measurements and eight-hour run |
| AT06 | Edge ACK timing instrumentation and isolated JPEG commit tests | Real WAN delivery, 100 no-backlog ACK timings and rendered attendance |
| AT07 | Native 20-record queue and simulated full-queue feedback | Physical offline run and exact recovery of all 20 events within 120 seconds |
| AT08 | Isolated 100-retry, lost-ACK and invalid-payload tests | — |
| AT09 | Isolated upload-to-page date, time and attendance tests | — |
| AT10 | S3 diagnostic build and simulated error/clock feedback | Physical DNS, timeout, TLS and HTTP fault recovery while recognition continues |
| AT11 | Isolated HTTPS launcher, role, password and private-image checks | Target deployment HTTPS and physical Edge TLS |
| AT12 | Isolated 20-action audit and rollback checks | — |
| AT13 | Isolated UTF-8 CSV and live page filter comparisons | — |
| AT14 | Isolated running retention watcher and simulated status checks | Verify installed retention, image cutoff and diagnostics in the target deployment |

## Earlier S3 deployment evidence

Recorded 10 November 2026 (Asia/Ho_Chi_Minh). Baseline: SRS v1.2 in
`web/Report.pdf` and `AGENTS.md`. This records measured checks, not a waiver of
missing acceptance gates. Synthetic inputs were used only in isolated tests.

### Automated results

| Check | Result and scope |
|---|---|
| Host/native suite | 23 passed; one PostgreSQL-specific test skipped in default discovery, then run separately and passed in a uniquely named migrated temporary database. 24 checks covered in total. |
| Django attendance suite | 31 passed in Django's isolated test database; live records untouched. |
| Preview frontend suite | 16 passed with isolated synthetic settings. |
| Django system/migration checks | No issues and no migration drift. |
| S3 firmware build | Passed with ESP-IDF 6.1 and existing target/partition map. Application image 5,917,808 bytes at the verified flash; fits its 8-MiB application partition. This is flash size, not a peak-RAM benchmark. |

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

### Server state at that run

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
No system/browser trust store was modified automatically. A bounded handshake
probe with the real certificate confirmed that the ESP32 reaches the server but
closes before certificate exchange completes. The normal authenticated API was
restored and its CA-verified health check passes. Root cause is not yet proven;
certificate verification was never disabled. Native USB diagnostics are needed to
read clock/heap/queue/TLS status without resetting potentially pending records.

### Deployment milestones and remaining checks

1. **Completed:** serial access granted; chip verified as ESP32-S3 revision 0.2,
   MAC `90:70:69:06:ff:34`, reported embedded PSRAM 8 MB. Actual partition table
   matches factory application `0x10000`/8 MiB and hybrid NVS `0x810000`/2 MiB.
   Default/hybrid NVS and the original partition table were backed up privately.
2. **Completed:** application-only flash at `0x10000`; esptool verified its written
   hash. No bootloader/partition-table write or NVS erase. Firmware boots, joins
   the current Wi-Fi, and serves its new local page at `http://192.168.100.4/`.
   Its ARP MAC matches the verified device. This is not yet a confirmed HTTPS
   upload: no new image records were present. Live diagnostics use the native USB
   connector. The QinHeng UART adapter used at the time exposed ROM boot logs.
3. **Completed:** the user selected `quyennr`; its dedicated `boss` account is
   created and linked with no staff/superuser privilege. A strong generated initial
   password is retained in the encrypted desktop keyring under
   **Attendance System — boss (quyennr)**; PostgreSQL stores its salted hash.
   No plaintext password was written to project files or logs. The earlier manual
   bootstrap command is no longer needed. Verified actual password login over
   CA-checked HTTPS and authenticated rendering of the real older ESP32 history.
4. Verify real clock synchronization, camera quality/matching, trusted Edge HTTPS,
   commit ACK and genuine JPEG/attendance display through authorized web login.
   Current old events and server health do not prove this path.
5. Exercise actual local Manager face login/enrollment/delete, 180-second idle
   expiry, mode-boundary frames, offline failure, cache-application retry, queue
   recovery and hardware timing. Verify real image-deadline scheduling as well as
   the deterministic deletion functions already tested.
6. Complete SRS Internet/WAN recovery, ESP32-S3 resource/latency tests,
   measured Validation calibration, 50-person/500-trial accuracy with Unknown
   trials, and endurance gates. An S3 build or synthetic test is not that evidence.

Last verified application SHA256: `f537cffb28c9c88d17efd18f6733922231f7b43ccfae39a5ab106f5a147bb56d`.
The retained flashed image is stored privately at `var/backups/face_embedding_flashed.bin`.

The complete pipeline goal remains unproven until the missing live/hardware
checks are satisfied. Automated green results must not be presented as full
acceptance.
