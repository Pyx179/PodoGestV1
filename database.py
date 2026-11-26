"""
Accès aux données de PodoGest (SQLite).

Modèle :
  - patients      : la fiche (identité, clinique, bilan médical) + la catégorie.
                    Saisie une seule fois, à la création du patient.
  - consultations : une ligne par visite ; son contenu (motif, soins, bilan
                    biomécanique et ses tableaux…) est stocké en JSON.
  - historique    : journal des actions, avec l'état antérieur de la fiche
                    pour pouvoir la restaurer.
  - dossiers / fichiers : pièces jointes.

Chaque action de l'application qui écrit plusieurs lignes (ex. créer un patient ET
sa première consultation ET leurs lignes d'historique) passe par UNE transaction :
tout est enregistré, ou rien.
"""

import json
import logging
import os
import sqlite3
import time
import unicodedata
from contextlib import closing, contextmanager
from datetime import datetime, timedelta

import compta
from config import (
    CATALOGUE_DEFAUT,
    DB_PATH,
    APPDATA_DIR,
    CHAMPS_PATIENT,
    CATEGORIES,
    JOURS_HISTORIQUE_PATIENT_SUPPRIME,
)

LOG = logging.getLogger("podogest")

# Colonnes de la table patients = champs de la fiche + catégorie.
# (Les anciennes colonnes de consultation éventuellement présentes dans une base
#  existante sont conservées telles quelles, mais ne sont plus écrites.)
COLONNES_PATIENTS = [c.cle for c in CHAMPS_PATIENT] + ["categorie"]

FORMAT_DATE_HEURE = "%d/%m/%Y %H:%M"


# =============================================================================
#  CONNEXION & TRANSACTIONS
# =============================================================================

def db():
    os.makedirs(APPDATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction():
    """Connexion avec validation (commit) à la sortie, ou annulation (rollback) en cas d'erreur."""
    conn = db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _maintenant():
    return datetime.now().strftime(FORMAT_DATE_HEURE)


def _nom_patient(valeurs):
    return f"{valeurs.get('nom') or ''} {valeurs.get('prenom') or ''}".strip()


def _nom_encaissement(valeurs):
    """Nom du patient tel qu'il est écrit dans la comptabilité : « DUPONT Marie »."""
    return f"{(valeurs.get('nom') or '').upper()} {valeurs.get('prenom') or ''}".strip()


# =============================================================================
#  CRÉATION / MIGRATION DU SCHÉMA
# =============================================================================

def init_db():
    os.makedirs(APPDATA_DIR, exist_ok=True)
    with transaction() as conn:
        # "categorie" est déclarée à part (avec sa valeur par défaut) : ne pas la dupliquer ici
        colonnes = ", ".join(f"{c} TEXT" for c in COLONNES_PATIENTS if c != "categorie")
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                {colonnes},
                categorie TEXT DEFAULT 'soins'
            )
        """)

        # --- Migration : ajoute les colonnes manquantes dans les bases existantes ---
        existantes = {row[1] for row in conn.execute("PRAGMA table_info(patients)")}
        for c in COLONNES_PATIENTS:
            if c not in existantes:
                defaut = " DEFAULT 'soins'" if c == "categorie" else ""
                conn.execute(f"ALTER TABLE patients ADD COLUMN {c} TEXT{defaut}")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS historique (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                patient TEXT,
                date_heure TEXT,
                action TEXT,
                details TEXT,
                old_data TEXT
            )
        """)
    init_db_consultations()
    init_db_fichiers()
    init_db_documents()
    init_db_paiements()
    init_db_prestations()


def init_db_consultations():
    with transaction() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consultations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                date_consultation TEXT,
                motif TEXT,
                categorie TEXT,
                donnees_json TEXT,
                FOREIGN KEY (patient_id) REFERENCES patients (id) ON DELETE CASCADE
            )
        """)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(consultations)")}
        if "donnees_json" not in cols:
            conn.execute("ALTER TABLE consultations ADD COLUMN donnees_json TEXT")
        if "categorie" not in cols:
            conn.execute("ALTER TABLE consultations ADD COLUMN categorie TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_consultations_patient ON consultations(patient_id)")


# =============================================================================
#  PATIENTS
# =============================================================================

def _verifier_valeurs(valeurs):
    """Refuse toute valeur non textuelle destinée à une colonne de la fiche."""
    for cle, val in valeurs.items():
        if cle in COLONNES_PATIENTS and val is not None and not isinstance(val, str):
            raise TypeError(
                f"Valeur non textuelle pour le champ « {cle} » ({type(val).__name__}) : "
                "ce champ ne peut pas être enregistré dans la fiche patient.")


def _ecrire_patient(conn, valeurs, pid=None):
    """INSERT (pid=None) ou UPDATE partiel : seules les clés fournies sont modifiées."""
    _verifier_valeurs(valeurs)
    if pid:
        champs = [c for c in COLONNES_PATIENTS if c in valeurs]
        if "categorie" in champs and not valeurs["categorie"]:
            champs.remove("categorie")
        if champs:
            set_clause = ", ".join(f"{c} = ?" for c in champs)
            params = [valeurs[c] or "" for c in champs] + [pid]
            cur = conn.execute(f"UPDATE patients SET {set_clause} WHERE id = ?", params)
            if cur.rowcount == 0:
                raise ValueError("Patient introuvable.")
        return pid

    ligne = {c: valeurs.get(c) or "" for c in COLONNES_PATIENTS}
    if not ligne["categorie"]:
        ligne["categorie"] = "soins"
    cols = ", ".join(ligne)
    placeholders = ", ".join("?" for _ in ligne)
    cur = conn.execute(f"INSERT INTO patients ({cols}) VALUES ({placeholders})", list(ligne.values()))
    return cur.lastrowid


def enregistrer_patient(valeurs, pid=None):
    """Crée (pid=None) ou met à jour partiellement un patient. Retourne son id."""
    with transaction() as conn:
        return _ecrire_patient(conn, valeurs, pid)


def lister_patients(recherche="", categorie=None):
    query = "SELECT * FROM patients WHERE 1=1"
    params = []

    if recherche:
        query += (" AND (nom LIKE ? ESCAPE '\\' OR prenom LIKE ? ESCAPE '\\'"
                  " OR telephone LIKE ? ESCAPE '\\')")
        echappe = recherche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        term = f"%{echappe}%"
        params.extend([term, term, term])

    if categorie:
        query += " AND categorie = ?"
        params.append(categorie)

    query += " ORDER BY nom COLLATE NOCASE ASC"
    with closing(db()) as conn:
        return [dict(l) for l in conn.execute(query, params).fetchall()]


def lire_patient(patient_id):
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    return dict(ligne) if ligne else None


def supprimer_patient(patient_id, nom_historique=None, details_historique=None):
    """Supprime le patient et ses données en base (consultations, dossiers, fichiers), en une
    transaction. Si `nom_historique` est fourni, la ligne « Suppression » de l'historique est
    écrite dans la même transaction. Les fichiers sur disque sont supprimés par
    stockage.supprimer_patient_complet()."""
    with transaction() as conn:
        if nom_historique is not None:
            _ecrire_historique(conn, patient_id, nom_historique, "Suppression", details_historique or "")
        # Les encaissements (table paiements) sont VOLONTAIREMENT conservés : ce sont des pièces
        # comptables, qui gardent le nom du patient tel qu'il était à l'encaissement.
        for table in ("consultations", "fichiers", "dossiers", "documents_generes"):
            conn.execute(f"DELETE FROM {table} WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    LOG.info("Patient supprimé (id=%s)", patient_id)


def modifier_patient(patient_id, valeurs, details, ancien):
    """Met à jour la fiche (colonnes fournies uniquement) et journalise, en une transaction."""
    with transaction() as conn:
        _ecrire_patient(conn, valeurs, patient_id)
        ligne = conn.execute("SELECT nom, prenom FROM patients WHERE id = ?", (patient_id,)).fetchone()
        _ecrire_historique(conn, patient_id, _nom_patient(dict(ligne)), "Modification", details,
                           old_data=ancien)
    LOG.info("Fiche modifiée (id=%s)", patient_id)


def restaurer_patient(patient_id, old_data, etat_actuel):
    """Rétablit la fiche à un état antérieur et journalise, en une transaction."""
    with transaction() as conn:
        _ecrire_patient(conn, old_data, patient_id)
        _ecrire_historique(conn, patient_id, _nom_patient(old_data), "Restauration",
                           "Restauration de la fiche depuis l'historique.", old_data=etat_actuel)
    LOG.info("Fiche restaurée (id=%s)", patient_id)


# =============================================================================
#  CONSULTATIONS
# =============================================================================

def donnees_vides(donnees):
    """True si aucune valeur n'est renseignée (tableaux imbriqués compris)."""
    if isinstance(donnees, dict):
        return all(donnees_vides(v) for v in donnees.values())
    return not str(donnees or "").strip()


