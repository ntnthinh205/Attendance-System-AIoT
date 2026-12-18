# Authorized SRS amendments

The published requirements remain `web/Report.pdf`, SRS v1.3 (27 November
2026). This file records explicitly authorized implementation amendments; it
does not rewrite the PDF or retroactively claim conformance to an unamended
requirement.

## A1 — Alternative Manager account authentication

- **Amendment version:** v1.3-A1.1, recorded 1 December 2026.
- **Authorization:** The user explicitly requested account/password login as an
  alternative in Local Manager Mode on 30 November 2026.
- **Rationale:** Face-only authentication leaves initial setup and recovery
  unusable when no enrolled Manager face is available. On 1 December 2026, the
  user reported that browser sign-in failed; inspection showed CORS preflight
  returned 403 after the 30-second challenge expired while credentials were
  being entered. The authorized password path now allows 120 seconds.
- **Affected baseline requirements:** U002 (printed p. 17), U007 (p. 18), F03
  (p. 19), and N16 (p. 32). The face-only wording is amended to allow either
  an Edge-matched Manager face or the password of an active account linked to
  an active Manager Employee. N13–N15, N22 and C11 remain in force.
- **Behavior:** Password verification occurs at the canonical Server. The
  local Edge first issues a 120-second, device-authenticated challenge. The
  browser sends credentials directly to the configured HTTPS API, which
  accepts the request only from the exact local origin associated with that
  challenge. On success, the Server returns a one-use, 30-second grant; the
  Edge redeems it over its authenticated HTTPS channel and stores only the
  resulting device-bound session token. Passwords and session tokens are not
  logged or sent to the Edge browser endpoint. Failed password attempts are
  rate-limited. The Edge pauses attendance during authentication and Manager
  Mode, enforces the 10-minute idle expiry specified in A3, and requires fresh authentication
  by the same Manager for deletion. Face authentication remains available.
  The longer challenge window prevents browser HTTPS/CORS preflight from
  expiring while the Manager enters credentials; it remains one-use, local-
  origin-bound and device-bound. The password grant remains valid for 30 seconds.
- **Traceability:** `U002/U007/F03/N16` →
  `host/api/{schemas.py,manager.py,app.py}` →
  `esp32s3-firmware/main/{local_manager.cpp,local_manager.html}` → API contract
  tests and firmware build. Existing F04–F05, C10–C12/C16 and server/cache
  commit semantics are unchanged.
- **Verification status:** Django system check, migration drift check, Python
  compilation and ESP-IDF build pass; all 7 `attendance.test_identity` tests
  pass against an isolated PostgreSQL test database. The API pipeline test
  module could not load because the environment lacks `httpx2`. Browser CA and
  API HTTPS health are confirmed; CORS/private-network preflight for the live
  device origin returns 204. Password submission, device HTTPS, idle expiry and
  physical Manager Mode behavior remain to be verified by the user.
- **Setup limit:** A1 alone adds authentication for a provisioned Manager;
  A2 below separately documents the approved first-admin bootstrap. Neither
  amendment assigns the existing `faces.json` identity to another person.

## A2 — Password-provisioned local admin before face enrollment

- **Amendment version:** v1.3-A2, recorded 30 November 2026.
- **Authorization:** The user explicitly authorized changing the rules and
  adding a local admin account on 30 November 2026.
- **Rationale:** The only imported face sample belongs to another person, while
  the original face-only first-Manager bootstrap requires a pre-enrolled face.
- **Affected baseline requirements:** U002/U007 (printed pp. 17–18), F03–F05
  (pp. 19–20), C04/C10–C11 (p. 34), and N13–N16 (pp. 32–33). One explicitly
  provisioned local Manager may initially have no face template and
  `recognition_enabled=false`; it is excluded from the Edge attendance gallery
  and web attendance roster until its owner enrolls a face in Local Manager
  Mode. The account is a non-staff Django account and authenticates by A1's
  Server-verified password flow. Employee/Face Data remains canonical in the
  Server. All subsequent enrollment is performed in authenticated Local
  Manager Mode, committed on the Server and applied through the versioned Edge
  snapshot. The existing face-only Manager path remains available.
- **Provisioning control:** `bootstrap_local_admin` is an explicit local
  deployment/recovery command. It creates only the fixed `admin` account and
  `initial-manager` Employee identity, refuses collisions or a second
  unenrolled Manager, creates no face template, and prints a generated password
  only once when requested. It does not alter existing identities or history.
- **Traceability:** A2 →
  `web/attendance/identity.py`, the `bootstrap_local_admin` command,
  migration 0008, `host/api/gallery.py`, Manager enrollment update in
  `host/api/manager.py`, Local Manager roster UI and preview feedback,
  attendance preview recognition feedback, and the API pipeline test.
  Recognition-enabled roster filtering excludes the pending admin from
  attendance reports until enrollment.
- **Verification status:** Django system check, migration drift check, Python
  compilation and ESP-IDF build pass; the 7 identity tests pass. The API
  pipeline tests remain unrun because `httpx2` is missing. Migration 0008 was
  applied and `admin` / `initial-manager` was created in the local PostgreSQL
  database. The account has no face template, so camera enrollment and cache
  application remain hardware verification.

## A3 — Ten-minute Local Manager idle session

