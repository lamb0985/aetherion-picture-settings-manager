<p align="center">
  <img src="static/banner.svg" alt="Aetherion Picture Settings Manager">
</p>

# Aetherion Picture Settings Manager (APSM)

A self-hosted WebUI for managing AWOL Aetherion projector picture settings over Android Debug Bridge (ADB) and the native picture-settings middleware.

**Development release:** tested on Aetherion MAX firmware `V0000.01.00U.Q1015 31`. Other models and firmware are not yet verified. Native readback establishes stored values, not necessarily visible picture output.

> **Important: reboot the projector after any Bulk Apply operations before evaluating the picture.** Stored settings may be correct while the active picture-processing pipeline remains stale. Use **Reboot Projector** after finishing your bulk adjustments. Reconnect after startup; the wireless ADB port may change.

## Features

- Native-style Picture, Laser Luminance, Color, Clarity and Calibration menus.
- Live synchronization and supported single-setting adjustments without a scan or imported catalog.
- Persistent device registry, per-input SQLite snapshots, offline browsing and optional JSON import.
- Browser-based wireless ADB pairing with a six-digit code, automatic connection-port discovery and connection.
- Wireless debugging port discovery using mDNS with a targeted TCP fallback.
- Cancellable 53-profile scanner with general and indexed calibration readings.
- Bulk Apply preview, profile filters, validated writes, readback and backup journals.
- scrcpy remote control, screenshots and view-only mirroring during calibration operations.
- Live Log Viewer, read-only diagnostic console and integrated Help.
- Dedicated login page, account menu with Logout, and optional session authentication (enabled by default) protecting the WebUI, API and remote stream.
- Docker Hub image with runtime PUID/PGID support.

## Docker deployment

Requirements: Docker Engine with Compose v2, a reachable Aetherion projector, wireless debugging enabled and ADB authorization.

Download [compose.yaml](compose.yaml), replace the host volume paths, and set the numeric UID/GID of your host account.

```yaml
services:
  aetherion-picture-settings-manager:
    image: lamb0985/aetherion-picture-settings-manager:latest
    container_name: aetherion-picture-settings-manager
    restart: unless-stopped
    network_mode: host
    environment:
      PUID: "1000"
      PGID: "1000"
      TZ: America/New_York
      REQUIRE_AUTH: "True"
      AUTH_USER: "admin"
      AUTH_PSWD: "admin"
    volumes:
      - /path/to/config:/config
      - /path/to/backups:/backups
      - /path/to/logs:/logs
```

| Configuration | Purpose |
| --- | --- |
| PUID / PGID | Runtime UID and GID; both default to 1000. No Compose user directive required. |
| TZ | Timezone; defaults to America/New_York. |
| REQUIRE_AUTH | True by default; set False to disable session authentication (case-insensitive). |
| AUTH_USER | Login username; defaults to admin. |
| AUTH_PSWD | Login password; defaults to admin. Change before deployment. |
| network_mode: host | WebUI listens directly on host TCP 5055; no port mapping needed. |
| /config | SQLite apsm.db, authorized ADB keys (.android), screenshots and optional legacy catalog. |
| /backups | Bulk Apply JSON journals containing original values. |
| /logs | scrcpy.log. |
| ADB_HOST / ADB_PORT | Optional legacy initialization variables; saved devices take precedence. |

Create the host directories before deployment and ensure they are writable by the configured UID/GID. Directory permissions such as 775 are suitable with correct ownership; protect private ADB keys separately. Startup initializes internal directories, preserves bind-mounted ownership and permissions, and refuses to start if required directories are inaccessible. Existing deployments should keep all three volumes.

Deploy the Compose stack with Docker Compose or Portainer and open `http://DOCKER_HOST:5055`. Pull the updated image and recreate the container when upgrading. No .env file is required. Existing deployments also require authentication by default after updating, even if the new variables are omitted. Change the default password in Compose before deploying. Recreate the container to apply credential changes.

## First-time setup

1. On the projector, enable developer options and Wireless debugging. Open APSM and enter your configured credentials in the dedicated login page (defaults admin/admin unless changed).
2. In APSM, choose **New device** and enter a device name and projector IP address.
3. For a fresh installation, open **Wireless debugging → Pair device with pairing code** on the projector. Click **Pair Projector** in APSM and enter the displayed pairing port and six-digit code, then **Pair & connect**. APSM pairs, discovers the separate debugging connection port, saves the device and initiates connection/live synchronization. The pairing code is not stored or logged; ADB keys persist under /config/.android.
4. If already authorized, enter the normal debugging connection port and **Save & select** instead. If automatic discovery after pairing fails, enter that port manually and save; if unknown, save a temporary valid port, use **Find ADB port**, then save again. Pairing and connection ports are different.
5. Select **Connect / refresh** if not automatically connected. Supported live adjustments are available immediately, without an initial scan. No container terminal is required for normal pairing.
6. For Bulk Apply or full offline profile browsing, select the desired physical input on the projector and run **Scan → Scan Current Picture Modes**. No imported catalog is required. Repeat for each input you want to manage.
7. Open **Bulk Apply**, select a setting, target value and profile scope, then **Preview** and **Bulk Apply**. Preview uses the stored current-input snapshot; it is not a substitute for scanning.
8. After finishing bulk adjustments, choose **Reboot Projector**, confirm, and reconnect after startup. Discover and save the new ADB port if necessary.

