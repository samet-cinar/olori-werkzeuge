"""OLORI Werbe-Simulation (Monte Carlo, 90 Tage) — Kennzahlen aus eigener Recherche
(Branchenwerte fuer CPM/CTR/Conversion, als Spannen low/mid/high).

Kette: Tagesbudget -> Aufrufe (CPM) -> Klicks (CTR) bzw. Chats -> Bestellungen -> Laengen pro Bestellung.
- Saettigung: CPM steigt mit dem Tagesbudget (Zielgruppe Diaspora ist endlich).
- Lernphase: die ersten 14 Tage kosten je Bestellung 1,0-3,0x (Mitte 1,5x).
- Skalierung: +20 % Budget pro Woche, solange eine Laenge unter 40 EUR Werbung kostet, sonst -20 %; Deckel = Marktgroesse.
Spannen low/mid/high als Dreiecksverteilung; alles in Euro (USD x 0,92).
"""
import random, statistics, sys

DB_PRO_LAENGE = 100      # Deckungsbeitrag je verkaufter Laenge (5 Yards) in Euro, eigene Kalkulation
START = 20               # Euro pro Tag
ZIEL_CPL = 40
TAGE, LAEUFE = 90, 3000

def tri(r):
    lo, mid, hi = r
    return random.triangular(lo, hi, mid)

# gruppe = Anteil Gruppenbestellungen; gruppe_l = Laengen je Gruppe; sonst 1-2 Laengen
# saett = Tagesbudget, ab dem der CPM spuerbar steigt; ab_tag = fruehester Start
S = {
 "S1 Kalt · Stoff-Video -> Shop (UK/US)":   dict(cpm=(8, 10, 15), ctr=(.008, .012, .018), cvr=(.003, .008, .015), gruppe=(.10, .20, .35), saett=400, ab_tag=1, deckel=600),
 "S2 Kalt · Aso-ebi-Gruppe -> Shop":        dict(cpm=(8, 10, 15), ctr=(.006, .010, .016), cvr=(.002, .005, .010), gruppe=(.40, .60, .80), saett=400, ab_tag=1, deckel=600),
 "S3 Kalt · Gruppe -> WhatsApp (UK/US)":    dict(chat=(3, 6, 12),  abschluss=(.03, .08, .15), gruppe=(.30, .50, .70), saett=300, ab_tag=1, deckel=400),
 "S4 Kalt · WhatsApp Nigeria":              dict(chat=(.15, .35, .7), abschluss=(.005, .02, .05), gruppe=(.30, .50, .70), saett=150, ab_tag=1, deckel=80),
 "S5 Retargeting · Shopbesucher":           dict(cpm=(11, 15, 23), ctr=(.010, .020, .030), cvr=(.03, .06, .12), gruppe=(.15, .25, .40), saett=25, ab_tag=8, deckel=40),
 "S6 Kundinnen-Repost als Anzeige":         dict(cpm=(7, 9, 13),  ctr=(.010, .016, .025), cvr=(.004, .009, .016), gruppe=(.20, .35, .50), saett=400, ab_tag=29, deckel=300),
}
GRUPPE_L = (3, 5, 10)

def laengen(p_gruppe):
    return tri(GRUPPE_L) if random.random() < p_gruppe else random.choice((1, 1, 1, 2))

def lauf(p):
    zieh = {k: tri(v) for k, v in p.items() if isinstance(v, tuple)}
    lern = tri((1.0, 1.5, 3.0))
    budget, aus, l_sum, w_l, w_aus, test_aus, test_l = START, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    for tag in range(1, TAGE + 1):
        if tag < p["ab_tag"]:
            continue
        b = budget
        teuer = (1 + b / p["saett"]) ** 0.5 * (lern if tag - p["ab_tag"] < 14 else 1)
        if "chat" in p:
            versuche, quote = b / (zieh["chat"] * teuer), zieh["abschluss"]
        else:
            versuche, quote = b / (zieh["cpm"] * teuer) * 1000 * zieh["ctr"], zieh["cvr"]
        n = sum(1 for _ in range(int(versuche)) if random.random() < quote)
        if random.random() < versuche % 1 * quote:
            n += 1
        l = sum(laengen(zieh["gruppe"]) for _ in range(n))
        aus += b; l_sum += l; w_l += l; w_aus += b
        if tag - p["ab_tag"] < 30:
            test_aus += b; test_l += l
        if tag % 7 == 0:
            gut = w_l and w_aus / w_l < ZIEL_CPL
            budget = min(p["deckel"], max(START, budget * (1.2 if gut else 0.8)))
            w_l = w_aus = 0.0
    return (test_aus / test_l if test_l else 999), l_sum * DB_PRO_LAENGE - aus, budget, l_sum, (aus / l_sum if l_sum else 999)

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    random.seed(9)
    print(f"{'Strategie':40}{'Test 30 T. €/Länge':>19}{'unter 10 €':>11}{'90 T. €/Länge':>14}{'im Plus':>9}{'Gewinn 90 T.':>14}{'Längen':>8}{'€/Tag Ende':>12}")
    for name, p in S.items():
        r = [lauf(p) for _ in range(LAEUFE)]
        med = lambda i: statistics.median(x[i] for x in r)
        print(f"{name:40}{med(0):>17.0f} €{sum(x[0] < 10 for x in r)/LAEUFE:>11.0%}{med(4):>12.0f} €{sum(x[1] > 0 for x in r)/LAEUFE:>9.0%}"
              f"{med(1):>12,.0f} €{med(3):>8.0f}{med(2):>10,.0f} €")

if __name__ == "__main__":
    main()
