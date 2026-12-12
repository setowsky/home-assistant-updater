## 1.0.7

- Notify the administrator when Marketplace consent is missing and continue the remaining queue.

## 1.0.6

- Explain the manual preflight in the dashboard and preserve the result of a cancelled or blocked request.

## 1.0.5

- Start updates from the dashboard immediately after the preflight and backup.
- Keep the configured window for scheduled maintenance and existing deferred requests.

## 1.0.4

- Save manual install requests made outside the maintenance window and allow cancellation before they start.
- Show the planned components and the request time while waiting, plus the time of the last verified backup.

## 1.0.3

- Redesign the dashboard with compact navigation, a live queue and clearer maintenance timing.
- Show a disconnected status after a failed request and clear recovered API errors.
- Update the English README screenshot.

## 1.0.2

- Show live maintenance phases, reported operation progress, current versions and the next eligible window.
- Keep the dashboard updating while buttons have focus.
- Announce new Updater releases through configured notification channels, with a release link.

## 1.0.1

- Use the Supervisor v1 catalog refresh endpoint authorized for the app's manager role.
- Keep Dry Run catalog checks read-only and suppress outbound notifications in Dry Run.

## 1.0.0

- Scheduled maintenance, verified backups, persistent queue and sequential updates.
- Polish and English Ingress management panel.
