# Local Manager protocol

Requirements: U001/U002/U007, F01, F03–F05, C10–C12/C16, N03/N16, SRS pp. 17–18,
33–35. These endpoints are device service calls, not a web employee-management
interface. Device workflow endpoints require the configured Edge bearer
credential and exact device identity; session credentials stay on the device.
The browser password endpoint is the exception: it requires a live, one-use
device challenge and exact local-origin match, and accepts no Edge bearer token.
Never expose the bearer credential, face vectors or server session tokens to the
Edge browser endpoint or logs. The explicitly authorized account-password alternative is described in
[SRS amendments A1 and A5](REQUIREMENTS_AMENDMENTS.md).

1. `POST /v2/manager/challenge`: `device_id`, `purpose: login`. The Edge must pause
   attendance before authentication. Server returns a random 120-second challenge
   bound to the Edge's local IP origin or to `http://127.0.0.1:<viewer-port>`
   when an authenticated Edge request supplies the validated viewer port.
2. The Edge serves attendance at `/` and operational controls at `/admin`.
   The admin page lists the configured Edge first. Selecting its name and ID
   opens sign-in or the employee roster for the current session. The admin
   page uses a dedicated manager account for sign-in. Signing out resumes attendance and keeps the admin page
   open. The Add Employee form shows the device camera and alignment guide before
   and during face capture. The preview closes once the device accepts a face
   or the operator leaves the form.
   - **Compatible face-authentication API:** capture and match a fresh, valid face against the complete canonical
     cache. Only an Edge Manager result may call `/v2/manager/authenticate`, with
     the challenge, `employee_id`, versions and `gallery_revision`. The Server
     validates current authority and snapshot versions, consumes the challenge,
     and returns a device-bound session token. No server face recognition occurs.
   - **Account:** the browser posts username/password directly to
     `/v2/manager/password-authenticate` over verified HTTPS. The API allows the
     exact local origin tied to the live device challenge, validates an active
     independent LocalAdmin account using the stored password hash, and returns a
     single-use grant (never a session token). The browser passes that grant to
     the Edge, which redeems it at `/v2/manager/password-redeem` using its device
     bearer credential. Passwords and session tokens never pass through the
     Edge's local HTTP command endpoint. Five failed attempts lock password login
     for five minutes.
3. `/v2/manager/employees` accepts `device_id` and `session_token` and returns
   the active employee roster without biometric data. Local admins are independent
   of that roster. Successful explicit operations extend idle expiry to the
   configured limit. Browser status polling never extends it.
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
   profile update without `model` or `embedding`. The server rejects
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
5. Delete requires an active device-bound session and confirmation of the exact
   employee ID and version. The admin page sends `action: delete` and
   `confirmed: true` after one confirmation. The server deactivates the employee,
   template and related employee account in one transaction, preserving history.
   Older clients may still send a valid proof obtained using the earlier
   reauthentication flow. Manager accounts and historical Manager identities are
   excluded from the employee roster and protected from employee mutations.
6. A successful change returns `status: committed`, `gallery_revision`, and
   `cache_applied: false`. The Edge must fetch `/v2/gallery`, verify its complete
   checksum/model/versions, commit the cache and compare the applied revision
   before showing synchronization complete. Server commit and cache application
   are separate results. Retry uncertain changes with the same ID and content;
   an identical committed operation returns its original result without applying
   again. The fingerprint is keyed and stored without passwords or vectors.
   PostgreSQL emits `attendance_roster_changed` on committed Employee or Face
   Template writes. The Edge polls the authenticated `/v2/gallery/generation`
   every three seconds when requests respond normally. The generation survives
   missed notifications and restarts. The Edge remembers the generation after
   verifying and applying its corresponding gallery fetch. Periodic full refresh
   also supports older APIs and deployment configuration changes.
   The configured single Edge receives all roster changes, including a
   permitted direct SQL `DELETE` or an `is_active = FALSE` update. A rolled-back
   transaction publishes neither a notification nor a new generation.
   The admin page displays the Edge-reported ID and its configured display
   name during U002 add, edit and delete. Delete confirmation names the
   selected employee and destination device before confirmation.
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
uncertain changes, deactivation confirmation and gallery-application failures before
operational use. The local HTTP interface is LAN-only; Edge–Server and attendance
Web HTTPS deployment remains a separate requirement.

The browser-local `POST /admin` response sets `change_committed: true` for the
request that confirms a server commit. `committed_revision` and `cache_applied`
describe the snapshot state. `GET /preview` requires the device-page cookie,
the literal device host and `X-Local-Control: 1`. It serves a recent on-demand
JPEG. Enrollment requests add `X-Enrollment-Preview: 1` to restrict access to
Manager and enrollment modes. The USB viewer serves attendance at
`http://127.0.0.1:8765/` and an admin
page at `http://127.0.0.1:8765/admin`. Its loopback-only relay accepts same-origin
commands at `POST /admin` and reads status at `GET /admin/status`.
`GET /admin/preview` relays the enrollment JPEG using the same session. The relay
obtains a cookie with `HEAD /admin` on the Edge only when the operator starts
a session. The Edge holds the server session and performs face capture. Password
login uses the configured HTTPS API directly from the browser, with the exact
viewer origin tied to the device-authenticated challenge. The viewer limits that
request to the HTTPS origin in its local `edge_config.json`.

The optional [USB Manager demo](SETUP.md#thu-che-do-quan-ly) runs on loopback
and simulates the browser workflow using camera telemetry and tab-local sample
data. Its simulated requests stay in the browser and carry no Device API
credentials.
