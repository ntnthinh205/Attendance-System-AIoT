# SRS implementation and acceptance plan

The baseline is [SRS v1.3](../web/Report.pdf), dated 27 November
2026. Printed pp. 48–51 define the acceptance tests. Each milestone keeps its
source changes, focused tests and evidence in a separate commit. Record the
tested revision, target, setup, result and artifact location for each AT.
Keep private credentials, participant data, JPEGs and flash dumps outside Git.

## 1. Establish a reproducible development baseline

- Preserve the renamed S3 project, localized web/local/camera interfaces, data
  paths and legacy adapters. Verify host/native tests, Django checks and
  migrations, browser workflows and an S3 build from the current paths.
- Document first setup, daily commands and verification ownership. Treat
  simulated browser screens and S3 compile results as development evidence.
- Preserve the existing database, private gallery, CA and pending device data.
  Run test fixtures in an isolated database and media directory.

## 2. Close software gaps on the existing pipeline

- Trace U001–U009 and F01–F13 through the current API, model, routes and device
  sources. Keep identity matching on the Edge, employee mutations in local
  Manager Mode, and canonical Employee/Face Data on the server.
- Check F02/N20/AT01 and AT07/AT10/AT14 feedback for distinct save, pending,
  ACK, queue failure, clock failure and stale camera states. Test the UI with
  synthetic inputs, followed by the hardware runs in milestones 4 and 5.
- Expand isolated PostgreSQL evidence for AT08 and AT12 to their specified
  retry and operation counts. Keep duplicates, invalid payloads, late records,
  conflicting edits and audit rollback in the fixtures. Check AT09, AT11,
  AT13 and AT14 against the same canonical web/API paths.
- Verify expiry during deployed retention operation, including access denial
  at the deadline, file deletion and preserved metadata. Keep image reads
  Manager-only and verify that diagnostics contain no credentials or templates.

## 3. Firmware scope and acceptance evidence

Use `esp32s3-firmware/` for the ESP32-S3 acceptance board (C01/C18, printed
pp. 34–35 and the v1.3 revision sheet). The user reported a successful ESP32-S3
run. Record the exact board, camera, Flash, PSRAM and firmware revision when
physical testing resumes. Continue software verification independently.

## 4. Measure recognition, maintenance and endurance on the baseline board

| Test | Required evidence |
|---|---|
| AT01 | No face waits, multiple faces and poor images prompt retry, and an eligible face displays its result. One continuous 30 s presence yields one event. A two-second face-free interval rearms. Unknown remains history. |
| AT02 | With 50 enrolled people, run ≥500 independent known trials, including ≥250 at 300–700 lux and ≥250 at 100–200 lux, at 0.5 ± 0.1 m. Run ≥100 Unknown trials with ≥10 people. Record model hash, per-condition results and identity accuracy ≥90%. Measure end-to-display latency over ≥100 valid trials and report median, P95 and max. Max must be ≤3 s. |
| AT03 | Exercise real Add/Edit/Delete, duplicate ID/face rejection during enrollment, compatible snapshot application and interruption between server commit and cache application. Verify edits save without face capture and retain the existing template under A4. Confirm prior records and the old cache survive the relevant failure paths. |
| AT04 | Exercise authorized and denied face login, delete reauthentication, zero detections during authentication/enrollment/Manager Mode, and exit or 10-minute idle expiry per amendment A3. Check that frames captured during the pause stay ineligible when it ends. |
| AT05 | With camera, 50 templates, a full JPEG queue and HTTPS active, record internal heap reserve ≥32 KiB, AI workspace ≤2,048 KiB, gallery ≤128 KiB, queue payload ≤650 KiB, app partition fit and stack/PSRAM measurements. Run eight hours without memory-related resets or OOM. |

Use a consenting test cohort. Publish aggregate scores and timings. Retain any
participant identities and images privately under the applicable retention limits.

## 5. Verify the deployed pipeline and website

Use the Edge's `Detection … committed ack_us=… pending_ahead=…` serial
line for AT06 and AT07. It measures from record creation to receipt of the
successful response on the Edge's monotonic clock, including any retries,
and is emitted after the matching commit ACK releases the record. Use
`pending_ahead=0` for the no-backlog AT06 run. Match each ID against its
server row and JPEG. Retain the serial logs privately.

| Test | Required evidence |
|---|---|
| AT06 | Confirm genuine board-to-server-to-website delivery across networks. With uplink ≥1 Mbit/s, RTT ≤150 ms, RSSI ≥−65 dBm and no starting backlog, capture ≥100 real detection IDs with their JPEGs. Measure elapsed time on the Edge from creation to commit ACK. Each must be ≤5 s. |
| AT07 | Interrupt uplink with LAN intact, queue 20 images while recognition continues, reject the next write visibly without overwriting, and drain all 20 exactly once within 120 s after stable recovery. |
| AT08 | Retry one detection 100 times, simulate lost ACK, reject conflicting contents and invalid schema, and observe one event, one logical image and consistent attendance. |
| AT09 | Check out-of-order and midnight data in UTC+07:00, boundary times, simultaneous late/early labels, one detection, absence and weekends. Checkout is estimated. |
| AT10 | Exercise timeout, DNS, invalid TLS and HTTP 4xx/5xx during recognition. Record visible outcomes, error categories and retention of unacknowledged events. Verify independent inference and verified TLS recovery. |
| AT11 | Verify deployed HTTPS trust and hostname checks, Employee self-only access, Manager scope, private image access, password hashing and password change with the authenticated session. |
| AT12 | Record ≥20 approvals, rejections, edits and injected transaction failures. Verify audit fields, atomic rollback, immutable originals and approved values after late delivery. |
| AT13 | Compare UTF-8 CSV with the exact filters and effective attendance shown in the UI. Exercise invalid ranges, simultaneous labels, unauthorized requests and empty results. |
| AT14 | Verify capture-based image access cutoff and scheduled deletion, preserved metadata and correct end-user/diagnostic status. Confirm responses and logs contain no credential or biometric template leaks. |

For AT10, use a test device and isolated server data. Keep the camera and local
network running. On cold boot, withhold SNTP and confirm the missing-clock
message, then restore SNTP and confirm synchronization resumes. Exercise DNS
failure, a server that delays response headers, an expired or untrusted
certificate, a wrong hostname, and HTTP 4xx/5xx one at a time.
For each case, record the sanitized error, the local status and the pending
count. Restore the endpoint with a trusted certificate, then compare the queued
IDs to the committed rows and JPEGs and check that each exact ACK clears its record.

## 6. Final acceptance, handoff and shutdown

- Reconcile every Must and C01–C18 against evidence from the current revision.
  Evidence from a substitute target, simulated input or unmeasured thresholds
  cannot close a hardware gate.
- Update the README with verified setup and run steps. Commit the acceptance
  record and verify each milestone is in history and Git contains no secrets.
- Shut down the computer only after full acceptance and the intended commits
  are confirmed. The user will connect the device and perform the deferred hardware checks later.