def _ecrire_consultation(conn, patient_id, date_cons, motif, categorie, donnees):
    donnees_str = json.dumps(donnees, ensure_ascii=False)
    cur = conn.execute("""
        INSERT INTO consultations (patient_id, date_consultation, motif, categorie, donnees_json)
        VALUES (?, ?, ?, ?, ?)
    """, (patient_id, date_cons, motif, categorie, donnees_str))
    return cur.lastrowid


def ajouter_consultation(patient_id, date_cons, motif, categorie, donnees):
    with transaction() as conn:
        return _ecrire_consultation(conn, patient_id, date_cons, motif, categorie, donnees)


def creer_consultation(patient_id, date_cons, motif, categorie, donnees, paiement=None):
    """Enregistre une consultation d'un patient existant + sa ligne d'historique (une transaction).

    `paiement` : None ou dict {"date_paiement" (ISO), "type_prestation", "prix", "tva", "moyen"}. Sans
    paiement, la consultation est enregistrée seule (elle sera « à régulariser » : aucun paiement fictif
    ou incomplet n'est créé). S'il est fourni, l'encaissement est créé dans la MÊME transaction (même
    validation que dans l'onglet Comptabilité) : si l'un des deux échoue, rien n'est enregistré. Lève
    ValueError si le paiement est invalide."""
    with transaction() as conn:
        ligne = conn.execute("SELECT nom, prenom FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if ligne is None:
            raise ValueError("Patient introuvable.")
        valeurs_paiement = None
        if paiement:
            valeurs_paiement = _preparer_paiement(paiement, _nom_encaissement(dict(ligne)), patient_id, conn)
        cid = _ecrire_consultation(conn, patient_id, date_cons, motif, categorie, donnees)
        _ecrire_historique(
            conn, patient_id, _nom_patient(dict(ligne)), "Consultation",
            f"Nouvelle consultation ({CATEGORIES.get(categorie, '')}) — Motif : {motif}")
        if valeurs_paiement:
            _inserer_paiement(conn, valeurs_paiement, consultation_id=cid)
    LOG.info("Consultation enregistrée (patient=%s, consultation=%s, paiement=%s)",
             patient_id, cid, bool(paiement))
    return cid


def creer_patient_avec_consultation(valeurs, consultation=None):
    """Crée le patient et, si fourni, sa première consultation — en une seule transaction.

    `consultation` : None ou dict {"date", "motif", "categorie", "donnees"} avec, en option, "paiement"
    (même forme que pour creer_consultation) : l'encaissement est alors créé dans la même transaction.
    Retourne l'id du patient. En cas d'erreur, rien n'est enregistré."""
    with transaction() as conn:
        pid = _ecrire_patient(conn, valeurs)
        nom = _nom_patient(valeurs)
        valeurs_paiement = None
        if consultation is not None and consultation.get("paiement"):
            valeurs_paiement = _preparer_paiement(consultation["paiement"], _nom_encaissement(valeurs), pid, conn)
        _ecrire_historique(conn, pid, nom, "Création", "Création de la fiche patient.")
        if consultation is not None:
            categorie = consultation["categorie"]
            motif = consultation["motif"]
            cid = _ecrire_consultation(conn, pid, consultation["date"], motif, categorie,
                                       consultation["donnees"])
            _ecrire_historique(
                conn, pid, nom, "Consultation",
                f"Consultation initiale enregistrée à la création ({CATEGORIES.get(categorie, '')})"
                f" — Motif : {motif}")
            if valeurs_paiement:
                _inserer_paiement(conn, valeurs_paiement, consultation_id=cid)
    LOG.info("Patient créé (id=%s, consultation initiale=%s, paiement=%s)", pid, consultation is not None,
             bool(valeurs_paiement))
    return pid


def _consultation_depuis_ligne(ligne, avec_donnees=True):
    d = dict(ligne)
    brut = d.pop("donnees_json", None)
    if avec_donnees:
        try:
            donnees = json.loads(brut) if brut else {}
        except (ValueError, TypeError):
            donnees = {}
        d["donnees"] = donnees if isinstance(donnees, dict) else {}
    return d


def lire_consultation(consultation_id):
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM consultations WHERE id = ?", (consultation_id,)).fetchone()
    return _consultation_depuis_ligne(ligne) if ligne else None


def _cle_recente(consultation):
    """Clé de tri « la plus récente d'abord » (avec reverse=True) : DATE de la consultation (« jj/mm/aaaa »,
    pas l'ordre de saisie), puis ordre d'enregistrement pour une même date. Date illisible : en dernier."""
    try:
        jour = datetime.strptime((consultation.get("date_consultation") or "").strip(), "%d/%m/%Y").date()
        return (1, jour.toordinal(), consultation["id"])
    except ValueError:
        return (0, 0, consultation["id"])


def derniere_consultation(patient_id, categorie):
    """Consultation la plus récente (par DATE de consultation) d'un patient pour un type donné, ou None.
    Une consultation saisie après coup avec une date ancienne n'est donc pas « la dernière »."""
    with closing(db()) as conn:
        lignes = conn.execute("SELECT * FROM consultations WHERE patient_id = ? AND categorie = ?",
                              (patient_id, categorie)).fetchall()
    if not lignes:
        return None
    return max((_consultation_depuis_ligne(l) for l in lignes), key=_cle_recente)


def lister_consultations_patient(patient_id):
    """Consultations d'un patient, les plus récentes d'abord PAR DATE de consultation (voir _cle_recente) :
    la première est « la dernière consultation » de la fiche. `nb_paiements` : nombre de paiements
    enregistrés en base ; `a_paiement` : au moins un (0 = « paiement manquant »)."""
    with closing(db()) as conn:
        lignes = conn.execute(
            f"SELECT c.*, {_SQL_NB_PAIEMENTS} FROM consultations c WHERE c.patient_id = ?",
            (patient_id,)).fetchall()
    consultations = sorted((_consultation_depuis_ligne(l) for l in lignes), key=_cle_recente, reverse=True)
    for c in consultations:
        c["a_paiement"] = c["nb_paiements"] > 0
    return consultations


# Nombre de paiements d'une consultation, dans la MÊME requête que la liste (pas de requête par ligne) ;
# sous-requête servie par l'index idx_paiements_consultation.
_SQL_NB_PAIEMENTS = "(SELECT COUNT(*) FROM paiements pa WHERE pa.consultation_id = c.id) AS nb_paiements"


def lister_toutes_consultations(recherche="", categorie=None, avec_donnees=False):
    """Liste toutes les consultations avec le nom du patient.
    Le contenu détaillé (JSON) n'est chargé que si `avec_donnees` est vrai."""
    colonne_json = "c.donnees_json," if avec_donnees else ""
    sql = f"""
        SELECT
            c.id,
            c.patient_id,
            c.date_consultation,
            c.motif,
            c.categorie,
            {colonne_json}
            {_SQL_NB_PAIEMENTS},
            p.nom AS nom_patient,
            p.prenom AS prenom_patient
        FROM consultations c
        JOIN patients p ON p.id = c.patient_id
        WHERE 1 = 1
    """
    params = []

    if recherche.strip():
        echappe = recherche.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        terme = f"%{echappe}%"
        sql += """
            AND (
                p.nom LIKE ? ESCAPE '\\'
                OR p.prenom LIKE ? ESCAPE '\\'
                OR c.motif LIKE ? ESCAPE '\\'
                OR c.date_consultation LIKE ? ESCAPE '\\'
            )
        """
        params.extend([terme, terme, terme, terme])

    if categorie:
        sql += " AND c.categorie = ?"
        params.append(categorie)

    sql += " ORDER BY c.id DESC"

    with closing(db()) as conn:
        lignes = conn.execute(sql, params).fetchall()
    consultations = [_consultation_depuis_ligne(l, avec_donnees) for l in lignes]
    for c in consultations:
        c["a_paiement"] = c["nb_paiements"] > 0
    return consultations


# =============================================================================
#  HISTORIQUE
# =============================================================================

def _ecrire_historique(conn, patient_id, patient_nom, action, details, old_data=None):
    old_json = json.dumps(old_data, ensure_ascii=False) if old_data else None
    conn.execute("""
        INSERT INTO historique (patient_id, patient, date_heure, action, details, old_data)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (patient_id, patient_nom, _maintenant(), action, details, old_json))


def ajouter_historique(patient_id, patient_nom, action, details, old_data=None):
    with transaction() as conn:
        _ecrire_historique(conn, patient_id, patient_nom, action, details, old_data)


def lister_historique(limite=100):
    with closing(db()) as conn:
        lignes = conn.execute("SELECT * FROM historique ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    return [dict(l) for l in lignes]


def lire_historique(histo_id):
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM historique WHERE id = ?", (histo_id,)).fetchone()
    return dict(ligne) if ligne else None


def purger_historique_supprimes(jours=JOURS_HISTORIQUE_PATIENT_SUPPRIME, maintenant=None):
    """Supprime tout l'historique (y compris les états antérieurs restaurables) des patients
    supprimés depuis plus de `jours` jours. Retourne le nombre de patients purgés.

    Prudence : un patient qui existe encore, ou une date de suppression illisible, ne
    déclenche jamais de purge."""
    maintenant = maintenant or datetime.now()
    limite = maintenant - timedelta(days=jours)
    purges = 0
    illisibles = 0
    with transaction() as conn:
        lignes = conn.execute(
            "SELECT patient_id, date_heure FROM historique "
            "WHERE action = 'Suppression' AND patient_id IS NOT NULL").fetchall()
        for ligne in lignes:
            try:
                date_suppression = datetime.strptime(ligne["date_heure"], FORMAT_DATE_HEURE)
            except (ValueError, TypeError):
                illisibles += 1
                continue
            if date_suppression > limite:
                continue
            if conn.execute("SELECT 1 FROM patients WHERE id = ?", (ligne["patient_id"],)).fetchone():
                continue
            conn.execute("DELETE FROM historique WHERE patient_id = ?", (ligne["patient_id"],))
            purges += 1
    if purges or illisibles:
        LOG.info("Purge de l'historique : %s patient(s) purgé(s), %s date(s) illisible(s)",
                 purges, illisibles)
    return purges


# =============================================================================
#  DOSSIERS ET FICHIERS JOINTS  (dossier_id / parent_id NULL = racine du patient)
# =============================================================================

def init_db_fichiers():
    with transaction() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dossiers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                parent_id INTEGER,
                nom TEXT NOT NULL,
                cree_le TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fichiers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                dossier_id INTEGER,
                nom TEXT NOT NULL,
                chemin TEXT,
                taille INTEGER DEFAULT 0,
                ajoute_le TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dossiers_patient ON dossiers(patient_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fichiers_patient ON fichiers(patient_id)")


def lister_dossiers(pid, parent_id=None):
    with closing(db()) as conn:
        rows = conn.execute(
            "SELECT * FROM dossiers WHERE patient_id = ? AND parent_id IS ? ORDER BY nom COLLATE NOCASE",
            (pid, parent_id)).fetchall()
    return [dict(r) for r in rows]


def lister_tous_dossiers(pid):
    with closing(db()) as conn:
        rows = conn.execute("SELECT * FROM dossiers WHERE patient_id = ?", (pid,)).fetchall()
    return [dict(r) for r in rows]


def lire_dossier(did):
    if not did:
        return None
    with closing(db()) as conn:
        row = conn.execute("SELECT * FROM dossiers WHERE id = ?", (did,)).fetchone()
    return dict(row) if row else None


def creer_dossier(pid, nom, parent_id=None):
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO dossiers (patient_id, parent_id, nom, cree_le) VALUES (?, ?, ?, ?)",
            (pid, parent_id, nom, _maintenant()))
        return cur.lastrowid


def renommer_dossier(did, nom):
    with transaction() as conn:
        conn.execute("UPDATE dossiers SET nom = ? WHERE id = ?", (nom, did))


def supprimer_dossiers_rows(ids):
    with transaction() as conn:
        conn.executemany("DELETE FROM dossiers WHERE id = ?", [(i,) for i in ids])


def lister_fichiers(pid, dossier_id=None):
    with closing(db()) as conn:
        rows = conn.execute(
            "SELECT * FROM fichiers WHERE patient_id = ? AND dossier_id IS ? ORDER BY nom COLLATE NOCASE",
            (pid, dossier_id)).fetchall()
    return [dict(r) for r in rows]


def lister_tous_fichiers(pid):
    with closing(db()) as conn:
        rows = conn.execute("SELECT * FROM fichiers WHERE patient_id = ?", (pid,)).fetchall()
    return [dict(r) for r in rows]


def lire_fichier(fid):
    if not fid:
        return None
    with closing(db()) as conn:
        row = conn.execute("SELECT * FROM fichiers WHERE id = ?", (fid,)).fetchone()
    return dict(row) if row else None


def creer_fichier(pid, dossier_id, nom, taille=0):
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO fichiers (patient_id, dossier_id, nom, chemin, taille, ajoute_le) "
            "VALUES (?, ?, ?, '', ?, ?)", (pid, dossier_id, nom, taille, _maintenant()))
        return cur.lastrowid


def maj_chemin_fichier(fid, chemin):
    with transaction() as conn:
        conn.execute("UPDATE fichiers SET chemin = ? WHERE id = ?", (chemin, fid))


def renommer_fichier(fid, nom):
    with transaction() as conn:
        conn.execute("UPDATE fichiers SET nom = ? WHERE id = ?", (nom, fid))


def supprimer_fichiers_rows(ids):
    with transaction() as conn:
        conn.executemany("DELETE FROM fichiers WHERE id = ?", [(i,) for i in ids])


def compter_pour_patient(pid):
    """(nombre de consultations, nombre de dossiers, nombre de fichiers) d'un patient."""
    with closing(db()) as conn:
        nb_c = conn.execute("SELECT COUNT(*) FROM consultations WHERE patient_id = ?", (pid,)).fetchone()[0]
        nb_d = conn.execute("SELECT COUNT(*) FROM dossiers WHERE patient_id = ?", (pid,)).fetchone()[0]
        nb_f = conn.execute("SELECT COUNT(*) FROM fichiers WHERE patient_id = ?", (pid,)).fetchone()[0]
    return nb_c, nb_d, nb_f


def compter_fichiers_hors_dossier(pid, nom_dossier_racine):
    """(nombre de dossiers, nombre de fichiers) d'un patient HORS du dossier racine `nom_dossier_racine`
    (insensible à la casse) et de tous ses sous-dossiers. Sert au résumé « Autres » de la fiche."""
    with closing(db()) as conn:
        row = conn.execute("""
            WITH RECURSIVE exclus(id) AS (
                SELECT id FROM dossiers
                 WHERE patient_id = ? AND parent_id IS NULL AND nom = ? COLLATE NOCASE
                UNION ALL
                SELECT d.id FROM dossiers d JOIN exclus e ON d.parent_id = e.id
            )
            SELECT (SELECT COUNT(*) FROM dossiers WHERE patient_id = ? AND id NOT IN exclus),
                   (SELECT COUNT(*) FROM fichiers WHERE patient_id = ?
                       AND (dossier_id IS NULL OR dossier_id NOT IN exclus))
        """, (pid, nom_dossier_racine, pid, pid)).fetchone()
    return row[0], row[1]


# =============================================================================
#  DOCUMENTS GÉNÉRÉS (suivi des fichiers Word produits, pour retrouver leur version annotée)
# =============================================================================

def init_db_documents():
    with transaction() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS documents_generes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                consultation_id INTEGER,
                cle_doc TEXT,
                libelle TEXT,
                nom TEXT,
                chemin TEXT,
                genere_le TEXT,
                taille INTEGER,
                modifie_ts REAL,
                fichier_id INTEGER,
                importe_le TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_docs_generes_patient ON documents_generes(patient_id)")
        cols = {r[1] for r in conn.execute("PRAGMA table_info(documents_generes)")}
        if "copie_fichier_id" not in cols:
            # Copie du document dans la fiche du patient (dossier « Documents générés »)
            conn.execute("ALTER TABLE documents_generes ADD COLUMN copie_fichier_id INTEGER")


def lier_copie_document(doc_id, fichier_id):
    """Relie un document généré à sa copie dans la fiche du patient."""
    with transaction() as conn:
        conn.execute("UPDATE documents_generes SET copie_fichier_id = ? WHERE id = ?", (fichier_id, doc_id))


def supprimer_document_genere(doc_id):
    """Retire un document du suivi (ne touche à aucun fichier)."""
    with transaction() as conn:
        conn.execute("DELETE FROM documents_generes WHERE id = ?", (doc_id,))


def deplacer_elements(pid, cible_id, dossiers, fichiers):
    """Range des dossiers et des fichiers du patient dans le dossier `cible_id`, en UNE transaction (tout ou
    rien). `dossiers` / `fichiers` : [(id, nouveau nom)]. Seule l'arborescence en base change : les fichiers
    sur le disque ne bougent pas."""
    with transaction() as conn:
        for did, nom in dossiers:
            conn.execute("UPDATE dossiers SET parent_id = ?, nom = ? WHERE id = ? AND patient_id = ?",
                         (cible_id, nom, did, pid))
        for fid, nom in fichiers:
            conn.execute("UPDATE fichiers SET dossier_id = ?, nom = ? WHERE id = ? AND patient_id = ?",
                         (cible_id, nom, fid, pid))


def enregistrer_document_genere(patient_id, consultation_id, cle_doc, libelle, chemin):
    """Mémorise un document généré : chemin, taille et date de modification au moment de la génération
    (servent à repérer plus tard qu'il a été annoté). Retourne l'id."""
    stat = os.stat(chemin)
    with transaction() as conn:
        cur = conn.execute("""
            INSERT INTO documents_generes
                (patient_id, consultation_id, cle_doc, libelle, nom, chemin, genere_le, taille, modifie_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (patient_id, consultation_id, cle_doc, libelle, os.path.basename(chemin), chemin,
              _maintenant(), stat.st_size, stat.st_mtime))
        return cur.lastrowid


def lister_documents_generes(patient_id):
    with closing(db()) as conn:
        rows = conn.execute("SELECT * FROM documents_generes WHERE patient_id = ? ORDER BY id DESC",
                            (patient_id,)).fetchall()
    return [dict(r) for r in rows]


def lire_document_genere(doc_id):
    with closing(db()) as conn:
        row = conn.execute("SELECT * FROM documents_generes WHERE id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def marquer_document_importe(doc_id, fichier_id):
    with transaction() as conn:
        conn.execute("UPDATE documents_generes SET fichier_id = ?, importe_le = ? WHERE id = ?",
                     (fichier_id, _maintenant(), doc_id))


# =============================================================================
#  ENCAISSEMENTS (comptabilité)
# =============================================================================

def init_db_paiements():
    with transaction() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paiements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                patient_nom TEXT NOT NULL,
                consultation_id INTEGER,
                document_cle TEXT,
                date_paiement TEXT NOT NULL,
                type_prestation TEXT NOT NULL,
                prix REAL NOT NULL,
                tva TEXT NOT NULL,
                moyen TEXT NOT NULL,
                cree_le TEXT,
                modifie_ts REAL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paiements_date ON paiements(date_paiement)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paiements_consultation ON paiements(consultation_id)")
        # Une consultation peut avoir PLUSIEURS paiements, mais AU PLUS UN par type de prestation (pas
        # d'acompte/solde), garanti par la base elle-même. Migration : l'ancien index « un seul paiement par
        # consultation » est remplacé (toute base qu'il acceptait est acceptée par le nouveau). Si une
        # ancienne base contient déjà des doublons, l'index ne peut pas être créé : on n'empêche pas
        # l'application de démarrer (le contrôle de _inserer_paiement reste actif) et on le signale dans le
        # journal. Idempotent : sans effet à partir du 2e démarrage.
        conn.execute("DROP INDEX IF EXISTS ux_paiements_consultation")
        try:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_paiements_consultation_prestation "
                         "ON paiements(consultation_id, type_prestation) WHERE consultation_id IS NOT NULL")
        except sqlite3.IntegrityError:
            LOG.warning("Index unique des paiements non créé : des consultations ont déjà plusieurs paiements "
                        "du même type")


def _libelles_prestations(conn=None):
    """Prestations acceptées pour un encaissement : tout le catalogue (les 5 livrées + celles créées dans
    Paramètres). `conn` : connexion de la transaction en cours, pour ne pas en ouvrir une seconde."""
    if conn is not None:
        return [r[0] for r in conn.execute("SELECT libelle FROM prestations")]
    with closing(db()) as c:
        return [r[0] for r in c.execute("SELECT libelle FROM prestations")]


def _verifier_paiement(valeurs, conn=None):
    compta.valider_encaissement(valeurs["date_paiement"], valeurs["type_prestation"], valeurs["prix"],
                                valeurs["tva"], valeurs["moyen"], types=_libelles_prestations(conn))
    if not (valeurs.get("patient_nom") or "").strip():
        raise ValueError("Indiquez le patient.")


def _journal_paiement(conn, valeurs, verbe):
    _ecrire_historique(
        conn, valeurs.get("patient_id"), valeurs["patient_nom"], "Encaissement",
        f"{verbe} : {compta.formater_prix(valeurs['prix'])} — {valeurs['type_prestation']} — "
        f"{valeurs['moyen']} — TVA {valeurs['tva']} — {compta.iso_vers_fr(valeurs['date_paiement'])}")


def _inserer_paiement(conn, valeurs, consultation_id=None):
    """INSERT d'un encaissement déjà validé + sa ligne d'historique, dans la transaction `conn`.
    Un paiement n'est jamais lié à un document (`document_cle` reste NULL : colonne conservée pour les
    anciennes données). Lève ValueError si la consultation a déjà un paiement de CE type de prestation
    (plusieurs paiements par consultation, au plus un par type)."""
    doublon = _message_doublon(valeurs["type_prestation"])
    if consultation_id is not None and _paiement_du_type_existe(conn, consultation_id, valeurs["type_prestation"]):
        raise ValueError(doublon)
    try:
        cur = conn.execute("""
            INSERT INTO paiements (patient_id, patient_nom, consultation_id, document_cle, date_paiement,
                                   type_prestation, prix, tva, moyen, cree_le, modifie_ts)
            VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)
        """, (valeurs["patient_id"], valeurs["patient_nom"], consultation_id,
              valeurs["date_paiement"], valeurs["type_prestation"], valeurs["prix"], valeurs["tva"],
              valeurs["moyen"], _maintenant(), time.time()))
    except sqlite3.IntegrityError:
        raise ValueError(doublon) from None
    _journal_paiement(conn, valeurs, "Encaissement enregistré")
    return cur.lastrowid


def _message_doublon(type_prestation):
    """Message du refus d'un 2e paiement du même type (le type de prestation n'est pas une donnée patient)."""
    return f"Cette consultation a déjà un paiement « {type_prestation} »."


def _paiement_du_type_existe(conn, consultation_id, type_prestation, sauf_id=None):
    """True si la consultation a déjà un paiement de ce type (hors paiement `sauf_id`)."""
    return conn.execute(
        "SELECT 1 FROM paiements WHERE consultation_id = ? AND type_prestation = ? AND id IS NOT ?",
        (consultation_id, type_prestation, sauf_id)).fetchone() is not None


def _preparer_paiement(paiement, patient_nom, patient_id, conn=None):
    """Valide un paiement saisi avec une consultation (même contrôle que l'onglet Comptabilité) et
    retourne ses valeurs normalisées. Lève ValueError (message lisible) s'il est invalide."""
    valeurs = {"patient_id": patient_id, "patient_nom": (patient_nom or "").strip(),
               "date_paiement": paiement.get("date_paiement"),
               "type_prestation": paiement.get("type_prestation"), "prix": paiement.get("prix", ""),
               "tva": paiement.get("tva"), "moyen": paiement.get("moyen")}
    _verifier_paiement(valeurs, conn)
    valeurs["prix"] = compta.lire_prix(valeurs["prix"])
    return valeurs


def creer_paiement(patient_id, patient_nom, date_paiement, type_prestation, prix, tva, moyen,
                   consultation_id=None):
    """Enregistre un encaissement. `date_paiement` au format ISO (AAAA-MM-JJ). Retourne son id.
    Lève ValueError si une valeur est invalide (moyen de paiement obligatoire, prix valide…) ou si la
    consultation indiquée a déjà un paiement de ce type de prestation."""
    valeurs = {"patient_id": patient_id, "patient_nom": (patient_nom or "").strip(),
               "date_paiement": date_paiement, "type_prestation": type_prestation,
               "prix": compta.lire_prix(prix), "tva": tva, "moyen": moyen}
    _verifier_paiement(valeurs)
    with transaction() as conn:
        return _inserer_paiement(conn, valeurs, consultation_id)


def enregistrer_paiement_consultation(consultation_id, date_paiement, type_prestation, prix, tva, moyen):
    """Paiement d'une consultation existante (une transaction). Point d'entrée unique pour « Ajouter un
    paiement » (détails de la consultation) et la régularisation depuis l'onglet Comptabilité. (Les
    attestations ne créent jamais de paiement : elles reprennent celui de leur prestation.)

    Le patient et son nom sont relus en base : ils ne viennent jamais de l'interface. Lève ValueError si la
    consultation n'existe pas, si elle a déjà un paiement de CE type de prestation (jamais de doublon,
    jamais de mise à jour silencieuse) ou si une valeur est invalide. Un paiement d'un AUTRE type est
    accepté (ex. semelles faites après la consultation). Retourne l'id du paiement."""
    with transaction() as conn:
        ligne = conn.execute(
            "SELECT c.patient_id, p.nom, p.prenom FROM consultations c "
            "JOIN patients p ON p.id = c.patient_id WHERE c.id = ?", (consultation_id,)).fetchone()
        if ligne is None:
            raise ValueError("Consultation introuvable.")
        valeurs = _preparer_paiement(
            {"date_paiement": date_paiement, "type_prestation": type_prestation, "prix": prix,
             "tva": tva, "moyen": moyen}, _nom_encaissement(dict(ligne)), ligne["patient_id"], conn)
        pid = _inserer_paiement(conn, valeurs, consultation_id)
    LOG.info("Paiement enregistré pour une consultation (consultation=%s)", consultation_id)
    return pid


def lire_paiement(paiement_id):
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM paiements WHERE id = ?", (paiement_id,)).fetchone()
    return dict(ligne) if ligne else None


def modifier_paiement(paiement_id, **champs):
    """Modifie un encaissement (champs : patient_id, patient_nom, date_paiement, type_prestation, prix,
    tva, moyen). Même validation qu'à la création. Lève ValueError si le nouveau type de prestation est
    déjà payé pour la même consultation (au plus un paiement par type)."""
    actuel = lire_paiement(paiement_id)
    if actuel is None:
        raise ValueError("Encaissement introuvable.")
    inconnus = set(champs) - {"patient_id", "patient_nom", "date_paiement", "type_prestation", "prix", "tva", "moyen"}
    if inconnus:
        raise KeyError(f"Champ inconnu : {sorted(inconnus)}")
    if actuel.get("consultation_id") is not None:
        # Un paiement lié à une consultation reste celui du patient de cette consultation.
        if ("patient_id" in champs and champs["patient_id"] != actuel["patient_id"]) or \
                ("patient_nom" in champs and (champs["patient_nom"] or "").strip() != actuel["patient_nom"]):
            raise ValueError("Le patient d'un paiement lié à une consultation ne peut pas être modifié.")
    nouveau = {**actuel, **champs}
    nouveau["prix"] = compta.lire_prix(nouveau["prix"])
    nouveau["patient_nom"] = (nouveau["patient_nom"] or "").strip()
    _verifier_paiement(nouveau)
    doublon = _message_doublon(nouveau["type_prestation"])
    with transaction() as conn:
        if actuel.get("consultation_id") is not None and _paiement_du_type_existe(
                conn, actuel["consultation_id"], nouveau["type_prestation"], sauf_id=paiement_id):
            raise ValueError(doublon)
        try:
            conn.execute("""
                UPDATE paiements SET patient_id = ?, patient_nom = ?, date_paiement = ?, type_prestation = ?,
                                     prix = ?, tva = ?, moyen = ?, modifie_ts = ?
                WHERE id = ?
            """, (nouveau["patient_id"], nouveau["patient_nom"], nouveau["date_paiement"],
                  nouveau["type_prestation"], nouveau["prix"], nouveau["tva"], nouveau["moyen"],
                  time.time(), paiement_id))
        except sqlite3.IntegrityError:
            raise ValueError(doublon) from None
        _journal_paiement(conn, nouveau, "Encaissement modifié")


def supprimer_paiement(paiement_id):
    actuel = lire_paiement(paiement_id)
    if actuel is None:
        return
    with transaction() as conn:
        conn.execute("DELETE FROM paiements WHERE id = ?", (paiement_id,))
        # Un encaissement supprimé change le mois concerné : on le note pour détecter un fichier périmé.
        _journal_paiement(conn, actuel, "Encaissement supprimé")


def lire_paiement_consultation(consultation_id):
    """Le PREMIER paiement enregistré pour une consultation (plus petit id), ou None s'il n'y en a pas.
    Conservée pour compatibilité : une consultation peut avoir plusieurs paiements (un par type de
    prestation), voir lister_paiements_consultation et lire_paiement_consultation_prestation."""
    if consultation_id is None:
        return None
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM paiements WHERE consultation_id = ? ORDER BY id LIMIT 1",
                             (consultation_id,)).fetchone()
    return dict(ligne) if ligne else None


