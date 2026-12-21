# Zasady domenowe: odstępy, przeliczniki, odznaki

Wynik zadania #42 „Weryfikacja wartości medycznych”. Każda wartość ma źródło w obowiązującym prawie.
Stan prawny sprawdzony 2026-12-19.

## Źródła

| Skrót | Akt | Co z niego bierzemy |
|---|---|---|
| **[U]** | Ustawa z 22 sierpnia 1997 r. o publicznej służbie krwi, tekst jedn. [Dz.U. 2024 poz. 281](https://api.sejm.gov.pl/eli/acts/DU/2024/281/text.html), zm. poz. 1229 | progi odznak (art. 6–7) |
| **[R-odstępy]** | Rozporządzenie MZ z 11 września 2017 r. w sprawie warunków pobierania krwi od kandydatów na dawców krwi i dawców krwi, tekst jedn. [Dz.U. 2025 poz. 756](https://api.sejm.gov.pl/eli/acts/DU/2025/756/text.pdf), załącznik nr 3 | odstępy, limity roczne, objętości |
| **[R-przelicznik]** | Rozporządzenie MZ z 22 listopada 2024 r. w sprawie ilości oddanych składników krwi odpowiadającej litrowi oddanej krwi, [Dz.U. 2024 poz. 1738](https://eli.gov.pl/eli/DU/2024/1738/ogl/pol/pdf) | przeliczniki na krew pełną |

> Aplikacja tylko **informuje**. O dopuszczeniu do donacji zawsze decyduje lekarz w RCKiK, który może ustalić inne odstępy (§ 6 i zał. 3 cz. II.C [R-odstępy]). Ten dopisek ma być widoczny w UI kalkulatorów.

---

## 1. Progi odznak „Zasłużony Honorowy Dawca Krwi” [U art. 6 ust. 3–5, art. 7 ust. 1]

Liczy się krew pełna **lub równoważna ilość składników** (przeliczona wg sekcji 2), oddana w dowolnym okresie.

| Odznaka | Kobiety | Mężczyźni |
|---|---|---|
| ZHDK III stopnia (brązowa) | 5 000 ml | 6 000 ml |
| ZHDK II stopnia (srebrna) | 10 000 ml | 12 000 ml |
| ZHDK I stopnia (złota) | 15 000 ml | 18 000 ml |
| „Honorowy Dawca Krwi – Zasłużony dla Zdrowia Narodu” | 20 000 ml | 20 000 ml |

Odznaki ZHDK wydaje PCK na podstawie danych z RCKiK. Tytuł „Zasłużony dla Zdrowia Narodu” nadaje minister zdrowia na wniosek, a próg 20 l jest tylko warunkiem koniecznym („mogą być nadawane”). Aplikacja pokazuje więc „osiągnięto próg”, a nie „masz odznakę”.

✅ Wartości w `model-danych.md` były poprawne.

---

## 2. Przeliczanie składników na krew pełną [R-przelicznik, załącznik]

Ekwiwalent **nie jest stały dla rodzaju donacji**. Zależy od ilości oddanego składnika, a płytki i granulocyty liczy się w **dawkach terapeutycznych**, nie w ml.

| Składnik | Ilość oddana | = krew pełna |
|---|---|---|
| Krew pełna | faktyczna objętość | 1:1 |
| Osocze (ml) | 150–600 | 200 ml |
| | > 600 | 250 ml |
| Krwinki płytkowe (dawki terapeutyczne) | 0,5–1 | 500 ml |
| | > 1 | 1 000 ml |
| Osocze + krwinki płytkowe | osocze 150–300 ml i płytki 0,5–1 dawki | 650 ml |
| | osocze > 300 ml i płytki > 1 dawki | 1 200 ml |
| Krwinki czerwone (ml) | 50–300 | 500 ml |
| | > 300 | 1 000 ml |
| Krwinki czerwone + krwinki płytkowe | KKCz ≥ 200 ml i płytki > 0,5 dawki | 1 000 ml |
| Krwinki białe – granulocyty (dawki terapeutyczne) | 0,2–1 | 1 000 ml |
| | > 1 | 2 000 ml |

Uwagi z załącznika:
- Objętości są **bez płynów konserwujących i antykoagulantu**.
- 1 dawka terapeutyczna płytek to 2,4–3,0 × 10¹¹ płytek, 1 dawka granulocytów to 1 × 10¹⁰ granulocytów (z separatora).
- Przy niedokończonej donacji łączonej każdy składnik przelicza się osobno wg tabeli.
- Ilości poniżej dolnej granicy przedziału (np. osocze < 150 ml) nie mają w tabeli ekwiwalentu, więc liczymy je jako 0.

### 2a. Donacje sprzed 27 sierpnia 2024 r.

Tabelę stosuje się do składników oddanych **od 27.08.2024** (§ 2 [R-przelicznik]). Wcześniej obowiązywał art. 8 ustawy w brzmieniu sprzed nowelizacji (tekst jedn. Dz.U. 2024 poz. 281). Według niego 1 litrowi krwi odpowiadają:

| Składnik | = 1 l krwi | czyli za 1 donację/jednostkę |
|---|---|---|
| Osocze | 3 l osocza | 1/3 objętości osocza |
| Krwinki płytkowe (separator) | 2 donacje | 500 ml |
| Krwinki białe (separator) | 0,5 donacji | 2 000 ml |
| Krwinki czerwone (separator) | 2 jednostki | 500 ml za jednostkę |

⚠️ To, że zmianę wprowadziła nowelizacja poz. 1229 z datą graniczną 27.08.2024, wnioskujemy z § 2 rozporządzenia. Tekstu samej nowelizacji nie czytaliśmy.

❌ Wartości w `model-danych.md` i migracji 0003 (osocze 200, płytki 250, KKCz 450, granulocyty 500, każdy stały) **były błędne**. Płytki dają 500 albo 1 000 ml, nie 250.

---

## 3. Minimalne odstępy między donacjami [R-odstępy, zał. 3 cz. I]

Odstęp zależy od **pary: poprzednia donacja → obecna**, a nie tylko od rodzaju obecnej.
„Przy obliczaniu terminów uwzględnia się dzień pobrania”, więc po krwi pełnej z dnia D następna krew pełna jest możliwa od D + 56 dni.

Wiersz to donacja planowana, kolumna to ostatnia oddana. Skróty: KP = krew pełna, E1 = pojedyncza erytroafereza (1 j. KKCz, także łączona z osoczem lub płytkami), Pł = trombafereza (płytki), Os = plazmafereza (osocze), Pł+Os = trombafereza z plazmaferezą, E2 = podwójna erytroafereza, L = leukafereza (granulocyty).

| Planowana ↓ / poprzednia → | KP / E1 | Pł | Os | Pł+Os | E2 | L |
|---|---|---|---|---|---|---|
| **Krew pełna / E1** | 8 tyg. | 48 h | 48 h | 48 h | K 24 tyg. / M 16 tyg. | 8 tyg. |
| **E1 + osocze** | 8 tyg. | 48 h | 2 tyg. | 2 tyg. | K 24 / M 16 tyg. | 8 tyg. |
| **E1 + płytki** | 8 tyg. | 2 tyg. | 48 h | 2 tyg. | K 24 / M 16 tyg. | 8 tyg. |
| **E1 + osocze + płytki** | 8 tyg. | 2 tyg. | 2 tyg. | 2 tyg. | K 24 / M 16 tyg. | 8 tyg. |
| **Płytki** | 4 tyg. | 2 tyg. | 48 h | 2 tyg. | 4 tyg. | 4 tyg. |
| **Osocze** | 4 tyg. | 48 h | 2 tyg. | 2 tyg. | 4 tyg. | 4 tyg. |
| **Płytki + osocze** | 4 tyg. | 2 tyg. | 2 tyg. | 2 tyg. | 4 tyg. | 4 tyg. |
| **Podwójna erytroafereza** | 12 tyg. | 48 h | 48 h | 48 h | K 24 / M 16 tyg. | 12 tyg. |
| **Leukafereza** | 4 tyg. | 2 tyg. | 48 h | 2 tyg. | K 24 / M 16 tyg. | 8 tyg. |

(Kolumna „KP / E1” w oryginale obejmuje też E1 łączoną z innymi składnikami oraz nieudany zwrot krwi przy aferezie.)

Odstępy liczy się od **każdej** wcześniejszej donacji, nie tylko od ostatniej. Przykład z zał. 3 cz. II.A.4: przed krwią pełną po osoczu trzeba też sprawdzić, czy minęło 8 tygodni od ostatniej krwi pełnej. Najbliższy termin to więc maksimum po wszystkich wcześniejszych donacjach.

Leukafereza: lekarz może ustalić odstępy indywidualnie (cz. II.B.8).

❌ Stare wartości w migracji 0003 (osocze 14, płytki 28, KKCz 112, granulocyty 28 dni) były uproszczeniem, które nie zgadza się z tabelą (np. płytki po płytkach to 14 dni, nie 28).

---

## 4. Limity roczne i objętości [R-odstępy, zał. 3 cz. II]

| Reguła | Wartość | Źródło |
|---|---|---|
| Krew pełna: objętość jednej donacji | 450 ± 45 ml (405–495), masa ciała ≥ 50 kg | II.A.1 |
| Krew pełna: maks. donacji w 12 miesiącach | K 4, M 6 | II.A.3 |
| Erytroafereza 1 j. KKCz (także łączona): maks. w 12 mies. | K 4, M 6; łączna utrata krwinek czerwonych jak przy krwi pełnej | II.B.3–4 |
| Erytroafereza: krwinki czerwone w jednej donacji | maks. 400 ml (bez płynu konserwującego) | II.B.4 |
| Podwójna erytroafereza | masa ciała ≥ 70 kg, Hb ≥ 140 g/l | II.B.5, zał. 2 pkt 1.1–1.2 |
| Osocze (plazmafereza): maks. w 12 mies. | 33 donacje | II.B.2 |
| Osocze: jedna donacja | maks. 880 ml **z antykoagulantem** | II.B.2 |
| Wiek dawcy | 18–65 lat (17 lat i ponad 65 lat warunkowo) | zał. 2 pkt 1.1 |

---

## 5. Decyzje dla aplikacji (2026-12-19)

| # | Decyzja | Gdzie w kodzie |
|---|---|---|
| D1 | **7 rodzajów donacji:** krew pełna, osocze, płytki, płytki + osocze, krwinki czerwone 1 j., krwinki czerwone 2 j. (podwójna erytroafereza), granulocyty. Pomijamy rzadkie kombinacje pojedynczej erytroaferezy z osoczem lub płytkami. | migracja `0007_verified_medical_data` |
| D2 | **Odstępy jako tabela `DonationInterval`** (49 par poprzednia → następna, osobno dla K i M), edytowalna w panelu admina. 48 h liczymy jako 2 dni. | `DonationInterval`, `services/donations.binding_interval` |
| D3 | Najbliższy termin to **maksimum po ostatniej donacji każdego rodzaju**, nie tylko po ostatniej donacji. | `binding_interval` |
| D4 | Płeć nieznana (np. konto admina): przyjmujemy **dłuższy** odstęp. | `DonationInterval.min_days_for` |
| D5 | Aplikacja tylko **ostrzega**, nie blokuje zapisu donacji. | `interval_warning` |
| D6 | Płytki, płytki + osocze i granulocyty: formularz pyta o **liczbę dawek terapeutycznych**, a przelicznik działa według tabeli z sekcji 2. Przy płytkach z osoczem pole „objętość” oznacza **samo osocze**. Donacjom zapisanym przed #41 migracja wpisuje 1 dawkę. | `Donation.therapeutic_doses`, migracja `0008`, `services/equivalent.py` |
| D7 | Przelicznik **zależny od daty**: donacje sprzed 27.08.2024 liczymy według starego art. 8 ustawy (sekcja 2a). Płytki z osoczem sprzed tej daty: 500 ml za płytki + 1/3 objętości osocza. | `services/equivalent.py` |
| D8 | Zakresy objętości w formularzu służą do wyłapywania literówek. Normą prawną są tylko krew pełna 405–495 ml, KKCz ≤ 400 ml i osocze ≤ 880 ml. | migracja `0007` |
| D9 | ~~Limity roczne na razie nie są walidowane.~~ Zastąpione przez D12 (#62). | — |
| D10 | Płytki + osocze w kombinacji, której tabela nie opisuje (np. osocze 400 ml i 0,8 dawki): każdy składnik liczymy **osobno i sumujemy**, jak przy niedokończonej donacji łączonej. | `equivalent._platelets_plasma` |
| D11 | Płeć nieznana (np. konto admina): panel dawcy pokazuje postęp do **wyższych, męskich** progów odznak, tak jak przy odstępach (D4). Odznaki pokazujemy jako „osiągnięto próg”, bo nadaje je PCK. | `services/dashboard.badges_for` |
| D12 | Limity roczne (sekcja 4) są **wliczane do kalkulatora terminów** i dają **ostrzeżenie** przy zapisie (nie blokują). Krew pełna, krwinki czerwone 1 j. i podwójna erytroafereza mają **wspólny limit** K 4 / M 6 jednostek w 12 miesiącach, a podwójna erytroafereza liczy się jako 2 jednostki. Osocze: 33 donacje, liczymy tylko plazmaferezę (bez płytek z osoczem). Okno to 12 miesięcy wstecz: donacja z dnia X przestaje się liczyć w dniu X + 1 rok. Bez płci przyjmujemy niższy limit. ⚠️ Wspólny limit i liczenie podwójnej erytroaferezy jako 2 jednostek to nasza interpretacja zapisu o „łącznej utracie krwinek czerwonych” (II.B.3–4). | `services/limits.py` |
