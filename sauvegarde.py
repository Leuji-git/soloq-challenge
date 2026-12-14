# =====================================================================
#  sauvegarde.py — sortir toutes les données de la base, et l'archive
#
#  POURQUOI CE SCRIPT
#
#  Le challenge est fini, et tant que ses données ne vivaient que dans
#  Supabase elles dépendaient d'un projet gratuit : suspendu une fois
#  pour la bande passante, mis en pause ensuite faute d'activité. Le
#  code était dans le dépôt, pas les parties, ni l'or, ni les cours.
#
#  Ce script fait deux choses, en lecture seule :
#
#    1. sauvegarde/<table>.json — CHAQUE table, en entier, une ligne de
#       la base par ligne de fichier. Le texte de chaque ligne est celui
#       que la base a renvoyé, au caractère près : rien n'est relu puis
#       réécrit, donc aucun prix n'est arrondi au passage.
#
#    2. archive.json — ce que le site affiche, dans la forme exacte que
#       produit la partie 4 de supabase/cloture.sql. Posé à la racine,
#       il fait basculer les deux pages en mode archive : elles
#       n'appellent plus jamais la base.
#
#  CE QU'IL NE PEUT PAS LIRE
#
#  Il passe par la clé publique de config.js, donc par la RLS, comme un
#  visiteur. Deux tables n'ont volontairement aucune policy de lecture :
#  bataille_duels et bourse_faillites. Les interroger d'ici renverrait
#  une liste vide SANS erreur — une fausse sauvegarde. Elles sont donc
#  sorties à la main depuis le SQL Editor (la requête est dans
#  sauvegarde/LISEZMOI.txt) et ce script n'y touche pas.
#
#  USAGE
#      python sauvegarde.py
#
#  Aucune dépendance : la bibliothèque standard suffit. Relançable à
#  volonté, il réécrit les mêmes fichiers.
# =====================================================================

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
DOSSIER = ICI / "sauvegarde"

# Le plafond de PostgREST sur ce projet : mille lignes par réponse.
PAGE = 1000

# Chaque table avec sa clé primaire. Le tri n'est pas décoratif : sans
# ordre total, deux pages successives peuvent se chevaucher ou laisser
# un trou, et rien ne le signalerait.
TABLES = {
    "challenge": "id",
    "profiles": "id",
    "players": "id",
    "games": "id",
    "rank_snapshots": "player_id",
    "rank_syncs": "player_id",
    "sync_state": "id",
    "pending_bets": "player_id",
    "items": "key",
    "player_items": "id",
    "player_boxes": "id",
    "item_locks_log": "id",
    "gold_ledger": "id",
    "live_games": "player_id",
    "team_boosts": "team",
    "bourse_societes": "code",
    "bourse_cours": "code,slot",
    "bourse_etat": "id",
    "bourse_positions": "player_id,code",
    "bourse_shorts": "player_id,code",
    "bourse_opa": "id",
    "bourse_depeches": "id",
    "bataille": "id",
    "bataille_inscrits": "player_id",
    "bataille_champions": "cle",
    "rewind": "id",
    "rewind_categories": "cle",
}

# Les vues ne stockent rien, mais ce qu'elles calculent dépend de
# fonctions de la base : on garde leur dernier résultat.
VUES = {
    "bourse_resume": None,
    "bourse_etats": "code",
    "bataille_duels_vue": "id",
}

# Sans policy de lecture : sorties par le SQL Editor, jamais d'ici.
FERMEES = ["bataille_duels", "bourse_faillites"]


def config():
    texte = (ICI / "config.js").read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', texte).group(1)
    cle = re.search(r'SUPABASE_ANON_KEY\s*=\s*"([^"]+)"', texte).group(1)
    return url.rstrip("/"), cle


def decouper(texte):
    """Le tableau JSON reçu, rendu ligne par ligne SANS le réécrire."""
    dec = json.JSONDecoder()
    i = texte.index("[") + 1
    brutes = []
    while True:
        while texte[i] in " \t\r\n,":
            i += 1
        if texte[i] == "]":
            return brutes
        _, fin = dec.raw_decode(texte, i)
        brutes.append(texte[i:fin])
        i = fin


def lire(url, cle, nom, tri):
    """Toutes les lignes d'une table, page après page."""
    brutes, total = [], None
    while True:
        adresse = f"{url}/rest/v1/{nom}?select=*&limit={PAGE}&offset={len(brutes)}"
        if tri:
            adresse += "&order=" + ",".join(c + ".asc" for c in tri.split(","))
        requete = urllib.request.Request(adresse, headers={
            "apikey": cle,
            "Authorization": "Bearer " + cle,
            "Prefer": "count=exact",
        })
        with urllib.request.urlopen(requete, timeout=90) as r:
            texte = r.read().decode("utf-8")
            plage = r.headers.get("Content-Range", "")
        total = int(plage.rsplit("/", 1)[1])
        page = decouper(texte)
        brutes += page
        if not page or len(brutes) >= total:
            break

    # Deux contrôles, parce qu'une sauvegarde incomplète qui ne dit
    # rien est pire que pas de sauvegarde : le compte annoncé par la
    # base, et l'absence de doublon sur la clé.
    if len(brutes) != total:
        raise RuntimeError(f"{nom} : {len(brutes)} ligne(s) lues, la base en annonce {total}")
    lignes = [json.loads(b) for b in brutes]
    if tri:
        cles = {tuple(l[c] for c in tri.split(",")) for l in lignes}
        if len(cles) != len(lignes):
            raise RuntimeError(f"{nom} : des lignes en double dans la lecture")
    if not tri and total > PAGE:
        raise RuntimeError(f"{nom} : plus de {PAGE} lignes sans clé de tri")
    return brutes, lignes


