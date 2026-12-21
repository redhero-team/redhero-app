# Model danych i relacje — RedHero

## 1\. Cel i zakres

Model danych RedHero umożliwia przechowywanie kont użytkowników, rejestrowanie historii donacji oraz zarządzanie słownikami rodzajów donacji i placówek. Dane są przechowywane w relacyjnej bazie PostgreSQL 16, a dostęp do nich zapewnia ORM Django. Główną encją biznesową jest `Donation`, dla której aplikacja realizuje operacje CRUD (tworzenie, odczyt, edycja i usuwanie).

Dokument opisuje cztery główne encje domenowe i sposób realizacji ról. Nie opisuje wszystkich technicznych tabel Django (np. sesji i historii migracji). Kalkulator, odznaki i pełny dashboard dawcy nie są jeszcze gotowe; ich docelowe reguły nie są częścią obecnego schematu.

## 2\. Diagram ERD

```mermaid
erDiagram
    USER ||--o{ DONATION : "posiada"
    DONATION_TYPE ||--o{ DONATION : "okresla rodzaj"
    FACILITY |o--o{ DONATION : "jest miejscem"
    USER }o--o{ AUTH_GROUP : "nalezy do"

    USER {
        bigint id PK
        varchar email UK
        varchar password
        varchar first_name
        varchar last_name
        date date_of_birth "NULL dozwolony"
        varchar sex "K, M lub pusty"
        boolean is_active
        boolean is_staff
        boolean is_superuser
        timestamp date_joined
        timestamp last_login "NULL dozwolony"
    }
    DONATION {
        bigint id PK
        bigint user_id FK
        bigint donation_type_id FK
        date donation_date
        integer volume_ml
        bigint facility_id FK "NULL dozwolony"
        varchar location_text
        text notes
        timestamp created_at
        timestamp updated_at
    }
    DONATION_TYPE {
        bigint id PK
        varchar code UK
        varchar name
        integer default_volume_ml
        integer min_volume_ml
        integer max_volume_ml
        integer whole_blood_equivalent_ml
        integer min_interval_days
        boolean is_active
    }
    FACILITY {
        bigint id PK
        varchar name
        varchar city
        varchar address
        boolean is_active
    }
    AUTH_GROUP {
        integer id PK
        varchar name UK
    }
```

**Legenda:** PK — klucz główny; FK — klucz obcy; UK — wartość unikalna. `||` oznacza dokładnie jeden, `|o` — zero lub jeden, a `o{` / `}o` — zero lub wiele. Relację użytkownik–grupa pokazano logicznie; fizycznie Django używa tabeli pośredniej. Diagram pomija techniczne relacje uprawnień Django dla czytelności; opisano je w sekcji 4.

## 3\. Encje i atrybuty

Typy podano zgodnie z deklaracjami Django. `blank=True` pozwala na pustą wartość przy walidacji formularza; nie jest równoznaczne z `NULL` w bazie. Domyślne klucze główne czterech encji to automatycznie nadawane `BigAutoField`.

### 3.1. User — użytkownik (`redhero_user`)

Model dziedziczy po `AbstractUser`, ale usuwa pole `username`. Identyfikatorem przy logowaniu jest e-mail.

|Pole|Typ Django|Ograniczenia / znaczenie|
|-|-|-|
|`id`|BigAutoField|PK, automatyczny identyfikator|
|`email`|EmailField(254)|Unikalny, wymagany; identyfikator logowania|
|`password`|CharField(128)|Zakodowany hash hasła, nie hasło jawne|
|`first_name`|CharField(150)|Pusty dopuszczalny w modelu; wymagany przy rejestracji dawcy|
|`last_name`|CharField(150)|Pusty dopuszczalny w modelu; wymagany przy rejestracji dawcy|
|`date_of_birth`|DateField|NULL/puste dozwolone w modelu; wymagane przy rejestracji dawcy|
|`sex`|CharField(1)|Wybór `K` lub `M`; pusty dopuszczalny w modelu, nie w rejestracji dawcy|
|`is_active`|BooleanField|Domyślnie `True`; aktywność konta|
|`is_staff`|BooleanField|Domyślnie `False`; dostęp do panelu Django zależnie od uprawnień|
|`is_superuser`|BooleanField|Domyślnie `False`; uprawnienia superużytkownika|
|`date_joined`|DateTimeField|Domyślnie bieżący czas; data utworzenia konta|
|`last_login`|DateTimeField|NULL/puste dozwolone; ostatnie logowanie|
|`groups`|ManyToManyField|Grupy Django, w tym role USER i ADMIN|
|`user_permissions`|ManyToManyField|Indywidualne uprawnienia Django|

