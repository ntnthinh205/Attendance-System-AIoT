# SRS review and implementation boundaries

This review records the original gaps. For current implementation and
verification, see the [evidence ledger](../../docs/PIPELINE_PROGRESS.md) and
[acceptance plan](../../docs/ACCEPTANCE_PLAN.md).

Reviewed against `web/Report.pdf`, SRS v1.3 (27 November 2026); the historical
review entries below retain their original v1.2 context.
Page references below are the **printed** pages (1–52). This document records
implementation status; it does not amend the baseline or approve missing Musts.
This is a historical review of v1.2. The v1.3 revision in the current report
designates ESP32-S3 as the acceptance board.

## Ownership required by the SRS

```mermaid
flowchart LR
    Camera --> Edge[Edge: detection, quality, embedding, identity matching]
    Local[Local Control Interface: Manager face or account authentication and Employee CRUD] <--> Edge
    Local -->|Authorized device workflow; server must be available| Server[Server: canonical Employee and Face Data]
    Server -->|Versioned, integrity-checked snapshot| Edge
    Edge -->|Detection metadata and JPEG; retry until commit ACK| Backend[Backend: validation and attendance business rules]
    Backend --> DB[(Server database and private image storage)]
    Browser[Employee / Manager website: attendance and corrections] --> Backend
```

Employee management is local-only **as a user operation** (U002/U007, pp. 17–18),
while Employee/Face Data is authoritative on the **server** (§1.7, pp. 7–10;
C10–C11, p. 34). Neither a web Employee CRUD screen nor a laptop-owned face JSON
database is a replacement for that contract. The website did not contain live
Employee CRUD; its actual problem was incomplete business identity/role support.
The existing web architecture documents already placed CRUD locally, but treating
the entire identity workflow as deferred did not satisfy the approved SRS.

## Deviations found and changes made