def ecrire(nom, brutes):
    corps = "[\n" + ",\n".join(brutes) + "\n]\n" if brutes else "[]\n"
    (DOSSIER / f"{nom}.json").write_text(corps, encoding="utf-8", newline="\n")


def quand(ligne, colonne):
    return datetime.fromisoformat(ligne[colonne])


def batir_archive(d, duels):
    """La partie 4 de cloture.sql, refaite ici clé pour clé."""
    seul = lambda nom: next((l for l in d[nom] if l.get("id") == 1), None)
    return {
        "fige_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "challenge": seul("challenge"),
        "players": sorted(d["players"], key=lambda p: (p["sort"], p["id"])),
        # is_admin forcé à faux, comme dans cloture.sql : personne
        # n'est connecté dans un musée, et qui administre ne regarde
        # pas le visiteur.
        "profiles": [{"id": p["id"], "display_name": p["display_name"],
                      "avatar_url": p["avatar_url"], "is_admin": False}
                     for p in d["profiles"]],
        "games": sorted(d["games"], key=lambda g: quand(g, "created_at")),
        "snaps": d["rank_snapshots"],
        "items": sorted(d["items"], key=lambda i: (i["sort"], i["key"])),
        "inventory": sorted(d["player_items"], key=lambda i: quand(i, "obtained_at")),
        "boxes": d["player_boxes"],
        "ledger": sorted(d["gold_ledger"], key=lambda l: quand(l, "at"), reverse=True)[:200],
        "sync": seul("sync_state"),
        "bourse": d["bourse_resume"][0] if d["bourse_resume"] else None,
        "societes": sorted((s for s in d["bourse_societes"] if s["actif"]),
                           key=lambda s: (s["sort"], s["code"])),
        # Un point sur six : un toutes les trente minutes.
        "cours": [{k: c[k] for k in ("code", "slot", "o", "h", "b", "c")}
                  for c in sorted(d["bourse_cours"], key=lambda c: (c["slot"], c["code"]))
                  if c["slot"] % 6 == 0],
        "depeches": sorted(d["bourse_depeches"], key=lambda x: quand(x, "at"), reverse=True)[:60],
        "positions": d["bourse_positions"],
        "rewind": seul("rewind"),
        "rewcats": sorted(d["rewind_categories"], key=lambda c: (c["ordre"], c["cle"])),
        "bataille": seul("bataille"),
        "inscrits": d["bataille_inscrits"],
        # Tout est révélé : la soirée est passée.
        "duels": [{"id": x["id"], "manche": x["manche"], "revele": True,
                   "joueur_a": x["joueur_a"], "joueur_b": x["joueur_b"],
                   "champion": x["champion"], "gagnant": x["gagnant"]}
                  for x in sorted(duels, key=lambda x: x["id"])],
        "champions": d["bataille_champions"],
    }


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    url, cle = config()
    DOSSIER.mkdir(exist_ok=True)

    d, comptes = {}, {}
    for nom, tri in {**TABLES, **VUES}.items():
        try:
            brutes, lignes = lire(url, cle, nom, tri)
        except urllib.error.HTTPError as e:
            print(f"  ECHEC  {nom} : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:200]}")
            return 1
        ecrire(nom, brutes)
        d[nom], comptes[nom] = lignes, len(lignes)
        print(f"  {len(lignes):>6}  {nom}")

    # Les deux tables fermées : on prend ce que le SQL Editor a donné.
    fermees = {}
    for nom in FERMEES:
        fichier = DOSSIER / f"{nom}.json"
        if fichier.exists():
            fermees[nom] = json.loads(fichier.read_text(encoding="utf-8"))
            print(f"  {len(fermees[nom]):>6}  {nom}  (SQL Editor)")
        else:
            print(f"  absent  {nom}  — à sortir depuis le SQL Editor, voir sauvegarde/LISEZMOI.txt")

    # Les duels : la table si on l'a, sinon la vue — qui rend NULL ce
    # qui n'a pas été révélé.
    duels = fermees.get("bataille_duels", d["bataille_duels_vue"])

    archive = batir_archive(d, duels)
    corps = "{\n" + ",\n".join(
        f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}"
        for k, v in archive.items()) + "\n}\n"
    (ICI / "archive.json").write_text(corps, encoding="utf-8", newline="\n")

    manifeste = {
        "fige_le": archive["fige_le"],
        "source": url,
        "lignes": comptes,
        "par_sql_editor": {nom: len(l) for nom, l in fermees.items()},
        "manquantes": [nom for nom in FERMEES if nom not in fermees],
    }
    (DOSSIER / "manifeste.json").write_text(
        json.dumps(manifeste, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print()
    print(f"  {sum(comptes[n] for n in TABLES)} ligne(s) dans {len(TABLES)} tables -> sauvegarde/")
    print(f"  archive.json : {(ICI / 'archive.json').stat().st_size // 1024} Ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