## Device management and ADB discovery

Saved devices retain their identity, endpoint and snapshots when their connection port is edited. **Find ADB port** first queries mDNS for wireless debugging connection services, excluding pairing advertisements. If no match is found, it scans TCP ports 32768–60999 on the selected IP only and checks for the ADB wireless TLS protocol response. No additional scanner package is required. Multiple matching ports are rejected rather than guessed. Standalone Find ADB port does not pair, authorize, save or connect automatically. Pair Projector is a separate workflow that pairs using the supplied code and attempts discovery, saving and connection automatically. If discovery fails, the authorization is retained and the normal debugging port can be entered manually.

**Disconnect** stops live synchronization and the selected mirror while retaining saved records. **Reboot Projector** requires confirmation and an authorized connection, sends the ADB reboot command to the selected device, and stops its mirror/live session. It does not reboot the Docker host. Wait for the projector to finish booting before rediscovering and reconnecting. Reboot and disconnect are blocked during active scan/bulk operations.

## Live picture settings

Connect / refresh enables approximately one-second polling of the shared native parameter inventory. Signal format, picture profile and database source follow the actual projector context and are locked during live synchronization. Change the active picture mode through the Picture menu or projector remote. Disable live synchronization to browse stored profiles without writing to the projector.

Supported numeric sliders and enum controls validate the current context, value and native range before writing and check readback afterward. Native Apply Picture Settings scope is read and checked; no separate All Sources acknowledgment is required. Not every setter has been validated on hardware. In particular, changing the native Apply Picture Settings scope through the generic setter is not reliable; use the projector's native menu.

Live polling refreshes matching existing SQLite profile records, but does not create a complete snapshot on a fresh installation. Indexed calibration reads show the current native index in live mode; use the projector remote to change that index. Indexed writes and reset remain disabled. Iris-related parameters are excluded.

## Scanner and offline snapshots

Scan the active physical input to capture supported picture profiles, general native parameters and indexed tables. The built-in inventory is shared with live polling and can be supplemented by existing catalog metadata. Import is optional, not a first-run prerequisite.

| Signal | Profile count |
| --- | ---: |
| SDR 2K | 9 |
| SDR 4K | 9 |
| SDR 8K | 9 |
| HDR10 | 9 |
| HLG | 9 |
| Dolby Vision | 4 |
| HDR10+ | 4 |
| Total | 53 |

Indexed tables include 20-point white balance (60 RGB records), gamma calibration (20 gain records) and Color Tuner (21 records), for 101 indexed records per profile. Native availability may vary. The scanner temporarily changes context and calibration selectors, uses a persistent middleware CLI with picture-update bypass, and verifies restoration of selectors, context and bypass mask. Do not change inputs, adjust settings or restart APSM during a scan. Cancellation requests restoration; connection loss can prevent it.

A completed validated scan replaces the snapshot for the current input. Failed/cancelled scans do not replace it. DB Source selects an existing snapshot or imports compatible scanner JSON. Import replaces the relevant snapshot. Live and bulk readback update existing matching records without replacing indexed tables.

Verified source IDs: HDMI 1 = 4, HDMI 2 = 5, HDMI 3 = 6, Google TV = 9. Other IDs appear as Source N. Format and mode names may differ across firmware; unverified profile labels use numeric IDs.

## Bulk Apply

Scan the current physical input first. Bulk Apply uses that input's stored profiles, not another input's catalog. Preview lists candidates and skips based on stored records; execution rechecks native context, availability, range, dependencies and apply scope. Already-matching values are skipped as writes but reported separately. A preview expires after five minutes. Cancel stops further work and attempts restoration, not rollback.

Available scopes:

- All profiles on current input (53 on a complete scan).
- SDR only (27: SDR 2K, SDR 4K and SDR 8K).
- HDR only (22: HDR10, HLG and HDR10+; excludes Dolby Vision).
- Dolby Vision only (4).
- Exclude Dolby Vision (49).
- Current signal format.
- Manually selected profiles.

Only allowlisted general setters are enabled. Native Apply Picture Settings and picture mode/context selectors are excluded from bulk setting choices. Indexed calibration setters remain disabled. Gamma writes are restricted to supported SDR values; custom motion adjustments require Custom motion mode. Native Apply Picture Settings scope is preserved, not automatically changed. Filtering controls direct profile writes, not possible propagation via shared native storage.

Bulk Apply uses a persistent middleware CLI and temporary bypass mask 2 to reduce context-switch overhead. Original context and bypass mask are restored and verified. Existing matching snapshot records are updated after verified operations.