Formularz rejestracji wymaga imienia, nazwiska, e-maila, daty urodzenia, płci i dwukrotnego wpisania hasła. Drugie hasło jest polem formularza, nie kolumną tabeli. Serwis sprawdza duplikaty e-maila bez rozróżniania wielkości liter i weryfikuje wiek (18–120 lat, bez dat przyszłych). Górna granica jest technicznym zabezpieczeniem przed literówkami, a nie kwalifikacją medyczną. Unikalność w bazie dotyczy wartości `email`; nie zadeklarowano osobnego ograniczenia unikalności bez rozróżniania wielkości liter. Hasła są hashowane z wykorzystaniem konfiguracji Django (Argon2 jako pierwszy algorytm).

### 3.2. Donation — donacja (`redhero_donation`)

Reprezentuje pojedynczy wpis w dzienniku dawcy.

|Pole|Typ Django|Ograniczenia / znaczenie|
|-|-|-|
|`id`|BigAutoField|PK|
|`user_id`|ForeignKey(User)|FK wymagany; właściciel donacji; CASCADE|
|`donation_type_id`|ForeignKey(DonationType)|FK wymagany; rodzaj donacji; PROTECT|
|`donation_date`|DateField|Wymagana data oddania krwi/składnika|
|`volume_ml`|PositiveIntegerField|Wymagana objętość w ml; większa od zera|
|`facility_id`|ForeignKey(Facility)|FK opcjonalny (NULL); PROTECT|
|`location_text`|CharField(200)|Inne miejsce oddania; może być puste, jeśli wskazano placówkę|
|`notes`|TextField|Opcjonalne uwagi|
|`created_at`|DateTimeField|Automatyczna data utworzenia (`auto_now_add`)|
|`updated_at`|DateTimeField|Automatyczna data zmiany (`auto_now`)|

Pola czasowe pochodzą z abstrakcyjnego `TimeStampedModel`, który nie tworzy osobnej tabeli. Właściwość `place` zwraca nazwę placówki lub tekst miejsca; nie jest dodatkową kolumną bazy.

### 3.3. DonationType — rodzaj donacji (`redhero_donationtype`)

Słownik konfigurowalnych parametrów donacji, zarządzany przez administratora.

|Pole|Typ Django|Ograniczenia / znaczenie|
|-|-|-|
|`id`|BigAutoField|PK|
|`code`|SlugField(50)|Unikalny kod rodzaju, np. `whole_blood`|
|`name`|CharField(100)|Nazwa rodzaju|
|`default_volume_ml`|PositiveIntegerField|Typowa objętość w ml|
|`min_volume_ml`|PositiveIntegerField|Minimalna objętość w ml|
|`max_volume_ml`|PositiveIntegerField|Maksymalna objętość w ml|
|`whole_blood_equivalent_ml`|PositiveIntegerField|Ekwiwalent krwi pełnej w ml za jedną donację danego rodzaju|
|`min_interval_days`|PositiveIntegerField|Minimalny odstęp w dniach do kolejnej donacji tego samego rodzaju|
|`is_active`|BooleanField|Domyślnie `True`; dostępność w formularzu|

