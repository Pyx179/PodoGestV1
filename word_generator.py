"""
Génération des documents Word (.docx) de PodoGest à partir des modèles.

Les modèles (dossier MODELES_DIR) contiennent des placeholders {{cle}}. Les valeurs
viennent de documents.construire_valeurs(patient, consultation, extras).

Règles de sécurité :
  - un document n'est généré que si la consultation appartient bien au patient et
    correspond au type du document (aucun mélange possible entre patients) ;
  - un modèle n'est jamais modifié : le résultat est un NOUVEAU fichier, jamais écrasé ;
  - un placeholder inconnu est laissé vide ET signalé à l'utilisateur.
"""

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

# python-docx (≈ 50 à 150 ms à l'import) n'est chargé qu'à l'ouverture d'un modèle (_ouvrir_docx) : jamais au
# démarrage (ui.app importe ouvrir_dossier d'ici). Nuitka suit aussi cet import local : docx reste dans l'exe.
import documents
from config import DOCUMENTS, MODELES_ANCIENNES_VERSIONS, MODELES_DEFAUT_DIR, MODELES_DIR, MOYEN_VERS_MODELE

LOG = logging.getLogger("podogest")

RE_PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


# =============================================================================
#  PARCOURS DU DOCUMENT
# =============================================================================

def _ouvrir_docx(chemin):
    """Ouvre un fichier .docx avec python-docx (import différé : voir l'en-tête du module)."""
    from docx import Document
    return Document(chemin)


def _paragraphes_tableau(tableau):
    for ligne in tableau.rows:
        for cellule in ligne.cells:
            yield from cellule.paragraphs
            for sous_tableau in cellule.tables:
                yield from _paragraphes_tableau(sous_tableau)


def _parties(doc):
    """Corps du document, puis en-têtes et pieds de page réellement définis."""
    yield doc
    for section in doc.sections:
        for partie in (section.header, section.footer, section.first_page_header,
                       section.first_page_footer, section.even_page_header,
                       section.even_page_footer):
            if not partie.is_linked_to_previous:
                yield partie


def paragraphes(doc):
    """Tous les paragraphes du document : corps, tableaux (imbriqués compris), en-têtes, pieds."""
    for partie in _parties(doc):
        yield from partie.paragraphs
        for tableau in partie.tables:
            yield from _paragraphes_tableau(tableau)


# =============================================================================
#  REMPLACEMENT
# =============================================================================

def _remplacer_plage(runs, debut, fin, valeur):
    """Remplace le texte [debut:fin] du paragraphe (concaténation des runs) par `valeur`.
    Seuls les runs concernés sont modifiés : la mise en forme des autres est conservée ;
    la valeur reprend la mise en forme du run où commence le placeholder."""
    bornes, position = [], 0
    for run in runs:
        bornes.append((position, position + len(run.text)))
        position += len(run.text)
    i0 = next(i for i, (a, b) in enumerate(bornes) if a <= debut < b)
    i1 = next(i for i, (a, b) in enumerate(bornes) if a < fin <= b)
    avant = runs[i0].text[:debut - bornes[i0][0]]
    apres = runs[i1].text[fin - bornes[i1][0]:]
    if i0 == i1:
        runs[i0].text = avant + valeur + apres
    else:
        runs[i0].text = avant + valeur
        for j in range(i0 + 1, i1):
            runs[j].text = ""
        runs[i1].text = apres


def _remplacer_dans_paragraphe(paragraphe, valeurs, inconnus):
    runs = paragraphe.runs
    texte = "".join(r.text for r in runs)
    if "{{" not in texte:
        return
    # De la fin vers le début : un remplacement ne décale pas les positions des précédents.
    for m in reversed(list(RE_PLACEHOLDER.finditer(texte))):
        cle = documents.normaliser(m.group(1))
        if cle in valeurs:
            valeur = valeurs[cle]
        else:
            valeur = ""
            inconnus.add(m.group(0))
        _remplacer_plage(runs, m.start(), m.end(), valeur)