def lister_paiements_consultation(consultation_id):
    """Tous les paiements d'une consultation (au plus un par type de prestation), par date puis ordre
    d'enregistrement. Liste vide si elle n'en a aucun (« paiement manquant »)."""
    if consultation_id is None:
        return []
    with closing(db()) as conn:
        lignes = conn.execute("SELECT * FROM paiements WHERE consultation_id = ? ORDER BY date_paiement, id",
                              (consultation_id,)).fetchall()
    return [dict(l) for l in lignes]


def lire_paiement_consultation_prestation(consultation_id, type_prestation):
    """Le paiement de ce type de prestation pour cette consultation (un seul possible), ou None."""
    if consultation_id is None or not type_prestation:
        return None
    with closing(db()) as conn:
        ligne = conn.execute(
            "SELECT * FROM paiements WHERE consultation_id = ? AND type_prestation = ? ORDER BY id LIMIT 1",
            (consultation_id, type_prestation)).fetchone()
    return dict(ligne) if ligne else None


def mois_consultation(date_fr):
    """(année, mois) d'une date de consultation « jj/mm/aaaa », ou None si elle est illisible."""
    try:
        jour = datetime.strptime((date_fr or "").strip(), "%d/%m/%Y")
    except ValueError:
        return None
    return jour.year, jour.month


