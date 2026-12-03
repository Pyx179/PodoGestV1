"""
Auto-vérification de l'installation : `PodoGest.exe --autotest`.

Vérifie, dans un dossier TEMPORAIRE (jamais vos vraies données), que tout ce dont l'application a
besoin est bien présent dans l'exécutable : base de données, modèles Word livrés, génération des
6 documents, sauvegarde automatique, interface (thèmes CustomTkinter), réglages.
"""

import os
import platform
import sys
import tempfile
import traceback


def executer(dossier_donnees, avec_interface=True):
    """Retourne (ok, lignes de rapport). `dossier_donnees` doit déjà être celui défini dans config."""
    lignes, ok = [], True

    def etape(nom, fonction):
        nonlocal ok
        try:
            detail = fonction()
            lignes.append(f"OK      {nom}" + (f" — {detail}" if detail else ""))
        except Exception as exc:
            ok = False
            lignes.append(f"ÉCHEC   {nom} — {type(exc).__name__}: {exc}")
            lignes.append("        " + traceback.format_exc().strip().splitlines()[-3].strip())

    import config
    lignes.append(f"Python {platform.python_version()} — {'exécutable' if (getattr(sys, 'frozen', False) or '__compiled__' in globals()) else 'scripts'} "
                  f"— {platform.system()}")
    lignes.append(f"Ressources : {config.RESSOURCES_DIR}")
    lignes.append(f"Données du test (temporaires) : {dossier_donnees}")

    import database
    import documents
    import reglages
    import sauvegarde
    import word_generator
    from config import DOCUMENTS

    def base():
        database.init_db()
        pid = database.creer_patient_avec_consultation(
            {"civilite": "Mme", "nom": "Test", "prenom": "Patient", "categorie": "biomeca",
             "date_naissance": "01/01/1980", "medecin": "Dr Test"},
            {"date": "24/10/2026", "motif": "Essai", "categorie": "biomeca",
             "donnees": {"motif": "Essai", "palpation": {"Talon": {"Pied gauche": "g", "Pied droit": "d",
                                                                    "Remarques": "r"}}}})
        database.creer_consultation(pid, "25/10/2026", "Soin", "soins", {"motif": "Soin"})
        return "base créée, patient et consultations enregistrés"

    def modeles():
        copies = word_generator.installer_modeles_par_defaut()
        manquants = [d["fichier"] for d in DOCUMENTS.values()
                     if not os.path.exists(os.path.join(config.MODELES_DIR, d["fichier"]))]
        if manquants:
            raise FileNotFoundError(f"modèles non livrés : {manquants}")
        inconnus = {cle: word_generator.verifier_modele(cle) for cle in DOCUMENTS}
        inconnus = {k: v for k, v in inconnus.items() if v}
        if inconnus:
            raise ValueError(f"champs inconnus : {inconnus}")
        return f"{len(DOCUMENTS)} modèles présents ({len(copies)} installés), aucun champ inconnu"

    def generation():
        patient = database.lister_patients()[0]
        sortie = os.path.join(dossier_donnees, "sortie")
        fabriques = 0
        for cle, info in DOCUMENTS.items():
            consultation = database.derniere_consultation(patient["id"], info["categorie"])
            chemin, avert = word_generator.generer_document(
                cle, patient, consultation, sortie,
                {"destinataire": "Dr Test", "prix": "35 €", "tva": "/"}, "Espèces")
            if avert:
                raise ValueError(f"{cle}: {avert}")
            if not os.path.getsize(chemin):
                raise ValueError(f"{cle}: fichier vide")
            fabriques += 1
        return f"{fabriques} documents Word générés"

    def comptabilite():
        import compta
        for i, (jour, type_, prix, tva, moyen) in enumerate([
                ("2026-10-02", "soins pédicurie", 35, "exempté", "Espèces"),
                ("2026-10-09", "semelles", 180, "6%", "Virement"),
                ("2026-10-15", "analyse de marche", 70, "exempté", "Bancontact")]):
            database.creer_paiement(None, "TEST Patient", jour, type_, prix, tva, moyen)
        chemin = compta.generer_fichier_compta(2026, 10, database.lister_paiements_mois(2026, 10),
                                               os.path.join(dossier_donnees, "compta"))
        import openpyxl
        ws = openpyxl.load_workbook(chemin).active
        assert ws["D3"].value == 180 and ws["I6"].value.startswith("=")
        return "fichier compta Excel généré (3 encaissements)"

    def plusieurs_paiements():
        """Étape 2 de la To Do : plusieurs paiements par consultation, AU PLUS UN par type de prestation.
        Migration d'une base à l'ANCIEN index (un seul paiement par consultation), doublons refusés, statut
        « manquant » seulement sans aucun paiement, fichier compta d'une ligne par paiement."""
        import sqlite3
        import compta

        # 1. Migration d'une base au schéma ancien (fichier à part, remis en place ensuite)
        ancien_sql = """CREATE TABLE paiements (id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER,
            patient_nom TEXT NOT NULL, consultation_id INTEGER, document_cle TEXT, date_paiement TEXT NOT NULL,
            type_prestation TEXT NOT NULL, prix REAL NOT NULL, tva TEXT NOT NULL, moyen TEXT NOT NULL,
            cree_le TEXT, modifie_ts REAL)"""
        ligne_sql = ("INSERT INTO paiements (patient_nom, consultation_id, date_paiement, type_prestation, prix, "
                     "tva, moyen) VALUES ('X', ?, '2026-01-05', ?, 70, 'exempté', 'Espèces')")

        def index_de(chemin):
            with sqlite3.connect(chemin) as c:
                return {r[1] for r in c.execute("PRAGMA index_list(paiements)")}

        chemin_reel = database.DB_PATH
        try:
            ancienne = os.path.join(dossier_donnees, "ancien_schema.db")
            with sqlite3.connect(ancienne) as c:
                c.execute(ancien_sql)
                c.execute("CREATE UNIQUE INDEX ux_paiements_consultation ON paiements(consultation_id) "
                          "WHERE consultation_id IS NOT NULL")
                c.execute(ligne_sql, (7, "analyse de marche"))
            database.DB_PATH = ancienne
            database.init_db_paiements()
            database.init_db_paiements()                                  # idempotente
            idx = index_de(ancienne)
            assert "ux_paiements_consultation" not in idx, f"ancien index conservé : {idx}"
            assert "ux_paiements_consultation_prestation" in idx, f"nouvel index absent : {idx}"
            with sqlite3.connect(ancienne) as c:
                assert c.execute("SELECT COUNT(*) FROM paiements").fetchone()[0] == 1, "paiement perdu"
                c.execute(ligne_sql, (7, "semelles"))                     # autre type : accepté
                try:
                    c.execute(ligne_sql, (7, "semelles"))
                    raise AssertionError("doublon de type accepté par la base migrée")
                except sqlite3.IntegrityError:
                    pass
            # Ancienne base avec doublons de type : pas d'index, mais l'application démarre
            doublons = os.path.join(dossier_donnees, "ancien_doublons.db")
            with sqlite3.connect(doublons) as c:
                c.execute(ancien_sql)
                c.execute(ligne_sql, (8, "semelles"))
                c.execute(ligne_sql, (8, "semelles"))
            database.DB_PATH = doublons
            database.init_db_paiements()
            assert "ux_paiements_consultation_prestation" not in index_de(doublons)
        finally:
            database.DB_PATH = chemin_reel
        assert "ux_paiements_consultation_prestation" in index_de(chemin_reel), "base de test non migrée"

        # 2. Consultation payée « analyse de marche » puis semelles (même mois, mars 2027)
        pid = database.creer_patient_avec_consultation(
            {"nom": "Multi", "prenom": "Paiements", "categorie": "biomeca"},
            {"date": "05/03/2027", "motif": "Analyse", "categorie": "biomeca", "donnees": {},
             "paiement": {"date_paiement": "2027-03-05", "type_prestation": "analyse de marche", "prix": 70,
                          "tva": "exempté", "moyen": "Bancontact"}})
        cid = database.derniere_consultation(pid, "biomeca")["id"]
        vide = database.creer_consultation(pid, "06/03/2027", "Sans paiement", "biomeca", {})

        def nb(c):
            return next(x for x in database.lister_consultations_patient(pid) if x["id"] == c)

        assert (nb(cid)["nb_paiements"], nb(cid)["a_paiement"]) == (1, True)
        assert (nb(vide)["nb_paiements"], nb(vide)["a_paiement"]) == (0, False)
        empreinte_1 = compta.empreinte(database.lister_paiements_mois(2027, 3))
        id_semelles = database.enregistrer_paiement_consultation(cid, "2027-03-20", "semelles", 180, "6%", "Virement")
        assert [p["type_prestation"] for p in database.lister_paiements_consultation(cid)] == \
            ["analyse de marche", "semelles"]
        assert database.lire_paiement_consultation_prestation(cid, "semelles")["id"] == id_semelles
        assert database.lire_paiement_consultation_prestation(cid, "soins pédicurie") is None
        assert database.lire_paiement_consultation(cid)["type_prestation"] == "analyse de marche"
        assert nb(cid)["nb_paiements"] == 2
        toutes = {c["id"]: c for c in database.lister_toutes_consultations()}
        assert (toutes[cid]["nb_paiements"], toutes[vide]["nb_paiements"]) == (2, 0)
        sans = {c["id"] for c in database.lister_consultations_sans_paiement(pid)}
        assert sans == {vide}, f"statut manquant : {sans}"

        # 3. Doublons de type refusés (création directe, attestation, modification du type)
        for creer in (lambda: database.enregistrer_paiement_consultation(cid, "2027-03-21", "semelles", 180, "6%",
                                                                         "Espèces"),
                      lambda: database.creer_paiement(pid, "MULTI Paiements", "2027-03-21", "semelles", 180, "6%",
                                                      "Espèces", consultation_id=cid)):
            try:
                creer()
                raise AssertionError("2e paiement « semelles » accepté")
            except ValueError as exc:
                assert "semelles" in str(exc) and "Multi" not in str(exc), f"message : {exc}"
        try:
            database.modifier_paiement(id_semelles, type_prestation="analyse de marche")
            raise AssertionError("changement de type créant un doublon accepté")
        except ValueError:
            pass
        assert database.lire_paiement(id_semelles)["type_prestation"] == "semelles"
        database.modifier_paiement(id_semelles, prix=175)                 # même type : accepté
        database.modifier_paiement(id_semelles, prix=180)
        assert nb(cid)["nb_paiements"] == 2

        # 4. Fichier compta du mois : une ligne par paiement, empreinte changée par le 2e paiement
        paiements_mois = database.lister_paiements_mois(2027, 3)
        assert compta.empreinte(paiements_mois) != empreinte_1, "empreinte inchangée après le 2e paiement"
        chemin = compta.generer_fichier_compta(2027, 3, paiements_mois, os.path.join(dossier_donnees, "compta_multi"))
        import openpyxl
        ws = openpyxl.load_workbook(chemin).active
        types = [ws.cell(row=r, column=3).value for r in range(2, 6)]
        assert types == ["analyse de marche", "semelles", None, None], f"lignes du fichier compta : {types}"
        assert (ws["D2"].value, ws["D3"].value) == (70, 180)
        return ("migration de l'ancien index ; 2 paiements (analyse de marche + semelles), doublon refusé ; "
                "manquant à 0 seulement ; fichier compta à 2 lignes, empreinte changée")

    def derniere_par_date():
        """« Dernière consultation » = la plus récente par DATE de consultation, pas la dernière saisie
        (bouton « Documents » de la fiche, carte « Dernière consultation », type par défaut)."""
        pid = database.creer_patient_avec_consultation(
            {"nom": "Dates", "prenom": "Ordre", "categorie": "soins"},
            {"date": "10/01/2027", "motif": "Récente", "categorie": "soins", "donnees": {}})
        recente = database.derniere_consultation(pid, "soins")["id"]
        ancienne = database.creer_consultation(pid, "05/01/2026", "Saisie après coup", "soins", {})
        meme_jour = database.creer_consultation(pid, "10/01/2027", "Même jour, saisie après", "soins", {})
        illisible = database.creer_consultation(pid, "date ?", "Date illisible", "soins", {})
        assert database.derniere_consultation(pid, "soins")["id"] == meme_jour, "dernière consultation par date"
        ordre = [c["id"] for c in database.lister_consultations_patient(pid)]
        assert ordre == [meme_jour, recente, ancienne, illisible], f"ordre de la fiche : {ordre}"
        assert database.derniere_consultation(pid, "biomeca") is None
        return "la plus récente par date (même jour : la dernière saisie), date illisible en dernier"

    def sauvegardes():
        r = sauvegarde.sauvegarder_auto(os.path.join(dossier_donnees, "sauvegardes"), 2)
        return f"sauvegarde créée et vérifiée ({os.path.getsize(r['chemin']) // 1024} Ko)"

    def reglage():
        reglages.ecrire(mode_sombre=True)
        assert reglages.lire("mode_sombre") is True
        reglages.ecrire(mode_sombre=False)
        return "réglages lus/écrits"

    def alias():
        assert documents.construire_valeurs({"nom": "X"}, None)["nom"] == "X"

    def interface():
        import customtkinter
        from ui.app import App
        app = App()
        try:
            app.update()
            app.ouvrir_workspace("Paramètres")
            app.update()
            app.ouvrir_workspace("Patients")
            app.update()
        finally:
            app.destroy()
        return f"fenêtre principale ouverte (customtkinter {customtkinter.__version__})"

    def taches_de_fond():
        """Sauvegarde lancée par l'interface : copie dans un thread de travail, résultat sur le fil Tk,
        interface qui continue de tourner pendant la copie (ui/taches.py)."""
        import threading
        import time
        from ui.app import App
        principal = threading.current_thread()
        fils, resultat = {}, {}
        origine = sauvegarde.sauvegarder_auto

        def espion(*a, **k):
            fils["copie"] = threading.current_thread()
            time.sleep(0.3)                       # laisse à la boucle Tk le temps de tourner pendant la copie
            return origine(*a, **k)

        app = App()
        sauvegarde.sauvegarder_auto = espion
        try:
            app.update()
            tours = [0]

            def tic():
                tours[0] += 1
                app.after(20, tic)
            app.after(20, tic)
            lancee = app._lancer_sauvegarde_auto(
                lambda ok: resultat.update(ok=ok, fil=threading.current_thread()))
            debut = time.time()
            while "ok" not in resultat and time.time() - debut < 60:
                app.update()
                time.sleep(0.01)
        finally:
            sauvegarde.sauvegarder_auto = origine
            app.destroy()
        if not lancee or "ok" not in resultat:
            raise AssertionError("la sauvegarde en arrière-plan ne s'est pas terminée")
        if not resultat["ok"]:
            raise AssertionError("la sauvegarde en arrière-plan a échoué")
        if fils.get("copie") in (None, principal):
            raise AssertionError("la copie a été faite sur le fil de l'interface")
        if resultat["fil"] is not principal:
            raise AssertionError("le résultat n'est pas revenu sur le fil de l'interface")
        if tours[0] < 5:
            raise AssertionError(f"interface figée pendant la copie ({tours[0]} tours de boucle)")
        return f"copie hors du fil de l'interface, {tours[0]} tours de boucle Tk pendant la copie"

    def formulaires_consultation():
        """Formulaire « Nouvelle consultation » de la fiche (construit une fois, puis réutilisé) : bascule
        Soins → Biomécanique → Soins, enregistrement, 2e ouverture sans recréation des champs ; liste des
        patients de l'écran indépendant rechargée seulement si elle a changé."""
        from tkinter import messagebox
        from config import champs_consultation
        from ui.app import App
        pid = next(p["id"] for p in database.lister_patients() if p["nom"] == "Test")
        cles_soins = [c.cle for c in champs_consultation("soins")]
        cles_biomeca = [c.cle for c in champs_consultation("biomeca")]

        # Pas de boîte de dialogue bloquante, pas de tâche de démarrage pendant la vérification.
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        app = App()
        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            assert app._fiche_affichee == pid, "fiche du patient de test non affichée"

            # 1re ouverture
            app.ouvrir_formulaire_consultation()
            app.update()
            assert app._mode_consultation and app.zone_consultation_fiche.winfo_ismapped(), \
                "formulaire de la fiche non affiché"
            assert not app.zone_contenu_fiche.winfo_ismapped(), "zone de lecture encore affichée"
            ids = {cle: id(ui) for sec in app.sections_consultation_fiche for cle, ui in sec["saisies"].items()}
            tous = {cle: ui for sec in app.sections_consultation_fiche for cle, ui in sec["saisies"].items()}

            # Soins → Biomécanique → Soins
            app.choix_type_consultation_fiche.set("Soins")
            app._changer_type_consultation_fiche("Soins")
            assert list(app.saisies_consultation) == cles_soins, "champs Soins attendus"
            app.saisies_consultation["motif"].set("Essai autotest")
            app.saisies_consultation["soins_realises"].set("Soin autotest")
            app._changer_type_consultation_fiche("Biomécanique")
            assert list(app.saisies_consultation) == cles_biomeca, "champs Biomécanique attendus"
            assert app.saisies_consultation["motif"].get() == "Essai autotest", "champ commun perdu"
            assert tous["soins_realises"].get() == "", "champ Soins non vidé à la bascule"
            app.saisies_consultation["palpation"].set({"Talon": {"Pied gauche": "g"}})
            app._changer_type_consultation_fiche("Soins")
            assert list(app.saisies_consultation) == cles_soins, "champs Soins attendus (retour)"
            assert app.saisies_consultation["motif"].get() == "Essai autotest", "champ commun perdu (retour)"
            assert app.saisies_consultation["soins_realises"].get() == "", "ancienne saisie Soins réapparue"
            assert tous["palpation"].get()["Talon"]["Pied gauche"] == "", "tableau biomécanique non vidé"
            assert app._saisie_en_cours(), "saisie non détectée"

            # Enregistrement (Ctrl+S)
            app.saisies_consultation["soins_realises"].set("Soin final")
            avant = {c["id"] for c in database.lister_consultations_patient(pid)}
            app._raccourci_enregistrer()
            app.update()
            nouvelles = [c["id"] for c in database.lister_consultations_patient(pid) if c["id"] not in avant]
            assert len(nouvelles) == 1, "consultation non enregistrée"
            cons = database.lire_consultation(nouvelles[0])
            assert cons["categorie"] == "soins" and set(cons["donnees"]) <= set(cles_soins), \
                "données d'un autre type enregistrées"
            assert cons["donnees"]["motif"] == "Essai autotest" and cons["donnees"]["soins_realises"] == "Soin final"
            assert not app._mode_consultation and app.zone_contenu_fiche.winfo_ismapped() \
                and not app.zone_consultation_fiche.winfo_ismapped(), "pas de retour à la fiche"

            # 2e ouverture : mêmes widgets, formulaire vierge
            app.ouvrir_formulaire_consultation()
            app.update()
            ids2 = {cle: id(ui) for sec in app.sections_consultation_fiche for cle, ui in sec["saisies"].items()}
            assert ids2 == ids, "champs recréés à la 2e ouverture"
            def vide(v):
                return all(vide(x) for x in v.values()) if isinstance(v, dict) else not str(v).strip()
            assert all(vide(ui.get()) for ui in tous.values()), "formulaire non vidé (champs visibles ou masqués)"
            assert not app._saisie_en_cours(), "saisie détectée sur un formulaire vierge"
            app.annuler_edition()
            app.update()

            # Écran indépendant : liste des patients rechargée seulement si elle a changé
            import ui.app as module_app
            appels = [0]

            def lister_compte(*a, **k):
                appels[0] += 1
                return lister_origine(*a, **k)
            lister_origine = module_app.lister_patients
            module_app.lister_patients = lister_compte
            try:
                app.ouvrir_nouvelle_consultation()
                app.update()
                ids_nc = [id(ui) for ui in app.saisies_nouvelle_consultation.values()]
                app.ouvrir_workspace("Patients")
                appels[0] = 0
                app.ouvrir_nouvelle_consultation()
                assert appels[0] == 0, "liste des patients rechargée sans changement"
                assert [id(ui) for ui in app.saisies_nouvelle_consultation.values()] == ids_nc, \
                    "champs de « Nouvelle consultation » recréés"
                app.ouvrir_workspace("Patients")
                app._patients_modifies()
                appels[0] = 0
                app.ouvrir_nouvelle_consultation()
                assert appels[0] == 1, "liste des patients non rechargée après une modification"
                assert app.map_patients_consultation.get(app.combo_patient_consultation.get()) == pid, \
                    "patient courant non présélectionné"
            finally:
                module_app.lister_patients = lister_origine
            app.ouvrir_workspace("Patients")
            app.update()
        finally:
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return "ouverture, bascule de type, enregistrement, réutilisation des champs"

    # ---- Fiche patient allégée (phase 4) : documents générés en différé, cadres légers
    contexte_fiche = {}

    def preparer_documents_generes():
        """Patient de test avec 3 documents générés suivis : inchangé, modifié (annoté), introuvable ;
        plus un 2e patient sans document."""
        pid = next(p["id"] for p in database.lister_patients() if p["nom"] == "Test")
        patient = database.lire_patient(pid)
        cles = [c for c, i in DOCUMENTS.items() if database.derniere_consultation(pid, i["categorie"])][:3]
        assert len(cles) == 3, "pas assez de modèles utilisables"
        ids, chemins = {}, {}
        for etat, cle in zip(("inchange", "modifie", "absent"), cles):
            cons = database.derniere_consultation(pid, DOCUMENTS[cle]["categorie"])
            sortie = os.path.join(dossier_donnees, "sortie_fiche", etat)   # un dossier par document
            chemin, _ = word_generator.generer_document(
                cle, patient, cons, sortie, {"destinataire": "Dr Test", "prix": "35 €", "tva": "/"}, "Espèces")
            ids[etat] = database.enregistrer_document_genere(pid, cons["id"], cle, DOCUMENTS[cle]["libelle"], chemin)
            chemins[etat] = chemin
        with open(chemins["modifie"], "ab") as f:
            f.write(b"annotation")
        os.remove(chemins["absent"])
        autre = database.creer_patient_avec_consultation(
            {"civilite": "M.", "nom": "Autre", "prenom": "Patient", "categorie": "soins"},
            {"date": "26/10/2026", "motif": "Essai", "categorie": "soins", "donnees": {"motif": "Essai"}})
        contexte_fiche.update(pid=pid, autre=autre, ids=ids)
        return "3 documents suivis (inchangé, modifié, introuvable), 2e patient sans document"

    def fiche_documents_generes():
        """Fiche : une carte « Documents et fichiers joints » (résumé + ouverture de la fenêtre des fichiers).
        Fenêtre des fichiers : racine = « Documents générés » + « Autres » (fichiers de la racine rangés dans
        « Autres ») ; « Documents générés » liste tous les documents suivis, état calculé hors du fil de
        l'interface puis appliqué, résultat périmé ignoré ; import de la version annotée ; dossiers protégés."""
        import threading
        import time
        from tkinter import messagebox
        import stockage
        import ui.taches as taches
        from ui.app import App
        from ui.components import sections_repliables
        pid, autre, ids = contexte_fiche["pid"], contexte_fiche["autre"], contexte_fiche["ids"]
        attendu = {"inchange": "Non modifié depuis sa génération",
                   "modifie": "Modifié — prêt à importer",
                   "absent": "Introuvable dans le dossier de sortie"}

        # Un fichier joint « à l'ancienne », à la racine : il doit être rangé dans « Autres »
        source = os.path.join(dossier_donnees, "ancien_fichier.txt")
        with open(source, "w", encoding="utf-8") as f:
            f.write("ancien")
        fid_racine = stockage.ajouter_fichier(pid, source)

        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        origine_etats, origine_lancer = stockage.etats_documents_generes, taches.lancer_en_fond
        fils = []

        def espion(docs):
            fils.append(threading.current_thread())
            return origine_etats(docs)
        stockage.etats_documents_generes = espion
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def pomper(condition=None, delai=5.0):
            fin = time.time() + delai
            while time.time() < fin and not (condition and condition()):
                app.update()
                time.sleep(0.01)
            return condition() if condition else True

        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            assert app._fiche_affichee == pid, "fiche du patient de test non affichée"

            # 1. Fiche : une seule carte « Documents et fichiers joints », sans liste de documents
            titres = {s.titre.cget("text") for s in sections_repliables(app.zone_contenu_fiche)}
            assert "DOCUMENTS ET FICHIERS JOINTS" in titres, "carte « Documents et fichiers joints » absente"
            assert "DOCUMENTS GÉNÉRÉS" not in titres, "carte « Documents générés » séparée encore présente"

            # 2. Fenêtre des fichiers : racine organisée
            app.ouvrir_fichiers()
            app.update()
            panneau = app.panneau_fichiers
            id_docs, id_autres = stockage.dossier_documents_generes(pid), stockage.dossier_autres(pid)
            assert set(panneau.arbre.get_children()) == {f"d{id_docs}", f"d{id_autres}"}, \
                "la racine ne contient pas exactement « Documents générés » et « Autres »"
            assert database.lire_fichier(fid_racine)["dossier_id"] == id_autres, \
                "fichier de la racine non rangé dans « Autres »"
            assert os.path.isfile(stockage.chemin_fichier(database.lire_fichier(fid_racine))), \
                "fichier rangé introuvable sur le disque"
            assert panneau._cible_ajout() == id_autres, "les ajouts depuis la racine ne vont pas dans « Autres »"
            stockage.organiser_racine(pid)        # 2e passage : rien à ranger, rien ne change
            assert database.lire_fichier(fid_racine)["dossier_id"] == id_autres

            # Dossiers protégés : ni renommés ni supprimés
            panneau.arbre.selection_set(f"d{id_docs}")
            panneau.supprimer()
            panneau.arbre.selection_set(f"d{id_autres}")
            panneau.supprimer()
            assert database.lire_dossier(id_docs) and database.lire_dossier(id_autres), "dossier protégé supprimé"

            # 3. « Documents générés » : tous les documents suivis, « Vérification… » puis état (autre fil)
            fils.clear()
            panneau.dossier_courant = id_docs
            panneau.rafraichir()

            def etats():
                return {e: panneau.arbre.set(f"g{i}", "etat") for e, i in ids.items()}
            assert all(panneau.arbre.exists(f"g{i}") for i in ids.values()), "document généré absent du dossier"
            assert all(t == "Vérification…" for t in etats().values()), "état calculé avant l'affichage"
            assert pomper(lambda: "Vérification…" not in etats().values()), "état jamais appliqué"
            assert etats() == attendu, f"états inattendus : {etats()}"
            assert fils and all(f is not threading.main_thread() for f in fils), \
                "état calculé sur le fil de l'interface"
            assert panneau.bouton_importer.winfo_ismapped(), "bouton « Importer la version annotée » absent"

            # 4. Résultat périmé ignoré (ordre des résultats maîtrisé par le test)
            captures = []
            taches.lancer_en_fond = lambda _app, fonction, quand_fini, *a, **k: captures.append((fonction, quand_fini))
            faux = {i: (stockage.ETAT_ABSENT, []) for i in ids.values()}
            panneau.rafraichir()                  # A (sera périmé)
            panneau.rafraichir()                  # B (le plus récent)
            (_, fini_a), (fct_b, fini_b) = captures
            fini_b(True, fct_b())
            fini_a(True, faux)                    # arrive APRÈS : doit être ignoré
            assert etats() == attendu, "résultat périmé appliqué"
            panneau.rafraichir()                  # C, puis on quitte le dossier
            panneau.monter()
            captures[2][1](True, faux)            # dossier quitté : ignoré, sans erreur
            panneau.dossier_courant = id_docs
            panneau.rafraichir()                  # D, puis la fenêtre est fermée (autre patient)
            app.liste.selection_set(str(autre))
            app.update()
            assert app._fiche_affichee == autre and app.panneau_fichiers is None, "2e patient non affiché"
            captures[3][1](True, faux)            # fenêtre détruite : ignoré, sans erreur
            taches.lancer_en_fond = origine_lancer

            # 5. Import de la version annotée depuis la fenêtre : elle reste ouverte, le fichier y apparaît
            app.liste.selection_set(str(pid))
            app.update()
            app.ouvrir_fichiers()
            panneau = app.panneau_fichiers
            panneau.dossier_courant = id_docs
            panneau.rafraichir()
            avant = {f["id"] for f in database.lister_fichiers(pid, id_docs)}
            panneau.arbre.selection_set(f"g{ids['modifie']}")
            panneau.importer_version_annotee()
            app.update()
            nouveaux = [f for f in database.lister_fichiers(pid, id_docs) if f["id"] not in avant]
            assert len(nouveaux) == 1 and "(annoté)" in nouveaux[0]["nom"], "version annotée non importée"
            assert app.panneau_fichiers is panneau and panneau.winfo_exists(), "fenêtre des fichiers fermée"
            assert panneau.arbre.exists(f"f{nouveaux[0]['id']}"), "version annotée absente du dossier affiché"
            app.fermer_fichiers()
            app.update()
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            taches.lancer_en_fond = origine_lancer
            stockage.etats_documents_generes = origine_etats
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return ("fiche : carte unique ; fenêtre : « Documents générés » + « Autres », état en différé, "
                "résultat périmé ignoré, import de la version annotée, dossiers protégés")

    def fiche_cadres_legers():
        """Cadres structurels légers (tk.Frame) de la fiche : bascule sombre → clair, enfants CTk qui suivent
        le thème, clic, défilement centralisé, pas d'accumulation d'inscriptions au suivi du thème."""
        import tkinter as tk
        import customtkinter as ctk
        from customtkinter import AppearanceModeTracker
        from ui.app import App
        from ui.components import CadreLeger
        pid = contexte_fiche["pid"]
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def descendants(w):
            for e in w.winfo_children():
                yield e
                yield from descendants(e)
        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            legers = [w for w in descendants(app.zone_contenu_fiche) if isinstance(w, CadreLeger)]
            assert legers, "aucun cadre léger dans la fiche"
            enfants_ctk = [e for w in legers for e in w.winfo_children() if isinstance(e, ctk.CTkLabel)]
            assert enfants_ctk and all(isinstance(e.cget("bg_color"), (tuple, list)) for e in enfants_ctk), \
                "les libellés CTk d'un cadre léger ne suivraient pas le thème"

            for mode, index in (("dark", 1), ("light", 0)):
                ctk.set_appearance_mode(mode)
                app.update()
                faux = [w for w in legers if str(tk.Frame.cget(w, "bg")).lower() != w._couleur[index].lower()]
                assert not faux, f"cadres légers pas à la couleur du thème « {mode} »"

            tag = app.zone_contenu_fiche.bindtags()[0]
            assert tag.startswith("PodoGestCentralScroll_") and all(w.bindtags()[0] == tag for w in legers), \
                "défilement centralisé non installé sur les cadres légers"

            clics = []
            app._rendre_cliquable(legers[0], lambda: clics.append(1))
            assert str(legers[0].cget("cursor")) == "hand2", "curseur non appliqué"
            legers[0].event_generate("<Button-1>")
            app.update()
            assert clics, "clic non reçu par un cadre léger"

            app.charger_patient_fiche()
            app.update()
            n1 = len(AppearanceModeTracker.callback_list)
            app.charger_patient_fiche()
            app.update()
            assert len(AppearanceModeTracker.callback_list) == n1, "inscriptions au suivi du thème accumulées"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            ctk.set_appearance_mode("light")
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            app.destroy()
        return f"{len(legers)} cadres légers : thème sombre → clair, clic, défilement, pas de fuite"

    def tableaux_legers():
        """Tableaux biomécaniques en widgets natifs (CelluleLegere / LibelleLeger) : plus aucun CTkEntry dans les
        tableaux, saisie et lecture, saisie non enregistrée détectée, thème sombre ↔ clair, mise à l'échelle
        (DPI), enregistrement Ctrl+S, détail d'une consultation, pas d'inscription au suivi du thème qui reste."""
        from tkinter import messagebox
        import customtkinter as ctk
        from customtkinter import AppearanceModeTracker, ScalingTracker
        from config import BORDER, CARD, TEXT
        from ui.app import App
        from ui.components import CelluleLegere, LibelleLeger
        pid = next(p["id"] for p in database.lister_patients() if p["nom"] == "Test")
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def descendants(w):
            for e in w.winfo_children():
                yield e
                yield from descendants(e)

        def couleur(w, option):
            return str(w.cget(option)).lower()
        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            app.ouvrir_formulaire_consultation()
            app.choix_type_consultation_fiche.set("Biomécanique")
            app._changer_type_consultation_fiche("Biomécanique")
            app.update()
            tableaux = [ui for ui in app.saisies_consultation.values() if ui.champ.type == "tableau"]
            assert tableaux, "aucun tableau dans le formulaire biomécanique"
            cellules = [c for t in tableaux for ligne in t.cellules.values() for c in ligne.values()]
            libelles = [w for t in tableaux for w in descendants(t.cadre) if isinstance(w, LibelleLeger)]
            assert cellules and all(isinstance(c, CelluleLegere) for c in cellules), "cellule non native"
            assert not [w for t in tableaux for w in descendants(t.cadre) if isinstance(w, ctk.CTkEntry)], \
                "CTkEntry restant dans un tableau"
            attendus = sum(len(t.champ.colonnes) + len(t.champ.lignes) for t in tableaux)
            assert len(libelles) == attendus, f"{len(libelles)} libellés natifs au lieu de {attendus}"

            # Saisie / lecture
            palpation = app.saisies_consultation["palpation"]
            ligne, colonne = palpation.champ.lignes[0], palpation.champ.colonnes[1]
            palpation.set({ligne: {colonne: "12°"}})
            assert palpation.get()[ligne][colonne] == "12°", "valeur de cellule non relue"
            assert app._saisie_en_cours(), "saisie dans un tableau non détectée"

            # Thème sombre ↔ clair
            for mode, i in (("dark", 1), ("light", 0)):
                ctk.set_appearance_mode(mode)
                app.update()
                faux = [c for c in cellules if (couleur(c, "bg"), couleur(c, "fg"), couleur(c, "highlightbackground"))
                        != (CARD[i].lower(), TEXT[i].lower(), BORDER[i].lower())]
                faux += [w for w in libelles if couleur(w, "bg") != CARD[i].lower()]
                assert not faux, f"{len(faux)} widget(s) de tableau pas à la couleur du thème « {mode} »"

            # Mise à l'échelle (affichage à 125 %)
            c = cellules[0]
            ctk.set_widget_scaling(1.25)
            app.update()
            echelle = ScalingTracker.get_widget_scaling(c)
            assert int(c.cget("bd")) == round(CelluleLegere.MARGE * echelle), "marge de cellule pas à l'échelle"
            assert str(round(-13 * echelle)) in str(c.cget("font")), "police de cellule pas à l'échelle"
            ctk.set_widget_scaling(1.0)
            app.update()

            # Enregistrement (Ctrl+S) d'une consultation biomécanique
            app.saisies_consultation["motif"].set("Tableaux natifs")
            avant = {c["id"] for c in database.lister_consultations_patient(pid)}
            app._raccourci_enregistrer()
            app.update()
            nouvelles = [c for c in database.lister_consultations_patient(pid) if c["id"] not in avant]
            assert len(nouvelles) == 1, "consultation biomécanique non enregistrée"
            cons = nouvelles[0]
            assert cons["categorie"] == "biomeca" and cons["donnees"]["palpation"][ligne][colonne] == "12°", \
                "valeur du tableau non enregistrée"

            # Détail de la consultation : tableau en libellés natifs, thème, aucune inscription restante
            inscrits = len(AppearanceModeTracker.callback_list)
            app.ouvrir_details_consultation(cons)
            app.update()
            dialog = [w for w in app.winfo_children() if isinstance(w, ctk.CTkToplevel)][-1]
            natifs = [w for w in descendants(dialog) if isinstance(w, LibelleLeger)]
            assert any(w.cget("text") == "12°" for w in natifs), "valeur du tableau absente du détail"
            ctk.set_appearance_mode("dark")
            app.update()
            assert all(couleur(w, "bg") == CARD[1].lower() for w in natifs), "détail pas en thème sombre"
            ctk.set_appearance_mode("light")
            app.update()
            dialog.destroy()
            app.update()
            assert len(AppearanceModeTracker.callback_list) == inscrits, "inscriptions au suivi du thème restantes"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            ctk.set_appearance_mode("light")
            ctk.set_widget_scaling(1.0)
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            app.destroy()
        return (f"{len(cellules)} cellules et {len(libelles)} libellés natifs ; détail : {len(natifs)} libellés ; "
                "thème, échelle, Ctrl+S, pas de fuite")

    def barres_regroupees():
        """H1 : la barre de défilement des zones défilantes est mise à jour au repos, une fois pour plusieurs
        changements de la vue, avec les dernières valeurs ; rappel en attente annulé si la barre est détruite ;
        l'interrupteur de l'essai A/B (REGROUPER_MAJ_BARRES) rétablit le comportement d'origine."""
        from tkinter import messagebox
        import customtkinter as ctk
        import ui.components as composants
        from ui.app import App
        pid = next(p["id"] for p in database.lister_patients() if p["nom"] == "Test")
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def rappels_en_attente():
            return set(app.tk.splitlist(app.tk.call("after", "info")))

        class Ev:
            delta = -120
        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            app.ouvrir_formulaire_consultation()
            app.choix_type_consultation_fiche.set("Biomécanique")
            app._changer_type_consultation_fiche("Biomécanique")
            app.update()
            app._assurer_creation()
            app._assurer_champs_nouvelle_consultation()
            app._assurer_panneau_parametres()
            app.update()
            zones = {"consultation (fiche)": app.zone_consultation_fiche, "fiche": app.zone_contenu_fiche,
                     "nouvelle consultation": app.zone_form_consultation,
                     "création": app.zone_form_creation, "paramètres": app.panneau_parametres}
            manquantes = [n for n, z in zones.items() if not getattr(z._scrollbar, "_podogest_maj_regroupee", False)]
            assert not manquantes, f"barre non regroupée : {', '.join(manquantes)}"
            assert not composants.regrouper_maj_barre(app.zone_consultation_fiche), "regroupement appliqué deux fois"

            # Plusieurs mises à jour → un seul dessin, au repos, avec les dernières valeurs
            zone = app.zone_consultation_fiche
            barre, canevas = zone._scrollbar, zone._parent_canvas
            dessins = []
            dessin_origine = barre._draw
            barre._draw = lambda *a, **k: (dessins.append(1), dessin_origine(*a, **k))
            try:
                barre.set(0.1, 0.2)
                barre.set(0.3, 0.4)
                barre.set(0.25, 0.5)
                assert not dessins, "barre redessinée avant le repos"
                app.update()
                assert len(dessins) == 1, f"{len(dessins)} dessins au lieu d'un seul"
                assert barre.get() == (0.25, 0.5), f"valeurs appliquées {barre.get()} au lieu des dernières"
            finally:
                del barre._draw
            # Défilement réel (molette) : la barre suit la vue du canevas
            canevas.yview_moveto(0)
            app.update()
            for _ in range(3):
                app._faire_defiler_formulaire(Ev, zone)
            app.update()
            haut, bas = canevas.yview()
            assert haut > 0, "le formulaire n'a pas défilé"
            assert abs(barre.get()[0] - haut) < 1e-6 and abs(barre.get()[1] - bas) < 1e-6, \
                f"barre {barre.get()} ≠ vue {canevas.yview()}"

            # Barre détruite avec une mise à jour en attente : rappel annulé
            fenetre = ctk.CTkToplevel(app)
            temporaire = app._zone_defilante_temporaire(fenetre, fenetre)
            temporaire.pack(fill="both", expand=True)
            app.update()
            assert temporaire._scrollbar._podogest_maj_regroupee, "zone temporaire non regroupée"
            avant = rappels_en_attente()
            temporaire._scrollbar.set(0.2, 0.6)
            ajoutes = rappels_en_attente() - avant
            assert ajoutes, "aucune mise à jour en attente"
            fenetre.destroy()
            assert not (ajoutes & rappels_en_attente()), "rappel de la barre détruite toujours en attente"
            app.update()

            # Interrupteur de l'essai A/B : comportement d'origine
            composants.REGROUPER_MAJ_BARRES = False
            try:
                brute = ctk.CTkScrollableFrame(app)
                assert not composants.regrouper_maj_barre(brute) \
                    and not getattr(brute._scrollbar, "_podogest_maj_regroupee", False), "interrupteur A/B inopérant"
                brute.destroy()
            finally:
                composants.REGROUPER_MAJ_BARRES = True
            app.update()
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            app.destroy()
        return f"{len(zones)} zones + fenêtre temporaire : 1 dessin pour 3 mises à jour, molette, annulation, A/B"

    def copie_documents_dans_fiche():
        """Document généré par la fenêtre de génération : l'original reste dans le dossier de sortie, et une
        copie identique est TOUJOURS ajoutée à la fiche du patient (« Documents générés »), sans écrasement."""
        import filecmp
        from tkinter import messagebox
        import stockage
        from ui.app import App
        from ui.dialogues import DialogueDocument
        pid = contexte_fiche["pid"]
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: False
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        fins = []
        App._fin_generation = lambda self, generes, erreurs: fins.append((generes, erreurs))
        app = App()
        try:
            app.update()
            app.dossier_sortie = os.path.join(dossier_donnees, "sortie_copie")
            os.makedirs(app.dossier_sortie, exist_ok=True)
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            dossier_id = stockage.dossier_documents_generes(pid)
            cle = next(c for c, i in DOCUMENTS.items() if database.derniere_consultation(pid, i["categorie"]))
            cons = database.derniere_consultation(pid, DOCUMENTS[cle]["categorie"])
            autres_avant = database.compter_fichiers_hors_dossier(pid, stockage.DOSSIER_DOCS_GENERES)
            for essai in (1, 2):                  # 2 fois : la 2e copie ne doit pas écraser la 1re
                avant = {f["id"] for f in database.lister_fichiers(pid, dossier_id)}
                dlg = DialogueDocument(app, cle, database.lire_patient(pid), cons)
                app.update()
                if hasattr(dlg, "combo_paiement"):
                    dlg.combo_paiement.set("Espèces")
                dlg.generer()
                app.update()
                assert fins and fins[-1][0], f"document non généré (essai {essai})"
                generes, erreurs = fins[-1]
                assert not erreurs, f"erreurs : {erreurs}"
                nouveaux = [f for f in database.lister_fichiers(pid, dossier_id) if f["id"] not in avant]
                assert len(nouveaux) == 1, f"copie absente de la fiche (essai {essai})"
                copie = stockage.chemin_fichier(nouveaux[0])
                assert os.path.isfile(generes[0]), "original absent du dossier de sortie"
                assert filecmp.cmp(generes[0], copie, shallow=False), "copie différente de l'original"
                suivi = database.lister_documents_generes(pid)[0]      # le plus récent
                assert suivi["copie_fichier_id"] == nouveaux[0]["id"], \
                    "copie non reliée à son document (il apparaîtrait deux fois)"
            assert database.compter_fichiers_hors_dossier(pid, stockage.DOSSIER_DOCS_GENERES) == autres_avant, \
                "les documents générés sont comptés dans « Autres »"
            # Un fichier joint ailleurs (racine) compte bien dans « Autres »
            source = os.path.join(dossier_donnees, "autre_fichier.txt")
            with open(source, "w", encoding="utf-8") as f:
                f.write("x")
            stockage.ajouter_fichier(pid, source)
            d_av, f_av = autres_avant
            assert database.compter_fichiers_hors_dossier(pid, stockage.DOSSIER_DOCS_GENERES) == (d_av, f_av + 1), \
                "fichier joint hors « Documents générés » non compté dans « Autres »"
            noms = [f["nom"] for f in database.lister_fichiers(pid, dossier_id)]
            assert len(noms) == len({n.lower() for n in noms}), "noms en double dans « Documents générés »"
            assert app._fiche_affichee == pid, "fiche du patient non réaffichée après la génération"
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation) = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return "copie identique ajoutée à « Documents générés » à chaque génération, sans écrasement"

    def paiements_relus_partout():
        """Bug « toujours Manquant » : un paiement ajouté depuis les détails de la consultation (onglet
        Consultations affiché, fenêtre de détails ouverte) est visible PARTOUT sans changer d'onglet : base,
        ligne de la liste des Consultations (tag), rubrique « Paiement » des détails, onglet Comptabilité au
        mois du paiement, fiche affichée. L'attestation est refusée tant que le paiement manque et ne crée
        jamais de paiement. Puis la suppression depuis l'onglet Comptabilité remet « ● Manquant »."""
        from tkinter import messagebox
        from ui.app import App
        from ui.dialogues import DialogueDocument
        pid = database.creer_patient_avec_consultation(
            {"nom": "Regularisation", "prenom": "Test", "categorie": "soins"},
            {"date": "20/11/2026", "motif": "Sans paiement", "categorie": "soins", "donnees": {}})
        cons = database.derniere_consultation(pid, "soins")
        iid = str(cons["id"])
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        fins = []
        App._fin_generation = lambda self, generes, erreurs: fins.append((generes, erreurs))
        erreurs_tk = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs_tk.append(val)

        def a_paiement():
            return next(c for c in database.lister_consultations_patient(pid) if c["id"] == cons["id"])["a_paiement"]

        def ligne():
            item = app.liste_consultations.item(iid)
            return item["values"][3], tuple(item["tags"] or ())

        def textes(widget):
            for enfant in widget.winfo_children():
                try:
                    yield str(enfant.cget("text"))
                except Exception:
                    pass
                yield from textes(enfant)
        try:
            app.update()
            app.dossier_sortie = os.path.join(dossier_donnees, "sortie_paiements")
            os.makedirs(app.dossier_sortie, exist_ok=True)
            app._assurer_panneau_compta()
            app.panneau_compta.choisir_mois(2020, 1)              # un autre mois que celui du paiement
            app.ouvrir_workspace("Consultations")
            app.update()
            assert not a_paiement(), "la consultation a déjà un paiement"
            assert ligne() == ("● Manquant", ("manquant",)), f"ligne avant : {ligne()}"
            app.liste_consultations.selection_set(iid)

            # Fenêtre de détails, onglet Consultations affiché : l'attestation est refusée sans paiement
            app.ouvrir_details_consultation(cons)
            app.update()
            details = next(d for d in app._details_ouverts)
            assert any("Paiement manquant" in t for t in textes(details)), "détails : marqueur manquant absent"
            assert app._dialogue_document("attestation_soins", cons) is None, "attestation ouverte sans paiement"
            try:
                DialogueDocument(app, "attestation_soins", database.lire_patient(pid), cons)
                raise AssertionError("DialogueDocument accepté sans paiement")
            except ValueError:
                pass
            assert not a_paiement(), "un paiement a été créé par l'attestation refusée"

            # « ＋ Ajouter un paiement » dans les détails
            ajout = app._ajouter_paiement_consultation(cons["id"])
            app.update()
            ajout.bloc.combo_moyen.set("Espèces")
            ajout.enregistrer()
            app.update()
            assert a_paiement(), "paiement ajouté absent en base"
            assert app.onglets.get() == "Consultations", "l'onglet a changé"
            assert ligne() == ("Enregistré", ()), f"liste des Consultations non relue : {ligne()}"
            assert app.liste_consultations.selection() == (iid,), "sélection de la liste perdue"
            assert not any("Paiement manquant" in t for t in textes(details)) \
                and any("soins pédicurie" in t for t in textes(details)), "détails ouverts non relus"
            paiement = database.lire_paiement_consultation(cons["id"])
            annee, mois = int(paiement["date_paiement"][:4]), int(paiement["date_paiement"][5:7])
            assert app.panneau_compta.mois_annee() == (annee, mois), "Comptabilité pas au mois du paiement"
            assert app.panneau_compta.liste.exists(str(paiement["id"])), "paiement absent de la Comptabilité"

            # Attestation : valeurs du paiement, en lecture seule ; aucun paiement créé ni modifié
            dlg = app._dialogue_document("attestation_soins", cons)
            app.update()
            assert dlg is not None, "attestation refusée alors que le paiement existe"
            assert dlg.combo_paiement.get() == "Espèces" and dlg.combo_paiement.cget("state") == "disabled"                 and dlg.saisie_prix.cget("state") == "disabled", "champs de l'attestation modifiables"
            dlg.generer()
            app.update()
            assert fins and fins[-1][0] and not fins[-1][1], f"attestation non générée : {fins[-1:]}"
            assert database.lister_paiements_consultation(cons["id"]) == [paiement], "paiement changé par l'attestation"
            details.destroy()
            app.update()
            assert not app._details_ouverts, "fenêtre de détails fermée encore suivie"

            # Fiche affichée en lecture : marqueur rouge retiré sans recharger à la main
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            assert app._fiche_affichee == pid
            assert not any("Paiement manquant" in t for t in textes(app.zone_contenu_fiche)), \
                "fiche : marqueur rouge alors que le paiement existe"

            # Suppression depuis l'onglet Comptabilité : de nouveau « ● Manquant » partout
            app.panneau_compta.liste.selection_set(str(paiement["id"]))
            app.panneau_compta.supprimer()
            app.update()
            assert not a_paiement(), "paiement non supprimé"
            assert ligne() == ("● Manquant", ("manquant",)), f"liste après suppression : {ligne()}"
            assert app._fiche_affichee == pid, "fiche non réaffichée après la suppression"
            assert any("Paiement manquant" in t for t in textes(app.zone_contenu_fiche)), \
                "fiche : marqueur rouge absent après la suppression"

            # Saisie en cours dans la fiche : jamais détruite par la relecture
            app.ouvrir_formulaire_consultation()
            app.saisies_consultation["motif"].set("Saisie en cours")
            app.update()
            app._paiements_modifies(pid)
            app.update()
            assert app.saisies_consultation["motif"].get() == "Saisie en cours", "saisie en cours détruite"
            assert not erreurs_tk, f"erreur dans un rappel Tk : {erreurs_tk[0]!r}"
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation) = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return ("attestation refusée sans paiement ; « Ajouter un paiement » : base, liste des Consultations, "
                "détails, Comptabilité relus ; attestation en lecture seule ; suppression → « Manquant » ; "
                "saisie en cours intacte")

    def plusieurs_paiements_interface():
        """Étape 2 de la To Do, côté interface : consultation payée « analyse de marche » ; attestation semelles
        refusée tant que les semelles ne sont pas payées ; « Ajouter un paiement » (prestations pas encore
        payées seulement) → 2e paiement (colonne « 2 paiements », détails relus) ; attestation semelles en
        lecture seule, sans doublon ; semelles ajoutées à une consultation de soins."""
        from tkinter import messagebox
        from ui.app import App
        from ui.dialogues import DialogueDocument
        pid = database.creer_patient_avec_consultation(
            {"nom": "Semelles", "prenom": "Apres", "categorie": "biomeca"},
            {"date": "21/11/2026", "motif": "Analyse payée", "categorie": "biomeca", "donnees": {},
             "paiement": {"date_paiement": "2026-11-21", "type_prestation": "analyse de marche", "prix": 70,
                          "tva": "exempté", "moyen": "Bancontact"}})
        cons = database.derniere_consultation(pid, "biomeca")
        iid = str(cons["id"])
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation)
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        fins = []
        App._fin_generation = lambda self, generes, erreurs: fins.append((generes, erreurs))
        erreurs_tk = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs_tk.append(val)

        def types_payes():
            return [p["type_prestation"] for p in database.lister_paiements_consultation(cons["id"])]

        def ligne():
            item = app.liste_consultations.item(iid)
            return item["values"][3], tuple(item["tags"] or ())

        def textes(widget):
            for enfant in widget.winfo_children():
                try:
                    yield str(enfant.cget("text"))
                except Exception:
                    pass
                yield from textes(enfant)
        try:
            app.update()
            app.dossier_sortie = os.path.join(dossier_donnees, "sortie_multi")
            os.makedirs(app.dossier_sortie, exist_ok=True)
            app.ouvrir_workspace("Consultations")
            app.update()
            assert ligne() == ("Enregistré", ()), f"ligne avant : {ligne()}"

            app.ouvrir_details_consultation(cons)
            app.update()
            details = next(d for d, (c, _) in app._details_ouverts.items() if c == cons["id"])
            assert any("Ajouter un paiement" in t for t in textes(details)), "bouton « Ajouter un paiement » absent"

            # « Ajouter un paiement » : prestations utilisables pas encore payées, celles du type d'abord
            ajout = app._ajouter_paiement_consultation(cons["id"])
            app.update()
            proposees = list(ajout.bloc.combo_type.cget("values"))
            assert proposees == ["semelles", "soins pédicurie"], f"prestations proposées : {proposees}"
            assert ajout.bloc.combo_type.get() == "semelles", "prestation proposée par défaut"

            # Attestation semelles refusée : les semelles ne sont pas encore payées
            assert app._dialogue_document("attestation_semelles", cons) is None, "attestation semelles ouverte"
            assert types_payes() == ["analyse de marche"], f"paiement créé par l'attestation : {types_payes()}"

            # Semelles ajoutées depuis les détails : 2e paiement
            ajout.bloc.combo_moyen.set("Virement")
            ajout.enregistrer()
            app.update()
            assert sorted(types_payes()) == ["analyse de marche", "semelles"], f"paiements : {types_payes()}"
            assert ligne() == ("2 paiements", ()), f"colonne Paiement : {ligne()}"
            vus = list(textes(details))
            assert any(t.startswith("semelles") for t in vus) and any(t.startswith("analyse de marche") for t in vus), \
                "détails : les 2 paiements ne sont pas listés"

            # Attestation semelles : valeurs du paiement semelles, en lecture seule, aucun doublon
            avant = database.lister_paiements_consultation(cons["id"])
            dlg = app._dialogue_document("attestation_semelles", cons)
            app.update()
            assert dlg is not None and dlg.combo_paiement.get() == "Virement"                 and dlg.saisie_date.cget("state") == "disabled", "attestation non reprise du paiement semelles"
            dlg.generer()
            app.update()
            assert fins and fins[-1][0] and not fins[-1][1], f"attestation non générée : {fins[-1:]}"
            assert database.lister_paiements_consultation(cons["id"]) == avant, "paiements changés par l'attestation"
            details.destroy()

            # « Ajouter un paiement » enregistré : semelles vendues après une consultation de soins payée
            soins = database.creer_consultation(
                pid, "22/11/2026", "Soins payés", "soins", {},
                paiement={"date_paiement": "2026-11-22", "type_prestation": "soins pédicurie", "prix": 35,
                          "tva": "exempté", "moyen": "Espèces"})
            app.rafraichir_consultations()
            ajout = app._ajouter_paiement_consultation(soins)
            app.update()
            assert list(ajout.bloc.combo_type.cget("values"))[-2:] == ["analyse de marche", "semelles"], \
                f"menu : {ajout.bloc.combo_type.cget('values')}"
            ajout.bloc.choisir_type("semelles")
            ajout.bloc.combo_moyen.set("Virement")
            ajout.enregistrer()
            app.update()
            payes = sorted(p["type_prestation"] for p in database.lister_paiements_consultation(soins))
            assert payes == ["semelles", "soins pédicurie"], f"paiements de la consultation de soins : {payes}"
            assert database.lire_paiement_consultation_prestation(soins, "semelles")["prix"] == 180, \
                "prix du catalogue non repris"
            assert app.liste_consultations.item(str(soins))["values"][3] == "2 paiements", "liste non relue"
            assert not erreurs_tk, f"erreur dans un rappel Tk : {erreurs_tk[0]!r}"
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage, App._fin_generation) = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return ("attestation semelles refusée avant paiement ; « Ajouter un paiement » (prestations non payées) "
                "→ « 2 paiements » ; attestation en lecture seule sans doublon ; semelles ajoutées à une "
                "consultation de soins")

    def menu_documents_fiche():
        """Bouton « Documents » de la fiche : fiches patient, puis attestations et rapports de la DERNIÈRE
        consultation (par date) de chaque type du patient. Attestation non payée : listée, refusée au clic
        (aucun paiement créé) ; attestation payée et rapport : fenêtre ouverte sur la bonne consultation.
        Patient sans consultation : bouton désactivé."""
        from tkinter import messagebox
        from ui.app import App
        from ui.dialogues import DialogueDocument
        pid = database.creer_patient_avec_consultation(
            {"nom": "Menu", "prenom": "Documents", "categorie": "biomeca"},
            {"date": "05/11/2026", "motif": "Ancienne analyse", "categorie": "biomeca", "donnees": {}})
        bio = database.creer_consultation(
            pid, "10/11/2026", "Analyse payée", "biomeca", {},
            paiement={"date_paiement": "2026-11-10", "type_prestation": "analyse de marche", "prix": 70,
                      "tva": "exempté", "moyen": "Bancontact"})
        soins = database.creer_consultation(pid, "12/11/2026", "Soins non payés", "soins", {})
        vide = database.creer_patient_avec_consultation({"nom": "Sans", "prenom": "Consultation",
                                                         "categorie": "soins"})
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        avertissements = []
        messagebox.showwarning = lambda titre, texte, **k: avertissements.append(titre)
        messagebox.showinfo = messagebox.showerror = lambda *a, **k: "ok"
        messagebox.askyesno = lambda *a, **k: True
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs_tk = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs_tk.append(val)

        def nb_paiements():
            return {c: len(database.lister_paiements_consultation(c)) for c in (bio, soins)}
        try:
            app.update()
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            assert app.patient_courant == pid, "patient non affiché"
            assert str(app.btn_gen_word.cget("state")) == "normal", "bouton « Documents » désactivé"
            groupes = dict(app._entrees_menu_fiches())
            assert list(groupes) == ["Fiches patient", "Attestations", "Rapports"], f"groupes : {list(groupes)}"
            assert [(c, a) for c, _, a in groupes["Fiches patient"]] == \
                [("fiche_soins", True), ("fiche_biomeca", True)], f"fiches : {groupes['Fiches patient']}"
            att = {c: l for c, l, _ in groupes["Attestations"]}
            assert set(att) == {"attestation_soins", "attestation_marche", "attestation_semelles"}, \
                f"attestations : {list(att)}"
            assert "12/11/2026" in att["attestation_soins"] and "non enregistré" in att["attestation_soins"], \
                "attestation soins : date ou mention « non payée » absente"
            assert "10/11/2026" in att["attestation_marche"] and "non enregistré" not in att["attestation_marche"], \
                "attestation marche : pas sur la dernière consultation biomécanique, ou marquée non payée"
            assert "non enregistré" in att["attestation_semelles"], "attestation semelles : non payée"
            assert [c for c, _, _ in groupes["Rapports"]] == ["rapport_biomeca"], f"rapports : {groupes['Rapports']}"

            # Attestation soins non payée : refusée, aucun paiement créé
            avant = nb_paiements()
            assert app.generer_fiche("attestation_soins") is None, "attestation soins non payée ouverte"
            assert avertissements[-1:] == ["Paiement non enregistré"], f"refus non affiché : {avertissements}"
            assert nb_paiements() == avant, "paiement créé par l'attestation"

            # Attestation marche, rapport et fiche : fenêtre ouverte sur la dernière consultation du type
            for cle, cid in (("attestation_marche", bio), ("rapport_biomeca", bio), ("fiche_soins", soins)):
                dlg = app.generer_fiche(cle)
                app.update()
                assert isinstance(dlg, DialogueDocument), f"{cle} : fenêtre non ouverte"
                assert dlg.consultation.get("id") == cid, f"{cle} : mauvaise consultation"
                dlg.destroy()
            assert nb_paiements() == avant, "paiements changés"

            # Patient sans consultation : bouton désactivé, aucune attestation ni rapport
            app.liste.selection_set(str(vide))
            app.update()
            assert str(app.btn_gen_word.cget("state")) == "disabled", "bouton actif sans consultation"
            groupes = app._entrees_menu_fiches()
            assert [t for t, _ in groupes] == ["Fiches patient"] and not any(a for _, _, a in groupes[0][1]), \
                f"menu sans consultation : {groupes}"
            assert not erreurs_tk, f"erreur dans un rappel Tk : {erreurs_tk[0]!r}"
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage) = demarrage
            for n, f in remplaces.items():
                setattr(messagebox, n, f)
            app.destroy()
        return ("fiches + 3 attestations + rapport de la dernière consultation de chaque type ; non payée → "
                "refus sans paiement ; fenêtres sur la bonne consultation ; désactivé sans consultation")

    # ---- Démarrage (phase 5) : imports différés, écrans construits à la demande, préconstruction
    def imports_differes():
        """openpyxl et python-docx ne sont plus chargés au démarrage (import de l'interface) ; ils le sont
        à la génération d'un fichier (étapes « Génération des documents » et « Comptabilité » qui suivent)."""
        import ui.app  # noqa: F401
        charges = [m for m in ("openpyxl", "docx") if m in sys.modules]
        if charges:
            raise AssertionError(f"chargé(s) au démarrage : {charges}")
        return "openpyxl et docx non chargés par « import ui.app »"

    # ---- To Do, étape 3 : tri des colonnes par clic sur l'en-tête
    def tri_colonnes():
        """Outil `ui.components.activer_tri` : dates (vide/invalide en dernier), texte sans accents ni
        majuscules ; 1er clic / 2e clic ; flèches ; sélection et tags conservés ; tri gardé après un nouveau
        remplissage. Puis : seules les colonnes choisies par le développeur sont triables (aucune dans les
        fichiers) ; désélection d'un patient (clic sur le patient sélectionné, Échap)."""
        import time
        import tkinter as tk
        from tkinter import ttk
        from ui import components
        from ui.app import App
        retablir = _sans_dialogues()
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def ordre(arbre):
            return list(arbre.get_children())

        def valeurs(arbre, col):
            return [arbre.set(i, col) for i in arbre.get_children()]

        def cliquer(arbre, col):
            components._cliquer_entete(arbre, col)
            app.update_idletasks()

        def triables(arbre):
            return {c for c in arbre["columns"] if arbre.heading(c, "command")}

        try:
            app.update()
            # 1. L'outil seul
            fen = tk.Toplevel(app)
            arbre = ttk.Treeview(fen, columns=("date", "nom", "prix"), show="headings")
            for col in ("date", "nom", "prix"):
                arbre.heading(col, text=col.capitalize())
            donnees = [("a", "05/03/2026", "Zoé", "35 €"), ("b", "", "élise", "9,50 €"),
                       ("c", "28/12/2025", "Eric", "120 €"), ("d", "1/1/2027", "émile", "exempté"),
                       ("e", "31/02/x", "Adam", "1 234,50 €")]

            def remplir():
                arbre.delete(*arbre.get_children())
                for iid, *vals in donnees:
                    arbre.insert("", "end", iid=iid, values=vals, tags=("manquant",) if iid == "b" else ())
                components.reappliquer_tri(arbre)
            remplir()
            components.activer_tri(arbre, {"date": "date", "nom": "texte"})
            assert ordre(arbre) == list("abcde"), "ordre modifié sans clic"
            assert triables(arbre) == {"date", "nom"}, f"colonnes triables : {triables(arbre)}"
            arbre.selection_set("c")
            cliquer(arbre, "date")
            assert ordre(arbre) == list("dacbe"), f"date décroissante : {ordre(arbre)}"
            assert arbre.heading("date", "text") == "Date ▼" and arbre.heading("nom", "text") == "Nom"
            cliquer(arbre, "date")
            assert ordre(arbre) == list("cadbe"), f"date croissante (vides en dernier) : {ordre(arbre)}"
            assert arbre.heading("date", "text") == "Date ▲"
            remplir()                                       # nouveau remplissage : tri conservé
            assert ordre(arbre) == list("cadbe"), f"tri perdu après remplissage : {ordre(arbre)}"
            arbre.selection_set("c")
            cliquer(arbre, "nom")
            assert ordre(arbre) == list("ebdca"), f"texte A→Z sans accents : {ordre(arbre)}"
            assert arbre.heading("date", "text") == "Date" and arbre.heading("nom", "text") == "Nom ▲"
            assert arbre.heading("prix", "text") == "Prix", "en-tête non triable modifié"
            assert arbre.selection() == ("c",), "sélection perdue"
            assert arbre.item("b", "tags") == ("manquant",), "tag perdu"
            fen.destroy()

            # 2. Onglet Consultations : date décroissante puis croissante, conservée après rafraîchissement et recherche
            pid = database.creer_patient_avec_consultation(
                {"nom": "Tritest", "prenom": "Élodie", "categorie": "soins"},
                {"date": "03/02/2026", "motif": "Tri", "categorie": "soins", "donnees": {}})
            for date_c in ("15/11/2026", "01/01/2024", "20/06/2026"):
                database.creer_consultation(pid, date_c, "Tri", "soins", {})
            app.ouvrir_workspace("Consultations")
            app.update()
            liste = app.liste_consultations
            t0 = time.perf_counter()
            cliquer(liste, "date")
            duree = (time.perf_counter() - t0) * 1000
            cles = [components._cle_date(v) for v in valeurs(liste, "date")]
            valides = [k for k in cles if k is not None]
            assert valides == sorted(valides, reverse=True) and cles[:len(valides)] == valides, \
                "Consultations : date non décroissante"
            cliquer(liste, "date")
            cles = [components._cle_date(v) for v in valeurs(liste, "date")]
            valides = [k for k in cles if k is not None]
            assert valides == sorted(valides), "Consultations : date non croissante"
            app.rafraichir_consultations()
            assert [components._cle_date(v) for v in valeurs(liste, "date")] == cles, "tri perdu (rafraîchir)"
            assert liste.heading("date", "text").endswith("▲"), "flèche perdue après rafraîchissement"
            app.recherche_consultations.insert(0, "Tritest")
            app.rafraichir_consultations()
            assert valeurs(liste, "date") == ["01/01/2024", "03/02/2026", "20/06/2026", "15/11/2026"], \
                f"tri perdu après recherche : {valeurs(liste, 'date')}"
            app.recherche_consultations.delete(0, "end")
            app.rafraichir_consultations()
            manquants = [i for i in liste.get_children() if "manquant" in liste.item(i, "tags")]
            assert manquants, "tag « manquant » perdu"

            # 3. Patients : texte A→Z puis Z→A, conservé après rafraîchissement
            app.ouvrir_workspace("Patients")
            app.update()
            cliquer(app.liste, "nom")
            noms = [components._cle_texte(v) for v in valeurs(app.liste, "nom")]
            assert noms == sorted(noms), "Patients : noms non triés A→Z"
            cliquer(app.liste, "nom")
            app.rafraichir_liste(recharger_fiche=False)
            noms = [components._cle_texte(v) for v in valeurs(app.liste, "nom")]
            assert noms == sorted(noms, reverse=True), "Patients : tri Z→A perdu après rafraîchissement"

            # 4. Comptabilité : date croissante puis décroissante, conservée après rafraîchissement
            for jour in ("12", "03", "25"):
                database.creer_consultation(
                    pid, f"{jour}/11/2026", "Tri compta", "soins", {},
                    paiement={"date_paiement": f"2026-11-{jour}", "type_prestation": "soins pédicurie",
                              "prix": 35, "tva": "exempté", "moyen": "Espèces"})
            app._assurer_panneau_compta()
            compta_ui = app.panneau_compta
            compta_ui.choisir_mois(2026, 11)
            cliquer(compta_ui.liste, "date")
            dates = [components._cle_date(v) for v in valeurs(compta_ui.liste, "date")]
            assert len(dates) >= 3 and dates == sorted(dates, reverse=True), "Comptabilité : dates non décroissantes"
            compta_ui.rafraichir()
            assert [components._cle_date(v) for v in valeurs(compta_ui.liste, "date")] == dates, \
                "Comptabilité : tri perdu après rafraîchissement"

            # 5. Colonnes triables : seulement celles choisies par le développeur ; aucune dans les fichiers
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            app.ouvrir_fichiers()
            app.update()
            attendu = {"patients": (app.liste, {"nom", "cat"}),
                       "consultations": (liste, {"date", "patient", "categorie"}),
                       "historique": (app.liste_historique, {"date", "patient"}),
                       "compta": (compta_ui.liste, {"date", "patient", "type"}),
                       "compta manquants": (compta_ui.liste_manquants, {"date", "patient", "type"}),
                       "fichiers": (app.panneau_fichiers.arbre, set())}
            ecarts = {n: triables(t) for n, (t, cols) in attendu.items() if triables(t) != cols}
            assert not ecarts, f"colonnes triables inattendues : {ecarts}"
            app._fermer_panneau_fichiers()
            app.update()

            # 6. Désélection d'un patient : la fiche se vide ; un tri ne resélectionne rien
            assert app.patient_courant == pid, "patient non sélectionné"
            app.liste.update()
            app.liste.see(str(pid))
            app.update()
            x, y, _, h = app.liste.bbox(str(pid), "nom")
            assert app._clic_liste_patients(type("E", (), {"x": x + 5, "y": y + h // 2})()) == "break", \
                "clic sur le patient sélectionné non intercepté"
            app.update()
            assert not app.liste.selection() and app.patient_courant is None and app._fiche_affichee is None, \
                "patient non désélectionné"
            assert app.titre_fiche.cget("text") == "Sélectionnez un patient dans la liste", "fiche non vidée"
            cliquer(app.liste, "nom")
            app.rafraichir_liste(recharger_fiche=False)
            app.update()
            assert not app.liste.selection() and app.patient_courant is None, "patient resélectionné après tri"
            autre = ordre(app.liste)[0]
            x, y, _, h = app.liste.bbox(autre, "nom")
            assert app._clic_liste_patients(type("E", (), {"x": x + 5, "y": y + h // 2})()) is None, \
                "clic sur un autre patient bloqué"
            app.liste.selection_set(str(pid))
            app.update()
            assert app.patient_courant == pid, "resélection impossible"
            # Formulaire ouvert : retour à SA fiche en lecture (patient toujours sélectionné), pas de désélection
            app.ouvrir_formulaire_consultation()            # formulaire ouvert, rien saisi
            app.update()
            assert app._mode_consultation, "formulaire de consultation non ouvert"
            app.deselectionner_patient()
            app.update()
            assert not app._mode_consultation and not app.btn_sauver_cons.winfo_ismapped(), \
                "formulaire resté ouvert"
            assert app.liste.selection() == (str(pid),) and app.patient_courant == pid \
                and app._fiche_affichee == pid, "pas de retour à la fiche du patient après le formulaire"
            from tkinter import messagebox
            app.activer_mode_edition()
            app.update()
            saisie = App._saisie_en_cours
            App._saisie_en_cours = lambda self: True        # modification en cours (simulée)
            try:
                messagebox.askyesno = lambda *a, **k: False  # « Non » : on reste dans le formulaire
                app.deselectionner_patient()
                assert app._mode_edition and app.patient_courant == pid, "saisie abandonnée malgré « Non »"
                messagebox.askyesno = lambda *a, **k: True   # « Oui » : retour à la fiche en lecture
                app.deselectionner_patient()
            finally:
                App._saisie_en_cours = saisie
                messagebox.askyesno = lambda *a, **k: False
            app.update()
            assert not app._mode_edition and app.patient_courant == pid and app._fiche_affichee == pid \
                and app.liste.selection() == (str(pid),), "modification annulée : pas de retour à la fiche"

            # Fiche en lecture : seuls le patient sélectionné et la bande du titre « Patients » désélectionnent
            colonne = app.saisie_recherche.master._canvas   # fond de la colonne de la liste
            app.liste.master._canvas.event_generate("<Button-1>", x=1, y=1)   # marge autour de la liste
            colonne.event_generate("<Button-1>", x=20, y=colonne.winfo_height() - 3)  # sous le bouton
            vide = app.liste.winfo_height() - 3             # sous les lignes de la liste
            if not app.liste.identify_row(vide):
                assert app._clic_liste_patients(type("E", (), {"x": 20, "y": vide})()) is None, \
                    "zone vide de la liste interceptée"
            app.update()
            assert app.liste.selection() == (str(pid),) and app.patient_courant == pid, \
                "désélection par un clic hors du titre"
            colonne.event_generate("<Button-1>", x=20, y=3)  # bande du titre, au-dessus de la recherche
            app.update()
            assert not app.liste.selection() and app.patient_courant is None, "titre : pas de désélection"
            app.liste.selection_set(str(pid))
            app.update()
            app.liste.focus_set()                           # comme après un clic sur le patient
            app.liste.event_generate("<Escape>")
            app.update()
            assert not app.liste.selection() and app.patient_courant is None, "Échap ne désélectionne pas"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
            nb = len(liste.get_children())
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage) = demarrage
            retablir()
            app.destroy()
        return (f"dates, texte accentué, flèches ; colonnes triables choisies (aucune dans les fichiers) ; "
                f"désélection d'un patient ; tri des {nb} consultations : {duree:.0f} ms")

    def accueil_et_nouveau_patient():
        """Accueil : exactement 4 cartes (Patients, Nouveau patient, Consultations, Nouvelle consultation), chacune
        ouvre sa destination ; les fonctions « modèles » sont dans Paramètres. Fiche en lecture : barre du bas
        Documents, Modifier la fiche, Nouvelle consultation, Nouveau patient (dans cet ordre), masquée dans les
        formulaires et les fichiers ; « Nouveau patient » ouvre la création (confirmation si saisie en cours)."""
        import customtkinter as ctk
        from tkinter import messagebox
        from ui.app import App
        pid = database.creer_patient_avec_consultation(
            {"nom": "Accueil", "prenom": "Boutons", "categorie": "soins"},
            {"date": "20/11/2026", "motif": "Contrôle", "categorie": "soins", "donnees": {}})
        retablir = _sans_dialogues()
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def textes_boutons(widget):
            trouves = []
            for enfant in widget.winfo_children():
                if isinstance(enfant, ctk.CTkButton):
                    trouves.append(enfant.cget("text"))
                trouves += textes_boutons(enfant)
            return trouves

        def barre():
            app.update_idletasks()
            return [b for b in app.bas_fiche.pack_slaves() if b in app._boutons_lecture]

        attendu = [app.btn_gen_word, app.btn_edit_toggle, app.btn_nouvelle_cons, app.btn_nouveau_patient]
        try:
            app.update()
            # 1. Accueil : 4 cartes, dans l'ordre, chacune vers sa destination
            assert list(app.cartes_accueil) == ["patients", "nouveau_patient", "consultations",
                                                "nouvelle_consultation"], f"cartes : {list(app.cartes_accueil)}"
            destinations = {"patients": ("workspace", "Patients"), "nouveau_patient": ("creation", None),
                            "consultations": ("workspace", "Consultations"),
                            "nouvelle_consultation": ("nouvelle_consultation", None)}
            for cle, (vue, onglet) in destinations.items():
                app.afficher_accueil()
                app.update()
                assert app._vue == "accueil", f"retour à l'accueil impossible avant « {cle} »"
                app.cartes_accueil[cle].invoquer()
                app.update()
                assert app._vue == vue, f"carte « {cle} » : vue {app._vue!r} au lieu de {vue!r}"
                if onglet:
                    assert app.onglets.get() == onglet, f"carte « {cle} » : onglet {app.onglets.get()!r}"
            # 2. Les fonctions « modèles » sont dans Paramètres
            app.ouvrir_workspace("Paramètres")
            app.update()
            textes = textes_boutons(app.panneau_parametres)
            for texte in ("Ouvrir le dossier des modèles", "Vérifier les modèles",
                          "Réinstaller les modèles par défaut"):
                assert texte in textes, f"Paramètres : bouton « {texte} » absent"

            # 3. Barre de la fiche en lecture, sans patient puis avec
            app.ouvrir_workspace("Patients")
            app.update()
            assert barre() == attendu, "ordre des boutons (sans patient)"
            app.liste.selection_set(str(pid))
            app.update()
            assert app._fiche_affichee == pid, "fiche non affichée"
            assert barre() == attendu, "ordre des boutons (fiche en lecture)"
            # Masquée dans les formulaires et les fichiers, remise dans l'ordre ensuite
            for ouvrir in (app.activer_mode_edition, app.ouvrir_formulaire_consultation, app.ouvrir_fichiers):
                ouvrir()
                app.update()
                assert barre() == [], f"boutons de lecture visibles après {ouvrir.__name__}"
                app.charger_patient_fiche()
                app.update()
                assert barre() == attendu, f"ordre des boutons après {ouvrir.__name__}"

            # 4. « Nouveau patient » depuis la fiche : confirmation si une saisie est en cours
            app.activer_mode_edition()
            app.update()
            saisie = App._saisie_en_cours
            App._saisie_en_cours = lambda self: True          # modification en cours (simulée)
            try:
                messagebox.askyesno = lambda *a, **k: False     # « Non » : saisie gardée
                app.btn_nouveau_patient.invoke()
                app.update()
                assert app._vue == "workspace" and app._mode_edition, "saisie abandonnée malgré « Non »"
                messagebox.askyesno = lambda *a, **k: True      # « Oui » : écran de création
                app.btn_nouveau_patient.invoke()
            finally:
                App._saisie_en_cours = saisie
                messagebox.askyesno = lambda *a, **k: False
            app.update()
            assert app._vue == "creation", "« Nouveau patient » n'ouvre pas la création après « Oui »"
            # Fiche en lecture sans saisie : création directe
            app.ouvrir_workspace("Patients")
            app.liste.selection_set(str(pid))
            app.update()
            app.btn_nouveau_patient.invoke()
            app.update()
            assert app._vue == "creation", "« Nouveau patient » n'ouvre pas la création"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage) = demarrage
            retablir()
            app.destroy()
        return ("4 cartes dans l'ordre, chacune vers sa destination ; modèles dans Paramètres ; barre de la fiche "
                "Documents / Modifier / Nouvelle consultation / Nouveau patient ; confirmation d'abandon")

    def minuteries_zones_texte():
        """Une zone de texte (`ui.components.ZoneTexte`) détruite ne laisse aucune minuterie planifiée sur une
        commande supprimée (la boucle de 200 ms de CTkTextbox, jamais annulée par la bibliothèque, pouvait sinon
        appeler une AUTRE fonction qui avait repris le même nom : erreur intermittente « SectionRepliable…
        <lambda>() missing 1 required positional argument: 'e' »). Témoin : un CTkTextbox nu en laisse une."""
        import time
        import customtkinter as ctk
        from ui.components import ZoneTexte

        def orphelines(racine):
            n = 0
            for ident in racine.tk.splitlist(racine.tk.call("after", "info")):
                try:
                    script = racine.tk.splitlist(racine.tk.call("after", "info", ident))[0]
                except Exception:
                    continue
                if not racine.tk.call("info", "commands", script):
                    n += 1
            return n

        def essai(classe):
            zone = classe(racine, height=60)
            zone.pack()
            fin = time.time() + 0.6                       # la boucle de surveillance a démarré (50 ms puis 200 ms)
            while time.time() < fin:
                racine.update()
                time.sleep(0.02)
            avant = orphelines(racine)
            zone.destroy()
            return orphelines(racine) - avant

        racine = ctk.CTk()
        try:
            racine.withdraw()
            temoin = essai(ctk.CTkTextbox)
            corrige = essai(ZoneTexte)
        finally:
            racine.destroy()
        assert corrige == 0, f"ZoneTexte détruite : {corrige} minuterie(s) orpheline(s)"
        return f"ZoneTexte : 0 minuterie orpheline (CTkTextbox nu : {temoin})"

    # ---- To Do, étape 5 : outils développeur
    def _horloge_test():
        """Horloge factice pour le verrou (avancée à la main)."""
        temps = [1000.0]
        return temps, (lambda: temps[0])

    def dev_mot_de_passe():
        """Hash PBKDF2 (format, sel aléatoire, itérations minimales), mot de passe correct / incorrect, hash absent
        ou illisible = outils inaccessibles, verrou (3 échecs -> 30 s, même le bon mot de passe est refusé
        pendant l'attente), aucun mot de passe dans le journal."""
        import developpeur
        secret = "Essai-Dev-7319"
        h1 = developpeur.creer_hash(secret, iterations=developpeur.ITERATIONS_MIN)
        h2 = developpeur.creer_hash(secret, iterations=developpeur.ITERATIONS_MIN)
        morceaux = h1.split("$")
        assert morceaux[0] == "pbkdf2_sha256" and int(morceaux[1]) >= 200_000, f"format : {morceaux[:2]}"
        assert h1 != h2, "sel non aléatoire (deux hash identiques)"
        assert secret not in h1, "mot de passe en clair dans le hash"
        assert developpeur.ITERATIONS >= 200_000, "itérations par défaut < 200 000"
        assert developpeur.verifier_mot_de_passe(secret, h1), "bon mot de passe refusé"
        for faux in ("", "essai-dev-7319", "Essai-Dev-731", secret + " "):
            assert not developpeur.verifier_mot_de_passe(faux, h1), f"mauvais mot de passe accepté : {faux!r}"
        for illisible in ("", "   ", "abc", "pbkdf2_sha256$1000$00$00", h1.replace("pbkdf2_sha256", "md5"),
                          "pbkdf2_sha256$300000$zz$" + "0" * 64):
            assert not developpeur.hash_configure(illisible), f"hash illisible accepté : {illisible!r}"
        try:
            developpeur.creer_hash(secret, iterations=1000)
            raise AssertionError("moins de 200 000 itérations accepté")
        except ValueError:
            pass
        # Verrou : sans hash, inaccessible
        temps, horloge = _horloge_test()
        verrou = developpeur.Verrou(horloge=horloge)
        assert verrou.essayer(secret, "") == "non_configure", "accès sans hash configuré"
        verrou = developpeur.Verrou(horloge=horloge)
        assert [verrou.essayer("x", h1), verrou.essayer("y", h1)] == ["refuse", "refuse"], "échecs 1-2"
        assert verrou.essayer("z", h1) == "bloque", "pas de blocage au 3e échec"
        assert 29 < verrou.attente_restante() <= 30, f"attente : {verrou.attente_restante()}"
        temps[0] += 29
        assert verrou.essayer(secret, h1) == "bloque", "bon mot de passe accepté pendant l'attente"
        assert not verrou.deverrouille, "déverrouillé pendant l'attente"
        temps[0] += 1.5
        assert verrou.attente_restante() == 0, "attente non terminée après 30 s"
        assert verrou.essayer("x", h1) == "refuse", "après l'attente : 3 nouveaux essais attendus"
        assert verrou.essayer(secret, h1) == "ok" and verrou.deverrouille, "bon mot de passe refusé après l'attente"
        assert verrou.essayer("", h1) == "ok", "déverrouillage non conservé pour la session"
        # Journal : jamais le mot de passe
        import logging
        for handler in logging.getLogger("podogest").handlers:
            handler.flush()
        journal = developpeur.fin_journal(5000)
        assert secret not in journal and "Essai-Dev" not in journal, "mot de passe dans le journal"
        assert "mot de passe refusé" in journal, "échecs non journalisés"
        return "hash PBKDF2 ≥ 200 000 itérations, sel aléatoire ; 3 échecs -> 30 s ; rien dans le journal"

    def dev_diagnostic():
        """Emplacements, versions, base (comptages, colonnes, integrity_check), fin du journal ; dossier de
        diagnostic SANS base par défaut et sans aucun nom de patient (noms des documents générés, pièces jointes
        et fichiers inconnus anonymisés) ; base incluse seulement sur demande ; écriture atomique."""
        import sqlite3
        import zipfile
        import developpeur
        import reglages
        import stockage
        nom, prenom = "Zorglubien", "Quetzalia"
        pid = database.creer_patient_avec_consultation(
            {"nom": nom, "prenom": prenom, "categorie": "soins"},
            {"date": "21/11/2026", "motif": "Diagnostic", "categorie": "soins", "donnees": {}})
        sortie = os.path.join(dossier_donnees, "sortie_diagnostic")
        compta_dir = os.path.join(sortie, "Compta")
        os.makedirs(compta_dir, exist_ok=True)
        ancien_compta = reglages.lire("compta_dossier")
        reglages.ecrire(compta_dossier=compta_dir)
        try:
            # Fichiers portant le nom du patient : document généré, pièce jointe (et sous-dossier), sauvegarde
            for chemin in (os.path.join(sortie, f"Attestation_{nom}_{prenom}_2026-11-21.docx"),
                           os.path.join(sortie, f"Dossier {nom}", f"Rapport {prenom}.docx"),
                           os.path.join(compta_dir, "Compta_2026-11.xlsx"),
                           os.path.join(compta_dir, f"Notes {nom}.txt"),
                           os.path.join(reglages.dossier_sauvegarde(), f"copie_{nom}.zip")):
                os.makedirs(os.path.dirname(chemin), exist_ok=True)
                with open(chemin, "wb") as f:
                    f.write(b"x" * 10)
            source = os.path.join(dossier_donnees, f"Radio {nom} {prenom}.pdf")
            with open(source, "wb") as f:
                f.write(b"%PDF-1.4 test")
            stockage.ajouter_fichier(pid, source)
            os.remove(source)
            sous_dossier = os.path.join(stockage.dossier_patient(pid), f"Radios {nom}")
            os.makedirs(sous_dossier, exist_ok=True)
            with open(os.path.join(sous_dossier, f"{prenom}.jpg"), "wb") as f:
                f.write(b"jpg")

            libelles = [lib for lib, _ in developpeur.emplacements(sortie)]
            for attendu in ("Données", "Base de données", "Pièces jointes", "Modèles Word", "Documents générés",
                            "Fichiers compta", "Sauvegardes", "Journaux"):
                assert attendu in libelles, f"emplacement absent : {attendu}"
            versions = dict(developpeur.versions())
            for attendu in ("PodoGest", "Python", "Tk", "CustomTkinter", "python-docx", "openpyxl", "Pillow",
                            "Exécution"):
                assert versions.get(attendu) not in (None, "", "absent"), f"version absente : {attendu}"
            infos = developpeur.infos_base()
            tables = {n: (nb, cols) for n, nb, cols in infos["tables"]}
            assert tables["patients"][0] >= 1 and "nom" in tables["patients"][1], "comptage / colonnes patients"
            assert "paiements" in tables and "prestations" in tables, f"tables : {sorted(tables)}"
            assert developpeur.verifier_integrite() == "ok", "integrity_check"
            assert isinstance(developpeur.fin_journal(10), str)
            assert developpeur.mode_emplacement(), "mode d'emplacement vide"

            # Sans base (défaut)
            zip_sans = os.path.join(dossier_donnees, "diag", developpeur.nom_zip_diagnostic())
            noms = developpeur.creer_zip_diagnostic(zip_sans, dossier_sortie=sortie)
            assert os.path.isfile(zip_sans) and not os.path.exists(zip_sans + ".part"), "écriture atomique"
            for attendu in ("diagnostic.txt", "liste_fichiers.txt", "reglages.json", "journal/podogest.log"):
                assert attendu in noms, f"absent du zip : {attendu} ({noms})"
            assert not any(n.endswith(".db") for n in noms), f"base dans le zip par défaut : {noms}"
            with zipfile.ZipFile(zip_sans) as z:
                for entree in z.namelist():
                    texte = z.read(entree).decode("utf-8", errors="ignore").casefold()
                    for mot in (nom, prenom):
                        assert mot.casefold() not in entree.casefold() and mot.casefold() not in texte, \
                            f"nom de patient dans le zip ({entree})"
                liste = z.read("liste_fichiers.txt").decode("utf-8")
                diag = z.read("diagnostic.txt").decode("utf-8")
            for attendu in ("fichier_001.docx", "fichier_001.pdf", f"{pid}\\", "Compta_2026-11.xlsx",
                            "podo_gest.db", "reglages.json"):
                assert attendu in liste, f"liste des fichiers : « {attendu} » absent"
            for attendu in ("ARCHITECTURE", "EMPLACEMENTS", "VERSIONS", "patients :", "integrity_check : ok",
                            config.VERSION):
                assert attendu in diag, f"diagnostic.txt : « {attendu} » absent"

            # Avec base (case cochée)
            zip_avec = os.path.join(dossier_donnees, "diag", "avec_base.zip")
            noms = developpeur.creer_zip_diagnostic(zip_avec, inclure_base=True, dossier_sortie=sortie)
            assert "podo_gest.db" in noms, "base absente alors que demandée"
            with zipfile.ZipFile(zip_avec) as z:
                z.extract("podo_gest.db", os.path.join(dossier_donnees, "diag"))
            conn = sqlite3.connect(os.path.join(dossier_donnees, "diag", "podo_gest.db"))
            try:
                assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] >= 1, "copie de base vide"
            finally:
                conn.close()
        finally:
            reglages.ecrire(compta_dossier=ancien_compta)
        return "zip sans base par défaut, aucun nom de patient (documents et pièces jointes anonymisés) ; base sur demande"

    def dev_interface():
        """Bouton discret de Paramètres ; sans hash : message, rien ne s'ouvre ; mot de passe masqué, 3 échecs ->
        saisie bloquée 30 s ; bon mot de passe -> fenêtre des outils (sections, case « base » décochée,
        « Effacer la base » désactivé) ; réouverture sans mot de passe ; integrity_check et dossier de diagnostic
        dans un thread de travail."""
        import threading
        import time
        import zipfile
        from tkinter import messagebox
        import developpeur
        from ui import developpeur as ui_dev
        from ui.app import App
        secret = "Essai-Dev-7319"
        texte_hash = developpeur.creer_hash(secret, iterations=developpeur.ITERATIONS_MIN)
        ancien_hash = config.MOT_DE_PASSE_DEV_HASH
        retablir = _sans_dialogues()
        messages = []
        messagebox.showinfo = lambda *a, **k: messages.append(a) or "ok"
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None
        origine_zip = developpeur.creer_zip_diagnostic
        fils = {}

        def espion(*a, **k):
            fils["zip"] = threading.current_thread()
            return origine_zip(*a, **k)

        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)

        def attendre(condition, delai=30):
            debut = time.time()
            while not condition() and time.time() - debut < delai:
                app.update()
                time.sleep(0.01)
            return condition()

        try:
            app.update()
            app.ouvrir_workspace("Paramètres")
            app.update()
            panneau = app.panneau_parametres
            assert panneau.bouton_developpeur.cget("text") == "Outils développeur", "bouton absent"
            # Sans hash : message, rien ne s'ouvre
            config.MOT_DE_PASSE_DEV_HASH = ""
            assert panneau._ouvrir_developpeur() is None, "ouverture sans hash configuré"
            assert messages and "Aucun mot de passe" in messages[-1][1], "message « sans hash » absent"
            assert getattr(app, "_fenetre_dev", None) is None, "fenêtre ouverte sans hash"

            config.MOT_DE_PASSE_DEV_HASH = texte_hash
            temps, horloge = _horloge_test()
            app._verrou_dev = developpeur.Verrou(horloge=horloge)
            dialogue = panneau._ouvrir_developpeur()
            app.update()
            assert isinstance(dialogue, ui_dev.DialogueMotDePasse), "pas de demande de mot de passe"
            assert dialogue.saisie.cget("show") == "•", "saisie non masquée"
            for i, faux in enumerate(("a", "b", "c"), start=1):
                dialogue.saisie.insert(0, faux)
                resultat = dialogue.valider()
                assert dialogue.saisie.get() == "", "mot de passe resté dans la saisie"
                assert resultat == ("bloque" if i == 3 else "refuse"), f"essai {i} : {resultat}"
            assert dialogue.saisie.cget("state") == "disabled", "saisie non bloquée après 3 échecs"
            assert getattr(app, "_fenetre_dev", None) is None, "fenêtre ouverte après des échecs"
            temps[0] += 31
            dialogue._compter()
            assert dialogue.saisie.cget("state") == "normal", "saisie toujours bloquée après 30 s"
            dialogue.saisie.insert(0, secret)
            assert dialogue.valider() == "ok", "bon mot de passe refusé"
            app.update()
            fenetre = app._fenetre_dev
            assert isinstance(fenetre, ui_dev.FenetreDeveloppeur), "fenêtre des outils non ouverte"
            assert not dialogue.winfo_exists(), "demande de mot de passe restée ouverte"
            # Contenu
            for attendu in ("Base de données", "Pièces jointes", "Journaux", "Sauvegardes", "Documents générés"):
                assert attendu in fenetre.chemins, f"emplacement absent : {attendu}"
            assert "patients" in fenetre.texte_base.get("1.0", "end"), "comptages de la base absents"
            assert fenetre.var_inclure_base.get() is False, "base incluse par défaut"
            fenetre.var_inclure_base.set(True)
            fenetre._case_base_changee()
            assert "TOUTE la base" in fenetre.texte_avertissement_base.cget("text"), "avertissement absent"
            fenetre.var_inclure_base.set(False)
            fenetre._case_base_changee()
            boutons = [b for b in fenetre.bouton_effacer.winfo_children()]
            assert boutons and boutons[0].cget("state") == "disabled", "« Effacer la base » actif"
            # Réouverture : même fenêtre, sans mot de passe
            assert panneau._ouvrir_developpeur() is fenetre, "réouverture : mot de passe redemandé ou 2e fenêtre"
            # integrity_check en tâche de fond
            assert fenetre.verifier_integrite(), "vérification non lancée"
            assert attendre(lambda: "ok" in fenetre.texte_integrite.cget("text")), "intégrité non affichée"
            # Dossier de diagnostic en tâche de fond (sans base)
            developpeur.creer_zip_diagnostic = espion
            chemin = os.path.join(dossier_donnees, "diag_ui", "diagnostic.zip")
            assert fenetre.creer_diagnostic(chemin=chemin), "diagnostic non lancé"
            assert attendre(lambda: hasattr(fenetre, "dernier_resultat")), "diagnostic non terminé"
            assert fenetre.dernier_resultat[0], f"diagnostic en échec : {fenetre.dernier_resultat[1]!r}"
            assert fils.get("zip") not in (None, threading.main_thread()), "zip créé sur le fil de l'interface"
            with zipfile.ZipFile(chemin) as z:
                assert "podo_gest.db" not in z.namelist(), "base dans le zip sans la case"
            fenetre.fermer()
            app.update()
            assert app._fenetre_dev is None, "fenêtre non oubliée après fermeture"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            developpeur.creer_zip_diagnostic = origine_zip
            config.MOT_DE_PASSE_DEV_HASH = ancien_hash
            (App._sauvegarde_au_demarrage, App._compta_au_demarrage) = demarrage
            retablir()
            app.destroy()
        return ("sans hash : inaccessible ; 3 échecs -> saisie bloquée ; fenêtre des outils ; réouverture sans "
                "mot de passe ; intégrité et diagnostic en arrière-plan")

    def _sans_dialogues():
        """Boîtes de dialogue neutralisées ; retourne de quoi les rétablir."""
        from tkinter import messagebox
        remplaces = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror", "askyesno")}
        for n in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, n, lambda *a, **k: "ok")
        messagebox.askyesno = lambda *a, **k: False
        return lambda: [setattr(messagebox, n, f) for n, f in remplaces.items()]

    def ecrans_a_la_demande():
        """Écran de création, « Nouvelle consultation », Comptabilité, Paramètres : absents au démarrage,
        construits à la 1re ouverture, une seule fois ; Ctrl+S sur chaque écran (et avant leur construction) ;
        thème sombre choisi AVANT la 1re ouverture de l'écran de création."""
        import customtkinter as ctk
        from config import BG
        from ui.app import App
        retablir = _sans_dialogues()
        demarrage = (App._sauvegarde_au_demarrage, App._compta_au_demarrage)
        App._sauvegarde_au_demarrage = App._compta_au_demarrage = lambda self: None   # pas de préconstruction
        erreurs = []
        app = App()
        app.report_callback_exception = lambda typ, val, tb: erreurs.append(val)
        try:
            app.update()
            absents = [n for n in ("cadre_creation", "cadre_nouvelle_consultation", "panneau_compta",
                                   "panneau_parametres") if getattr(app, n) is not None]
            assert not absents, f"construit(s) au démarrage : {absents}"

            # Ctrl+S et navigation avant toute construction : aucune erreur
            app._raccourci_enregistrer()
            app.ouvrir_workspace("Patients")
            app._raccourci_enregistrer()
            app.afficher_accueil()
            app.update()

            # Thème sombre AVANT la 1re ouverture de l'écran de création
            app.appliquer_mode_sombre(True)
            app.update()
            nb_patients = len(database.lister_patients())
            app.ouvrir_creation_patient()
            app.update()
            cadre = app.cadre_creation
            assert cadre is not None and cadre.winfo_ismapped(), "écran de création non affiché"
            # Couleur réellement dessinée : le canevas du CTkFrame (son « bg » Tk interne n'est jamais mis à jour
            # par CustomTkinter, même pour un écran construit au démarrage)
            def couleurs(w):
                return {str(w._canvas.cget("bg")).lower(), str(w._canvas.itemcget("inner_parts", "fill")).lower()}
            assert couleurs(cadre) == {BG[1].lower()}, "écran de création pas en thème sombre"
            app.appliquer_mode_sombre(False)
            app.update()
            assert couleurs(cadre) == {BG[0].lower()}, "écran de création ne suit pas le thème"
            app.saisies_creation["nom"].set("Paresseux")
            app._raccourci_enregistrer()           # Ctrl+S : crée le patient, puis retour à la liste
            app.update()
            assert len(database.lister_patients()) == nb_patients + 1, "Ctrl+S : patient non créé"
            app.ouvrir_creation_patient()
            app.update()
            assert app.cadre_creation is cadre, "écran de création reconstruit à la 2e ouverture"

            # « Nouvelle consultation »
            pid = next(p["id"] for p in database.lister_patients() if p["nom"] == "Paresseux")
            app.ouvrir_workspace("Patients")
            app.patient_courant = pid
            app.ouvrir_nouvelle_consultation()
            app.update()
            cadre_nc = app.cadre_nouvelle_consultation
            champs = [id(ui) for sec in app.sections_nouvelle_consultation for ui in sec["saisies"].values()]
            assert cadre_nc.winfo_ismapped() and champs, "écran « Nouvelle consultation » non affiché"
            app.saisies_nouvelle_consultation["motif"].set("Consultation paresseuse")
            avant = len(database.lister_consultations_patient(pid))
            app._raccourci_enregistrer()
            app.update()
            assert len(database.lister_consultations_patient(pid)) == avant + 1, "Ctrl+S : consultation non créée"
            app.ouvrir_nouvelle_consultation()
            app.update()
            assert app.cadre_nouvelle_consultation is cadre_nc and champs == [
                id(ui) for sec in app.sections_nouvelle_consultation for ui in sec["saisies"].values()], \
                "« Nouvelle consultation » reconstruit à la 2e ouverture"

            # Onglets Comptabilité et Paramètres (par ouvrir_workspace, puis par le clic sur l'onglet)
            app.appliquer_mode_sombre(True)        # avant la construction du panneau Paramètres
            panneaux = {}
            for onglet, attribut in (("Comptabilité", "panneau_compta"), ("Paramètres", "panneau_parametres")):
                app.ouvrir_workspace(onglet)
                app.update()
                panneaux[attribut] = getattr(app, attribut)
                assert panneaux[attribut] is not None and panneaux[attribut].winfo_ismapped(), f"onglet {onglet} vide"
                app._raccourci_enregistrer()       # aucun formulaire : rien ne se passe, sans erreur
                app.onglets.set("Patients")
                app._changement_onglet()
                app.onglets.set(onglet)
                app._changement_onglet()
                app.update()
                assert getattr(app, attribut) is panneaux[attribut], f"onglet {onglet} reconstruit"
            assert app.panneau_parametres.choix_mode.get() == "Sombre", "Paramètres : thème courant non repris"
            assert len(database.lister_patients()) == nb_patients + 1, "Ctrl+S hors formulaire : effet inattendu"
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            ctk.set_appearance_mode("light")
            reglages.ecrire(mode_sombre=False)
            App._sauvegarde_au_demarrage, App._compta_au_demarrage = demarrage
            retablir()
            app.destroy()
        return "4 écrans absents au démarrage, construits une fois, Ctrl+S, thème appliqué après bascule"

    def preconstruction_et_compta_auto():
        """Démarrage réel (sauvegarde neutralisée) : comptabilité automatique du mois écoulé, puis
        préconstruction des écrans restants ; aucune préconstruction pendant une opération longue ou une
        frappe ; au 2e démarrage sans changement, reglages.json n'est pas réécrit."""
        import time
        import compta_auto
        import stockage
        from ui.app import App
        retablir = _sans_dialogues()
        dossier_compta = os.path.join(dossier_donnees, "compta_auto")   # jamais le vrai dossier de sortie
        os.makedirs(dossier_compta, exist_ok=True)
        reglages.ecrire(compta_dossier=dossier_compta, compta_auto=True, compta_impression_auto=False,
                        compta_mois_traites=[])
        if not database.lister_paiements_mois(2026, 10):
            database.creer_paiement(None, "TEST Patient", "2026-10-20", "soins pédicurie", 35, "exempté", "Espèces")
        origines = (App._sauvegarde_au_demarrage, stockage.ouvrir_fichier, stockage.imprimer_fichier)
        App._sauvegarde_au_demarrage = lambda self: None
        stockage.ouvrir_fichier = stockage.imprimer_fichier = lambda chemin: None
        app = None
        erreurs = []

        def demarrer():
            a = App()
            a.report_callback_exception = lambda typ, val, tb: erreurs.append(val)
            return a

        def pomper(condition, delai):
            fin = time.time() + delai
            while time.time() < fin and not condition():
                app.update()
                time.sleep(0.02)
            return condition()

        def tout_construit():
            return all(getattr(app, n) is not None for n in ("cadre_creation", "cadre_nouvelle_consultation",
                                                              "panneau_compta", "panneau_parametres")) \
                and bool(app.sections_nouvelle_consultation)
        try:
            app = demarrer()
            app.update()
            # Conditions de la préconstruction
            assert app._preconstruction_possible(), "préconstruction refusée sans raison"
            app._noter_activite()
            assert not app._preconstruction_possible(), "préconstruction possible pendant une frappe"
            app._derniere_activite = 0.0
            app._tache_de_fond = object()
            assert not app._preconstruction_possible(), "préconstruction possible pendant une opération longue"
            app._tache_de_fond = None
            assert app.cadre_creation is None, "écran de création construit avant la fin du démarrage"

            assert pomper(tout_construit, 30), "préconstruction inachevée"
            assert app._preconstruction == [], "préconstruction non terminée"
            chemin = compta_auto.chemin_fichier(2026, 10)
            assert os.path.isfile(chemin), "fichier compta du mois écoulé non généré"
            assert "2026-10" in reglages.lire("compta_mois_traites"), "mois non marqué traité"
            import openpyxl
            assert openpyxl.load_workbook(chemin).active["A1"] is not None
            app.ouvrir_creation_patient()          # écran préconstruit : affiché, pas reconstruit
            cadre = app.cadre_creation
            app.update()
            assert app.cadre_creation is cadre and cadre.winfo_ismapped()
            app.afficher_accueil()
            app.destroy()
            app = None

            # 2e démarrage, rien de nouveau : reglages.json intact
            avant = os.stat(config.REGLAGES_PATH).st_mtime_ns
            with open(config.REGLAGES_PATH, "rb") as f:
                contenu = f.read()
            time.sleep(0.05)
            app = demarrer()
            assert pomper(tout_construit, 30), "préconstruction inachevée (2e démarrage)"
            assert os.stat(config.REGLAGES_PATH).st_mtime_ns == avant, "reglages.json réécrit sans changement"
            with open(config.REGLAGES_PATH, "rb") as f:
                assert f.read() == contenu
            assert not erreurs, f"erreur dans un rappel Tk : {erreurs[0]!r}"
        finally:
            App._sauvegarde_au_demarrage, stockage.ouvrir_fichier, stockage.imprimer_fichier = origines
            retablir()
            if app is not None:
                app.destroy()
        return "compta auto du mois écoulé, puis 5 morceaux préconstruits ; reglages.json intact au 2e démarrage"

    def detection_sources_exe():
        """config.DEPUIS_SOURCES suit la même règle que l'en-tête du rapport ; garde-fou des sources dans les
        4 cas (testé comme fonction pure : on ne quitte rien, on n'affiche rien)."""
        exe = bool(getattr(sys, "frozen", False) or "__compiled__" in globals())
        assert config.DEPUIS_SOURCES is (not exe), \
            f"détection incohérente : DEPUIS_SOURCES={config.DEPUIS_SOURCES}, exécutable={exe}"
        bloque = config.lancement_sources_bloque
        assert bloque(True, {}) is True, "sources sans profil : doit être refusé"
        assert bloque(True, {"PODOGEST_DOCUMENTS": ""}) is True, "sources, variable vide : doit être refusé"
        assert bloque(True, {"PODOGEST_DOCUMENTS": r"D:\x\documents"}) is False, "sources avec profil : refusé à tort"
        assert bloque(False, {}) is False, "exécutable sans profil : refusé à tort"
        assert bloque(False, {"PODOGEST_DOCUMENTS": r"D:\x\documents"}) is False, "exécutable avec profil : refusé"
        if exe:
            assert config.controler_lancement_sources() is True, "garde-fou actif dans l'exécutable"
        return ("exécutable" if exe else "sources") + " ; garde-fou vérifié dans les 4 cas"

    etape("Détection sources / exécutable et garde-fou", detection_sources_exe)
    etape("Imports différés (démarrage)", imports_differes)
    etape("Base de données", base)
    etape("Modèles Word livrés", modeles)
    etape("Génération des documents", generation)
    etape("Comptabilité (fichier Excel)", comptabilite)
    etape("Plusieurs paiements par consultation (un par prestation)", plusieurs_paiements)
    etape("Dernière consultation = la plus récente par date", derniere_par_date)
    etape("Sauvegarde automatique", sauvegardes)
    etape("Réglages", reglage)
    etape("Valeurs des documents", alias)
    etape("Outils développeur : mot de passe et verrou", dev_mot_de_passe)
    etape("Outils développeur : dossier de diagnostic", dev_diagnostic)
    if avec_interface:
        etape("Interface graphique", interface)
        etape("Opérations en arrière-plan", taches_de_fond)
        etape("Zones de texte : minuteries annulées à la destruction", minuteries_zones_texte)
        etape("Formulaires de consultation", formulaires_consultation)
        etape("Fiche : préparation des documents générés", preparer_documents_generes)
        etape("Fichiers du patient : « Documents générés » et « Autres »", fiche_documents_generes)
        etape("Fiche : cadres légers et thème", fiche_cadres_legers)
        etape("Tableaux biomécaniques en widgets natifs", tableaux_legers)
        etape("Barres de défilement mises à jour au repos (H1)", barres_regroupees)
        etape("Documents générés copiés dans la fiche", copie_documents_dans_fiche)
        etape("Paiement ajouté visible partout (statut « Manquant »)", paiements_relus_partout)
        etape("Plusieurs paiements par consultation : attestation, détails, liste", plusieurs_paiements_interface)
        etape("Bouton « Documents » de la fiche : fiches, attestations, rapports", menu_documents_fiche)
        etape("Écrans construits à la demande", ecrans_a_la_demande)
        etape("Comptabilité automatique et préconstruction des écrans", preconstruction_et_compta_auto)
        etape("Tri des colonnes par clic sur l'en-tête", tri_colonnes)
        etape("Page d'accueil et bouton « Nouveau patient » de la fiche", accueil_et_nouveau_patient)
        etape("Outils développeur : accès et fenêtre", dev_interface)
    else:
        lignes.append("IGNORÉ  Interface graphique")
        lignes.append("IGNORÉ  Opérations en arrière-plan")
        lignes.append("IGNORÉ  Formulaires de consultation")
        lignes.append("IGNORÉ  Fiche (documents générés, cadres légers)")
        lignes.append("IGNORÉ  Documents générés copiés dans la fiche")
        lignes.append("IGNORÉ  Écrans construits à la demande, préconstruction")
        lignes.append("IGNORÉ  Outils développeur : accès et fenêtre")
    lignes.append("")
    lignes.append("RÉSULTAT : tout est en ordre." if ok else "RÉSULTAT : au moins une vérification a échoué.")
    return ok, lignes


PREFIXE_DOSSIER_TEST = "podogest_autotest_"
AGE_MIN_PURGE_S = 3600     # un autotest en cours (lancé en parallèle) n'est jamais concerné


def _est_dossier_test(chemin):
    """Vrai seulement pour un dossier « podogest_autotest_* » placé directement dans le dossier temporaire."""
    chemin = os.path.realpath(chemin)
    return (os.path.isdir(chemin) and os.path.basename(chemin).startswith(PREFIXE_DOSSIER_TEST)
            and os.path.normcase(os.path.dirname(chemin)) == os.path.normcase(os.path.realpath(tempfile.gettempdir())))


def _supprimer_dossier_test(chemin):
    """Supprime un dossier de test (données fictives créées par l'autotest). Retourne True si supprimé."""
    import shutil
    if not _est_dossier_test(chemin):
        return False
    try:
        shutil.rmtree(chemin)
        return True
    except OSError:
        return False


def _purger_anciens_dossiers_test():
    """Supprime les dossiers laissés par d'anciens autotests (échecs conservés pour diagnostic, ou arrêts brutaux)."""
    import time
    racine = tempfile.gettempdir()
    try:
        noms = os.listdir(racine)
    except OSError:
        return 0
    n = 0
    for nom in noms:
        chemin = os.path.join(racine, nom)
        if not nom.startswith(PREFIXE_DOSSIER_TEST):
            continue
        try:
            if time.time() - os.path.getmtime(chemin) < AGE_MIN_PURGE_S:
                continue
        except OSError:
            continue
        n += _supprimer_dossier_test(chemin)
    return n


def _fermer_journal():
    """Ferme le fichier journal (ouvert dans le dossier de test) pour pouvoir supprimer ce dossier."""
    import logging
    from logs import NOM_LOGGER
    logger = logging.getLogger(NOM_LOGGER)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def lancer(sans_fenetre=False):
    """Point d'entrée de `--autotest`. Retourne le code de sortie (0 = tout va bien)."""
    import config
    purges = _purger_anciens_dossiers_test()
    dossier = tempfile.mkdtemp(prefix=PREFIXE_DOSSIER_TEST)
    if config.lancement_sources_bloque(config.DEPUIS_SOURCES, os.environ):
        reel = "aucun (sources sans profil : l'application refuserait de démarrer, voir dev\\lancer_sources.ps1)"
    else:
        reel = config.APPDATA_DIR                      # emplacement réel des données de l'application
    config.utiliser_dossier_donnees(dossier)           # AVANT d'importer database, stockage… : jamais vos vraies données
    from logs import configurer_logs
    configurer_logs()
    ok, lignes = executer(dossier, avec_interface=True)
    lignes.insert(0, f"Emplacement réel des données de l'application : {reel}")
    _fermer_journal()
    if ok:
        etat = "supprimé" if _supprimer_dossier_test(dossier) else "NON supprimé (fichier encore ouvert ?)"
    else:
        etat = "conservé pour diagnostic (supprimé au prochain autotest, après 1 h)"
    lignes.append(f"Dossier temporaire du test {etat} : {dossier}")
    if purges:
        lignes.append(f"Anciens dossiers temporaires d'autotest supprimés : {purges}")
    rapport = os.path.join(tempfile.gettempdir(), "PodoGest_autotest.txt")
    with open(rapport, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes))
    if sans_fenetre:
        print("\n".join(lignes))
    else:
        try:
            import tkinter as tk
            from tkinter import messagebox
            racine = tk.Tk()
            racine.withdraw()
            (messagebox.showinfo if ok else messagebox.showerror)(
                "PodoGest — vérification", "\n".join(lignes) + f"\n\nRapport enregistré : {rapport}")
            racine.destroy()
        except Exception:
            pass
    return 0 if ok else 1
