# RedHero

Aplikacja webowa dla honorowych dawców krwi. Dawca prowadzi w niej dziennik donacji,
a aplikacja liczy za niego to, co zwykle liczy się ręcznie z kartki z RCKiK:

- ile krwi pełnej oddał łącznie (osocze, płytki i krwinki są przeliczane według przepisów),
- ile brakuje do kolejnego progu odznaki Zasłużonego Honorowego Dawcy Krwi,
- kiedy najwcześniej może oddać każdy rodzaj donacji (minimalne odstępy i limity roczne).

Wszystkie wartości medyczne mają źródło w obowiązujących przepisach: [docs/domain-rules.md](docs/domain-rules.md).
Aplikacja tylko informuje. O dopuszczeniu do donacji zawsze decyduje lekarz w RCKiK.

Tablica Scrum: https://github.com/orgs/redhero-team/projects/1

## Uruchomienie

Wymagany jest tylko [Docker Desktop](https://www.docker.com/products/docker-desktop/) (bez lokalnego Pythona i Postgresa) oraz Git.

```bash
git clone https://github.com/redhero-team/redhero-app.git
cd redhero-app
cp .env.example .env                                   # jednorazowo: lokalna konfiguracja
docker compose up --build                              # baza + aplikacja, migracje uruchamiają się same
```

Aplikacja działa pod adresem http://localhost:8000.

W drugim oknie terminala załóż konta testowe:

```bash
docker compose exec web python manage.py seed_demo
```

Aplikację zatrzymasz przez `Ctrl+C` albo `docker compose stop`. Dane w bazie zostają między uruchomieniami.
Żeby zacząć od pustej bazy: `docker compose down -v`.

## Konta testowe

Zakłada je komenda `seed_demo`. Hasła są jawne, bo to konta **wyłącznie do testów**:
komenda odmawia działania, gdy `DJANGO_DEBUG=False`. Każde uruchomienie przywraca konta i ich dane do stanu początkowego.

| Rola | E-mail | Hasło | Co pokazuje |
|---|---|---|---|
| Dawca (USER) | `dawczyni@example.com` | `Dawczyni-Demo-2026` | 20 donacji różnych rodzajów (także sprzed zmiany przepisów 27.08.2024), osiągnięty próg ZHDK III, wykorzystany limit roczny krwi pełnej |
| Dawca (USER) | `dawca@example.com` | `Dawca-Demo-2026` | kilka donacji krwi pełnej, inne progi i limity dla mężczyzn, najbliższy termin za kilkanaście dni |
| Administrator (ADMIN) | `admin@example.com` | `Admin-Demo-2026` | panel administratora ze statystykami i pytaniami dawców, zarządzanie danymi w `/admin/` |

Rolę dowolnemu kontu nadaje komenda:

```bash
docker compose exec web python manage.py set_role adres@example.com ADMIN   # albo USER
```

## Funkcje

| Rola | Co może |
|---|---|
| Gość | rejestracja, logowanie, kalkulator przelicznika i terminów (tryb „co jeśli”), FAQ i pytanie mailowe |
| Dawca (USER) | to co gość oraz: panel z sumą krwi, postępem do odznaki i najbliższym terminem; dziennik donacji z dodawaniem, edycją i usuwaniem; ostrzeżenia o zbyt krótkim odstępie i przekroczonym limicie rocznym; terminy wyliczone z własnego dziennika |
| Administrator (ADMIN) | panel ze statystykami i nowymi pytaniami dawców; w `/admin/` zarządzanie rodzajami donacji, macierzą odstępów, placówkami, FAQ, pytaniami i donacjami. Zwykły dawca dostaje 403 |

Pytania z formularza FAQ zapisują się w bazie i idą e-mailem na `REDHERO_CONTACT_EMAIL`.
Lokalnie nie ma serwera pocztowego: treść e-maila widać w `docker compose logs web`.

## Testy i lint

```bash
docker compose run --rm web pytest              # testy + raport pokrycia (próg 60%)
docker compose run --rm web ruff check .        # linter
docker compose run --rm web ruff format .       # automatyczne formatowanie
```

Te same kroki uruchamia GitHub Actions przy każdym PR (`.github/workflows/ci.yml`).
PR z błędem lintera, brakującą migracją albo nieprzechodzącym testem nie może zostać zmergowany.

## Stos technologiczny

Python 3.12, Django 5.2, PostgreSQL 16, Bootstrap 5, pytest, ruff, Docker.
Uzasadnienie wyboru: [ADR-001](docs/architecture/ADR-001-stos-technologiczny.md).

## Struktura projektu (architektura warstwowa, W6)

```
config/                 ustawienia Django, główne URL-e
redhero/
  presentation/         widoki, formularze, szablony, URL-e   → obsługa HTTP
  services/             logika biznesowa                      → bez request i szablonów
  data/                 modele, migracje, komendy             → dostęp do bazy
tests/                  testy jednostkowe i integracyjne
docs/                   dokumentacja (zasady domenowe, ADR, Scrum)
```

Zasada: widok wywołuje serwis, a serwis korzysta z modeli. Nigdy odwrotnie.

| Serwis | Odpowiada za |
|---|---|
| `services/accounts.py`, `auth.py`, `roles.py` | rejestracja, logowanie e-mailem, role USER i ADMIN |
| `services/donations.py` | dziennik donacji, minimalne odstępy, najbliższe terminy |
| `services/equivalent.py` | przeliczanie składników na krew pełną |
| `services/limits.py` | roczne limity donacji |
| `services/dashboard.py` | panel dawcy: suma, progi odznak, terminy |
| `services/faq.py` | FAQ i pytania dawców |
| `services/stats.py` | statystyki panelu administratora |
| `services/demo.py` | konta testowe (`seed_demo`) |

## Konfiguracja

Wszystko, co zależy od środowiska, jest w `.env` (wzór z opisami: [.env.example](.env.example)). Plik `.env` nie trafia do repozytorium.
Na produkcji trzeba ustawić co najmniej `DJANGO_DEBUG=False`, własny `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` i hasło do bazy.
Hasła użytkowników są przechowywane wyłącznie jako skrót Argon2.

## Zespół

Role Scrum: [docs/scrum/roles-and-responsibilities.md](docs/scrum/roles-and-responsibilities.md).
Każda osoba dopisuje się sama.

| Osoba | GitHub | Rola w Scrum |
|---|---|---|
| Filip | [Qurin3](https://github.com/Qurin3) | Developer |
| _do uzupełnienia_ | | Product Owner i Scrum Master |
| _do uzupełnienia_ | | Developer |
| _do uzupełnienia_ | | Developer |
| _do uzupełnienia_ | | Interesariusz / klient (symulacja roli) |
