# Changelog

## 1.0.7

- Check Marketplace consent and report missing consent separately.
- Defer affected Marketplace updates and continue other eligible updates, including in an existing queue.

## 1.0.6

- Explain the configuration check and backup before a manual installation starts.
- Record manual submissions, cancellations and preflight results so they remain visible after pause or resume.

## 1.0.5

- Start interactive updates immediately, retaining safety checks, backups and optional restarts.
- Keep scheduled maintenance and earlier queued requests within the configured window.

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

- Durable maintenance queue and history, maintenance windows, exclusions and five operating modes.
- Supervisor API and update-entity discovery for apps, HACS, Marketplace, Core and the operating system.
- Encrypted, verified full backups with independent retention and recovery guidance.
- Polish and English administration panel with Ingress, light and dark themes, logs and CSV/JSON history.
- Multi-platform container builds for amd64 and aarch64.
