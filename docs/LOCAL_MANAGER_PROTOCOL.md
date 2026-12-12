# Local Manager protocol

Requirements: U001/U002/U007, F01, F03–F05, C10–C12/C16, N03/N16, SRS pp. 17–18,
33–35. These endpoints are device service calls, not a web employee-management
interface. Device workflow endpoints require the configured Edge bearer
credential and exact device identity; session credentials stay on the device.
The browser password endpoint is the exception: it requires a live, one-use
device challenge and exact local-origin match, and accepts no Edge bearer token.
Never expose the bearer credential, face vectors or server session tokens to the
Edge browser endpoint or logs. The explicitly authorized account-password alternative is described in
[SRS amendment A1](REQUIREMENTS_AMENDMENTS.md).

1. `POST /v2/manager/challenge`: `device_id`, `purpose: login`. The Edge must pause
   attendance before authentication. Server returns a random 120-second challenge
   bound to the Edge's local IP origin.
2. The page shows face authentication by default. Opening the local device
   page with `?debug=1` also shows the account form during authentication
   or reauthentication. This flag controls form visibility for U007/F03.
   Manager authorization and face verification under N16 are separate checks.
   - **Face:** capture and match a fresh, valid face against the complete canonical
     cache. Only an Edge Manager result may call `/v2/manager/authenticate`, with
     the challenge, `employee_id`, versions and `gallery_revision`. The Server
     validates current authority and snapshot versions, consumes the challenge,
     and returns a device-bound session token. No server face recognition occurs.
   - **Account:** the browser posts username/password directly to
     `/v2/manager/password-authenticate` over verified HTTPS. The API allows the
     exact local origin tied to the live device challenge, validates an active
     linked Manager account using the stored password hash, and returns a
     single-use grant (never a session token). The browser passes that grant to
     the Edge, which redeems it at `/v2/manager/password-redeem` using its device
     bearer credential. Passwords and session tokens never pass through the
     Edge's local HTTP command endpoint. Five failed attempts lock password login
     for five minutes; face login remains available.
   When using the localhost console, its preview subscribes to
   the viewer's existing `/stream` MJPEG endpoint. The viewer keeps one exclusive
   USB serial reader and shares its latest JPEG frames among preview clients; the
   Manager page does not open another serial connection or poll the ESP32 for
   snapshots. The page opened directly by device IP uses its own LAN preview.
3. `/v2/manager/employees` accepts `device_id`, `session_token` and returns active
   names, domain roles, recognition-enabled state, versions and usernames, without
   biometric data. A password-provisioned Manager with `recognition_enabled=false`
   appears in this roster but is excluded from attendance/gallery until its owner
   captures a face using the local **Register face** workflow. Successful
   explicit operations extend idle expiry to 10 minutes per authorized amendment A3; browser status polling
   must not extend it. Firmware must enforce the same idle timeout independently.
   The firmware holds the mode lock through each frame's local attendance
   decision, including queue insertion. Frames captured at or before a return
   to Attendance Mode remain ineligible. Network requests run outside that lock.
   The attendance viewer highlights a fresh Edge match on the preview. Local
   Manager authentication and enrollment show a scan state and a green success
   cue when the Edge accepts a face. During enrollment, the page shows the
   current Edge quality reason and prompts the operator to center the face,
   look straight ahead, keep the head straight, and hold still in adequate light.
   After the operator starts enrollment, Edge
   automatically accepts the first fresh quality-approved frame; frames that
   do not meet the capture checks are ignored. Attendance recognition also
   remains automatic. Enrollment enables **Lưu nhân viên** only after the Edge
   accepts a face; the cue does not mean the Server has committed it.
4. `/v2/manager/change` takes those credentials plus a stable `operation_id`,
   `action`, `employee_id`, and `expected_version`. Create requires version zero,
   `name`, `role`, `model: MBF_S8_V1`, a newly captured normalized 512-value
   `embedding`, `username` and `password`. Under amendment A4, updating an
   enrolled employee requires the current version, name and role. Send the
   profile update without `model` or `embedding`. First-time registration for
   the provisional Manager uses `update` with both fields. The server rejects
   a new template on an enrolled profile and accepts exact retries of already
   committed operations. Deploy the API before using the new firmware editor.
   Related passwords are changed by their owner through the authenticated website.
   Duplicate IDs/accounts/faces, stale versions and over-capacity changes fail
   without partial employee/template/account commits. Edits preserve existing
   template rows and archive history. The actor cannot delete or demote their
   own session identity.
   HTTP 409 and 422 responses can include a fixed `code` for enrollment conflicts
   and field validation. Firmware displays local messages for recognized codes
   and falls back to the HTTP status category for older API responses.
