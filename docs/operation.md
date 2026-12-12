# Operator guide

## Update sources

Core, OS and apps use the Supervisor. The store decides which app releases are available for this host and architecture. The Updater respects the native Supervisor auto-update switch and monitors work that it makes visible. The Updater’s own update uses its native Home Assistant update entity when present because the Supervisor forbids apps from updating themselves directly.

HACS and Marketplace software is discovered through the entity registry and Home Assistant’s update entities. Available states, feature bits, version, progress and source are consulted. Marketplace acceptance must already be configured in Home Assistant. Components that expose an update without supported installation appear as manual. Software sideloaded without an update entity cannot be inventoried comprehensively. Physical firmware requires an explicit category opt-in and an installable entity classified as firmware.

Only numeric stable versions and releases verified as stable are accepted by default. GitHub public release metadata, when available, supplies the publication date and indicators of withdrawn releases, breaking changes and known issues. Missing dates use the first observation. These indicators are heuristic. Cross-package dependency metadata is limited to declared requirements visible through the available APIs. The app applies the declared minimum Core version for apps and rechecks the offer before dispatch. For apps where Supervisor only accepts the current store offer, a concurrent store refresh may change that offer. Later verification reports a mismatch instead of accepting it silently.

If the account used for updates has no Marketplace consent, Updater defers those items, sends a separate notice and continues other eligible updates. Dashboard and Updates show the reason. An administrator reviews the warning in **Settings → Marketplace**. Home Assistant checks consent for the account calling the update.

## Settings and modes

| Setting | Default and behavior |
| --- | --- |
| Operating mode | Automatic. Safe requires available compatibility evidence, waits at least 7 days and takes extra copies for critical updates. Notify Only discovers and reports changes. Dry Run reads the live catalog and builds a plan. Manual mode waits for user action. |
| Schedule | Every weekday and weekend at 03:00 in the time zone configured in Home Assistant. A window is 120 elapsed minutes, even across a clock change. A duplicated wall-clock start triggers once. A skipped start moves forward across the gap. |
| Refresh | 60 minutes. HACS and Marketplace refresh on their own schedules. |
| Release delay | 0 days generally and 3 days for new monthly Core releases. |
| Retries | 1 after an explicit rejection or a failed Supervisor job. An uncertain dispatch is reconciled first. |
| Minimum free disk | 5 GiB immediately before maintenance; backup size varies. |
| Backup retention | 5 recent verified Updater backups, plus backups pinned after errors. Choose local or an existing Supervisor backup mount. |
| Restarts | Enabled. Core and OS verification wait for the corresponding service. A scheduled OS update may await an in-window reboot. Community updates are batched for a shared restart where possible. |
| Extra critical copies | Optional in Automatic mode. |
| Compatibility and release type | Enable blocking flagged notes if desired. Pre-releases require a separate opt-in and must already be offered by the source. |
| Exclusions | Disable categories, selected components or individual versions. Ingress provides per-component controls. |
| Notifications | Select persistent notifications and available legacy `notify.*` services, including Companion services if registered. |
| Appearance | English, Polish and system, light or dark theme. |

**Update all** begins the preflight immediately and respects configured exclusions and release delays. An individual **Install** explicitly selects one version. Both actions still require system health checks, firmware opt-in, compatibility checks, skipped-version rules and a verified backup. Manual updates can run at any time, including required restarts if enabled. Scheduled updates can finish and be verified after the window closes. The next scheduled installation or restart waits for an open window.

A request already saved for a maintenance window keeps its timing after upgrading. You can cancel it before it starts, or use **Update all** to begin the checks now.

After a manual start, the dashboard shows the configuration check and backup. Installation begins after the backup is verified. If you cancel the manual request before the session starts, the outcome remains in Dashboard and Logs.

## Backups and recovery

The native Core backup configuration must already contain a password and a location. The Updater passes the native password to Supervisor in memory. It requires a full backup with a protected copy, nonzero size and its own unique ownership marker before dispatch. It does not expose keys in log output, the UI, settings or exports. Retention uses its database and validates the ownership marker before deleting any old archive. The latest failed session’s copies are retained.

When a failure pauses the queue, use **History** and **Backups** to identify the relevant verified archive. Check the original issue first. To recover, open **Settings → System → Backups**, choose the matching archive and restore the minimum components needed with your emergency kit. If Home Assistant is unavailable, boot a usable HAOS instance and use backup restoration during onboarding. An HA backup is a logical backup, so use a separately managed hypervisor backup for VM recovery. Automatic full restore is disabled. A restore can interrupt devices and rolling back versions might be incompatible with changed data.

## Permissions and privacy

- `hassio_api` and the minimum applicable `manager` role allow system health, jobs, app updates, backups and Core/OS operations. `backup` can only manage backups and cannot run system updates.
- `homeassistant_api` allows reading Core configuration and update entities, selecting notification services, calling `update.install` and reusing the native backup configuration.
- Ingress is limited to the Supervisor and the admin panel. No host ports, Docker socket, host mounts or privileged mode are required. Release metadata requests go to public GitHub repositories with neither the instance token nor device identifiers.

## Automations and status

Two switches in Settings enable these independently. **Expose status as Home Assistant states** publishes ten transient REST states with the prefix `sensor.home_assistant_updater_`. They reappear after a Core restart. This uses the documented state endpoint and does not add a device or integration to the entity registry.

For **Accept commands from Home Assistant automations**, add the [Write data to app stdin](https://www.home-assistant.io/actions/hassio.app_stdin/) action in an automation, choose the Updater and send an object such as `{"command":"scan"}`. Commands are `scan`, `backup`, `apply`, `pause` and `resume`. Older Core versions label this action `hassio.addon_stdin`. The update engine applies the same window and backup checks to automation requests.

## FAQ

**No updates?** Check Home Assistant’s native update page, log codes, window and delays. An unavailable update provider or an unknown release version can block installation.

**Backup failed or is unverified?** Confirm local or mounted storage works and that an encrypted manual backup succeeds in Home Assistant. Resume after checking the cause.

**The Updater stopped after a reboot?** Wait for the Supervisor and Core to report their version and healthy state. Its SQLite resume checkpoint survives app and VM restarts. An unconfirmed failure pauses the queue and points to recovery.

**Will it change Supervisor settings?** The Supervisor’s native auto-update setting belongs to Home Assistant. Excluding Supervisor in this app does not disable that mechanism.

**Why is an update marked as manual?** The installation action is missing or the provider is outside the recognized software/firmware categories. Install it through the component’s supported mechanism.

References for [Supervisor API](https://contributors.home-assistant.io/apps/supervisor-api/), [update entities](https://www.home-assistant.io/integrations/update/), [Marketplace](https://www.home-assistant.io/integrations/marketplace/) and [HAOS backup recovery](https://www.home-assistant.io/common-tasks/os/#backup).
