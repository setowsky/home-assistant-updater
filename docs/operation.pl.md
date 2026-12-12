# Instrukcja użytkownika

## Źródła aktualizacji

Core, system operacyjny i aplikacje korzystają z Supervisora. Sklep podaje wersje dostępne dla hosta i architektury. Updater respektuje natywny mechanizm Supervisora i monitoruje widoczne zadania. Aktualizacja samego Updatera korzysta z jego natywnej encji Home Assistant, jeśli jest dostępna. Supervisor blokuje bezpośrednią aktualizację aplikacji przez nią samą.

HACS i Marketplace są rozpoznawane przez rejestr encji i domenę `update`. Updater sprawdza stan, flagi funkcji, wersję, postęp i dostawcę. Marketplace wymaga zaakceptowania swojego ostrzeżenia w Home Assistant. Komponent z wykrytą aktualizacją bez akcji instalacji jest oznaczany jako ręczny. Komponentów wgranych samodzielnie bez encji aktualizacji nie można wiarygodnie wykryć w całości. Firmware wymaga włączenia kategorii i rozpoznanej encji z możliwością instalacji.

Domyślnie dozwolone są stabilne wersje liczbowe i wydania ze zweryfikowanym statusem stabilności. Dostępne metadane publicznych wydań w GitHub dostarczają daty publikacji i sygnały o wycofaniu, zmianach niekompatybilnych lub znanych problemach. Datę pierwszego wykrycia stosuje się przy braku daty publikacji. Ocena jest heurystyczna. Informacje o zależnościach są tak kompletne, jak deklaracje udostępnione przez API. Dodatek uwzględnia minimalny Core zadeklarowany przez aplikację i ponownie sprawdza ofertę przed wysłaniem aktualizacji. Jeśli Supervisor pozwala instalować wyłącznie bieżącą ofertę sklepu, równoczesne odświeżenie może zmienić wersję. Weryfikacja wykryje tę rozbieżność.

Jeżeli konto używane do aktualizacji nie ma zgody Marketplace, Updater odłoży te pozycje, wyśle oddzielne powiadomienie i wykona inne dozwolone aktualizacje. Brak zgody jest widoczny w Przeglądzie i Aktualizacjach. Administrator może przeczytać ostrzeżenie w **Ustawienia → Marketplace**. Home Assistant sprawdza zgodę dla konta wywołującego aktualizację.

## Ustawienia i tryby

| Ustawienie | Domyślne działanie |
| --- | --- |
| Tryb | Automatyczny. Bezpieczny wymaga dostępnych informacji o zgodności, czeka co najmniej 7 dni i tworzy dodatkowe kopie przed krytycznymi aktualizacjami. Tylko powiadomienia sprawdza i zgłasza. Symulacja odczytuje katalog i układa plan. Tryb ręczny czeka na polecenie użytkownika. |
| Harmonogram | Codziennie o 03:00 według strefy Home Assistant. Okno trwa 120 rzeczywistych minut. Przy powtórzonej godzinie zaczyna się raz. Pominięta godzina przesuwa start o przerwę. |
| Częstotliwość | 60 minut. HACS i Marketplace odświeżają się we własnym cyklu. |
| Opóźnienie | 0 dni zwykle, 3 dni dla nowych miesięcznych wydań Core. |
| Ponowienia | 1 po jawnym odrzuceniu lub błędzie zadania Supervisora. Przy nieznanym wyniku obowiązuje najpierw uzgodnienie stanu. |
| Dysk | Co najmniej 5 GiB bezpośrednio przed sesją. Rozmiar kopii zależy od instalacji. |
| Retencja | 5 ostatnich zweryfikowanych kopii Updatera oraz przypięte kopie po błędach. Dostępna jest lokalizacja lokalna lub zamontowany w Supervisorze zasób kopii. |
| Restarty | Włączone. Core i OS muszą wrócić do działania. Zaplanowana aktualizacja OS może oczekiwać na restart w oknie. Zmiany społecznościowe w miarę możliwości korzystają z jednego wspólnego restartu. |
| Dodatkowe kopie | Opcjonalne przed krytyczną aktualizacją w trybie Automatycznym. |
| Zgodność i typ wydania | Możesz blokować wydania ze wskazanymi problemami. Wersje testowe wymagają oddzielnej zgody i muszą być oferowane przez źródło. |
| Wykluczenia | Kategorie, komponenty i konkretne wersje. Kontrolki poszczególnych pozycji znajdują się w zakładce Aktualizacje. |
| Powiadomienia | Wybierz trwałe powiadomienia lub dostępne usługi `notify.*`, w tym aplikacje Companion, jeśli je zarejestrowano. |
| Wygląd | Polski, angielski oraz motyw systemowy, jasny lub ciemny. |

**Aktualizuj wszystko** od razu rozpoczyna sprawdzanie warunków i respektuje ustawione wykluczenia oraz opóźnienia. **Zainstaluj** przy pojedynczej pozycji to jawny wybór wersji. Obie akcje wymagają sprawdzenia stanu systemu, przestrzegają zgody na firmware, zgodności i pominiętych wersji oraz wymagają zweryfikowanej kopii. Ręcznie uruchomiona sesja może działać o dowolnej porze, także podczas wymaganego restartu, jeśli jest włączony. Po zamknięciu okna bieżąca aktualizacja automatyczna może się zakończyć i zostać sprawdzona. Następna instalacja lub restart z harmonogramu czeka na otwarcie okna.

