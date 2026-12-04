"""OLORI: nur Meta -> Shop (Entscheidung 09.10.: Meta-Anzeigen fuehren in den Shop, kein WhatsApp-Verkauf).
Kombi: 80 % kalt (Stoff-/Gruppen-Video -> Shop), 20 % Retargeting auf die Besucher der letzten 30 Tage.
Variante 'Paket': ein Aso-ebi-Paket (z. B. 6 Laengen) als eigenes Produkt im Shop -> mehr Gruppenkaeufe pro Kauf.
Kennzahlen wie in simulation.py; Skalierung +20 %/Woche solange Laenge < 40 EUR, sonst -20 %.
"""
import random, statistics, sys
from simulation import tri, laengen
DB, START, ZIEL, TAGE, LAEUFE = 100, 20, 40, 90, 3000

def lauf(gruppe, rt_anteil=0.2, deckel=600, ctr_f=1.0, organisch=0):
    # ctr_f: starke Creatives (Klickrate x, CPM sinkt mit 1/sqrt); organisch: Gratis-Shopbesucher/Tag aus viralen Reels
    cpm, ctr, cvr = tri((8, 10, 15)) / ctr_f ** 0.5, tri((.008, .012, .018)) * ctr_f, tri((.003, .008, .015))
    rcpm, rctr, rcvr = tri((11, 15, 23)), tri((.010, .020, .030)), tri((.03, .06, .12))
    g, lern = tri(gruppe), tri((1.0, 1.5, 3.0))
    budget, pool, aus, ls, w_aus, w_l, t_aus, t_l = START, [], 0, 0, 0, 0, 0, 0
    for tag in range(1, TAGE + 1):
        teuer = (1 + budget / 400) ** 0.5 * (lern if tag <= 14 else 1)
        kalt, rt = budget * (1 - rt_anteil), budget * rt_anteil
        klicks = kalt / (cpm * teuer) * 1000 * ctr
        org = tri((0, organisch, organisch * 3)) if organisch else 0
        klicks += org
        pool = (pool + [klicks])[-30:]
        rklicks = min(rt / (rcpm * teuer) * 1000 * rctr, sum(pool) * 0.15)  # nur 15 % der Besucher klicken nochmal
        n = sum(random.random() < cvr for _ in range(int(klicks))) + sum(random.random() < rcvr for _ in range(int(rklicks)))
        l = sum(laengen(g) for _ in range(n))
        aus += budget; ls += l; w_aus += budget; w_l += l
        if tag <= 30: t_aus += budget; t_l += l
        if tag % 7 == 0:
            budget = min(deckel, max(START, budget * (1.2 if w_l and w_aus / w_l < ZIEL else 0.8))); w_aus = w_l = 0
    return t_aus / t_l if t_l else 999, aus / ls if ls else 999, ls * DB - aus, ls, budget

def zeige(name, **kw):
    r = [lauf(**kw) for _ in range(LAEUFE)]
    m = lambda i: statistics.median(x[i] for x in r)
    print(f"{name:46}{m(0):>9.0f} €{m(1):>10.0f} €{sum(x[1] < 10 for x in r)/LAEUFE:>8.0%}{sum(x[2] > 0 for x in r)/LAEUFE:>9.0%}{m(2):>11,.0f} €{m(3):>7.0f}{m(4):>8.0f} €")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    random.seed(9)
    print(f"{'Meta -> Shop':46}{'Monat 1':>11}{'90 Tage':>11}{'< 10 €':>8}{'im Plus':>9}{'Gewinn':>13}{'Längen':>7}{'€/Tag':>9}")
    zeige("A nur kalt, Einzelstoffe", gruppe=(.10, .20, .35), rt_anteil=0.0)
    zeige("B kalt + 20 % Retargeting", gruppe=(.10, .20, .35))
    zeige("C kalt + Retargeting + Aso-ebi-Paket im Shop", gruppe=(.30, .45, .60))
    zeige("D wie C, 30 % Retargeting", gruppe=(.30, .45, .60), rt_anteil=0.3)
    zeige("E wie D + starke KI-Bilder (Klickrate x1,5)", gruppe=(.30, .45, .60), rt_anteil=0.3, ctr_f=1.5)
    zeige("F wie D + Klickrate x2", gruppe=(.30, .45, .60), rt_anteil=0.3, ctr_f=2.0)
    zeige("G wie D + viral (30 Gratis-Besucher/Tag)", gruppe=(.30, .45, .60), rt_anteil=0.3, organisch=30)
    zeige("H wie D + x1,5 + viral", gruppe=(.30, .45, .60), rt_anteil=0.3, ctr_f=1.5, organisch=30)
