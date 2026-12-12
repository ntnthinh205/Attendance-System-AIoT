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