Dane początkowe obejmują krew pełną, osocze, płytki krwi, krwinki czerwone i krwinki białe. Parametry medyczne w migracji `0003` są wstępne i wymagają potwierdzenia w zadaniu [#42](https://github.com/redhero-team/redhero-app/issues/42). Nie należy traktować ich jako zatwierdzonych zaleceń medycznych. Model nie przechowuje jeszcze macierzy odstępów między różnymi rodzajami donacji ani progów odznak.

### 3.4. Facility — placówka (`redhero_facility`)

Słownik miejsc, w których można zarejestrować oddanie krwi.

|Pole|Typ Django|Ograniczenia / znaczenie|
|-|-|-|
|`id`|BigAutoField|PK|
|`name`|CharField(200)|Nazwa placówki|
|`city`|CharField(100)|Miasto|
|`address`|CharField(200)|Opcjonalny adres|
|`is_active`|BooleanField|Domyślnie `True`; dostępność w formularzu|

Dezaktywowanie placówki nie usuwa jej z historii. Migracja `0003` dodaje przykładowe placówki. Połączenie nazwy i miasta nie ma odrębnego ograniczenia unikalności w modelu.

## 4\. Relacje i role

|Relacja|Krotność|Klucz obcy / implementacja|Skutek usunięcia|
|-|-|-|-|
|User → Donation|1 : 0..N|`Donation.user_id`, wymagany|CASCADE: usunięcie konta usuwa jego donacje przez ORM Django|
|DonationType → Donation|1 : 0..N|`Donation.donation_type_id`, wymagany|PROTECT: nie można usunąć używanego rodzaju przez ORM|
|Facility → Donation|0..1 : 0..N|`Donation.facility_id`, opcjonalny|PROTECT: nie można usunąć używanej placówki przez ORM|
|User ↔ Group|N : M|`User.groups`, tabela pośrednia Django|Usunięcie powiązania zmienia członkostwo, nie usuwa konta|
|Group ↔ Permission|N : M|Wbudowany mechanizm uprawnień Django|Uprawnienia przypisywane do grup|
|User ↔ Permission|N : M|`User.user_permissions`|Uprawnienia indywidualne|

Każda donacja należy do dokładnie jednego użytkownika i jednego rodzaju donacji. Wskazanie placówki jest opcjonalne, ale gdy jej brak, wymagany jest tekst miejsca. Wskazanie obu wartości nie jest zabronione; `place` preferuje placówkę.

Role `USER` i `ADMIN` są grupami Django tworzonymi przez migrację `0005`, a nie odrębnym polem `role`. Relacja bazodanowa pozwala na wiele grup, jednak `set_role()` wymienia członkostwo w grupach tych dwóch ról, nadając jedną z nich. Aktywny superużytkownik jest administratorem niezależnie od członkostwa. Rola ADMIN ma uprawnienia CRUD dla rodzajów i placówek, odczyt/edycję/usuwanie donacji oraz odczyt użytkowników. Rola MODERATOR nie jest zaimplementowana.

## 5\. Integralność danych i reguły biznesowe

|Reguła|Miejsce realizacji|
|-|-|
|Unikalny e-mail użytkownika i kod rodzaju donacji|Ograniczenia `unique=True` w modelach/bazie|
|`min_volume_ml ≤ default_volume_ml ≤ max_volume_ml`|`donation_type_volume_range` (CHECK w bazie)|
|Objętość donacji większa od 0|`donation_volume_positive` (CHECK w bazie)|
|Placówka albo niepusty tekst miejsca|`donation_facility_or_location` (CHECK w bazie); `Donation.clean()` dodatkowo odrzuca same białe znaki w tekście przy braku placówki|
|Data donacji nie może być z przyszłości|`Donation.clean()`|
|Objętość w zakresie danego rodzaju donacji|`Donation.clean()`|
|Właściciel donacji jest zalogowanym dawcą|`create_donation()`; pole użytkownika nie jest dostępne w formularzu|
|Dostęp dawcy wyłącznie do własnych donacji|Filtrowanie w `donations_for()` i kontrola w serwisach edycji/usuwania|
|Za krótki odstęp od poprzedniej donacji tego samego rodzaju|`interval_warning()` — ostrzeżenie, a nie blokada zapisu|
|Nowe donacje korzystają z aktywnych słowników|Querysety formularza; edycja zachowuje także aktualnie przypisany nieaktywny wpis|

Walidacja aplikacyjna i ograniczenia bazy pełnią różne funkcje. `clean()` nie uruchamia się automatycznie przy każdym `save()`; formularze i serwisy tworzenia/edycji donacji wywołują odpowiednią walidację, a ograniczenia SQL chronią wybrane reguły niezależnie od formularza.

## 6\. Indeksy, sortowanie i migracje

* `donation_user_date_idx` — indeks złożony na użytkowniku i dacie donacji, wspierający pobieranie historii dawcy.
* Dziennik domyślnie sortuje donacje malejąco według daty donacji, a następnie daty utworzenia. Rodzaje sortowane są według nazwy, placówki według miasta i nazwy.
* `0001_initial` — utworzenie własnego modelu User.
* `0002_donation_models` — utworzenie Donation, DonationType i Facility oraz relacji, indeksu i ograniczeń.
* `0003_seed_donation_types_and_facilities` — wstępne dane słownikowe.
* `0004_user_birth_date_and_sex` — dodanie daty urodzenia i płci.
* `0005_roles_groups` — utworzenie grup i nadanie uprawnień.

## 7\. Aktualizacja dokumentacji

Po zmianie modeli lub migracji należy zaktualizować diagram, tabele atrybutów oraz reguły integralności. Po weryfikacji wartości medycznych (#42) należy opisać faktycznie wdrożone reguły kalkulatorów (#40, #41), jeżeli zmienią schemat lub sposób interpretacji danych. Suma oddanej krwi, postęp do odznak i terminy nie są obecnie osobnymi encjami w modelu.

## 8\. Źródła w repozytorium

* [Modele Django](../../redhero/data/models.py), [konfiguracja aplikacji](../../redhero/data/apps.py), [migracje](../../redhero/data/migrations/).
* [Formularze](../../redhero/presentation/forms.py), [serwis kont](../../redhero/services/accounts.py), [serwis donacji](../../redhero/services/donations.py), [serwis ról](../../redhero/services/roles.py).
* [Ustawienia Django](../../config/settings.py), [ADR-001](ADR-001-stos-technologiczny.md), [plan testowania](../testing/test-plan.md) (zadanie #25).