| Requirement / source | Before review | Change / current status |
|---|---|---|
| C02; F01; pp. 4, 33–34, 38 | Firmware tried `/v1/recognize` first; laptop could match faces for older firmware. | Firmware always calls `edge_match`; HTTP synchronization has its own task. Server recognition returns authenticated `410`; viewer displays only fresh `source=edge` results. Model inference and identity matching stay on the board. Hardware latency is unverified. |
| C04, p. 34; §4.1.7, pp. 38–39 | Five active samples/person, 250 records, up to 608,084 bytes. | One latest active sample/person, at most 50. V2 binary maximum is 121,684 bytes, below 128 KiB. Archived JSON samples remain unchanged. Native C++ and Python agree on format. |
| C05/C10, p. 34 | Revision looked like SHA-256 but firmware only validated its syntax and structure. | V2 firmware verifies SHA-256 over threshold, margin, count and float32 records before loading/staging. Duplicate IDs, wrong version/dimensions, malformed vectors and partial snapshots are rejected. NVS cache is replaced only after successful commit. Authentication of the channel still depends on TLS deployment. |
| C13, p. 35; §4.1.8, p. 40 | Two stable results plus a 60-second per-person cooldown; a continuous presence could create another event, and a quick return could be lost. | Explicit presence state: one saved event per continuous recognized/Unknown identity; at least two seconds of observed no-face rearms; a valid identity change rearms immediately. Invalid/multiple-face results do not establish absence. Failed storage leaves the event eligible for retry. |
| U001/U008; §4.1.8, p. 40 | Unknown results were never uploaded. | New firmware queues `result=unknown`, empty Employee ID. API persists it; migration 0003 adds a constrained result column. History displays Unknown; daily attendance and CSV exclude it. Images remain missing. |
| §4.1.8, p. 40; N12 | Board could display a saved event without a trustworthy calendar clock. | New firmware reports `clock_unready` and does not save a new event until its calendar clock is available. API still preserves old queued unsynced events explicitly, without inventing capture time or attendance. |
| U002/U007; N16; C11–C12 | Viewer allowed unauthenticated enrollment into its local JSON; loopback/custom header substituted for Manager authorization. | `/enroll` fails closed with `403`, registration form removed, viewer reads only. **This removes an unsafe write path; it does not implement Manager Mode or complete F03–F05.** No substitute web management screen was added. |
| U002/U007; F03; N16; N13–N15; N22 | SRS v1.3 specified face-only local Manager authentication and 180-second idle expiry. | At the user's explicit request, amendments A1/A3 allow Server-verified password login for active linked Manager accounts and set the device-bound idle session to 10 minutes. Password travels directly from browser to Server over verified HTTPS; Edge redeems a one-use grant. Face login remains available; delete reauthentication, attendance pause and no-secret logging remain required. See [`REQUIREMENTS_AMENDMENTS.md`](../../docs/REQUIREMENTS_AMENDMENTS.md). |
| U002; F04; AT03 | An employee edit required face re-enrollment. | Amendment A4 allows a Manager to edit the profile during an authenticated Local Manager session while retaining the existing face template. New enrollment still requires capture. See [A4](../../docs/REQUIREMENTS_AMENDMENTS.md#a4--profile-edits-preserve-face-templates). |
| F08–F09/F13; N12; p. 40 | Live site showed min/max but no observed late/early labels or CSV. | Shared selectors implement capture-date min/max, weekday/time boundaries and simultaneous late/estimated-early labels. Live CSV and page use the same rows/labels, filters and staff guard. CSV escapes spreadsheet formulas. No absence is fabricated without an active Employee roster. Corrected effective times are still missing. |
| C06–C07; p. 34 | Up to 128 metadata-only NVS events; no per-event metadata bound. | New records limited to 20 pending and 512 metadata bytes. Existing pending records are preserved and may drain even above the new limit. **C06 remains unmet:** this is still a legacy NVS metadata queue, not a 20-image PSRAM queue. No image-based acceptance is claimed. |

Implementation locations after the folder refactor:
`esp32s3-firmware/main/{face_embedding.cpp,hybrid_match.h,hybrid_recognition.cpp}`,
`host/gallery/`, `host/api/`, `host/viewer/`,
`web/attendance/{models.py,forms.py,selectors.py,exports.py,views.py}` and migration
0003. Old Python paths are compatibility adapters. See `docs/REFACTOR.md` for the
move map; no requirement, protocol or data migration changed in this refactor.

## Outstanding requirements recorded in the v1.2 review

| Requirement | Remaining work and acceptance implication |
|---|---|
| C01/C18; AT02/AT05 | Classic ESP32-CAM implementation/toolchain and measured resource profile are absent. Retained S3 development firmware builds to approximately 5.65 MiB, larger than the baseline target app partition `0x370000` (3.44 MiB). Do not deploy this image to classic ESP32-CAM or cite S3 results as proof of compliance. |
| F03–F05; U002/U007; C10–C12/C16; N03/N16 | Core workflow is implemented: canonical Employee/Face Data on Server, device-bound local Manager Mode, face authentication plus the explicitly authorized account-password alternative, 10-minute idle expiry per A3, same-Manager delete reauthentication, attendance suspension, CRUD checks and commit/cache distinction. Automated integration coverage exists; physical camera enrollment and hardware session-expiry evidence remain pending. `faces.json` is an explicit initial import only; existing identities/history must not be reassigned to guess a Manager. |
| F02/F06/F07; C06–C09; N02/N05/N09/N10 | Capture and retain the **corresponding** JPEG with every recognized/Unknown detection; implement bounded PSRAM queue and ownership of image buffers; preserve pending legacy events during migration. Upload, validate and commit both image and metadata before ACK. Metadata-only idempotency tests do not satisfy AT06–AT08 image requirements. |
| F08–F09; C14–C16; N11/N12 | Validate Employee identity/activity/version at capture time, including late records. Current orphan IDs remain inspectable legacy events rather than verified Employee records. Add canonical Attendance with automatic and corrected values. Compute absence only after the weekday ends and within active Employee dates; preserve corrections during late ingestion. |
| F10; U005/U009; N13 | Live access is still Django active staff access, not the SRS Employee/Manager domain roles. Link web accounts to canonical Employees, enable self-only employee attendance/password changes and enforce business Manager permissions on every route. Preserve existing accounts; do not infer role from `is_staff` during migration. |
| F11–F12; N11/N19/N21; AT12 | Preview corrections are synthetic/session-only. Implement persistent proposals, approval/rejection/direct edits, authorization, concurrent-update protection, immutable original detections, and atomic Attendance + Audit transactions. A failed audit must roll back the edit. |
| F13; AT13 | CSV is available for current live observations. Full acceptance requires canonical Employee scope, approved effective times, absence/corrections and domain Manager authorization. |
| N15; C17; AT10–AT11 | Local development currently allows HTTP. Deploy HTTPS for device/server/web, verify certificate and hostname, configure trusted origins/secure cookies and test invalid certificates. Do not add `verify=False`, public local UI access, or declare loopback HTTP compliant. |
| N17–N18; AT14 | Private detection image storage, Manager-only reads, expiry from capture time and actual deletion within 30 days are not implemented. Late uploads cannot reset expiry. Preserve metadata after image deletion. |
| N20/N22; AT10/AT14 | Local saved/pending/error states are distinct from server ACK. Detailed connection/TLS/schema/conflict/server sync diagnostics still need implementation and fault tests without secrets in logs. |
| N01/N04–N07; C03/C05/C18 | No 8-hour hardware run, 50-person/500-trial independent Test, 100 Unknown trials, lighting/distance evaluation, validation-locked thresholds, max local latency, memory low-water/stack measurements, full JPEG queue or HTTPS load benchmark has been performed. Build success is not acceptance evidence. |
| N08; AT01 | Single-face, landmark/size/pose gating is implemented and tested with synthetic inputs. Blur/exposure quality has no independent measurement; actual invalid-image rejection still requires camera tests. |

All F01–F13 remain subject to end-to-end acceptance. Existing isolated algorithm,
API and page tests cover only their exercised subcontracts. Hardware and missing
cross-component workflows prevent declaring G1–G3 complete.

## Safe rollout and compatibility

1. Keep this S3 target separate from baseline ESP32-CAM acceptance. No partition
   table, credentials, source PDF, existing database rows or face JSON was rewritten.
2. Run `./run-local.sh manage migrate` before starting the revised API. Migration
   0003 adds a result column, backfills existing records as recognized, and adds an
   identity/result constraint. The API startup checks the new schema. Do not reset
   the database or re-create manager accounts.
3. Deploy server and rebuilt firmware together. `MBF512V2` is intentionally
   incompatible with old five-sample galleries. Old firmware must not consume V2;
   rebuild/reflash the application after review. No hardware was flashed here.
4. Old queued events without `result`, including `source=server`, retain their
   exact canonical payload for retry/conflict comparison. Optional old `event_type`
   remains historical metadata; it is not authoritative for attendance min/max.
5. V1 cache is rejected, not erased on initialization. The board uses its valid
   embedded V2 snapshot until it can commit a valid server V2 snapshot. Synchronize
   with the canonical server before relying on a rebuilt board offline. Legacy
   pending NVS events are still loaded and drained, never silently truncated.
6. Viewer enrollment is unavailable until the actual U002/U007 workflow exists.
   Do not bypass this by editing production JSON or exposing an alternate CRUD UI.

## Verification

- Firmware/server/viewer suite: 14 tests, including native C++ presence/matching,
  50-template payload limit, read-only viewer/reconnect/quality behavior,
  PostgreSQL event idempotency/conflict/auth and disabled server recognition.
- Django attendance suite: 11 tests against an isolated PostgreSQL test database,
  covering concurrent retries, capture-date aggregation, Unknown exclusion,
  timestamp validation, CSV consistency/formula escaping/permissions, and labels.
- S3 ESP-IDF 6.1 build succeeded using the installed Python 3.12 tool environment.
  This verifies compilation and S3 partition fit only.
- Additional Django/migration/frontend checks are recorded in the delivery reply.
- No flashing, hardware acceptance, production migration, production deployment,
  employee role assignment, or destructive data cleanup was performed.
