# olori-werkzeuge

Zwei kleine Python-Werkzeuge aus meiner eigenen Marke **OLORI** – ein Online-Shop für bestickte Spitzenstoffe (African Lace) aus Lustenau, der sich an Kundinnen in der afrikanischen Diaspora (UK/US) richtet. Beide Werkzeuge habe ich gebaut, um Entscheidungen mit Zahlen statt Bauchgefühl zu treffen und die wöchentliche Social-Media-Arbeit zu automatisieren.

Keine externen Pakete nötig (nur Python-Standardbibliothek, ab 3.9).

## 1. `simulation/` – Monte-Carlo-Simulation für Meta-Werbung

Frage dahinter: *Lohnt sich bezahlte Werbung auf Instagram/Facebook für einen Stoffladen, und welcher Weg zuerst?* Statt mit einer einzigen Schätzung zu rechnen, spielt das Skript 90 Tage Werbung 3.000-mal durch, jedes Mal mit zufällig gezogenen Kennzahlen aus realistischen Spannen (Dreiecksverteilung low/mid/high).

Kette pro Tag: Tagesbudget → Aufrufe (CPM) → Klicks (CTR) bzw. Chats → Bestellungen (Conversion) → verkaufte Längen (Einzelkauf 1–2 Längen oder Gruppenbestellung 3–10 Längen für Hochzeiten, „Aso-ebi“).

Eingebaut sind:
- **Sättigung:** der CPM steigt mit dem Tagesbudget (Zielgruppe ist endlich),
- **Lernphase:** die ersten 14 Tage sind 1,0–3,0x teurer,
- **Regel-Skalierung:** +20 % Budget pro Woche, solange eine Länge unter 40 € Werbung kostet, sonst −20 %, gedeckelt auf die Marktgröße.

`simulation.py` vergleicht sechs Strategien (Shop, WhatsApp, Retargeting, Kundinnen-Reposts), `simulation_shop.py` rechnet den gewählten Weg „nur Meta → Shop“ mit Varianten durch (Retargeting-Anteil, Paket-Produkt, bessere Bilder, organische Besucher).

```bash
python simulation/simulation.py
python simulation/simulation_shop.py
```

Ausgabe (fester Zufallsstartwert 9, daher reproduzierbar; Laufzeit ca. 9 s bzw. 25 s):

```
Strategie                                Test 30 T. €/Länge unter 10 € 90 T. €/Länge  im Plus  Gewinn 90 T.  Längen  €/Tag Ende
S1 Kalt · Stoff-Video -> Shop (UK/US)                  65 €         0%          51 €      86%       1,829 €      38        20 €
S2 Kalt · Aso-ebi-Gruppe -> Shop                       66 €         0%          53 €      83%       1,803 €      38        23 €
S3 Kalt · Gruppe -> WhatsApp (UK/US)                   29 €         2%          25 €      98%       8,299 €     110        44 €
S4 Kalt · WhatsApp Nigeria                              6 €        80%           6 €     100%      82,029 €     870        80 €
S5 Retargeting · Shopbesucher                           8 €        64%           8 €     100%      33,535 €     365        40 €
S6 Kundinnen-Repost als Anzeige                        27 €         1%          24 €      99%       5,199 €      68        35 €
```

```
Meta -> Shop                                      Monat 1    90 Tage  < 10 €  im Plus       Gewinn Längen    €/Tag
A nur kalt, Einzelstoffe                             66 €        53 €      0%      85%      1,757 €     37      20 €
B kalt + 20 % Retargeting                            26 €        21 €      1%     100%     12,585 €    159      69 €
C kalt + Retargeting + Aso-ebi-Paket im Shop         17 €        14 €     14%     100%     29,392 €    342     124 €
D wie C, 30 % Retargeting                            13 €        11 €     41%     100%     46,208 €    519     149 €
E wie D + starke KI-Bilder (Klickrate x1,5)          11 €         9 €     63%     100%     59,002 €    649     178 €
F wie D + Klickrate x2                                9 €         8 €     82%     100%     74,823 €    808     178 €
G wie D + viral (30 Gratis-Besucher/Tag)              8 €         9 €     63%     100%     63,644 €    701     178 €
H wie D + x1,5 + viral                                7 €         8 €     81%     100%     76,186 €    827     178 €
```