def remplacer_placeholders(doc, valeurs):
    """Remplace tous les {{...}} du document. Retourne l'ensemble des placeholders inconnus
    (laissés vides)."""
    inconnus = set()
    for paragraphe in paragraphes(doc):
        _remplacer_dans_paragraphe(paragraphe, valeurs, inconnus)
    return inconnus


def lister_placeholders(doc):
    """Placeholders présents dans le document (texte exact, sans doublon)."""
    trouves = set()
    for paragraphe in paragraphes(doc):
        texte = "".join(r.text for r in paragraphe.runs)
        trouves.update(m.group(0) for m in RE_PLACEHOLDER.finditer(texte))
    return trouves


def cocher_moyen_paiement(doc, moyen):
    """Remplace « [  ] Moyen » par « [X] Moyen ». Retourne True si le moyen a été trouvé."""
    if not moyen:
        return True
    motif = re.compile(r"\[\s*\]\s*(" + re.escape(moyen) + r")", re.IGNORECASE)
    trouve = False
    for paragraphe in paragraphes(doc):
        for run in paragraphe.runs:
            nouveau, n = motif.subn(r"[X] \1", run.text)
            if n:
                run.text = nouveau
                trouve = True
    return trouve


# =============================================================================
#  GÉNÉRATION
# =============================================================================

def _chemin_unique(dossier, nom_fichier):
    nom_fichier = re.sub(r'[<>:"/\\|?*]', "", nom_fichier).strip()
    base, ext = os.path.splitext(nom_fichier)
    chemin = os.path.join(dossier, nom_fichier)
    n = 1
    while os.path.exists(chemin):
        chemin = os.path.join(dossier, f"{base}_{n}{ext}")
        n += 1
    return chemin


def _date_iso(date_fr):
    try:
        return datetime.strptime(date_fr, "%d/%m/%Y").strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return datetime.now().strftime("%Y-%m-%d")


def _utilise_prix(doc):
    """True si le document contient le placeholder {{prix}} (modèle d'attestation à jour)."""
    return any(documents.normaliser(RE_PLACEHOLDER.match(p).group(1)) == "prix"
               for p in lister_placeholders(doc))


def modele_a_prix_variable(cle_doc):
    """True si le modèle d'attestation utilise {{prix}} ; False s'il contient un prix fixe.
    Lève FileNotFoundError si le modèle est absent."""
    modele = chemin_modele(cle_doc)
    if not os.path.exists(modele):
        raise FileNotFoundError(f"Modèle introuvable : {DOCUMENTS[cle_doc]['fichier']}")
    return _utilise_prix(_ouvrir_docx(modele))


def chemin_modele(cle_doc):
    return os.path.join(MODELES_DIR, DOCUMENTS[cle_doc]["fichier"])


def verifier_modele(cle_doc):
    """Liste les placeholders du modèle que l'application ne sait pas remplir (vide = tout est connu).
    Lève FileNotFoundError si le modèle est absent."""
    modele = chemin_modele(cle_doc)
    if not os.path.exists(modele):
        raise FileNotFoundError(f"Modèle introuvable : {DOCUMENTS[cle_doc]['fichier']}")
    connues = documents.cles_connues()
    return sorted(p for p in lister_placeholders(_ouvrir_docx(modele))
                  if documents.normaliser(RE_PLACEHOLDER.match(p).group(1)) not in connues)


