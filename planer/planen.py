# -*- coding: utf-8 -*-
"""Der Planer: legt Bilder und Filme oeffentlich ab und traegt die Woche in Metricool ein.

Warum zwei Schritte: Metricool nimmt keine Dateien entgegen, jeder Beitrag braucht eine
oeffentliche Adresse. Statt dafuer eigenen Speicher zu mieten, landen die Dateien in der
Dateiablage des eigenen Shopify-Shops (Staged Upload -> fileCreate -> warten bis READY).
Ohne Shopify-Schluessel gibt es einen Ausweichweg ueber einen eigenen Cloudflare-Worker.

Zugangsdaten kommen NIE aus dem Code, sondern aus Umgebungsvariablen oder einer lokalen
Konfigurationsdatei (--config, Vorlage: config.example.json):

    SHOPIFY_SHOP, SHOPIFY_ADMIN_TOKEN            (Rechte der eigenen App: write_files)
    METRICOOL_USER_ID, METRICOOL_USER_TOKEN, METRICOOL_BLOG_ID
    CLOUDFLARE_HOST_URL, CLOUDFLARE_HOST_ORDNER  (optional, Ausweichweg)

Aufruf:
    python planen.py --plan plan.json                       zeigt nur, was geplant wuerde (nichts geht raus)
    python planen.py --plan plan.json --config cfg.json --eintragen   traegt es wirklich ein
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = "2026-07"                      # Shopify Admin API Version

CFG = {}                              # wird in main() gefuellt


# ---------------------------------------------------------------- Konfiguration

def konfig_laden(pfad=None):
    """Datei (falls angegeben) + Umgebungsvariablen. Umgebungsvariablen gewinnen."""
    c = {"shopify": {}, "metricool": {}, "cloudflare": {}, "zeitzone": "Europe/Vienna", "text_zusatz": ""}
    if pfad:
        datei = json.load(io.open(pfad, encoding="utf-8"))
        for k, v in datei.items():
            if isinstance(v, dict):
                c.setdefault(k, {}).update(v)
            else:
                c[k] = v
    env = {("shopify", "shop"): "SHOPIFY_SHOP", ("shopify", "admin_token"): "SHOPIFY_ADMIN_TOKEN",
           ("metricool", "user_id"): "METRICOOL_USER_ID", ("metricool", "user_token"): "METRICOOL_USER_TOKEN",
           ("metricool", "blog_id"): "METRICOOL_BLOG_ID",
           ("cloudflare", "host_url"): "CLOUDFLARE_HOST_URL", ("cloudflare", "host_ordner"): "CLOUDFLARE_HOST_ORDNER"}
    for (gruppe, feld), name in env.items():
        if os.environ.get(name):
            c[gruppe][feld] = os.environ[name]
    return c


def pflicht(gruppe, feld):
    wert = (CFG.get(gruppe) or {}).get(feld)
    if not wert:
        raise SystemExit("Fehlt in der Konfiguration: %s.%s (Datei per --config oder Umgebungsvariable)"
                         % (gruppe, feld))
    return wert


def karte_lesen(pfad):
    return json.load(io.open(pfad, encoding="utf-8")) if os.path.exists(pfad) else {}


def karte_schreiben(pfad, k):
    io.open(pfad, "w", encoding="utf-8").write(json.dumps(k, ensure_ascii=False, indent=1, sort_keys=True))


def holen(url, daten=None, kopf=None, method=None, zeit=120):
    req = urllib.request.Request(url, data=daten, headers=kopf or {},
                                 method=method or ("POST" if daten else "GET"))
    try:
        r = urllib.request.urlopen(req, timeout=zeit)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


# ------------------------------------------------------------------- Shopify

def shopify(frage, variablen=None):
    url = "https://%s.myshopify.com/admin/api/%s/graphql.json" % (pflicht("shopify", "shop"), API)
    code, roh = holen(url, json.dumps({"query": frage, "variables": variablen or {}}).encode("utf-8"),
                      {"X-Shopify-Access-Token": pflicht("shopify", "admin_token"),
                       "Content-Type": "application/json"})
    antwort = json.loads(roh.decode("utf-8", "replace"))
    if code != 200 or "errors" in antwort:
        raise SystemExit("Shopify sagt nein: %s %s" % (code, roh[:400]))
    return antwort["data"]


ZIEL_ANLEGEN = """
mutation ($input: [StagedUploadInput!]!) {
  stagedUploadsCreate(input: $input) {
    stagedTargets { url resourceUrl parameters { name value } }
    userErrors { field message }
  }
}"""

DATEI_ANLEGEN = """
mutation ($files: [FileCreateInput!]!) {
  fileCreate(files: $files) {
    files { id fileStatus }
    userErrors { field message }
  }
}"""

DATEI_LESEN = """
query ($ids: [ID!]!) {
  nodes(ids: $ids) {
    ... on MediaImage { id fileStatus image { url } }
    ... on Video { id fileStatus sources { url format height } }
  }
}"""


def _schieben(ziel, pfad):
    """Laedt eine Datei als multipart/form-data an das von Shopify genannte Staged-Ziel."""
    b = uuid.uuid4().hex
    typ = [p["value"] for p in ziel["parameters"] if p["name"] == "Content-Type"][0]
    teile = [("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
              % (b, p["name"], p["value"])).encode("utf-8") for p in ziel["parameters"]]
    teile.append(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                  % (b, os.path.basename(pfad), typ)).encode("utf-8"))
    teile.append(open(pfad, "rb").read())
    teile.append(("\r\n--%s--\r\n" % b).encode("utf-8"))
    code, roh = holen(ziel["url"], b"".join(teile), {"Content-Type": "multipart/form-data; boundary=" + b}, zeit=600)
    if code not in (200, 201, 204):
        raise SystemExit("Hochladen fehlgeschlagen (%s): %s" % (code, roh[:300]))


def _ablagename(p):
    """Ordner + Datei, weil gleiche Dateinamen in mehreren Ordnern liegen koennen."""
    teile = os.path.normpath(p).split(os.sep)
    return ("olori-" + teile[-2] + "-" + teile[-1]).lower().replace(" ", "-")


def oeffentlich_cloudflare(pfade):
    """Ausweichweg: Dateien in einen Worker-Ordner kopieren (Filme > 24 MB kleiner rechnen) und per wrangler deployen."""
    host, url = pflicht("cloudflare", "host_ordner"), pflicht("cloudflare", "host_url").rstrip("/")
    ziel = os.path.join(host, "medien")
    os.makedirs(ziel, exist_ok=True)
    for p in pfade:
        z = os.path.join(ziel, _ablagename(p))
        if os.path.exists(z) and os.path.getmtime(z) >= os.path.getmtime(p):
            continue
        if os.path.getsize(p) > 24e6 and p.lower().endswith(".mp4"):    # Cloudflare: max. 25 MB je Datei
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-c:v", "libx264", "-crf", "21",
                            "-preset", "slow", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", z], check=True)
        else:
            shutil.copy2(p, z)
        print("   abgelegt:", os.path.basename(z), round(os.path.getsize(z) / 1e6, 1), "MB")
    r = subprocess.run("npx --yes wrangler@latest deploy", cwd=host, shell=True,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("Cloudflare-Upload fehlgeschlagen: " + (r.stdout + r.stderr)[-500:])
    urls = [url + "/" + _ablagename(p) for p in pfade]
    for u in urls:                       # erst eintragen, wenn die Datei wirklich oben ist
        code, _ = holen(u, kopf={"User-Agent": "Mozilla/5.0"}, method="HEAD")
        if code != 200:
            raise SystemExit("Nicht erreichbar (%s): %s" % (code, u))
    return urls


def oeffentlich(pfade, kartenpfad):
    """Gibt zu jedem lokalen Pfad eine oeffentliche Adresse zurueck (bereits hochgeladene aus der Karte)."""
    if not CFG["shopify"].get("admin_token"):
        return oeffentlich_cloudflare(pfade)
    karte = karte_lesen(kartenpfad)
    offen = [p for p in pfade if os.path.abspath(p) not in karte]
    if offen:
        eingaben, art = [], {}
        for p in offen:
            typ = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                   ".mp4": "video/mp4", ".mov": "video/quicktime"}[os.path.splitext(p)[1].lower()]
            art[p] = "VIDEO" if typ.startswith("video") else "IMAGE"
            eingaben.append({"resource": "VIDEO" if typ.startswith("video") else "FILE",
                             "filename": "olori-" + os.path.basename(p).lower(), "mimeType": typ,
                             "httpMethod": "POST", "fileSize": str(os.path.getsize(p))})
        ziele = shopify(ZIEL_ANLEGEN, {"input": eingaben})["stagedUploadsCreate"]
        if ziele["userErrors"]:
            raise SystemExit(json.dumps(ziele["userErrors"]))
        dateien = []
        for p, ziel in zip(offen, ziele["stagedTargets"]):
            print("   hochladen:", os.path.basename(p))
            _schieben(ziel, p)
            dateien.append({"originalSource": ziel["resourceUrl"], "contentType": art[p],
                            "filename": "olori-" + os.path.basename(p).lower()})
        angelegt = shopify(DATEI_ANLEGEN, {"files": dateien})["fileCreate"]
        if angelegt["userErrors"]:
            raise SystemExit(json.dumps(angelegt["userErrors"]))
        ids = [f["id"] for f in angelegt["files"]]
        # Shopify rechnet Bilder und vor allem Filme erst um. Warten, bis alles READY ist.
        for _ in range(60):
            knoten = shopify(DATEI_LESEN, {"ids": ids})["nodes"]
            if all(k.get("fileStatus") == "READY" for k in knoten):
                break
            time.sleep(10)
        else:
            raise SystemExit("Shopify ist mit dem Umrechnen nicht fertig geworden.")
        for p, k in zip(offen, knoten):
            if k.get("image"):
                karte[os.path.abspath(p)] = k["image"]["url"]
            else:
                karte[os.path.abspath(p)] = sorted(k["sources"], key=lambda s: s.get("height") or 0)[-1]["url"]
        karte_schreiben(kartenpfad, karte)
    return [karte[os.path.abspath(p)] for p in pfade]


# ----------------------------------------------------------------- Metricool

def metricool_eintragen(beitrag):
    token = pflicht("metricool", "user_token")
    q = urllib.parse.urlencode({"userId": pflicht("metricool", "user_id"),
                                "blogId": pflicht("metricool", "blog_id"), "userToken": token})
    code, roh = holen("https://app.metricool.com/api/v2/scheduler/posts?" + q, json.dumps(beitrag).encode("utf-8"),
                      {"X-Mc-Auth": token, "Content-Type": "application/json"}, zeit=120)
    return code, roh.decode("utf-8", "replace")[:500]


def text_von(wert, basis):
    """Ein Eintrag im Plan ist entweder der Text selbst oder ein Pfad zu einer Textdatei."""
    if wert:
        p = wert if os.path.isabs(wert) else os.path.join(basis, wert)
        if os.path.isfile(p):
            return io.open(p, encoding="utf-8").read().strip()
    return (wert or "").strip()


def beitrag_bauen(e, basis):
    """Plan-Eintrag -> Metricool-Beitrag (ohne Medien-URLs)."""
    wann = "%sT%s:00" % (e["datum"], e["uhrzeit"])
    video = any(m.lower().endswith((".mp4", ".mov")) for m in e["medien"])
    b = {"providers": [{"network": n} for n in e["kanaele"]],
         "publicationDate": {"dateTime": wann, "timezone": CFG["zeitzone"]},
         "text": text_von(e.get("text"), basis), "media": [], "autoPublish": True, "draft": False, "shortener": False}
    if "tiktok" in e["kanaele"]:
        b["tiktokData"] = {"privacyOption": "PUBLIC_TO_EVERYONE", "allowComments": True, "allowDuet": True,
                           "allowStitch": True}
    if "instagram" in e["kanaele"]:
        b["instagramData"] = {"autoPublish": True, "type": "REEL" if video else "POST"}
    if "facebook" in e["kanaele"]:
        b["facebookData"] = {"type": "REEL" if video else "POST"}
    if CFG.get("text_zusatz"):           # z. B. Speichern-Aufforderung unter jedem Text
        b["text"] = b["text"].rstrip() + "\n\n" + CFG["text_zusatz"]
    if e.get("kommentar"):
        b["firstCommentText"] = text_von(e["kommentar"], basis)
    return wann, b


def lauf(planpfad, eintragen):
    basis = os.path.dirname(os.path.abspath(planpfad))
    kartenpfad = os.path.join(basis, "medien.json")
    plan = json.load(io.open(planpfad, encoding="utf-8"))
    for e in plan:
        if e.get("erledigt"):
            continue
        wann, beitrag = beitrag_bauen(e, basis)
        if wann <= time.strftime("%Y-%m-%dT%H:%M:00"):
            print("%s %s  VERGANGEN - uebersprungen  %s" % (e["datum"], e["uhrzeit"], e["name"]))
            continue
        print("%s %s  %-22s %s" % (e["datum"], e["uhrzeit"], "+".join(e["kanaele"]), e["name"]))
        if not eintragen:
            continue
        medien = [m if os.path.isabs(m) else os.path.join(basis, m) for m in e["medien"]]
        beitrag["media"] = oeffentlich(medien, kartenpfad)
        code, antwort = metricool_eintragen(beitrag)
        print("   ->", code, antwort[:200])
        if code in (200, 201):
            e["erledigt"] = True
    if eintragen:
        io.open(planpfad, "w", encoding="utf-8").write(json.dumps(plan, ensure_ascii=False, indent=1))


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Wochenplan: Medien oeffentlich ablegen (Shopify Files) und in "
                                             "Metricool einplanen. Ohne --eintragen wird nichts gesendet.")
    ap.add_argument("--plan", default="plan.json", help="Plan-Datei (Pfade darin relativ zu ihr)")
    ap.add_argument("--config", default=None, help="lokale Konfigurationsdatei (siehe config.example.json)")
    ap.add_argument("--eintragen", action="store_true", help="wirklich hochladen und einplanen")
    a = ap.parse_args(argv)
    CFG.clear()
    CFG.update(konfig_laden(a.config))
    lauf(a.plan, a.eintragen)


if __name__ == "__main__":
    main()