Zlecenie zapisane wcześniej na określone okno zachowuje termin po aktualizacji Updatera. Przed startem możesz je anulować albo wybrać **Aktualizuj wszystko**, aby od razu rozpocząć sprawdzanie.

Po ręcznym starcie panel pokazuje sprawdzanie konfiguracji i tworzenie kopii. Instalacja zaczyna się po jej weryfikacji. Jeśli anulujesz ręczne zlecenie przed rozpoczęciem sesji, jego wynik pozostanie w Przeglądzie i Logach.

## Kopie i odzyskiwanie

Natywne ustawienia kopii Core muszą już zawierać hasło i lokalizację. Updater przekazuje hasło Supervisorowi wyłącznie w pamięci. Przed aktualizacją potwierdza pełną kopię z szyfrowaniem, niezerowym rozmiarem i własnym znacznikiem. Nie ujawnia kluczy w panelu, logach i eksportach. Retencja wymaga wpisu w bazie oraz zgodnego znacznika z archiwum. Kopie związane z błędami są zachowywane.

Po zatrzymaniu sesji sprawdź **Historię** i **Kopie zapasowe**, aby odnaleźć zweryfikowane archiwum. Przed przywróceniem oceń przyczynę awarii. Użyj **Ustawienia → System → Kopie zapasowe**, wybierz wskazane archiwum i przywróć tylko potrzebne elementy z zestawem awaryjnym. Gdy Home Assistant nie działa, uruchom sprawne HAOS i przywróć kopię podczas konfiguracji startowej. Kopia HA jest kopią logiczną. Odzyskiwanie całej maszyny wirtualnej wymaga kopii z hypervisora. Pełne automatyczne przywracanie jest wyłączone. Przywracanie może przerwać działanie urządzeń, a wcześniejsza wersja może nie obsłużyć nowszych danych.

## Uprawnienia i prywatność

- `hassio_api` i minimalna odpowiednia rola `manager` pozwalają sprawdzać stan, śledzić zadania, zarządzać kopiami i aktualizacjami Core, OS i aplikacji. Rola `backup` nie zapewnia aktualizacji.
- `homeassistant_api` pozwala czytać konfigurację i encje, wybierać powiadomienia, wywołać `update.install` i użyć istniejącej konfiguracji kopii.
- Ingress przyjmuje ruch tylko od Supervisora i udostępnia panel administratorom. Nie są wymagane porty hosta, gniazdo Dockera, montowania systemu hosta ani wyłączanie ochrony. Odczyt metadanych publicznych repozytoriów GitHub odbywa się bez tokenu instalacji i identyfikatorów urządzeń.

## Automatyzacje i stany

W Ustawieniach znajdziesz dwa niezależne przełączniki. **Udostępnij stany w Home Assistant** publikuje dziesięć tymczasowych stanów REST z prefiksem `sensor.home_assistant_updater_`. Pojawiają się ponownie po restarcie Core. Ścieżka używa dokumentowanego API stanów i nie dodaje urządzenia do rejestru encji.

Po włączeniu **Zezwól na polecenia z automatyzacji** dodaj akcję [Zapisz dane na stdin aplikacji](https://www.home-assistant.io/actions/hassio.app_stdin/), wybierz Updater i podaj obiekt, np. `{"command":"scan"}`. Dostępne polecenia to `scan`, `backup`, `apply`, `pause` i `resume`. Starszy Core nazywa akcję `hassio.addon_stdin`. Do poleceń z automatyzacji stosowane są te same wymagania okna i kopii.

## FAQ

**Brak aktualizacji?** Sprawdź natywną zakładkę aktualizacji, logi, okno i datę wykrycia. Dostawca może być chwilowo niedostępny albo typ wydania nie został rozpoznany.

**Nieudana kopia?** Upewnij się, że lokalizacja jest dostępna i ręczna szyfrowana kopia Home Assistant przebiega poprawnie. Wznów po sprawdzeniu przyczyny.

**Po restarcie praca nie rusza?** Poczekaj na gotowość Core i Supervisora. Stan w SQLite przeżywa restart dodatku i VM. Przy braku potwierdzenia nieudany etap wstrzymuje kolejkę.

**Czy zmieni ustawienia Supervisora?** Natywny przełącznik należy do Home Assistant. Wykluczenie w Updaterze nie blokuje natywnego mechanizmu.

**Dlaczego aktualizacja jest ręczna?** Encja nie ma akcji instalacji lub źródło nie zostało rozpoznane jako oprogramowanie albo firmware. Użyj metody dostarczonej przez dany komponent.

Źródła [API Supervisora](https://contributors.home-assistant.io/apps/supervisor-api/), [encje update](https://www.home-assistant.io/integrations/update/), [Marketplace](https://www.home-assistant.io/integrations/marketplace/) i [kopie HAOS](https://www.home-assistant.io/common-tasks/os/#backup).