def generer_document(cle_doc, patient, consultation, dossier_sortie, extras=None, paiement=""):
    """Génère un document Word depuis son modèle. Retourne (chemin, avertissements).

    Lève ValueError si la consultation n'appartient pas au patient ou n'est pas du bon type,
    FileNotFoundError si le modèle est absent."""
    info = DOCUMENTS[cle_doc]
    if not consultation:
        raise ValueError("Aucune consultation n'est associée à ce document.")
    if consultation.get("patient_id") != patient.get("id"):
        raise ValueError("Cette consultation n'appartient pas à ce patient : document non généré.")
    if (consultation.get("categorie") or "") != info["categorie"]:
        raise ValueError(f"Ce document nécessite une consultation de type « {info['categorie']} ».")

    modele = chemin_modele(cle_doc)
    if not os.path.exists(modele):
        raise FileNotFoundError(
            f"Modèle introuvable : {info['fichier']}\n"
            "Placez-le dans le dossier des modèles (bouton « Modèles » de l'accueil).")

    valeurs = documents.construire_valeurs(patient, consultation, extras)
    doc = _ouvrir_docx(modele)
    modele_a_prix = _utilise_prix(doc)
    inconnus = remplacer_placeholders(doc, valeurs)

    avertissements = [f"Champ inconnu dans le modèle, laissé vide : {p}" for p in sorted(inconnus)]
    if "prix" in info["saisies"] and not modele_a_prix:
        avertissements.append(
            "Ce modèle d'attestation contient un prix fixe : il n'affiche PAS le prix enregistré. "
            "Utilisez la version mise à jour (Paramètres › Réinstaller les modèles par défaut).")
    if "paiement" in info["saisies"] and not cocher_moyen_paiement(doc, MOYEN_VERS_MODELE.get(paiement, paiement)):
        avertissements.append(
            f"Le moyen de paiement « {paiement} » n'a pas été trouvé dans le modèle : rien n'a été coché.")

    os.makedirs(dossier_sortie, exist_ok=True)
    nom = (f"{info['nom_fichier']}_{patient.get('nom') or ''}_{patient.get('prenom') or ''}"
           f"_{_date_iso(consultation.get('date_consultation'))}.docx")
    chemin = _chemin_unique(dossier_sortie, nom)
    doc.save(chemin)
    LOG.info("Document généré (%s, patient=%s, consultation=%s, avertissements=%s)",
             cle_doc, patient.get("id"), consultation.get("id"), len(avertissements))
    return chemin, avertissements


# =============================================================================
#  MODÈLES LIVRÉS AVEC L'APPLICATION
# =============================================================================

def _empreinte_fichier(chemin):
    with open(chemin, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def installer_modeles_par_defaut():
    """Copie dans MODELES_DIR les modèles livrés qui n'y sont pas encore, et met à jour ceux qui sont
    restés EXACTEMENT identiques à une ancienne version livrée (donc jamais modifiés par vous : l'ancien
    est conservé en « .avant_mise_a_jour »). Un modèle que vous avez modifié n'est JAMAIS touché.
    Retourne la liste des fichiers copiés ou mis à jour."""
    copies = []
    if not os.path.isdir(MODELES_DEFAUT_DIR):
        return copies
    os.makedirs(MODELES_DIR, exist_ok=True)
    for nom in sorted(os.listdir(MODELES_DEFAUT_DIR)):
        if not nom.lower().endswith(".docx") or nom.startswith("~$"):
            continue
        source = os.path.join(MODELES_DEFAUT_DIR, nom)
        destination = os.path.join(MODELES_DIR, nom)
        if not os.path.exists(destination):
            shutil.copy2(source, destination)
            copies.append(nom)
        elif _empreinte_fichier(destination) in MODELES_ANCIENNES_VERSIONS.get(nom, ()):
            shutil.copy2(destination, destination + ".avant_mise_a_jour")
            shutil.copy2(source, destination)
            copies.append(nom)
    if copies:
        LOG.info("Modèles installés ou mis à jour : %s", len(copies))
    return copies


def copier_modeles_par_defaut():
    """Copie les modèles livrés dans MODELES_DIR/par_defaut (ces copies-là peuvent être écrasées ;
    vos modèles, eux, ne sont jamais touchés). Retourne le dossier."""
    destination = os.path.join(MODELES_DIR, "par_defaut")
    os.makedirs(destination, exist_ok=True)
    for nom in sorted(os.listdir(MODELES_DEFAUT_DIR)):
        if nom.lower().endswith(".docx") and not nom.startswith("~$"):
            shutil.copy2(os.path.join(MODELES_DEFAUT_DIR, nom), os.path.join(destination, nom))
    return destination


def ouvrir_dossier(chemin):
    try:
        os.makedirs(chemin, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(chemin)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", chemin])
        else:
            subprocess.Popen(["xdg-open", chemin])
    except Exception:
        pass
