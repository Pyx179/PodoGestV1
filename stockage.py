"""
Pièces jointes des patients : copie des fichiers sur disque + suivi en base.

Les fichiers sont copiés dans  PodoGest/patients/<id_patient>/<id_fichier>_<nom>
(l'original n'est jamais modifié ni déplacé). L'arborescence de dossiers
affichée dans la fiche est enregistrée en base.
"""

import logging
import os
import re
import sys
import shutil
import subprocess

import reglages
from config import APPDATA_DIR
from database import (
    marquer_document_importe,
    lister_dossiers, lister_tous_dossiers, lire_dossier, creer_dossier, supprimer_dossiers_rows,
    lister_fichiers, lister_tous_fichiers, creer_fichier, maj_chemin_fichier,
    supprimer_fichiers_rows, supprimer_patient, deplacer_elements, compter_fichiers_hors_dossier,
)

LOG = logging.getLogger("podogest")

PATIENTS_DIR = os.path.join(APPDATA_DIR, "patients")   # 1 sous-dossier par patient
DOSSIER_DOCS_GENERES = "Documents générés"
DOSSIER_AUTRES = "Autres"
DOSSIERS_RESERVES = (DOSSIER_DOCS_GENERES, DOSSIER_AUTRES)   # à la racine, gérés par PodoGest
FICHIERS_IGNORES = {"thumbs.db", "desktop.ini", ".ds_store"}


# -------------------------------------------------------------------- chemins

def dossier_patient(pid):
    return os.path.join(PATIENTS_DIR, str(pid))


def chemin_fichier(fichier):
    """Chemin complet sur disque d'une ligne de la table fichiers."""
    return os.path.join(dossier_patient(fichier["patient_id"]), fichier["chemin"])


def _nom_sur(nom):
    propre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nom).strip().strip(".")
    return propre or "fichier"


def nom_libre(nom, existants, est_dossier=False):
    """Retourne `nom`, ou `nom (2)`, `nom (3)`… s'il existe déjà (insensible à la casse)."""
    pris = {e.lower() for e in existants}
    if nom.lower() not in pris:
        return nom
    base, ext = (nom, "") if est_dossier else os.path.splitext(nom)
    n = 2
    while f"{base} ({n}){ext}".lower() in pris:
        n += 1
    return f"{base} ({n}){ext}"


def noms_existants(pid, parent_id=None):
    return ([d["nom"] for d in lister_dossiers(pid, parent_id)]
            + [f["nom"] for f in lister_fichiers(pid, parent_id)])


def ouvrir_fichier(chemin):
    """Ouvre un fichier avec l'application par défaut du système."""
    if sys.platform.startswith("win"):
        os.startfile(chemin)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", chemin])
    else:
        subprocess.Popen(["xdg-open", chemin])


def imprimer_fichier(chemin):
    """Envoie un fichier à l'imprimante par défaut (Windows : commande « imprimer » de l'application
    associée, ex. Excel ; autres systèmes : lp)."""
    if sys.platform.startswith("win"):
        os.startfile(chemin, "print")  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["lp", chemin])


# -------------------------------------------------------------------- ajout

def _ignore(nom):
    """Fichiers techniques à ne jamais importer : verrous Word « ~$… », temporaires, miniatures."""
    bas = nom.lower()
    return bas in FICHIERS_IGNORES or bas.startswith("~$") or bas.endswith(".tmp")


def ajouter_fichier(pid, source, dossier_id=None, nom=None):
    """Copie `source` dans la fiche du patient (sous le nom `nom` si fourni). Retourne l'id du fichier."""
    nom = nom_libre(nom or os.path.basename(source), noms_existants(pid, dossier_id))
    fid = creer_fichier(pid, dossier_id, nom, os.path.getsize(source))
    try:
        os.makedirs(dossier_patient(pid), exist_ok=True)
        stocke = f"{fid}_{_nom_sur(nom)}"
        shutil.copy2(source, os.path.join(dossier_patient(pid), stocke))
        maj_chemin_fichier(fid, stocke)
    except Exception:
        supprimer_fichiers_rows([fid])
        raise
    return fid


def importer_dossier(pid, source, parent_id=None):
    """Importe un dossier du disque (avec ses sous-dossiers). Retourne un résumé."""
    nom = nom_libre(os.path.basename(os.path.normpath(source)) or "Dossier importé",
                    noms_existants(pid, parent_id), est_dossier=True)
    racine = creer_dossier(pid, nom, parent_id)
    bilan = {"dossier_id": racine, "nom": nom, "dossiers": 1, "fichiers": 0, "erreurs": []}

    def parcourir(chemin, did):
        try:
            entrees = sorted(os.scandir(chemin), key=lambda e: e.name.lower())
        except OSError as exc:
            bilan["erreurs"].append(f"{chemin} : {exc}")
            return
        for e in entrees:
            if e.is_dir(follow_symlinks=False):
                sous = creer_dossier(pid, e.name, did)
                bilan["dossiers"] += 1
                parcourir(e.path, sous)
            elif e.is_file() and not _ignore(e.name):
                try:
                    ajouter_fichier(pid, e.path, did)
                    bilan["fichiers"] += 1
                except OSError as exc:
                    bilan["erreurs"].append(f"{e.name} : {exc}")

    parcourir(source, racine)
    return bilan


