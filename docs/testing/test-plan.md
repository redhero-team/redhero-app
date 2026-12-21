# Plan testowania aplikacji — RedHero

Powiązane zadanie: [#25](https://github.com/redhero-team/redhero-app/issues/25)  


## 1. Cel

Celem testowania jest sprawdzenie, czy RedHero umożliwia bezpieczne zarządzanie kontem i dziennikiem donacji, poprawnie waliduje dane oraz ogranicza dostęp do danych zgodnie z rolą użytkownika. Plan wspiera wymagania W3 (CRUD), W4 (uwierzytelnianie i role), W5 (walidacja), W7 (testy i pokrycie kodu), W9 (uruchomienie) i W10 (bezpieczeństwo) opisane w ADR-001.

Plan określa zarówno przypadki istniejące w kodzie testów, jak i dodatkowe przypadki do wykonania. Nie jest raportem z wykonania testów. Wyniki należy uzupełnić po faktycznym uruchomieniu.

## 2. Zakres i strategia

| Rodzaj testu | Cel | Narzędzie / sposób |
|---|---|---|
| Jednostkowe | Sprawdzenie pojedynczych funkcji, np. obliczania wieku, reguł ról i odstępów | pytest; logika z `redhero/services/` |
| Integracyjne | Współpraca widoków, formularzy, serwisów i bazy | pytest-django, klient HTTP Django, testowa baza PostgreSQL |
| Modeli i integralności | Walidacja modeli, klucze obce, ograniczenia SQL, dane początkowe | pytest-django, ORM i PostgreSQL |
| Manualne / akceptacyjne | Ocena przebiegu działania interfejsu w przeglądarce | Lokalna aplikacja Docker, przeglądarka, scenariusze z sekcji 5 |
| Regresyjne | Sprawdzenie, czy nowe zmiany nie zepsuły istniejących funkcji | Cały zestaw pytest przy każdym PR oraz po merge do `main` |

Testy jednostkowe mają w miarę możliwości izolować logikę. Testy serwisów korzystające z ORM i bazy sprawdzają także integrację z warstwą danych. Priorytet mają logowanie, uprawnienia, izolacja donacji i integralność danych, a następnie poprawność funkcji użytkowych oraz interfejsu.

Nie zakłada się osobnego frameworka E2E ani testów obciążeniowych w aktualnym repozytorium. Kalkulator, FAQ i pełny dashboard dawcy wymagają dodatkowych testów po implementacji.

## 3. Środowisko testowe i uruchomienie

- Python 3.12, Django 5.2, PostgreSQL 16, Docker Compose.
- `pytest`, `pytest-django`, `pytest-cov` oraz Ruff (kontrola i formatowanie kodu).
- Testy umieszczone w `tests/`; konfiguracja w `pyproject.toml`.
- Dane testowe tworzone przez fixtures i migracje, bez rzeczywistych danych osobowych lub medycznych.
- Testy korzystające z bazy wykorzystują osobną bazę testową zarządzaną przez pytest-django. Weryfikacja manualna odbywa się w środowisku lokalnym, nie produkcyjnym.

Z katalogu głównego repozytorium, po uruchomieniu Docker Desktop, przygotować lokalną konfigurację (tylko jeśli `.env` nie istnieje):

```powershell
Copy-Item .env.example .env
```

W systemach z powłoką Bash odpowiednikiem jest `cp .env.example .env`. Nie dodawać `.env` do repozytorium.

Uruchomić aplikację:

```bash
docker compose up --build
```

Otworzyć `http://localhost:8000`. W drugim terminalu, z katalogu repozytorium, uruchomić:

```bash
# Pełny zestaw testów i raport pokrycia
docker compose run --rm web pytest

# Przykład wybranej grupy testów (próg globalny wyłączony tylko dla tego przebiegu)
docker compose run --rm web pytest tests/test_donation_journal.py --cov-fail-under=0

# Kontrole zgodne z CI
docker compose run --rm web ruff check .
docker compose run --rm web ruff format --check .
docker compose run --rm web python manage.py makemigrations --check --dry-run
```

Do testów manualnych panelu administratora można utworzyć lokalnego superużytkownika poleceniem `docker compose exec web python manage.py createsuperuser`. Do weryfikacji zwykłej roli ADMIN utworzyć osobnego dawcę i nadać mu rolę przez `docker compose exec web python manage.py set_role <email> ADMIN` (zastąpić `<email>` adresem fikcyjnego konta). Roli ADMIN nie należy utożsamiać z pełnymi uprawnieniami superużytkownika.

Pełny przebieg pytest mierzy pokrycie pakietu `redhero` z pominięciem migracji. Próg projektu wynosi 60% i jest wymuszany przez konfigurację `pyproject.toml`. Próg nie jest dowodem poprawności wszystkich ścieżek biznesowych. Do zatrzymania środowiska użyć `docker compose down` (bez `-v`, jeżeli dane lokalne mają zostać zachowane).

## 4. Istniejące testy automatyczne

Poniższa tabela wskazuje przykładowe scenariusze, dla których istnieją testy w repozytorium. Status „w kodzie” oznacza obecność testu, nie jego pomyślne wykonanie.

| ID | Obszar i dane/czynność | Oczekiwany rezultat | Plik testu | Priorytet |
|---|---|---|---|---|
| U-01 | Utworzenie konta z e-mailem i hasłem | E-mail identyfikuje użytkownika; hasło nie jest zapisane jawnie | `test_user_model.py` | High |
| U-02 | Utworzenie konta bez e-maila | Błąd walidacji w menedżerze modelu | `test_user_model.py` | High |
| U-03 | Poprawna data urodzenia, wiek poniżej 18 lat, data przyszła lub nierealistyczna | Poprawna data zaakceptowana, niepoprawne odrzucone | `test_registration.py` | High |
| U-04 | Sprawdzenie zajętości e-maila z inną wielkością liter | Adres uznany za istniejący | `test_registration.py` | High |
| U-05 | Logowanie z e-mailem zapisanym inną wielkością liter | Konto odnalezione przy poprawnym haśle | `test_login.py` | High |
| U-06 | Błędne hasło, nieznane lub nieaktywne konto | Brak uwierzytelnienia | `test_login.py` | High |
| U-07 | Pierwsza donacja / zbyt krótki / prawidłowy odstęp tego samego rodzaju | Brak ostrzeżenia dla pierwszej i prawidłowej; ostrzeżenie przy zbyt krótkim odstępie | `test_donation_create.py` | High |
| U-08 | Próba edycji lub usunięcia obcej donacji w serwisie | Operacja odrzucona, rekord pozostaje | `test_donation_journal.py` | High |
| U-09 | Zmiana roli ADMIN na USER | Poprzednia rola usunięta, `is_staff=False` dla zwykłego użytkownika | `test_roles.py` | High |
| U-10 | Podsumowanie admina z danymi i bez danych | Poprawne liczniki, sumy objętości i stan pusty | `test_roles.py` | Medium |
| I-01 | GET strony głównej | Strona renderuje się poprawnie | `test_home_view.py` | Medium |
| I-02 | Poprawna rejestracja dawcy | Konto powstaje, użytkownik zostaje zalogowany | `test_registration.py` | High |
| I-03 | Powtórny e-mail lub niepoprawne pola rejestracji | Brak nowego konta, czytelne błędy przy polach | `test_registration.py` | High |
| I-04 | Poprawne logowanie / nieprawidłowe dane | Przejście do panelu lub ogólny komunikat o błędzie | `test_login.py` | High |
| I-05 | Gość otwiera stronę chronioną | Przekierowanie do logowania | `test_login.py`, `test_donation_create.py`, `test_donation_journal.py` | High |
| I-06 | Logowanie z zewnętrznym adresem `next` | Brak przekierowania na zewnętrzną stronę | `test_login.py` | High |
| I-07 | Wylogowanie przez GET/POST | GET nie wylogowuje; po poprawnym POST strony dawcy są niedostępne bez logowania | `test_login.py` | High |
| I-08 | Dodanie poprawnej donacji przez formularz | Donacja zapisana dla bieżącego użytkownika; przekierowanie do dziennika | `test_donation_create.py` | High |
| I-09 | Podstawienie ID innego właściciela podczas dodawania | Donacja należy do zalogowanego dawcy, nie do wskazanej osoby | `test_donation_create.py` | High |
| I-10 | Data przyszła, objętość 0/ujemna/poza zakresem, brak miejsca lub rodzaju | Brak zapisu; komunikat przy właściwym polu | `test_donation_create.py` | High |
| I-11 | Poprawna donacja z krótkim odstępem od poprzedniej tego samego rodzaju | Zapis następuje, aplikacja pokazuje ostrzeżenie | `test_donation_create.py` | High |
| I-12 | Dziennik użytkownika z danymi innego dawcy | Widoczne tylko własne donacje, od najnowszej | `test_donation_journal.py` | High |
| I-13 | Pusty dziennik oraz więcej niż 20 wpisów | Stan pusty z linkiem do dodania; poprawna paginacja po 20 wpisów | `test_donation_journal.py` | Medium |
| I-14 | Edycja własnej donacji z poprawnymi danymi / błędem | Poprawna zmiana zapisana; błędna odrzucona | `test_donation_journal.py` | High |
| I-15 | Próba edycji lub usunięcia obcej donacji przez URL | HTTP 404; brak zmiany rekordu | `test_donation_journal.py` | High |
| I-16 | GET strony usuwania, a następnie POST dla własnej donacji | Najpierw potwierdzenie bez usunięcia; POST usuwa rekord | `test_donation_journal.py` | High |
| I-17 | Dawca otwiera dashboard administratora | HTTP 403, link admina niewidoczny w menu dawcy | `test_roles.py` | High |
| I-18 | Administrator otwiera dashboard i formularz dodania placówki | Dostęp do panelu i formularza; brak uprawnienia do dodawania kont | `test_roles.py` | High |
| D-01 | Usunięcie użytkownika z donacjami | Jego donacje usunięte przez CASCADE | `test_donation_models.py` | High |
| D-02 | Próba usunięcia używanego rodzaju donacji | Operacja odrzucona przez PROTECT | `test_donation_models.py` | High |
| D-03 | Zapis donacji bez placówki i tekstu miejsca z pominięciem formularza | Baza odrzuca zapis | `test_donation_models.py` | High |
| D-04 | Niespójne wartości min./typ./maks. rodzaju donacji | Ograniczenie bazy odrzuca zapis | `test_donation_models.py` | High |
| D-05 | Wykonanie migracji na pustej bazie | Istnieją dane słownikowe i grupy USER/ADMIN z odpowiednimi uprawnieniami | `test_donation_models.py`, `test_roles.py` | High |

Ścieżki w kolumnie „Plik testu” odnoszą się do katalogu [`tests/`](../../tests/). Tabela grupuje przypadki, nie jest liczbą zebranych testów pytest (część testów jest parametryzowana).

## 5. Scenariusze manualne / akceptacyjne

Poniższe przypadki są przeznaczone do wykonania w przeglądarce; status początkowy każdego z nich to **Not run**. Korzystać wyłącznie z fikcyjnych kont.

| ID | Warunki i kroki | Oczekiwany rezultat | Priorytet |
|---|---|---|---|
| M-01 | Gość → Rejestracja → poprawne dane pełnoletniego fikcyjnego dawcy → Wyślij | Konto powstaje; przekierowanie do panelu z powitaniem | High |
| M-02 | Rejestracja: niezgodne hasła, istniejący e-mail lub data urodzenia z przyszłości | Brak nowego konta; błędy przy właściwych polach | High |
| M-03 | Poprawne logowanie, następnie wylogowanie i próba otwarcia `/panel/` | Dostęp po zalogowaniu; po wylogowaniu przekierowanie do logowania | High |
| M-04 | Zalogowany dawca wybiera aktywny rodzaj, poprawną datę, objętość i placówkę | Podpowiedź typowej objętości; po zapisie wpis widoczny w dzienniku | High |
| M-05 | W formularzu donacji usunąć placówkę i wpisać własne miejsce; następnie powtórzyć bez żadnego miejsca | Pierwsza donacja zapisana; drugi formularz odrzucony | High |
| M-06 | W dzienniku edytować uwagi do własnej donacji, a potem usunąć ją po potwierdzeniu | Zmiany widoczne w dzienniku; usunięty wpis znika | High |
| M-07 | Zalogować się na dwa różne konta; sprawdzić dzienniki, następnie użyć URL edycji donacji drugiego konta | Brak cudzych wpisów; próba edycji zwraca 404 | High |
| M-08 | Dawca otwiera `/panel-admina/`; następnie zalogować się jako ADMIN i otworzyć tę samą stronę | Dawca otrzymuje 403; administrator widzi podsumowanie i link do zarządzania danymi | High |
| M-09 | Utworzyć donację, zrestartować aplikację przez `docker compose down` oraz `docker compose up` bez usuwania wolumenu | Donacja pozostaje w historii (trwałość danych) | High |
| M-10 | Otworzyć główne ekrany na małym i dużym ekranie (np. 375 i 1280 px) | Menu, pola i przyciski pozostają użyteczne; komunikaty nie są ucięte | Medium |
| M-11 | Administrator dezaktywuje placówkę używaną w historii; dawca otwiera formularz nowej donacji i edycji istniejącego wpisu | Placówka niedostępna przy nowym wpisie, zachowana w historii i przy edycji istniejącej donacji | Medium |

## 6. Dodatkowe przypadki i funkcjonalności planowane

Przypadki z tej sekcji są propozycją rozszerzenia testów; nie należy ich traktować jako już zaimplementowanych ani zaliczonych.

| ID | Przypadek | Oczekiwany rezultat | Warunek / priorytet |
|---|---|---|---|
| P-01 | Usunięcie placówki przypisanej do istniejącej donacji | ORM odrzuca usunięcie; donacja i placówka pozostają | Dodatkowy test modelu / High |
| P-02 | Bezpośredni zapis objętości 0 z pominięciem formularza | CHECK w bazie odrzuca zapis | Dodatkowy test integralności / High |
| P-03 | Żądanie POST do operacji zmieniającej dane bez tokenu CSRF (klient z wymuszonym CSRF) | HTTP 403, brak zmiany stanu | Dodatkowy test integracyjny / High |
| P-04 | Dashboard dawcy z historią oraz nowy dawca bez donacji | Suma ekwiwalentu, postęp do odznaki i termin zgodne z historią i zatwierdzonymi regułami; sensowny stan pusty | #40, zależność od #42 / High |
| P-05 | Przeliczanie donacji różnych rodzajów na ekwiwalent krwi pełnej | Wyniki zgodne z zatwierdzonymi przelicznikami, bez rozbieżności z dashboardem | #41, zależność od #42 / High |
| P-06 | Wyliczenie terminu dla różnych rodzajów donacji i wartości granicznych | Termin zgodny z zatwierdzonymi zasadami odstępów | #40/#42 / High |
| P-07 | Próg odznaki: wartość poniżej, równa i powyżej progu właściwego dla dawcy | Poprawne wskazanie osiągniętej/następnej odznaki lub stanu po ostatnim progu | #40/#42 / High |
| P-08 | FAQ i formularz pytania: prawidłowy/nieprawidłowy e-mail, pusta i prawidłowa treść | Walidacja błędów; poprawne pytanie trafia do testowego backendu pocztowego Django, bez rzeczywistej wysyłki | #39 / Medium |

Parametry medyczne obecne w migracji `0003` są wstępne. Oczekiwane wartości liczbowe w P-04–P-07 należy ustalić na podstawie rezultatów [#42](https://github.com/redhero-team/redhero-app/issues/42) i dopiero wtedy utrwalić w testach. Testy powinny sprawdzać wynik na podstawie niezależnie przygotowanych danych oczekiwanych, a nie tylko powtarzać algorytm produkcyjny.

## 7. Automatyzacja i kryteria akceptacji

Pipeline [CI](../../.github/workflows/ci.yml) jest uruchamiany dla Pull Requestów i pushów do `main`. Wykonuje instalację zależności, kontrolę Ruff, kontrolę formatowania, kontrolę brakujących migracji oraz pytest z raportem pokrycia. Wykorzystuje PostgreSQL 16 jako usługę testową.

Kryteria zakończenia testowania zmiany (odpowiednio do zakresu zadania):

- Wszystkie wymagane testy automatyczne przechodzą; pokrycie pakietu `redhero` wynosi co najmniej 60% w pełnym przebiegu.
- Ruff i kontrola migracji nie zgłaszają błędów.
- Wykonano adekwatne scenariusze manualne; brak błędów blokujących funkcjonalność, integralność lub dostęp do danych.
- Zmiany przeszły przegląd innego członka zespołu, a wyniki i ewentualne ograniczenia są udokumentowane zgodnie z [Definition of Done](../scrum/definition-of-done.md).

Dla funkcji planowanych należy dodać testy przed uznaniem ich za ukończone. Nie można uznać testów za zaliczone jedynie na podstawie obecności plików lub przekroczenia progu pokrycia.

## 8. Raportowanie wyników i błędów

Dla każdej sesji testowej odnotować: datę, osobę wykonującą, SHA testowanej wersji/branch, środowisko, polecenia, liczbę testów, wynik pokrycia oraz link do przebiegu GitHub Actions, jeśli dotyczy. Używać statusów `Pass`, `Fail`, `Blocked`, `Not run`.

Przykładowy szablon raportu (do uzupełnienia po rzeczywistym wykonaniu):

| ID przypadku | Wynik | Obserwacja / dowód | Issue błędu |
|---|---|---|---|
| M-01 | Not run | — | — |
| M-07 | Not run | — | — |
| M-09 | Not run | — | — |

W PR opisać sposób sprawdzenia zmiany i link do wyników CI. Błędy zgłaszać w GitHub Issues z wykorzystaniem [szablonu Bug](../../.github/ISSUE_TEMPLATE/bug.md): podać wersję, środowisko, kroki odtworzenia, wynik oczekiwany i rzeczywisty, istotność oraz opcjonalny zrzut lub log bez danych wrażliwych. Po poprawce powtórzyć scenariusz i odpowiedni zestaw regresyjny. Nie zmieniać statusu zadania na Done przed spełnieniem zespołowych kryteriów ukończenia.

## 9. Źródła w repozytorium

- [README — uruchomienie i testy](../../README.md), [ADR-001](../architecture/ADR-001-stos-technologiczny.md), [model danych](../architecture/data-model.md) (zadanie #24).
- [Testy](../../tests/), [konfiguracja pytest i Ruff](../../pyproject.toml), [CI](../../.github/workflows/ci.yml), [Docker Compose](../../docker-compose.yml).
- [Modele](../../redhero/data/models.py), [formularze](../../redhero/presentation/forms.py), [widoki](../../redhero/presentation/views.py), [serwisy](../../redhero/services/).
- [Zasady współpracy](../scrum/working-agreement.md), [Definition of Done](../scrum/definition-of-done.md).
