# Local Manager protocol

Requirements: U002/U007, F03–F05, C10–C12/C16, N03/N16, SRS pp. 17–18,
34–35. These endpoints are device service calls, not a web employee-management
interface. They require the configured Edge bearer credential and exact device
identity; session credentials must stay on the device. Never expose the bearer
credential, face vectors or server session tokens to browser JavaScript or logs.

1. `POST /v2/manager/challenge`: `device_id`, `purpose: login`. The Edge must pause
   attendance before authentication. Server returns a random 30-second challenge.
2. Capture a fresh, valid face locally. Match against the complete canonical cache.
   Only a Manager result may call `/v2/manager/authenticate`, supplying the challenge,
   `employee_id`, `employee_version`, `template_version`, and `gallery_revision`.
   Server validates current authority and snapshot versions, consumes the challenge,
   and returns a device-bound session token. No server face recognition occurs.
3. `/v2/manager/employees` accepts `device_id`, `session_token` and returns active
   names, domain roles, versions and usernames, without biometric data. Successful
   explicit operations extend idle expiry to 180 seconds; browser status polling
   must not extend it. Firmware must enforce the same idle timeout independently.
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
   challenge including the session, `target_id` and `target_version`. The same
   Manager presents a fresh face. Authenticate with the challenge, current versions,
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

The initial Manager uses the explicit deployment bootstrap command and a named
existing account. No role is inferred from Django staff/superuser flags. These
source changes are not deployed, built or tested yet; the local firmware workflow
and its security checks remain required before operational use.