def lister_consultations_sans_paiement(patient_id=None, mois=None):
    """Consultations qui n'ont aucun paiement enregistré (statut déduit de la base, rien n'est stocké),
    de la plus récente à la plus ancienne, avec le nom du patient. `patient_id` limite à un patient ;
    `mois` = (année, mois) limite aux consultations DATÉES de ce mois (regroupement par mois comptable)."""
    sql = """
        SELECT c.id, c.patient_id, c.date_consultation, c.motif, c.categorie,
               p.nom AS nom_patient, p.prenom AS prenom_patient
        FROM consultations c
        JOIN patients p ON p.id = c.patient_id
        WHERE NOT EXISTS (SELECT 1 FROM paiements pa WHERE pa.consultation_id = c.id)
    """
    params = []
    if patient_id is not None:
        sql += " AND c.patient_id = ?"
        params.append(patient_id)
    sql += " ORDER BY c.id DESC"
    with closing(db()) as conn:
        lignes = [dict(l) for l in conn.execute(sql, params).fetchall()]
    if mois is not None:
        lignes = [l for l in lignes if mois_consultation(l["date_consultation"]) == tuple(mois)]
    return lignes


def consultations_sans_paiement_du_mois(annee, mois):
    """(liste, nombres) en UN SEUL parcours des consultations sans paiement :
    - liste : celles DATÉES du mois (annee, mois), comme lister_consultations_sans_paiement(mois=…) ;
    - nombres : {(année, mois) ou None: nombre} pour tous les mois, comme compter_sans_paiement_par_mois()."""
    cible = (annee, mois)
    liste, nombres = [], {}
    for ligne in lister_consultations_sans_paiement():
        cle = mois_consultation(ligne["date_consultation"])
        nombres[cle] = nombres.get(cle, 0) + 1
        if cle == cible:
            liste.append(ligne)
    return liste, nombres