def _dossier_racine(pid, nom):
    for d in lister_dossiers(pid, None):
        if d["nom"].lower() == nom.lower():
            return d["id"]
    return creer_dossier(pid, nom, None)


def dossier_documents_generes(pid):
    """Retourne l'id du dossier « Documents générés » à la racine (le crée au besoin)."""
    return _dossier_racine(pid, DOSSIER_DOCS_GENERES)


def dossier_autres(pid):
    """Retourne l'id du dossier « Autres » à la racine (le crée au besoin)."""
    return _dossier_racine(pid, DOSSIER_AUTRES)


def resume_autres(pid):
    """(nombre de dossiers, nombre de fichiers) hors « Documents générés », sans compter le dossier
    « Autres » lui-même (son contenu, oui). Pour le résumé de la fiche."""
    nb_d, nb_f = compter_fichiers_hors_dossier(pid, DOSSIER_DOCS_GENERES)
    if any(d["nom"].lower() == DOSSIER_AUTRES.lower() for d in lister_dossiers(pid, None)):
        nb_d -= 1
    return max(nb_d, 0), nb_f


def est_dossier_reserve(dossier):
    """True pour les dossiers « Documents générés » et « Autres » de la racine (ni renommés ni supprimés)."""
    return bool(dossier) and dossier.get("parent_id") is None and \
        dossier["nom"].lower() in {n.lower() for n in DOSSIERS_RESERVES}


def organiser_racine(pid):
    """Racine du patient = « Documents générés » + « Autres » : crée ces deux dossiers au besoin et range
    dans « Autres » tout ce qui se trouve encore à la racine (fichiers joints avant cette organisation).
    Arborescence en base seulement (rien ne bouge sur le disque), en une transaction ; un nom déjà pris
    dans « Autres » devient « nom (2) ». Retourne le nombre d'éléments rangés."""
    id_docs = dossier_documents_generes(pid)
    id_autres = dossier_autres(pid)
    a_ranger_d = [d for d in lister_dossiers(pid, None) if d["id"] not in (id_docs, id_autres)]
    a_ranger_f = lister_fichiers(pid, None)
    if not (a_ranger_d or a_ranger_f):
        return 0
    pris = noms_existants(pid, id_autres)
    dossiers, fichiers = [], []
    for d in a_ranger_d:
        nom = nom_libre(d["nom"], pris, est_dossier=True)
        pris.append(nom)
        dossiers.append((d["id"], nom))
    for f in a_ranger_f:
        nom = nom_libre(f["nom"], pris)
        pris.append(nom)
        fichiers.append((f["id"], nom))
    deplacer_elements(pid, id_autres, dossiers, fichiers)
    LOG.info("Racine du patient %s organisée : %d élément(s) rangé(s) dans « Autres »", pid,
             len(dossiers) + len(fichiers))
    return len(dossiers) + len(fichiers)


# -------------------------------------------------------------------- suppression

def sous_arbre(pid, did):
    """Ids du dossier `did` et de tous ses sous-dossiers."""
    tous = lister_tous_dossiers(pid)
    ids, pile = [did], [did]
    while pile:
        courant = pile.pop()
        for d in tous:
            if d["parent_id"] == courant and d["id"] not in ids:
                ids.append(d["id"])
                pile.append(d["id"])
    return ids


def contenu_dossier(pid, did):
    """(nombre de sous-dossiers, nombre de fichiers) contenus, à n'importe quelle profondeur."""
    ids = sous_arbre(pid, did)
    nb_f = sum(1 for f in lister_tous_fichiers(pid) if f["dossier_id"] in ids)
    return len(ids) - 1, nb_f


def _supprimer_sur_disque(fichier):
    try:
        os.remove(chemin_fichier(fichier))
    except FileNotFoundError:
        pass


def supprimer_fichier(fichier):
    _supprimer_sur_disque(fichier)
    supprimer_fichiers_rows([fichier["id"]])


def supprimer_dossier(pid, did):
    """Supprime un dossier, ses sous-dossiers et tous les fichiers qu'ils contiennent."""
    ids = sous_arbre(pid, did)
    fichiers = [f for f in lister_tous_fichiers(pid) if f["dossier_id"] in ids]
    for f in fichiers:
        _supprimer_sur_disque(f)
    supprimer_fichiers_rows([f["id"] for f in fichiers])
    supprimer_dossiers_rows(ids)
    return len(fichiers)


