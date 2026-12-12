# Home Assistant Updater

[English](README.md)

Home Assistant Updater to społecznościowy dodatek do planowania i nadzorowania aktualizacji w Home Assistant OS. Wykrywa aplikacje i encje aktualizacji, weryfikuje pełną szyfrowaną kopię, wykonuje aktualizacje pojedynczo i sprawdza zainstalowane wersje przed przejściem dalej.

[![Dodaj repozytorium do Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fsetowsky%2Fhome-assistant-updater)

![Działający panel na instancji testowej](docs/screenshots/dashboard-en.png)

## Instalacja

1. Skonfiguruj szyfrowane kopie w **Ustawienia → System → Kopie zapasowe**. Przechowuj zestaw awaryjny w miejscu dostępnym również w razie awarii Home Assistant.
2. Użyj przycisku powyżej albo dodaj adres `https://github.com/setowsky/home-assistant-updater` w sekcji **Repozytoria** w sklepie aplikacji.
3. Wybierz **Home Assistant Updater**, zainstaluj i uruchom. Kliknij **Otwórz interfejs użytkownika** i włącz **Pokaż na pasku bocznym** na stronie aplikacji.
4. W Ustawieniach Updatera wybierz **Polski**. Przy pierwszej instalacji wybierz **Symulacja**, sprawdź plan, miejsce na dysku i kopię, a następnie ustaw docelowy tryb.
5. Włącz Watchdog na stronie aplikacji, jeśli Supervisor ma wznowić działanie po zatrzymaniu odpowiedzi panelu kontrolnego.

Obsługiwane architektury to amd64 i aarch64 z HAOS. Dodatek korzysta z Supervisora i API Core. Obsługa HACS i Marketplace zależy od funkcji udostępnianych przez encje `update`. Samodzielny Home Assistant Core i Home Assistant Container nie mają wymaganego Supervisora. [Instrukcja użytkownika](docs/operation.pl.md) opisuje obsługiwane aktualizacje, wymagania, uprawnienia i odzyskiwanie.

## Wydania Updatera i bieżący stan

Po odświeżeniu sklepu nowe wydania Updatera pojawiają się w **Ustawienia → System → Aktualizacje**. Dodatek wysyła też jedno powiadomienie o nowej wykrytej wersji przez wybrane kanały. W Przeglądzie widać zainstalowaną wersję, odnośnik do wydania, bieżący etap działania i najbliższe okno, jeśli praca czeka.

**Aktualizuj wszystko** od razu rozpoczyna sprawdzanie warunków i tworzenie kopii. Okno serwisowe wyznacza godziny aktualizacji automatycznych. Aktualizacja ręczna może też zrestartować Home Assistant poza oknem, jeśli jest to wymagane i ustawienia na to pozwalają.

## Przykład

W **Ustawieniach** wybierz tryb Automatyczny, 03:00 codziennie, 120 minut okna i sprawdzanie co 60 minut. Zachowuj 5 zweryfikowanych kopii lokalnych i użyj powiadomień trwałych Home Assistant. Nowe miesięczne wydania Core czekają domyślnie 3 dni. Firmware wymaga osobnego włączenia.

## Dokumentacja i zgłoszenia

- [Ustawienia, tryby, odzyskiwanie i FAQ](docs/operation.pl.md)
- [Zgłoś błąd lub propozycję](https://github.com/setowsky/home-assistant-updater/issues/new/choose)
- [Bezpieczeństwo](SECURITY.md) i [współtworzenie](CONTRIBUTING.md)
- [Licencja MIT](LICENSE)

Aktualizuj aplikację ze sklepu bez usuwania poprzedniej instalacji, żeby zachować jej dane. Przed odinstalowaniem wyeksportuj historię i zabezpiecz potrzebne kopie. Odinstalowanie usuwa ustawienia, kolejkę i historię przechowywaną w danych aplikacji.
