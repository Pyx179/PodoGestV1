"""
Comptabilité de PodoGest : encaissements, totaux et « fichier compta » mensuel (Excel).

Le fichier reprend la mise en page de PAYEMENT_PATIENT.xlsx (mêmes colonnes, mêmes listes
déroulantes, totaux à droite) avec quelques corrections :
  - les totaux couvrent TOUTES les lignes (plus de plage fixe qui ignore la fin du tableau) ;
  - un total Bancontact et un TOTAL GÉNÉRAL, avec un contrôle (le général doit égaler la somme
    des trois moyens de paiement : sinon une ligne n'a pas de moyen de paiement valide) ;
  - un compteur pour chacun des 5 types de prestation ;
  - un total par taux de TVA (somme des prix : aucun montant de TVA n'est calculé).

Les formules sont des formules Excel vivantes : le fichier reste modifiable à la main.
Ce module ne dépend pas de l'interface.
"""

import calendar
import hashlib
import logging
import os
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

# openpyxl (≈ 80 à 330 ms à l'import) n'est chargé qu'à la génération d'un fichier : jamais au démarrage
# (database importe ce module). Nuitka suit aussi ces imports locaux : openpyxl reste inclus dans l'exe.

from config import MOYENS_PAIEMENT, TAUX_TVA, TYPES_PRESTATION

LOG = logging.getLogger("podogest")

MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
           "octobre", "novembre", "décembre"]

FORMAT_EURO = '_-* #,##0.00\\ [$€-40C]_-;\\-* #,##0.00\\ [$€-40C]_-;_-* "-"??\\ [$€-40C]_-;_-@_-'
DERNIERE_LIGNE = 1000          # les totaux regardent les lignes 2 à 1000 : une ligne ajoutée à la main est comptée
LIGNES_LISTES = 200            # listes déroulantes disponibles sur les 200 premières lignes


# =============================================================================
#  SAISIES : prix, dates, validation
# =============================================================================

def lire_prix(texte):
    """« 35 », « 35,5 », « 35.50 », « 35 € » -> 35.0 / 35.5. Lève ValueError si invalide.
    Calcul en Decimal : arrondi au centime « au demi supérieur » (0,125 -> 0,13), sans erreur de flottant."""
    t = str(texte).replace("€", "").replace("\u00a0", "").replace(" ", "").replace(",", ".")
    if not t:
        raise ValueError("Saisissez un prix.")
    try:
        valeur = Decimal(t)
    except InvalidOperation:
        raise ValueError("Prix invalide : saisissez un nombre (ex. 35 ou 35,50).") from None
    if not valeur.is_finite() or valeur < 0 or valeur > 100000:
        raise ValueError("Prix invalide : il doit être compris entre 0 et 100 000.")
    return float(valeur.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) or 0.0


def formater_prix(valeur):
    """35.0 -> « 35 € » ; 35.5 -> « 35,50 € »."""
    valeur = round(float(valeur), 2)
    if valeur == int(valeur):
        return f"{int(valeur)} €"
    return f"{valeur:.2f}".replace(".", ",") + " €"


def tva_pour_document(tva):
    """Texte de la colonne TVA d'une attestation : « exempté » s'écrit « / »."""
    return "/" if tva == "exempté" else tva


