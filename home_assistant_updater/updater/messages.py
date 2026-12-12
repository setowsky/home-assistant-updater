"""Messages shared by the API and Home Assistant notifications."""

LABELS = {
    "updates_found": ("Updates available", "Dostępne aktualizacje"),
    "compatibility": ("Review compatibility before installing", "Sprawdź zgodność przed instalacją"),
    "session_started": ("Maintenance started", "Rozpoczęto sesję aktualizacji"),
    "session_done": ("Maintenance completed", "Zakończono sesję aktualizacji"),
    "backup_setup": ("Configure encrypted backups in Home Assistant first", "Najpierw skonfiguruj szyfrowane kopie w Home Assistant"),
    "backup_failed": ("Backup failed", "Tworzenie kopii nie powiodło się"),
    "backup_unverified": ("Backup could not be verified", "Nie udało się potwierdzić kopii"),
    "backup_verified": ("Full encrypted backup verified", "Zweryfikowano pełną szyfrowaną kopię"),
    "low_disk": ("Insufficient disk space", "Za mało wolnego miejsca"),
    "unhealthy": ("Home Assistant is unhealthy or still starting", "Home Assistant zgłasza problem lub jeszcze się uruchamia"),
    "internet_unavailable": ("The Supervisor cannot confirm Internet access", "Supervisor nie może potwierdzić dostępu do Internetu"),
    "external_job": ("Another maintenance operation is active", "Trwa inna operacja serwisowa"),
    "paused": ("Updates paused", "Wstrzymano aktualizacje"),
    "config_invalid": ("Home Assistant configuration check failed", "Sprawdzenie konfiguracji Home Assistant nie powiodło się"),
    "restart_failed": ("Restart failed", "Restart nie powiódł się"),
    "restart_unverified": ("Restart could not be verified", "Nie udało się potwierdzić restartu"),
    "restart_verified": ("Core is running after restart", "Core działa po restarcie"),
    "api_unavailable": ("Home Assistant API unavailable", "API Home Assistant jest niedostępne"),
    "api_rejected": ("The API rejected the request", "API odrzuciło żądanie"),
    "app_not_running": ("The app did not return to its running state", "Aplikacja nie wznowiła działania"),
    "install_failed": ("Installation failed", "Instalacja nie powiodła się"),
    "install_started": ("Installation started", "Rozpoczęto instalację"),
    "verification_timeout": ("Could not confirm the installed version", "Nie udało się potwierdzić zainstalowanej wersji"),
    "outside_window": ("Waiting for a maintenance window", "Oczekiwanie na okno serwisowe"),
    "nothing_to_update": ("No eligible updates", "Brak aktualizacji spełniających warunki"),
    "recovery": (
        "Review Settings → System → Backups. Select the verified session backup before restoring any affected parts. See the recovery guide.",
        "Sprawdź Ustawienia → System → Kopie zapasowe. Przed przywróceniem wybranych elementów odszukaj zweryfikowaną kopię tej sesji. Zobacz instrukcję odzyskiwania.",
    ),
}


def message(key, language):
    return LABELS.get(key, (key, key))[language == "pl"]
