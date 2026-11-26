"""
Relie les anciens paiements (sans consultation) à leur consultation.

Pourquoi : les paiements enregistrés avant l'ajout du suivi « paiement manquant » n'ont pas de
consultation_id : leurs consultations apparaissent donc « Paiement manquant » alors qu'elles sont payées.

Règle (prudente) : un paiement est relié SEULEMENT si, pour le même patient, il existe UNE SEULE
consultation sans paiement, datée du jour du paiement, et dont le type est compatible avec la prestation
(catalogue). Tout le reste (plusieurs candidats, date différente, patient introuvable) est LISTÉ, jamais
deviné. Aucun montant n'est modifié.

Plusieurs paiements par consultation : une consultation peut avoir plusieurs paiements (au plus un par type
de prestation). Ce script reste volontairement prudent : il ne relie qu'à une consultation qui n'a ENCORE
AUCUN paiement, et deux paiements orphelins qui visent la même consultation (même de types différents) sont
listés comme conflits, jamais reliés : on ne devine pas lequel est le paiement de la consultation et lequel
un achat en plus. Ces cas se relient à la main (onglet Comptabilité ou détails de la consultation).

Utilisation (fermer PodoGest d'abord) :
    python tools/relier_paiements.py "D:\\...\\donnees"              -> simulation, n'écrit rien
    python tools/relier_paiements.py "D:\\...\\donnees" --appliquer  -> copie de sécurité puis liaison
"""

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime


def iso(date_fr):
    try:
        return datetime.strptime((date_fr or "").strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return None


def nom_encaissement(p):
    return f"{(p['nom'] or '').upper()} {p['prenom'] or ''}".strip()


def analyser(conn):
    conn.row_factory = sqlite3.Row
    patients = {r["id"]: r for r in conn.execute("SELECT id, nom, prenom FROM patients")}
    par_nom = {}
    for p in patients.values():
        par_nom.setdefault(nom_encaissement(p).casefold(), []).append(p["id"])
    categories = {r["libelle"]: [c for c in (r["categories"] or "").split(",") if c]
                  for r in conn.execute("SELECT libelle, categories FROM prestations")}
    sans_paiement = [dict(r) for r in conn.execute(
        "SELECT c.id, c.patient_id, c.date_consultation, c.categorie, c.motif FROM consultations c "
        "WHERE NOT EXISTS (SELECT 1 FROM paiements pa WHERE pa.consultation_id = c.id) ORDER BY c.id")]
    orphelins = [dict(r) for r in conn.execute(
        "SELECT * FROM paiements WHERE consultation_id IS NULL ORDER BY date_paiement, id")]
    total = conn.execute("SELECT COUNT(*) FROM paiements").fetchone()[0]

    propositions, a_verifier, sans_patient = [], [], []
    for p in orphelins:
        pid = p["patient_id"] if p["patient_id"] in patients else None
        if pid is None:
            trouves = par_nom.get((p["patient_nom"] or "").strip().casefold(), [])
            pid = trouves[0] if len(trouves) == 1 else None
        if pid is None:
            sans_patient.append(p)
            continue
        cats = categories.get(p["type_prestation"], [])
        candidates = [c for c in sans_paiement if c["patient_id"] == pid and (not cats or c["categorie"] in cats)]
        exactes = [c for c in candidates if iso(c["date_consultation"]) == p["date_paiement"]]
        if len(exactes) == 1:
            propositions.append((p, exactes[0], pid))
        else:
            a_verifier.append((p, candidates, len(exactes)))

    # Une consultation visée par plusieurs paiements : on ne devine pas.
    visees = {}
    for p, c, pid in propositions:
        visees.setdefault(c["id"], []).append(p)
    sures, conflits = [], []
    for p, c, pid in propositions:
        (sures if len(visees[c["id"]]) == 1 else conflits).append((p, c, pid))
    return {"total": total, "orphelins": orphelins, "sans_paiement": sans_paiement, "sures": sures,
            "conflits": conflits, "a_verifier": a_verifier, "sans_patient": sans_patient}


def ligne_p(p):
    return (f"paiement n°{p['id']} — {p['date_paiement']} — {p['patient_nom']} — "
            f"{p['type_prestation']} — {p['prix']} €")


def ligne_c(c):
    return f"consultation n°{c['id']} — {c['date_consultation']} — {c['categorie']} — {c['motif'] or ''}"


def afficher(r, appliquer):
    print(f"Paiements : {r['total']} au total, {len(r['orphelins'])} sans consultation.")
    print(f"Consultations sans paiement : {len(r['sans_paiement'])}.\n")
    print(f"À RELIER automatiquement ({len(r['sures'])}) :")
    for p, c, _ in r["sures"]:
        print(f"  {ligne_p(p)}\n      -> {ligne_c(c)}")
    if r["conflits"]:
        print(f"\nCONFLITS, non reliés ({len(r['conflits'])}) : plusieurs paiements visent une même consultation "
              "(à relier à la main) :")
        for p, c, _ in r["conflits"]:
            print(f"  {ligne_p(p)}\n      ? {ligne_c(c)}")
    if r["a_verifier"]:
        print(f"\nÀ VÉRIFIER à la main ({len(r['a_verifier'])}) : aucune consultation unique à la même date :")
        for p, cands, nb in r["a_verifier"]:
            print(f"  {ligne_p(p)}")
            for c in cands[:5]:
                print(f"      ? {ligne_c(c)}")
            if not cands:
                print("      (aucune consultation sans paiement pour ce patient et ce type)")
    if r["sans_patient"]:
        print(f"\nPATIENT INTROUVABLE ({len(r['sans_patient'])}) (supprimé ou homonyme) :")
        for p in r["sans_patient"]:
            print(f"  {ligne_p(p)}")
    if not appliquer:
        print("\nSIMULATION : rien n'a été modifié. Ajoutez --appliquer pour relier.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("donnees", help="dossier « donnees » contenant podo_gest.db")
    ap.add_argument("--appliquer", action="store_true", help="écrit les liaisons (après copie de sécurité)")
    args = ap.parse_args()
    db = os.path.join(args.donnees, "podo_gest.db")
    if not os.path.exists(db):
        sys.exit(f"Base introuvable : {db}")

    conn = sqlite3.connect(db, timeout=10)
    try:
        r = analyser(conn)
        afficher(r, args.appliquer)
        if not args.appliquer or not r["sures"]:
            return
        conn.close()
        copie = db + datetime.now().strftime(".avant_liaison_%Y%m%d_%H%M%S.bak")
        shutil.copy2(db, copie)
        conn = sqlite3.connect(db, timeout=10)
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            for p, c, pid in r["sures"]:
                conn.execute("UPDATE paiements SET consultation_id = ?, patient_id = ? "
                             "WHERE id = ? AND consultation_id IS NULL", (c["id"], pid, p["id"]))
        print(f"\n{len(r['sures'])} paiement(s) relié(s). Copie de sécurité : {copie}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