**Reboot required:** after completing any bulk adjustments, reboot the projector before evaluating picture quality or switching picture profiles for comparison. If a cancelled or failed operation may have written values, reboot after checking restoration and logs as well. A successful readback is not proof of a refreshed physical picture. APSM does not automatically reboot after each adjustment.

## Backups and persistent data

Bulk Apply writes a timestamped JSON journal to /backups, recording original context, previous values and native apply scope before each attempted write. These are per-operation journals, not full calibration backups. Automated restoration is not implemented. Keep copies of important calibration data and persistent volumes before making changes.

## Remote control

scrcpy runs in a private Xvfb display with noVNC over a same-origin WebSocket. Select resolution, bitrate and frame rate; use mouse, keyboard or the remote buttons. Native Menu, Quick Settings, Picture Settings, HDMI input shortcuts, volume, fullscreen and screenshots are available. Audio is disabled. Screenshots are stored in /config/screenshots, logs in /logs/scrcpy.log.

During scans and bulk operations, APSM attempts to preserve the mirror in view-only mode; if locking fails, mirroring stops. Switching devices or disconnecting stops the selected mirror. Protected content and some native overlays may not be capturable. Reverse proxies must support WebSocket upgrades.

## Diagnostics

Live Log Viewer supports category filtering, auto-scroll, pause/resume, copying and clearing displayed history. Categories include APSM, Scanner, ADB, Middleware, Bulk and Errors. Middleware logging depends on device connectivity and available log tags. The command console supports a restricted set of read-only ADB and native middleware commands, command recall and output copying. Type help for available commands. Panel headings expand/collapse content.

## Hardware-observed performance

On tested Aetherion MAX hardware, a full 53-profile scan improved from 450.81 seconds to 47.92 seconds (9.41x faster). Bulk color temperature, RGB gains, sharpness, saturation and contrast operations across 53 profiles took approximately 6–8 seconds each, including already-matching values. Wireless TCP discovery has successfully checked 28,232 ports in about six seconds, finding the connection port within eight seconds including mDNS attempts.

These are observed results, not guaranteed timings. Stored-value verification does not establish visual application.

## Known issues and limitations

- Bulk Apply can leave picture-processing state stale despite successful persistent readback. Picture modes may look identical or adjustments may have no visible effect until reboot. HDMI black-screen behavior has also been observed and cleared after reboot. The bypass mechanism is suspected, but the root cause and a reliable no-reboot refresh are not established.
- Cross-input All Sources propagation is not established. Scan and manage each physical input separately as needed.
- Some signal banks may share storage; direct-write filtering cannot guarantee independent native calibration.
- Indexed writes, automatic backup restoration, factory reset, scan resume are not implemented. Browser-based pairing requires physical projector verification.
- Native state and range fields are hardware metadata, not universal permissions.
- First-run scanning without a seed catalog and the WebUI reboot action require hardware verification.
- Firmware and model compatibility beyond tested hardware are not established.

## Security

APSM uses session-based authentication by default. Sign in on the dedicated login page and open the user icon in the top-right corner to log out. All WebUI pages, application assets, API endpoints, diagnostics and WebSocket upgrades require a valid session, except the login page, its assets, logout endpoint and GET/HEAD /health. The remote stream additionally retains its existing origin and stream-token checks; an active mirror connection closes when its authentication session expires or is revoked. Invalid REQUIRE_AUTH values or empty credentials when enabled prevent startup. A startup warning is emitted for the default password. Passwords are not printed in application logs.

Existing Compose credentials are unchanged. Change AUTH_USER and AUTH_PSWD in Compose and recreate the container to update credentials. Sessions are held in server memory, expire after 12 hours, and are invalidated on logout or worker/container restart. Cookies are HttpOnly, SameSite=Strict, and Secure when APSM receives HTTPS or the reverse proxy indicates HTTPS via X-Forwarded-Proto or Cloudflare CF-Visitor. Use HTTPS and preserve the original Host and WebSocket upgrade headers when proxying APSM. HTTP Basic Authentication is no longer accepted: API clients must POST JSON containing username and password to /api/login, retain the apsm_session cookie, and send it on subsequent requests. POST an empty JSON object to /api/logout to revoke the session. Unauthenticated API calls return HTTP 401 without a Basic challenge. Set REQUIRE_AUTH to False only if you intentionally want unrestricted application access or have an authenticated reverse proxy protecting every route including WebSockets; prevent direct access to port 5055 in that case. Use APSM and ADB only on a trusted private network. Do not expose the WebUI or ADB server directly to the internet. Host networking shares the host network namespace. Protect the persisted ADB private key and backups. This independent project is not an official AWOL product; proprietary firmware, APKs, calibration data and authorization keys are not distributed.

## Build and tests

Build the Dockerfile locally and deploy the resulting image using the provided Compose template. Install the Python requirements and run unittest discovery in tests/ for development testing. GitHub Actions runs unit tests, builds a smoke-test image, verifies startup, authentication and bind-mounted UID/GID behavior, then publishes latest and commit-specific tags and checks the Docker Hub manifest digest. Publication success does not substitute for physical projector testing.