- **Amendment version:** v1.3-A3, recorded 1 December 2026.
- **Authorization:** The user explicitly requested a 10-minute Manager session
  on 1 December 2026.
- **Rationale:** The 180-second SRS timeout interrupted the user's employee
  enrollment and save workflow while they were testing the local interface.
- **Affected baseline requirements:** U002/U007 (printed pp. 17–18), F03–F05
  (pp. 19–20), and C12 (p. 34). The Local Manager idle timeout changes from
  180 to 600 seconds. Attendance remains paused for the whole authenticated
  Manager session and resumes on explicit exit or after 600 seconds without
  an explicit operation. Device and Server session expiry stay synchronized;
  successful explicit operations renew both. Browser polling does not renew
  the session. C11 server availability, device binding, face/password
  authentication, and delete reauthentication remain in force. The 120-second
  login challenge and 30-second one-use password grant are unchanged.
- **Traceability:** A3 → `host/api/manager.py` session create/touch/redeem,
  `esp32s3-firmware/main/local_manager.cpp` local expiry/countdown, session
  contract test, Manager protocol, setup, acceptance and verification docs.
- **Verification status:** Django system check and firmware build are run below.
  Automated session contract tests and real 10-minute idle expiry/attendance
  resumption remain to be verified.

## A4 — Profile edits preserve face templates

- **Amendment version** v1.3-A4, recorded 12 December 2026.
- **Affected requirements** U002 (printed p. 17), F04 (p. 20), and AT03.
  The user authorized saving employee profile changes within an authenticated
  Local Manager session using the existing face template. This removes the
  recapture step from routine edits, which can now be done without the
  employee present.
- **Scope** Manager face authentication (U007/F03/N16), new enrollment,
  first-time face registration for the provisional Manager, delete
  reauthentication, and the attendance pause (C11–C12) remain in force.
  F05/C10 still require the server to publish updated employee metadata
  and the device to apply the verified gallery. Existing and archived
  template rows are preserved (C04–C05/C16).
- **Traceability** The Local Manager form and firmware, `EmployeeChange`
  and `change_employee` in `host/api`, the Manager protocol, and AT03.
  Browser checks cover saving in Manager Mode without capture. PostgreSQL
  integration checks compare the entire stored template row before and after
  an edit, and cover version checks, idempotency, and gallery publication.

## A5 — Independent local admin and recoverable sync

- **Amendment version** v1.3-A5.1, recorded 18 December 2026. The follow-up
  clarifies that the USB viewer keeps its loopback origin and serves management
  at `/admin` on that origin.
- **Authorization and rationale** The user requested an independent password
  admin, a dedicated `/admin`, prompt roster refresh, and recoverable
  attendance writes after a deactivation left an old match stuck in the queue.
- **Requirements** U002/U007, F03–F05, C10–C12/C16 and N16 apply to the
  administration changes. A5 replaces A1's linked Employee password authority
  and A2's provisional Employee bootstrap with an independent local admin.
  The provisioned Manager face workflow remains available. Password traffic,
  session/device binding, idle expiry, attendance pause, and same-admin delete
  reauthentication retain their established security checks. Both sign-in
  paths use the Edge's Manager workflow via the loopback viewer's `/admin`
  or the Edge's LAN-only `/admin`. Eligible A2 credentials carry
  forward, with the previous placeholder and its history preserved.
- **Sync contract** U003, F06–F09, C06–C10/C14–C17, N15/N17–N20. PostgreSQL
  emits roster-change notifications at commit and records a generation for
  authenticated Edge polling. Detections from a known snapshot that matched
  an employee inactive at capture enter history with an exclusion reason and
  keep their original payload. They cannot change daily attendance. A late
  upload captured during an active interval can still count. The existing
  commit-before-ACK and retry content rules apply. The API journals validated
  metadata before database writes and uses a 3-second connection timeout,
  5-second statement limit and an 8-second transaction limit on PostgreSQL
  17+. Image retention is still based on capture time. A rejected detection
  remains queued while other eligible detections can upload.
- **Traceability** Migration 0010 and the local admin bootstrap, API Manager,
  gallery and detection routes, Edge `/admin`, the USB viewer, Django
  detection history, API and native queue regressions. Physical end-to-end
  authentication, synchronization latency, and endurance require board tests.

## A6 — Separate manager accounts and confirm employee deactivation once

**Version** v1.3-A6, recorded 18 December 2026. The user requested a dedicated
manager account table, an employee-only admin roster, and one confirmation
without additional authentication when deactivating an employee.

- **U002/U007, F03–F05, C10–C12/C16, N16/N20.** Manager credentials are linked
  through the dedicated `attendance_manager` table. Legacy employee rows used by
  Manager faces, attendance, or audit keep their historical identities. The
  migration moves their account association to the Manager table. Existing
  website access follows that association. The admin employee editor neither
  grants a Manager role nor modifies historical Manager records.
- **U002, F04, C11/C16, N16.** An active device-bound Manager session and
  confirmation of the exact employee/version authorize deactivation. This
  replaces the fresh-authentication step in U002 p. 17 and the earlier
  amendments. The transaction preserves attendance and audit records and
  publishes the revised gallery. Older clients can still present a valid
  one-use delete proof.
- **Traceability.** Migration 0011, employee roster and change API, ESP32
  Local Manager page, and regression tests for sign-in, employee-only writes,
  confirmation, version checks, and historical data.
