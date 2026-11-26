"""Génère un jeu de données synthétique réaliste pour le banc de mesure (jamais de vraies données).

Usage : python generer_donnees.py <projet> <dossier_donnees> [nb_patients] [Mo_pieces_jointes]
"""
import os
import random
import sys
import time

projet, dossier = sys.argv[1], sys.argv[2]
NB_PATIENTS = int(sys.argv[3]) if len(sys.argv) > 3 else 800
MO_PJ = int(sys.argv[4]) if len(sys.argv) > 4 else 150
sys.path.insert(0, projet)
os.environ["PODOGEST_DOCUMENTS"] = os.path.join(dossier, "documents")

import config  # noqa: E402
config.utiliser_dossier_donnees(dossier)
import database  # noqa: E402
import stockage  # noqa: E402

random.seed(42)
NOMS = ["Dupont", "Martin", "Lambert", "Dubois", "Leroy", "Peeters", "Janssens", "Maes", "Jacobs", "Mertens",
        "Willems", "Claes", "Goossens", "Wouters", "De Smet", "Simon", "Laurent", "Lefebvre", "Michel", "Renard"]
PRENOMS = ["Marie", "Jean", "Luc", "Anne", "Sophie", "Pierre", "Julie", "Marc", "Claire", "Paul", "Emma", "Louis"]
TEXTE = ("Douleur plantaire au réveil, améliorée après quelques pas. Port de chaussures de sécurité au travail. "
         "Antécédent d'entorse de cheville droite. ")


def texte(n=1):
    return (TEXTE * n).strip()


def donnees(categorie):
    d = {"motif": "Contrôle " + texte(), "localisation": "Avant-pied", "date_apparition": "01/03/2025",
         "circonstance": "Progressive", "douleur": "4/10 mécanique", "evolution_douleur": "Stable"}
    if categorie == "soins":
        d.update({"type_soins": "Durillons / cors", "zone_soins": "Plantaire", "etat_peau_ongles": texte(2),
                  "soins_realises": texte(2), "produits": "Crème urée 10 %", "prochain_rdv": "15/12/2026",
                  "conseils": texte(), "suivi_traitement": texte()})
    else:
        for cle in ("palpation", "prises_mesures", "examen_morphostatique", "souplesse_musculaire"):
            champ = next(c for c in config.TOUS_CHAMPS if c.cle == cle)
            d[cle] = {ligne: {col: f"{random.randint(0, 40)}°" for col in champ.colonnes[1:]}
                      for ligne in champ.lignes}
        d.update({"interpretation_clinique": texte(3), "traitement": texte(2), "date_controle": "10/01/2027"})
    return d


t0 = time.perf_counter()
database.init_db()
nb_cons = 0
for i in range(NB_PATIENTS):
    cat = random.choice(["soins", "soins", "biomeca"])
    valeurs = {"civilite": random.choice(["Mme", "M."]), "nom": random.choice(NOMS) + f"{i:04d}",
               "prenom": random.choice(PRENOMS), "date_naissance": "12/05/1968", "telephone": f"0470 {i:06d}",
               "email": f"patient{i}@exemple.be", "adresse": "Rue de l'Exemple 12, 7100 La Louvière",
               "profession": "Employé", "medecin": "Dr Exemple", "taille": "172", "poids": "75",
               "pointure": "42", "sport": "Marche", "antecedents": texte(2), "diabete": "Non",
               "allergie": "", "pathologie": texte(), "categorie": cat}
    paiement = {"date_paiement": "2026-10-02", "type_prestation": "soins pédicurie", "prix": "35",
                "tva": "exempté", "moyen": "Espèces"} if cat == "soins" else None
    pid = database.creer_patient_avec_consultation(
        valeurs, {"date": "02/10/2026", "motif": "Première consultation", "categorie": cat,
                  "donnees": donnees(cat), "paiement": paiement})
    nb_cons += 1
    for j in range(random.randint(2, 14)):
        c = random.choice(["soins", "soins", "biomeca"])
        jour = f"{random.randint(1, 28):02d}/{random.randint(1, 12):02d}/{random.choice([2025, 2026])}"
        p = None
        if random.random() < 0.85:
            iso = f"{jour[6:]}-{jour[3:5]}-{jour[:2]}"
            p = ({"date_paiement": iso, "type_prestation": "soins pédicurie", "prix": "35", "tva": "exempté",
                  "moyen": random.choice(["Espèces", "Virement", "Bancontact"])} if c == "soins" else
                 {"date_paiement": iso, "type_prestation": "analyse de marche", "prix": "70", "tva": "exempté",
                  "moyen": "Virement"})
        database.creer_consultation(pid, jour, "Suivi", c, donnees(c), paiement=p)
        nb_cons += 1
    if i % 10 == 0:   # quelques modifications de fiche (historique avec état antérieur)
        ancien = database.lire_patient(pid)
        database.modifier_patient(pid, {"telephone": "0499 000000"}, "Téléphone modifié", ancien)

# Pièces jointes (contenu non compressible, comme des PDF / photos) réparties sur 1 patient sur 4
pj_total = MO_PJ * 1024 * 1024
taille = 512 * 1024
src = os.path.join(dossier, "_source.bin")
os.makedirs(dossier, exist_ok=True)
with open(src, "wb") as f:
    f.write(os.urandom(taille))
nb_pj = pj_total // taille
for k in range(nb_pj):
    stockage.ajouter_fichier(1 + (k * 4) % NB_PATIENTS, src, None, nom=f"radio_{k}.pdf")
os.remove(src)

# Documents générés suivis (patient 1 : 15 documents) pour la carte « Documents générés »
sortie = os.environ["PODOGEST_DOCUMENTS"]
os.makedirs(sortie, exist_ok=True)
for k in range(15):
    chemin = os.path.join(sortie, f"Attestation_Soins_Patient1_{k}.docx")
    with open(chemin, "wb") as f:
        f.write(b"x" * 1000)
    database.enregistrer_document_genere(1, None, "attestation_soins", "Attestation de paiement", chemin)
for k in range(400):  # dossier de sortie bien rempli (listdir)
    open(os.path.join(sortie, f"Autre_document_{k}.docx"), "wb").close()

print(f"{NB_PATIENTS} patients, {nb_cons} consultations, {nb_pj} pièces jointes ({MO_PJ} Mo) "
      f"en {time.perf_counter() - t0:.1f} s ; base = {os.path.getsize(config.DB_PATH) / 1e6:.1f} Mo")