Spalten: Median-Werbekosten pro verkaufter Länge im ersten Monat und über 90 Tage, Anteil der Läufe unter 10 €/Länge, Anteil der Läufe mit Gewinn, Median-Gewinn (Deckungsbeitrag minus Werbung), verkaufte Längen, Tagesbudget am Ende.

Was ich daraus gelernt habe: Kalte Werbung allein trägt sich kaum; der Hebel liegt bei Retargeting und Gruppen-Paketen im Shop. **Wichtig:** Das sind Modellrechnungen mit angenommenen Branchenwerten, keine gemessenen Ergebnisse. Der Wert des Modells liegt im Vergleich der Strategien untereinander, nicht in den absoluten Euro-Beträgen.

## 2. `planer/` – Wochenplan nach Shopify Files + Metricool

Problem: Das Planungs-Tool Metricool nimmt keine Dateien an, jeder Beitrag braucht eine öffentliche URL. `planen.py` liest einen Wochenplan (`plan.json`), lädt die Reels und Bilder über die **Shopify Admin GraphQL API** in die Dateiablage des eigenen Shops (`stagedUploadsCreate` → multipart-Upload → `fileCreate` → warten, bis Shopify die Datei umgerechnet hat) und trägt jeden Beitrag mit Text, erstem Kommentar und kanalspezifischen Einstellungen (TikTok/Instagram/Facebook, Reel oder Post) über die Metricool-API ein. Bereits hochgeladene Dateien merkt es sich in `medien.json`, erledigte Beiträge werden im Plan markiert. Ausweichweg ohne Shopify-Schlüssel: ein eigener Cloudflare-Worker (Filme über 24 MB werden vorher mit ffmpeg kleiner gerechnet).

```bash
python planer/planen.py --plan planer/plan.example.json                 # Trockenlauf: zeigt nur, was geplant würde
python planer/planen.py --plan plan.json --config config.json --eintragen   # wirklich hochladen und einplanen
```

Zugangsdaten stehen nie im Code. Sie kommen aus Umgebungsvariablen (`SHOPIFY_SHOP`, `SHOPIFY_ADMIN_TOKEN`, `METRICOOL_USER_ID`, `METRICOOL_USER_TOKEN`, `METRICOOL_BLOG_ID`, optional `CLOUDFLARE_HOST_URL`, `CLOUDFLARE_HOST_ORDNER`) oder aus einer lokalen Datei nach dem Muster `planer/config.example.json` (wird nicht eingecheckt, siehe `.gitignore`). Pfade in `plan.json` sind relativ zur Plan-Datei.

Trockenlauf mit dem Beispielplan:

```
2027-01-11 16:00  tiktok                 TikTok Stoff-Reel 1
2027-01-12 18:00  instagram+facebook     Feed-Karussell Burgund
2027-01-13 12:00  instagram              Reel Stoff 1
```

(Der vierte Eintrag ist als `erledigt` markiert und wird übersprungen.)

## Tests

```bash
python -m pytest tests      # Planer offline: Beitrag-Aufbau, Konfiguration, Abbruch ohne Zugangsdaten
```

## Ehrlicher Stand

- Die Simulation läuft und ist reproduzierbar; die Eingangswerte sind Annahmen.
- Der Planer ist in dieser Fassung nur offline geprüft (Hilfe, Trockenlauf, Tests). Gegen die echten APIs lief die ursprüngliche Version in meinem Alltag; für dieses Repo habe ich bewusst keinen echten API-Aufruf gemacht. Die Shopify-API-Version (`2026-07`) ist im Kopf der Datei festgelegt.
- Die Code-Kommentare sind deutsch, weil das meine Arbeitssprache in dem Projekt war.

## Lizenz

MIT – siehe `LICENSE`.