def compter_sans_paiement_par_mois():
    """{(année, mois) ou None: nombre} des consultations sans paiement (None = date illisible)."""
    nombres = {}
    for ligne in lister_consultations_sans_paiement():
        cle = mois_consultation(ligne["date_consultation"])
        nombres[cle] = nombres.get(cle, 0) + 1
    return nombres


def lister_paiements_mois(annee, mois):
    premier, dernier = compta.bornes_mois(annee, mois)
    with closing(db()) as conn:
        lignes = conn.execute(
            "SELECT * FROM paiements WHERE date_paiement BETWEEN ? AND ? ORDER BY date_paiement, id",
            (premier, dernier)).fetchall()
    return [dict(l) for l in lignes]


def mois_avec_paiements():
    """Ensemble des mois (« AAAA-MM ») qui contiennent au moins un encaissement."""
    with closing(db()) as conn:
        lignes = conn.execute("SELECT DISTINCT substr(date_paiement, 1, 7) FROM paiements").fetchall()
    return {l[0] for l in lignes if l[0]}


# =============================================================================
#  CATALOGUE DES PRESTATIONS (prix et TVA proposés à la saisie ; réglables dans Paramètres)
# =============================================================================

def init_db_prestations():
    """Crée la table et y copie les prestations initiales manquantes (jamais d'écrasement : un prix ou une
    TVA réglé dans Paramètres n'est pas réécrit au démarrage)."""
    with transaction() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prestations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                libelle TEXT NOT NULL UNIQUE,
                ordre INTEGER NOT NULL,
                prix REAL,
                tva TEXT,
                categories TEXT NOT NULL DEFAULT ''
            )
        """)
        for ordre, (libelle, categories, prix, tva) in enumerate(CATALOGUE_DEFAUT):
            conn.execute("INSERT OR IGNORE INTO prestations (libelle, ordre, prix, tva, categories) "
                         "VALUES (?, ?, ?, ?, ?)", (libelle, ordre, prix, tva, ",".join(categories)))


def _prestation_depuis_ligne(ligne):
    d = dict(ligne)
    d["categories"] = [c for c in (d["categories"] or "").split(",") if c]
    d["disponible"] = bool(d["categories"]) and d["prix"] is not None and bool(d["tva"])
    return d


def lister_prestations(categorie=None):
    """Prestations du catalogue dans l'ordre des menus. Avec `categorie` (« soins » / « biomeca ») : seulement
    celles que l'on peut proposer pour ce type de consultation (type coché, prix et TVA définis)."""
    with closing(db()) as conn:
        lignes = conn.execute("SELECT * FROM prestations ORDER BY ordre, id").fetchall()
    prestations = [_prestation_depuis_ligne(l) for l in lignes]
    if categorie is not None:
        prestations = [p for p in prestations if p["disponible"] and categorie in p["categories"]]
    return prestations