def date_fr_vers_iso(texte):
    """« 24/10/2026 » -> « 2026-10-24 ». Lève ValueError si la date est invalide."""
    return datetime.strptime(texte.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")


def iso_vers_fr(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        return iso or ""


def valider_encaissement(date_iso, type_prestation, prix, tva, moyen, types=None):
    """Contrôle un encaissement. Lève ValueError avec un message destiné à l'utilisateur.
    `types` : prestations acceptées (le catalogue en base, créé dans Paramètres) ; par défaut les 5 prestations livrées."""
    try:
        # Forme ISO STRICTE (AAAA-MM-JJ, zéros compris) : « 2026-1-5 » serait accepté par strptime mais
        # sortirait des filtres mensuels (comparaison de texte) et de la liste des mois.
        if datetime.strptime(date_iso, "%Y-%m-%d").strftime("%Y-%m-%d") != date_iso:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Date invalide (jj/mm/aaaa).") from None
    if type_prestation not in (TYPES_PRESTATION if types is None else types):
        raise ValueError("Choisissez un type de prestation.")
    lire_prix(prix)
    if tva not in TAUX_TVA:
        raise ValueError("Choisissez un taux de TVA.")
    if moyen not in MOYENS_PAIEMENT:
        raise ValueError("Choisissez un moyen de paiement.")


# =============================================================================
#  TOTAUX
# =============================================================================

def resume(paiements):
    """Totaux d'une liste d'encaissements (dicts avec prix, moyen, tva, type_prestation)."""
    par_moyen = {m: 0.0 for m in MOYENS_PAIEMENT}
    par_tva = {t: 0.0 for t in TAUX_TVA}
    nb_par_type = {t: 0 for t in TYPES_PRESTATION}      # + toute prestation rencontrée (créée dans Paramètres)
    total = 0.0
    sans_moyen = 0.0
    for p in paiements:
        prix = float(p["prix"])
        total += prix
        if p["moyen"] in par_moyen:
            par_moyen[p["moyen"]] += prix
        else:
            sans_moyen += prix
        if p["tva"] in par_tva:
            par_tva[p["tva"]] += prix
        nb_par_type[p["type_prestation"]] = nb_par_type.get(p["type_prestation"], 0) + 1
    return {"total": round(total, 2), "par_moyen": {k: round(v, 2) for k, v in par_moyen.items()},
            "par_tva": {k: round(v, 2) for k, v in par_tva.items()}, "nb_par_type": nb_par_type,
            "sans_moyen": round(sans_moyen, 2), "nb": len(paiements)}


# =============================================================================
#  MOIS À GÉNÉRER AUTOMATIQUEMENT
# =============================================================================

def cle_mois(annee, mois):
    return f"{annee:04d}-{mois:02d}"


def mois_a_generer(mois_avec_encaissements, mois_courant, mois_traites):
    """Mois (« AAAA-MM ») à générer : terminés (strictement avant le mois courant), avec au moins un
    encaissement, pas encore traités. Rattrape les mois manquants si l'application n'a pas été ouverte."""
    return sorted(m for m in mois_avec_encaissements if m < mois_courant and m not in set(mois_traites))


def nom_fichier(annee, mois):
    return f"Compta_{annee:04d}-{mois:02d}.xlsx"


def empreinte(paiements):
    """Empreinte du contenu d'un mois : change si un encaissement est ajouté, modifié ou supprimé."""
    contenu = sorted((p["id"], p["date_paiement"], p["patient_nom"], p["type_prestation"],
                      round(float(p["prix"]), 2), p["tva"], p["moyen"]) for p in paiements)
    return hashlib.sha256(repr(contenu).encode("utf-8")).hexdigest()


def etat_fichier(chemin, empreinte_actuelle, empreinte_generation):
    """« absent » | « a_jour » | « perime » (des encaissements ont changé depuis la génération)."""
    if not os.path.exists(chemin):
        return "absent"
    if empreinte_generation and empreinte_generation != empreinte_actuelle:
        return "perime"
    return "a_jour"


# =============================================================================
#  FICHIER EXCEL
# =============================================================================

def _liste(valeurs):
    from openpyxl.worksheet.datavalidation import DataValidation
    return DataValidation(type="list", formula1='"' + ",".join(valeurs) + '"', allow_blank=True)


LIBELLES_NB = {"soins pédicurie": "NB DE SOINS", "analyse de marche": "NB ANALYSE DE MARCHE",
               "semelles": "NB DE SEMELLES", "orthoplastie": "NB ORTHOPLASTIE", "orthonyxie": "NB ORTHONYXIE"}


def _guillemets(texte):
    return str(texte).replace('"', '""')


def generer_fichier_compta(annee, mois, paiements, dossier, ecraser=False, types=None):
    """Écrit le fichier compta du mois et retourne son chemin.

    `types` : prestations du catalogue, dans l'ordre des menus (un compteur « NB … » chacune et une liste
    déroulante) ; par défaut les 5 prestations livrées. Une prestation présente dans les paiements du mois mais
    absente de `types` est ajoutée : aucune ligne n'est jamais sans compteur.

    Lève FileExistsError si le fichier existe et que `ecraser` est faux (l'automatisme ne remplace
    jamais un fichier existant)."""
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, nom_fichier(annee, mois))
    if os.path.exists(chemin) and not ecraser:
        raise FileExistsError(chemin)

    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    lignes = sorted(paiements, key=lambda p: (p["date_paiement"], p.get("id", 0)))
    wb = Workbook()
    ws = wb.active
    ws.title = f"{MOIS_FR[mois - 1].upper()} {annee}"

    base = Font(name="Calibri", size=11)
    gras = Font(name="Calibri", size=11, bold=True)
    entete = Font(name="Calibri", size=14, bold=True)

    for col, titre in enumerate(["Date", "Patient", "type de soins", "prix", "tva", "moyens de payement"], start=1):
        c = ws.cell(row=1, column=col, value=titre)
        c.font = entete

    for i, p in enumerate(lignes, start=2):
        try:
            jour = datetime.strptime(p["date_paiement"], "%Y-%m-%d").date()
        except (ValueError, TypeError):
            jour = p["date_paiement"]
        ws.cell(row=i, column=1, value=jour).number_format = "dd/mm/yyyy"
        ws.cell(row=i, column=2, value=p["patient_nom"])
        ws.cell(row=i, column=3, value=p["type_prestation"])
        ws.cell(row=i, column=4, value=float(p["prix"])).number_format = FORMAT_EURO
        ws.cell(row=i, column=5, value=p["tva"])
        ws.cell(row=i, column=6, value=p["moyen"])
        for col in range(1, 7):
            ws.cell(row=i, column=col).font = base

    # --- bloc de totaux (à droite, comme dans votre fichier)
    D, E, F, C = (f"${c}$2:${c}${DERNIERE_LIGNE}" for c in "DEFC")
    types_liste = list(types) if types else list(TYPES_PRESTATION)
    for p in lignes:
        if p["type_prestation"] not in types_liste:
            types_liste.append(p["type_prestation"])
    debut_tva = 9 + len(types_liste) + 1               # 15 avec les 5 prestations livrées (mise en page d'origine)
    blocs = [
        (3, "Total virement", f'=SUMIFS({D},{F},"Virement")', FORMAT_EURO, base),
        (4, "Total espèces", f'=SUMIFS({D},{F},"Espèces")', FORMAT_EURO, base),
        (5, "Total Bancontact", f'=SUMIFS({D},{F},"Bancontact")', FORMAT_EURO, base),
        (6, "TOTAL GÉNÉRAL", f"=SUM({D})", FORMAT_EURO, gras),
        (7, "Contrôle (doit être 0)", "=I6-I3-I4-I5", FORMAT_EURO, base),
    ]
    blocs += [(9 + i, LIBELLES_NB.get(t, f"NB {t.upper()}"), f'=COUNTIF({C},"{_guillemets(t)}")', "General", base)
              for i, t in enumerate(types_liste)]
    blocs += [
        (debut_tva, "Total TVA exempté", f'=SUMIFS({D},{E},"exempté")', FORMAT_EURO, base),
        (debut_tva + 1, "Total TVA 6%", f'=SUMIFS({D},{E},"6%")', FORMAT_EURO, base),
        (debut_tva + 2, "Total TVA 21%", f'=SUMIFS({D},{E},"21%")', FORMAT_EURO, base),
    ]
    for ligne, libelle, formule, fmt, police in blocs:
        ws.cell(row=ligne, column=8, value=libelle).font = police
        c = ws.cell(row=ligne, column=9, value=formule)
        c.number_format = fmt
        c.font = police
    derniere_ligne_bloc = debut_tva + 4
    ws.cell(row=derniere_ligne_bloc, column=8, value="Contrôle ≠ 0 : une ligne n'a pas de moyen de paiement valide.").font = \
        Font(name="Calibri", size=9, italic=True, color="808080")
    ws.conditional_formatting.add("I7", CellIsRule(operator="notEqual", formula=["0"],
                                                   fill=PatternFill("solid", bgColor="FFC7CE", fgColor="FFC7CE")))

    # --- listes déroulantes (mêmes listes que votre fichier)
    # Les prestations vont dans une feuille masquée « Listes » : une liste écrite dans la formule est limitée à
    # 255 caractères par Excel, ce qui ne suffit plus quand on crée des prestations.
    feuille_listes = wb.create_sheet("Listes")
    for i, t in enumerate(types_liste, start=1):
        feuille_listes.cell(row=i, column=1, value=t)
    feuille_listes.sheet_state = "hidden"
    dv_types = DataValidation(type="list", formula1=f"=Listes!$A$1:$A${len(types_liste)}", allow_blank=True)
    dv_types.add(f"C2:C{LIGNES_LISTES}")
    ws.add_data_validation(dv_types)
    for colonne, valeurs in (("E", TAUX_TVA), ("F", MOYENS_PAIEMENT)):
        dv = _liste(valeurs)
        dv.add(f"{colonne}2:{colonne}{LIGNES_LISTES}")
        ws.add_data_validation(dv)

    for lettre, largeur in {"A": 14, "B": 30, "C": 20, "D": 14, "E": 12, "F": 22, "G": 3, "H": 30, "I": 16}.items():
        ws.column_dimensions[lettre].width = largeur
    for ligne in range(2, max(len(lignes) + 2, 20)):
        ws.cell(row=ligne, column=1).alignment = Alignment(horizontal="left")
    ws.freeze_panes = "A2"

    # --- impression : A4 paysage, une page de large, titres répétés, en-tête et pied de page
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    ws.print_area = f"A1:I{max(len(lignes) + 1, derniere_ligne_bloc, 20)}"
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.page_margins.top = ws.page_margins.bottom = 0.75
    ws.oddHeader.center.text = f"Comptabilité — {MOIS_FR[mois - 1]} {annee}"
    ws.oddHeader.center.size = 14
    ws.oddFooter.left.text = "Généré par PodoGest le &D"
    ws.oddFooter.right.text = "Page &P / &N"

    wb.properties.title = f"Comptabilité {MOIS_FR[mois - 1]} {annee}"
    wb.properties.creator = "PodoGest"
    wb.calculation.fullCalcOnLoad = True           # Excel calcule les totaux à l'ouverture

    temporaire = chemin + ".part"
    try:
        wb.save(temporaire)
        os.replace(temporaire, chemin)
    except Exception:
        if os.path.exists(temporaire):
            os.remove(temporaire)
        raise
    LOG.info("Fichier compta généré (%s, %s ligne(s))", cle_mois(annee, mois), len(lignes))
    return chemin


def jours_du_mois(annee, mois):
    return calendar.monthrange(annee, mois)[1]


def bornes_mois(annee, mois):
    """(premier jour, dernier jour) du mois au format ISO."""
    return date(annee, mois, 1).isoformat(), date(annee, mois, jours_du_mois(annee, mois)).isoformat()