5. Delete requires an explicit confirmation, then a new `purpose: delete`
   challenge including the session, `target_id` and `target_version`. A failed
   request returns to the roster, or to attendance if the server rejects the
   session. The same Manager reauthenticates by face or account/password.
   Authentication returns a short-lived `delete_proof`. Change with `action: delete`, `confirmed: true`, that proof and
   the exact target/version. The proof is consumed in the transaction. Employee,
   template and related account deactivate; history stays intact.
6. A successful change returns `status: committed`, `gallery_revision`, and
   `cache_applied: false`. The Edge must fetch `/v2/gallery`, verify its complete
   checksum/model/versions, commit the cache and compare the applied revision
   before showing synchronization complete. Server commit and cache application
   are separate results. Retry uncertain changes with the same ID and content;
   an identical committed operation returns its original result without applying
   again. The fingerprint is keyed and stored without passwords or vectors.
7. `/v2/manager/logout` invalidates the session and outstanding challenges/proofs.
   Expiry/logout must restore attendance on the Edge; enrollment/authentication
   frames must never become attendance detections after a mode transition.

The firmware serves `http://<device-LAN-IP>/` on its own local port 80. Use the
literal IP reported by `@DEVICE` telemetry; Host validation rejects arbitrary DNS
names. Keep this port on the private LAN. The page binds an HttpOnly, SameSite
cookie to the local browser, checks Origin and a custom header on mutations, and
prevents framing. A link from the USB viewer can load the control page while
Manager Mode is active, even when the browser withholds the cookie on navigation.
Access to status and commands still requires the existing browser cookie. Polling
does not extend idle expiry. Endpoint credentials and
captured vectors never enter browser responses. HTTP calls run in the local HTTP
task; inference only copies an eligible fresh result/template and checks mode.
The password form uses the HTTPS API URL embedded by the firmware; the browser
must trust the configured CA. It submits the password directly to the API and
receives only a one-use grant. A local HTTP session alone cannot authenticate a
Manager password.
Gallery fetches are serialized to prevent an older in-flight response replacing a
newly committed cache. USB diagnostics no longer transmit embeddings; the laptop
viewer no longer reads its old JSON roster.

The initial Manager uses the explicit deployment bootstrap command and a named
existing account. No role is inferred from Django staff/superuser flags. These
screens and server flows have automated coverage. On the physical device, verify expired/failed
sessions, invalid origins/hosts, mode transitions with queued frames, rejected and
uncertain changes, delete reauthentication and gallery-application failures before
operational use. The local HTTP interface is LAN-only; Edge–Server and attendance
Web HTTPS deployment remains a separate requirement.

The LAN screen shows one task at a time on small displays. The browser-local
`POST /manager` response includes `change_committed: true` only when that request
confirms a server commit. The UI uses this action-scoped signal to close an edit
or delete screen. `committed_revision` and `cache_applied` still describe snapshot
state. Browser polling and the server API contracts are unchanged. The USB
camera screen links to the device's LAN control page in the same tab. Opening
the device IP directly shows the same-origin live preview and attendance feedback
without the USB viewer. `GET /preview` requires the device-page cookie, the literal
device host, and `X-Local-Control: 1`. It serves one recent JPEG on demand; preview
frames are neither persisted nor served from detection history. Preview requests
do not renew Manager sessions or affect attendance.
The default USB command opens `http://127.0.0.1:8765/` for both modes and uses
the viewer’s latest-frame MJPEG stream. Its loopback-only relay forwards status
and Manager requests to the private address from fresh USB telemetry. The relay
checks the literal local Host, the control header, and same-origin mutations.
Only an explicit Manager start obtains a board-issued, browser-scoped cookie.
In Attendance Mode, fresh USB telemetry supplies recognition, saved check-ins
and the sync queue when the LAN link is unavailable. Manager commands still
require the LAN connection and the existing board authorization.
The relay requests the cookie with `HEAD /` and `X-Local-Control: 1`, avoiding
a full page download. Older firmware falls back to `GET /`. If the Manager
start response is lost after the board issues the cookie, status polling can
recover the same session without resending the command.
The relay never authorizes a Manager itself or replays mutations. The password
debug form remains available only on the direct device page. For existing device links, `?from=camera`
still returns to USB diagnostics after exit; `?from=usb` stays on the device.

The optional [USB Manager demo](SETUP.md#thu-che-do-quan-ly) runs on loopback
and simulates the browser workflow using camera telemetry and tab-local sample
data. Its simulated requests stay in the browser and carry no Device API
credentials.
