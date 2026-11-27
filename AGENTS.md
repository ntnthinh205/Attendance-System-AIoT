# Project rules

## Communication

When the user writes in Vietnamese or unclear English, respond only with a polished
English version of the request, preserving its meaning. Do not act until the user
submits it again. Ask briefly if the meaning is materially ambiguous.

## Requirements authority

`web/Report.pdf`, SRS v1.2 Approved (17 October 2026), is the requirements baseline.
Use printed page numbers, not PDF viewer indices. Read the relevant sections before
changing code. `web/docs/`, READMEs, previews, and existing code are implementation
material; they cannot override the SRS. See `web/docs/SRS_REVIEW.md` for known gaps.

For each change, identify its U/F/N/C requirements, affected callers/config/tests,
and verification. Distinguish implemented, automated-tested, hardware-unverified,
and missing behavior. Never silently defer a Must or claim a benchmark passed from
source inspection. Changes to the baseline need explicit user authorization and
documented affected requirement IDs, rationale, version, and traceability.

## Architecture boundaries — do not move these

- **Edge performs detection, quality checks, embedding AND identity matching**,
  online and offline (C02, pp. 33–34). Server/laptop recognition is not a fallback
  that makes a noncompliant board compliant. Network I/O must not block inference.
- **Employee Add/Edit/Delete belongs only to Local Control Interface / Manager
  Mode**, not the website, Django admin, or an unguarded laptop enrollment endpoint
  (U002/U007, pp. 17–18; N16, p. 32). Manager must authenticate by face; bind the
  session to the device; expire after 180 seconds idle; reauthenticate for delete.
  Pause attendance during Manager Mode, enrollment, and authentication (C11–C12).
- **Server owns canonical Employee and Face Data**; Edge holds a versioned,
  integrity-checked snapshot (C10–C11). “Employee management on Edge” describes the
  user interface and authorization, not moving the authoritative database to Edge
  or a viewer's local file. CRUD requires Server availability; distinguish server
  commit from successful cache application. Deactivation preserves history (C16).
- **Web handles attendance**: Employee sees only their own records and submits
  corrections; Manager sees history including Unknown, edits with audit, decides
  corrections, exports CSV (F10–F13). No web Employee/Face CRUD. Web login/staff
  access does not authorize local Manager Mode or establish a business role.
- One company, one Edge, one face at a time. No HR modules, SPA, additional
  databases, queues/services, or architectural rewrites without a concrete need.

## Data, timing, and resource contracts

- C04–C05: at most 50 active templates, one per person, D <= 512, <= 4 bytes/value,
  total gallery payload <= 128 KiB. Lock model, preprocessing, normalization,
  score type, threshold, and gallery version before acceptance. Preserve archived
  samples when changing active-template selection; never rewrite biometric data
  silently. Reject incompatible/incomplete snapshots and retain the previous one.
- C06–C09: target queue is 20 metadata/JPEG records in PSRAM, metadata <= 512 bytes,
  JPEG <= 32 KiB, total <= 650 KiB. Preserve unacknowledged records on full/error;
  report failure honestly. ACK only after required data/images and DB commit.
  Same ID/content is idempotent; changed content with the same ID is a conflict.
- C13 / §4.1.8 (p. 40): one event per continuous presence; rearm after at least
  two continuous seconds with **no face**, or a valid identity change. A periodic
  cooldown is not equivalent. Unknown is history, never attendance. Invalid or
  multiple faces do not generate detections or count as a no-face interval.
- C14–C15: use capture time in UTC+07:00, never receipt time. Missing clock must
  be explicit. Daily min/max is order-independent; last observation is estimated
  checkout. Late uploads must preserve approved corrections. Correction + audit
  commits/rolls back together; original detections remain immutable.
- N17–N19: private detection images, Manager authorization on every read, delete
  within 30 days of capture; audit every successful attendance correction.
- C17 / N15: verify HTTPS certificates and hostname; never bypass TLS. Local HTTP
  development is not acceptance evidence. Keep Local Control Interface off the
  public Internet. Never log tokens, passwords, embeddings, or image bodies.
- C01/C18: the baseline board is classic ESP32-CAM. Current ESP32-S3 firmware is
  a development target, not evidence of ESP32-CAM resource/latency compliance.
  Do not relabel it, change the target/partition map, erase NVS, flash hardware,
  or overwrite pending records just to make checks pass.

## Maintenance and verification

Preserve existing user changes, database records, credentials, face files, and
pending device events. Use additive migrations; never reset a database or erase
flash to resolve an incompatibility. Update producers, consumers, fixtures, tests,
and documentation together when a protocol changes. Keep compatibility explicit.

Reuse the existing Django/FastAPI/ESP-IDF structure. Extract shared business rules
when actually shared; avoid generic frameworks and speculative layers. New
nontrivial logic needs a focused regression test. Test Python contracts and native
C++ behavior, run Django checks/migration checks, and build firmware when possible.
Hardware accuracy, timing, TLS/resource budgets, and endurance require actual
measurements; list anything that remains unverified.

## Source map after the folder refactor

Computer-side Python implementations live in `host/api`, `host/gallery` and
`host/viewer`. `host/paths.py` defines the private data paths. Old Python files
under `esp32s3-firmware/` are compatibility adapters only. Keep new logic in `host/`.
Maintain only the original ESP32-S3 firmware project in `esp32s3-firmware/`.
Implement firmware features there and keep its existing ESP-IDF target and device
configuration. Do not add a separate `esp32cam-firmware/` project.
Canonical Python/firmware contract tests are in `tests/`. Native C++ fixtures
stay beside the firmware under `esp32s3-firmware/tests/`.
Django uses neutral `config/base.py`, real `settings.py` and isolated
`preview_settings.py`; live settings must not inherit demo credentials/storage.
Read `docs/CODEBASE.md`, `docs/SETUP.md` and `docs/REFACTOR.md` for module ownership,
commands and the compatibility map. None of these change the SRS baseline.