def lire_prestation(libelle):
    """Une prestation du catalogue par son libellé, ou None."""
    with closing(db()) as conn:
        ligne = conn.execute("SELECT * FROM prestations WHERE libelle = ?", (libelle,)).fetchone()
    return _prestation_depuis_ligne(ligne) if ligne else None


MAX_PRESTATIONS = 40
CARACTERES_INTERDITS = set('*?~,"=<>;[]{}\\|%')      # casseraient les formules et listes du fichier Excel


def nettoyer_libelle(texte):
    """Nom d'une prestation : espaces normalisés, 2 à 40 caractères, sans caractère spécial de formule Excel.
    Lève ValueError (message lisible)."""
    nom = " ".join(str(texte or "").split())
    if len(nom) < 2 or len(nom) > 40:
        raise ValueError("Le nom de la prestation doit contenir de 2 à 40 caractères.")
    if not nom[0].isalnum():
        raise ValueError("Le nom de la prestation doit commencer par une lettre ou un chiffre.")
    interdits = sorted({c for c in nom if c in CARACTERES_INTERDITS or ord(c) < 32})
    if interdits:
        raise ValueError("Caractère(s) non autorisé(s) dans le nom : " + " ".join(interdits))
    return nom


def _cle_nom(texte):
    """Comparaison de noms sans accents ni casse : « Semelles » et « sémelles » sont le même nom."""
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")
    return sans_accents.casefold()


