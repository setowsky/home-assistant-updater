# Home Assistant Updater

[Polski](README.pl.md)

Home Assistant Updater is a community app for scheduling and supervising maintenance on Home Assistant OS. It discovers installed apps and update entities, verifies a full encrypted backup, installs updates sequentially, and checks the installed versions before continuing.

[![Add this app repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fsetowsky%2Fhome-assistant-updater)

![The running panel in a test instance](docs/screenshots/dashboard-en.png)

## Install

1. Open **Settings → System → Backups** and configure encrypted backups. Save the emergency kit in a safe place you can access if Home Assistant is offline.
2. Use the button above or add `https://github.com/setowsky/home-assistant-updater` in the Home Assistant app store under **Repositories**.
3. Select **Home Assistant Updater**, install it and start it. Use **Open Web UI** and turn on **Show in sidebar** on the app page.
4. Open **Settings** in the Updater. For a first installation, choose **Dry Run**, verify the plan, disk space and backup, then choose the desired mode.
5. Enable Watchdog on the app page if you want Supervisor to restart the process after the health endpoint stops responding.

Targets are HAOS on amd64 and aarch64. The app uses Supervisor and Core APIs. HACS and Marketplace support depends on what the installed versions expose through `update` entities. HA Container and independently managed Core installations lack the required Supervisor. See the [operator guide](docs/operation.md) for version coverage, permissions, backup setup, supported update types and recovery.

## Updater releases and live activity

Home Assistant lists Updater releases under **Settings → System → Updates** after its app store refreshes. The Updater also sends one notice per newly detected release through its configured channels. The dashboard shows the installed version, an available release link, the current maintenance phase and the next window if work is waiting.

Clicking **Update all** outside the configured hours saves a request for the next window. The dashboard lists the plan and allows cancellation until maintenance begins. A manual backup can start outside the maintenance window.

## Example

In **Settings**, choose Automatic, 03:00 every day, a 120-minute window and a 60-minute check interval. Keep 5 verified backups on local storage and use persistent notifications. Core monthly releases wait 3 days by default. Device firmware stays excluded unless you enable it explicitly.

## Documentation and support

- [Settings, operating modes, backup recovery and FAQ](docs/operation.md)
- [Report an issue](https://github.com/setowsky/home-assistant-updater/issues/new/choose)
- [Security](SECURITY.md) and [contributing](CONTRIBUTING.md)
- [MIT license](LICENSE)

When updating the Updater through the app store, keep the app installed to preserve its data. Stop and uninstall it from its app page to remove it. Export history and keep required backups first. Uninstalling removes the app’s settings, queue and history from Home Assistant’s app data.