def supprimer_patient_complet(pid, nom_historique=None, details_historique=None):
    """Supprime le patient : base de données (une transaction), puis ses fichiers sur disque.

    La base est traitée en premier : si elle échoue, aucun fichier n'est perdu.
    Retourne la liste des éléments du disque qui n'ont PAS pu être supprimés (fichier ouvert
    dans un autre programme, droits insuffisants…) — liste vide si tout est supprimé."""
    supprimer_patient(pid, nom_historique, details_historique)

    echecs = []
    dossier = dossier_patient(pid)
    if os.path.isdir(dossier):
        if sys.version_info >= (3, 12):
            shutil.rmtree(dossier, onexc=lambda fonction, chemin, exc: echecs.append(chemin))
        else:
            shutil.rmtree(dossier, onerror=lambda fonction, chemin, exc: echecs.append(chemin))
    if echecs:
        LOG.warning("Suppression du patient %s : %s élément(s) du disque non supprimé(s)",
                    pid, len(echecs))
    return echecs


# -------------------------------------------------------------------- navigation

def chemin_dossier_noms(did):
    """Liste des noms depuis la racine jusqu'au dossier `did` (pour le fil d'Ariane)."""
    noms = []
    vus = set()
    while did and did not in vus:
        vus.add(did)
        d = lire_dossier(did)
        if not d:
            break
        noms.append(d["nom"])
        did = d["parent_id"]
    return list(reversed(noms))


# -------------------------------------------------------------------- documents générés / annotés

ETAT_ABSENT = "absent"          # introuvable dans le dossier de sortie
ETAT_INCHANGE = "inchange"      # tel qu'il a été généré
ETAT_MODIFIE = "modifie"        # modifié (ex. annoté au stylet) ou version annotée à côté (ex. PDF)


def _variantes(doc, noms_dossier):
    """Fichiers du dossier de sortie qui ressemblent à `doc` : même début de nom (« …-annoté.pdf »,
    copie de conflit OneDrive…), hors verrous Word et hors le fichier d'origine lui-même."""
    dossier = os.path.dirname(doc["chemin"])
    base = os.path.splitext(os.path.basename(doc["chemin"]))[0].lower()
    trouves = []
    for nom in noms_dossier:
        if _ignore(nom) or nom.lower() == os.path.basename(doc["chemin"]).lower():
            continue
        if nom.lower().startswith(base):
            chemin = os.path.join(dossier, nom)
            try:
                trouves.append((os.stat(chemin).st_mtime, chemin))
            except OSError:
                pass
    return [c for _, c in sorted(trouves, reverse=True)]


def chemin_document(doc):
    """Chemin d'un document généré. Si le fichier n'est plus là où il a été écrit (dossier de l'application
    déplacé, autre disque), on le cherche par son nom dans le dossier de sortie actuel."""
    chemin = doc["chemin"]
    if os.path.exists(chemin):
        return chemin
    autre = os.path.join(reglages.dossier_sortie(), os.path.basename(chemin))
    return autre if os.path.exists(autre) else chemin


def etats_documents_generes(docs):
    """{id: (état, [fichiers candidats])} pour des documents générés.

    Ne lit QUE les métadonnées (taille, date) : cela ne force pas OneDrive à télécharger un fichier
    « en ligne seulement ». Le contenu n'est lu qu'à l'importation."""
    listings = {}
    resultat = {}
    for doc in docs:
        doc = {**doc, "chemin": chemin_document(doc)}
        dossier = os.path.dirname(doc["chemin"])
        if dossier not in listings:
            try:
                listings[dossier] = os.listdir(dossier)
            except OSError:
                listings[dossier] = []
        variantes = _variantes(doc, listings[dossier])
        try:
            st = os.stat(doc["chemin"])
        except OSError:
            st = None
        candidats = list(variantes)
        if st is None:
            etat = ETAT_MODIFIE if variantes else ETAT_ABSENT
        elif st.st_size != doc["taille"] or abs(st.st_mtime - (doc["modifie_ts"] or 0)) > 2:
            etat = ETAT_MODIFIE
            candidats.insert(0, doc["chemin"])
        else:
            etat = ETAT_MODIFIE if variantes else ETAT_INCHANGE
            candidats.insert(0, doc["chemin"])
        resultat[doc["id"]] = (etat, candidats)
    return resultat


def importer_document_annote(pid, doc, source):
    """Copie `source` (version annotée) dans le dossier « Documents générés » du patient, sous le nom
    « <nom du document> (annoté).<extension> ». Jamais d'écrasement. Retourne l'id du fichier."""
    dossier_id = dossier_documents_generes(pid)
    base = os.path.splitext(doc["nom"])[0]
    extension = os.path.splitext(source)[1]
    fid = ajouter_fichier(pid, source, dossier_id, nom=f"{base} (annoté){extension}")
    marquer_document_importe(doc["id"], fid)
    return fid
