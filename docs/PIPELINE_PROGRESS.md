# End-to-end pipeline implementation and evidence

Baseline: `web/Report.pdf`, SRS v1.2, and `AGENTS.md`. This is a work ledger,
not a change to acceptance criteria. The user's complete pipeline goal remains
active until its requirements are implemented and verified. Commit each coherent
tested increment, excluding credentials, biometric data, runtime data and binaries.

## Implementation stages

| Stage | Requirements | Implementation / evidence |
|---|---|---|
| Existing integration baseline | C02, C08–C09, C13–C14 | Commit `bb51234`; 46 regression tests. Existing S3 local recognition, metadata ingestion, read-only live pages and CSV. Not full SRS completion. |
| Canonical server schema and safe identity bootstrap | C10/C16, §4.3; foundation for F03–F13 | Add Employee/activity/template/snapshot, durable Attendance/Correction/Audit models and image metadata. Import existing identities/templates without altering source files, accounts or historical timestamps. Manager bootstrap requires an explicit identity/account mapping. Verified: 15 Django/PostgreSQL tests (including four identity tests) and 19 host/contract tests pass; no migration drift. Live migration/import is not yet applied. |
| Complete detection ingestion and time | F02/F06–F09; C06–C09/C14; N05/N09–N12 | Pending: corresponding JPEG, strict identity/activity/snapshot validation, capture-clock readiness, bounded 20-image PSRAM queue, commit-before-ACK and automatic attendance. Legacy records stay readable and unchanged. |
| Local Manager workflow and canonical gallery | F03–F05; U002/U007; C10–C12/C16; N03/N16 | Pending: device-bound face-authenticated local sessions, idle expiry, attendance pause, explicit delete reauthentication, server-committed CRUD, versioned gallery and cache-application feedback. No web Employee CRUD. |
| Live role-aware attendance and correction workflows | F10–F13; C14–C16; N11–N14/N19/N21 | Pending: Employee self-scope, Manager scope, effective vs calculated times, absence, atomic corrections/audit, shared page/CSV results. |
| Private images and deployment security | N15/N17–N18; C17 | Pending: authenticated image reads, capture-based 30-day expiry/deletion, HTTPS and verified certificates/hostname. |
| End-to-end and acceptance evidence | AT01–AT14; C01/C18; N01/N04–N07/N20/N22 | Pending: real device → PostgreSQL → rendered website evidence plus failure/concurrency/queue tests and measured hardware gates. Retained S3 is a development target; it cannot prove classic ESP32-CAM acceptance. |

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
