"""Temps des fonctions d'accès aux données (base synthétique) + plans de requête SQLite."""
import os
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time

projet, modele = sys.argv[1], sys.argv[2]
travail = tempfile.mkdtemp(prefix="pg_sql_")
shutil.copy2(os.path.join(modele, "podo_gest.db"), travail)
sys.path.insert(0, projet)
import config  # noqa: E402
config.utiliser_dossier_donnees(travail)
import database as db  # noqa: E402
import stockage  # noqa: E402

pc = time.perf_counter


def t(nom, fn, rep=20):
    d = []
    for _ in range(rep):
        a = pc()
        fn()
        d.append((pc() - a) * 1000)
    print(f"{nom:48s} {statistics.median(d):8.2f} ms")


with db.closing(db.db()) as c:
    pid = c.execute("SELECT patient_id FROM consultations GROUP BY patient_id ORDER BY COUNT(*) DESC").fetchone()[0]
t("db() ouverture+fermeture connexion", lambda: db.db().close(), 200)
t("lire_patient", lambda: db.lire_patient(pid))
t("lister_patients()", lambda: db.lister_patients())
t("lister_patients('Du')", lambda: db.lister_patients("Du"))
t("lister_consultations_patient (JSON décodé)", lambda: db.lister_consultations_patient(pid))
t("compter_pour_patient", lambda: db.compter_pour_patient(pid))
t("lister_documents_generes", lambda: db.lister_documents_generes(pid))
docs = db.lister_documents_generes(1)
t("stockage.etats_documents_generes (15 docs)", lambda: stockage.etats_documents_generes(docs))
t("lister_toutes_consultations()", lambda: db.lister_toutes_consultations(), 5)
t("lister_historique()", lambda: db.lister_historique())
t("lister_paiements_mois(2026,10)", lambda: db.lister_paiements_mois(2026, 10))
t("lister_consultations_sans_paiement(mois)", lambda: db.lister_consultations_sans_paiement(mois=(2026, 10)), 5)
t("compter_sans_paiement_par_mois()", lambda: db.compter_sans_paiement_par_mois(), 5)
t("lister_prestations()", lambda: db.lister_prestations())
t("purger_historique_supprimes()", lambda: db.purger_historique_supprimes(), 5)
t("init_db() (démarrage)", lambda: db.init_db(), 5)


def ecriture():
    ancien = db.lire_patient(pid)
    db.modifier_patient(pid, {"telephone": str(time.time_ns())}, "x", ancien)


t("modifier_patient (transaction + commit)", ecriture, 10)

conn = sqlite3.connect(config.DB_PATH)
print("\njournal_mode :", conn.execute("PRAGMA journal_mode").fetchone()[0],
      "| synchronous :", conn.execute("PRAGMA synchronous").fetchone()[0])
print("index :", [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")])
for sql, p in [
    ("SELECT c.*, EXISTS(SELECT 1 FROM paiements pa WHERE pa.consultation_id = c.id) AS a_paiement "
     "FROM consultations c WHERE c.patient_id = ? ORDER BY c.id DESC", (pid,)),
    ("SELECT * FROM patients WHERE 1=1 ORDER BY nom COLLATE NOCASE ASC", ()),
    ("SELECT c.id FROM consultations c JOIN patients p ON p.id = c.patient_id WHERE NOT EXISTS "
     "(SELECT 1 FROM paiements pa WHERE pa.consultation_id = c.id) ORDER BY c.id DESC", ()),
    ("SELECT * FROM historique ORDER BY id DESC LIMIT 100", ()),
    ("DELETE FROM historique WHERE patient_id = ?", (1,)),
    ("SELECT * FROM documents_generes WHERE patient_id = ? ORDER BY id DESC", (1,)),
]:
    plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, p)]
    print("-", sql[:70], "…\n   ", plan)
print("taille moyenne donnees_json :",
      round(conn.execute("SELECT AVG(LENGTH(donnees_json)) FROM consultations").fetchone()[0]), "octets")
conn.close()
shutil.rmtree(travail, ignore_errors=True)