def creer_prestation(libelle, prix, tva, categories):
    """Crée une prestation du catalogue (menu de la consultation, prix et TVA préremplis). Retourne son nom.

    Le prix et la TVA sont obligatoires ; elle doit être proposée dans au moins un type de consultation. Le nom
    ne peut pas doublonner une prestation existante (accents et casse ignorés). Lève ValueError sans rien écrire.
    Une prestation n'est jamais supprimée ni renommée : les paiements enregistrés la citent par son nom."""
    nom = nettoyer_libelle(libelle)
    try:
        valeur_prix = compta.lire_prix(prix)
    except ValueError as exc:
        raise ValueError(f"{nom} : {exc}") from None
    if tva not in compta.TAUX_TVA:
        raise ValueError(f"{nom} : choisissez un taux de TVA.")
    if any(c not in CATEGORIES for c in categories):
        raise ValueError(f"{nom} : type de consultation inconnu.")
    choisies = [c for c in CATEGORIES if c in categories]
    if not choisies:
        raise ValueError(f"{nom} : cochez au moins un type de consultation, sinon elle ne serait proposée nulle part.")
    with transaction() as conn:
        existants = [r[0] for r in conn.execute("SELECT libelle FROM prestations")]
        if len(existants) >= MAX_PRESTATIONS:
            raise ValueError(f"Le catalogue est limité à {MAX_PRESTATIONS} prestations.")
        for existant in existants:
            if _cle_nom(existant) == _cle_nom(nom):
                raise ValueError(f"Une prestation « {existant} » existe déjà.")
        ordre = conn.execute("SELECT COALESCE(MAX(ordre), -1) + 1 FROM prestations").fetchone()[0]
        cur = conn.execute("INSERT INTO prestations (libelle, ordre, prix, tva, categories) VALUES (?, ?, ?, ?, ?)",
                           (nom, ordre, valeur_prix, tva, ",".join(choisies)))
    LOG.info("Prestation créée (id=%s)", cur.lastrowid)
    return nom


