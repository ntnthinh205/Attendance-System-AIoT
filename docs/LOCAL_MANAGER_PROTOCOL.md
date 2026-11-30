# Local Manager protocol

Requirements: U002/U007, F03–F05, C10–C12/C16, N03/N16, SRS pp. 17–18,
34–35. These endpoints are device service calls, not a web employee-management
interface. They require the configured Edge bearer credential and exact device
identity; session credentials must stay on the device. Never expose the bearer
credential, face vectors or server session tokens to browser JavaScript or logs.

1. `POST /v2/manager/challenge`: `device_id`, `purpose: login`. The Edge must pause
   attendance before authentication. Server returns a random 30-second challenge.
   A failed request returns the device to attendance so the Manager can retry.
2. Capture a fresh, valid face locally. Match against the complete canonical cache.
   Only a Manager result may call `/v2/manager/authenticate`, supplying the challenge,
   `employee_id`, `employee_version`, `template_version`, and `gallery_revision`.
   Server validates current authority and snapshot versions, consumes the challenge,
   and returns a device-bound session token. No server face recognition occurs.
   The local browser's `/preview.jpg` shows recent JPEGs during login or delete
   reauthentication. It requires the bound browser cookie and a local-control
   header, serves only frames taken after the challenge, and never renews it.
3. `/v2/manager/employees` accepts `device_id`, `session_token` and returns active
   names, domain roles, versions and usernames, without biometric data. Successful
   explicit operations extend idle expiry to 180 seconds; browser status polling
   must not extend it. Firmware must enforce the same idle timeout independently.
   The firmware holds the mode lock through each frame's local attendance
   decision, including queue insertion. Frames captured at or before a return
   to Attendance Mode remain ineligible. Network requests run outside that lock.
4. `/v2/manager/change` takes those credentials plus a stable `operation_id`,
   `action`, `employee_id`, and `expected_version`. Create requires version zero,
   `name`, `role`, `model: MBF_S8_V1`, a newly captured normalized 512-value
   `embedding`, `username` and `password`. Update requires the current version,
   name, role and a newly captured template; it never resets an account password.
   Related passwords are changed by their owner through the authenticated website.
   Duplicate IDs/accounts/faces, stale versions and over-capacity changes fail
   without partial employee/template/account commits. Previous templates remain
   archived. The actor cannot delete or demote their own session identity.
5. Delete requires an explicit confirmation, then a new `purpose: delete`
   challenge including the session, `target_id` and `target_version`. A failed
   request returns to the roster, or to attendance if the server rejects the
   session. The same Manager presents a fresh face. Authenticate with the
   challenge, current versions,
   gallery revision and existing session token to receive a short-lived
   `delete_proof`. Change with `action: delete`, `confirmed: true`, that proof and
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
prevents framing. Polling does not extend idle expiry. Endpoint credentials and
captured vectors never enter browser responses. HTTP calls run in the local HTTP
task; inference only copies an eligible fresh result/template and checks mode.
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
camera screen links to the device's LAN control page in the same tab.
After a successful exit, the control page returns to the originating USB
viewer when opened from its link. A directly opened firmware page returns
to its idle screen.

The optional [USB Manager demo](SETUP.md#thu-che-do-quan-ly) runs on loopback
and simulates the browser workflow using camera telemetry and tab-local sample
data. Its simulated requests stay in the browser and carry no Device API
credentials.
