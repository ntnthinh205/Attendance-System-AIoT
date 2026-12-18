# End-to-end pipeline implementation and evidence

Baseline: `web/Report.pdf`, SRS v1.3, and `AGENTS.md`. This is a work ledger,
not a change to acceptance criteria. The user's complete pipeline goal remains
active until its requirements are implemented and verified. Commit each coherent
increment, excluding credentials, biometric data, runtime data and binaries.
Automated contracts and server rollout now have evidence below. The real-board
path remains incomplete until application flash and genuine event verification.
See [VERIFICATION.md](VERIFICATION.md) for current checks and remaining gates.

## Implementation stages

| Stage | Requirements | Implementation / evidence |
|---|---|---|
| Existing integration baseline | C02, C08–C09, C13–C14 | Commit `bb51234`; 46 regression tests. Existing S3 local recognition, metadata ingestion, read-only live pages and CSV. Not full SRS completion. |
| Input quality | U001, N08; C02/C05 | Existing single-face/pose/size/confidence gate now also checks face-region luminance, clipped pixels and Laplacian variance before embedding. Both enrollment and attendance consume only eligible vectors. Metrics are diagnostic only; no vectors are logged. New pixel thresholds are provisional development values, requiring Validation calibration and lock before Test/acceptance. S3 build and native pixel/pose tests pass. Physical calibration and blur/exposure trials remain pending. |
| Canonical server schema and safe identity bootstrap | C10/C16, §4.3; foundation for F03–F13 | Add Employee/activity/template/snapshot, durable Attendance/Correction/Audit models and image metadata. Import existing identities/templates without altering source files, accounts or historical timestamps. Manager bootstrap requires an explicit identity/account mapping. Live additive migrations and the two-identity import are applied, with the original source file and accounts preserved. Current 31-test Django suite passes with no migration drift; the explicitly selected quyennr identity is now linked to boss; its generated initial password is stored in the encrypted desktop keyring, with only a salted hash in PostgreSQL. |
| Complete detection ingestion and time | F02/F06–F09; C06–C09/C14; N05/N09–N12 | Server implementation added: strict bounded multipart JPEG/metadata, device binding, canonical activity/snapshot validation, durable image writes, immutable hash/retry identity and atomic automatic attendance preserving corrections. Firmware implementation added: original-frame JPEG ownership and capture timestamp, explicit clock readiness with SNTP before HTTPS, fixed 20-image 650-KiB PSRAM payload, exact commit-ACK removal and failure-category backoff. Legacy NVS records drain through the unchanged old API, never converted or erased. S3 build and isolated PostgreSQL JPEG/retry/late-event/failure tests pass. Application-only flash is verified on the expected S3; the board boots and serves its LAN page. Genuine HTTPS camera-event uploads remain pending. |
| Local Manager workflow and canonical gallery | F03–F05; U002/U007; C10–C12/C16; N03/N16 | Canonical V3 publisher/export and firmware reader added. Device-only API implements version-checked Manager assertions from Edge matching, single-use challenges, 10-minute idle sessions per amendment A3, delete reauthentication, transactional CRUD/account creation and retry results. Firmware local page and camera/session wiring now implemented: attendance pauses, pre-/during-mode frames are rejected at transitions, local idle expiry runs independently of networking, browser access is bound with same-origin/cookie/Host checks, credentials/templates remain on device, and uncertain changes retain their operation ID. Gallery application is reported separately and can be retried. S3 build and isolated Manager challenge/version/expiry/CRUD/delete tests pass. Local camera/session behavior still requires hardware verification. No web Employee CRUD. |
| Live role-aware attendance and correction workflows | F10–F13; C14–C16; N11–N14/N19/N21 | Implemented in source: canonical Employee/account authorization, self-only personal pages, Manager history/detail/export, effective/calculated separation, activity-aware absence, optimistic-versioned corrections/direct edits and atomic audit, rejection without attendance changes, password changes, shared page/CSV rows. Isolated role, HTML form, CSV, correction approval/rejection and atomic audit rollback tests pass. The user-selected quyennr/boss Manager is provisioned with an encrypted-keyring initial password; actual HTTPS password login and older ESP32 history rendering are verified. New camera-image attendance display still awaits successful device TLS. |
| Private images and deployment security | N15/N17–N18; C17 | Private storage, capture-based expiry/deadline worker and Manager-only image reads implemented. Direct HTTPS launch now requires a certificate/key for API and Django, with secure website cookies and no trusted client proxy headers. Firmware supports a bounded public CA file or ESP-IDF public roots, preserving chain/hostname verification. Development CA generation and explicit HTTP-only development switches documented. Development CA provisioned and preserved across LAN certificate renewal. Running API/Web return 200 with explicit CA verification; isolated trusted/untrusted/hostname-mismatch handshakes pass. The Edge reaches the TLS listener but resets before certificate exchange; native USB diagnostics are needed. Actual Edge TLS completion and full retention scheduling remain to verify. |
| End-to-end and acceptance evidence | AT01–AT14; C01/C18; N01/N04–N07/N20/N22 | Pending: real device → PostgreSQL → rendered website evidence plus failure/concurrency/queue tests and measured hardware gates. ESP32-S3 is the SRS v1.3 target. The user reported a successful run; measured hardware gates remain pending. |

## Preservation rules during rollout

- Add migrations; do not reset database, rewrite existing detections or fabricate
  missing capture times. Unknown/unsynced records never become invented attendance.
- Preserve archived face templates, passwords/accounts, NVS pending records and
  the verified partition map. Never erase NVS to get a successful test.
- Do not infer Manager authority from `is_staff` or choose a person's role without
  user input. Initial setup is separate from operational local Manager CRUD.
- Use isolated test databases and synthetic test inputs. Real hardware verification
  must use genuine device events, not synthetic rows in the live attendance DB.
- Green unit tests alone do not prove performance, image retention scheduling,
  hardware accuracy, TLS deployment or the complete user workflow.

Implementation references: [FastAPI multipart forms/files](https://fastapi.tiangolo.com/tutorial/request-forms-and-files/)
and [Pillow image verification/loading](https://pillow.readthedocs.io/en/stable/reference/Image.html).
The added multipart/JPEG decoder dependencies replace ad-hoc parsing at the upload
trust boundary; they are not required by the embedded firmware tool environment.

The viewer consumes separate `@DEVICE` telemetry, so clock/queue/ACK failures remain
visible without a face. Its synthetic reconnect/privacy checks pass. The V3 S3
application builds and is flashed successfully with its written hash verified; prior V2 runtime events
do not prove the new JPEG pipeline. The current live database still contains 18
legacy events, zero V3 image detections and zero canonical attendance rows.