def modifier_prestations(modifications):
    """Modifie des prestations en UNE transaction : tout est enregistré, ou rien.

    `modifications` : liste de (libelle, prix, tva, categories). `prix` : texte/nombre, « » ou None = non
    défini ; `tva` : un taux ou « »/None = non défini ; `categories` : types de consultation où elle est
    proposée. Une prestation proposée quelque part doit avoir un prix ET une TVA. Les paiements déjà
    enregistrés ne sont jamais modifiés (ils gardent une copie du prix et de la TVA). Lève ValueError
    (message lisible) sans rien écrire si une valeur est invalide."""
    a_ecrire = []
    for libelle, prix, tva, categories in modifications:
        if lire_prestation(libelle) is None:
            raise ValueError(f"Prestation inconnue : {libelle}.")
        texte_prix = "" if prix is None else str(prix).strip()
        try:
            valeur_prix = compta.lire_prix(texte_prix) if texte_prix else None
        except ValueError as exc:
            raise ValueError(f"{libelle} : {exc}") from None
        if tva and tva not in compta.TAUX_TVA:
            raise ValueError(f"{libelle} : taux de TVA invalide.")
        inconnues = [c for c in categories if c not in CATEGORIES]
        if inconnues:
            raise ValueError(f"{libelle} : type de consultation inconnu.")
        if categories and (valeur_prix is None or not tva):
            raise ValueError(f"{libelle} : renseignez un prix et une TVA pour la proposer "
                             "dans une consultation (ou décochez ses types de consultation).")
        a_ecrire.append((valeur_prix, tva or None, ",".join(c for c in CATEGORIES if c in categories), libelle))
    with transaction() as conn:
        for valeur_prix, tva, categories, libelle in a_ecrire:
            conn.execute("UPDATE prestations SET prix = ?, tva = ?, categories = ? WHERE libelle = ?",
                         (valeur_prix, tva, categories, libelle))
    LOG.info("Catalogue des prestations modifié (%s prestation(s))", len(a_ecrire))
