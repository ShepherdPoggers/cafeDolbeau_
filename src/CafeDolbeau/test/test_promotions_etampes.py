from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib import admin
from django.db import close_old_connections, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from ..models import (AffectationEmployeSuccursale, ChoixPromotion, Client, CompteurPromotion,
                      ParametresCafe, Promotion, Succursale, TransactionCafe)
from ..promotions import annuler_promotion, enregistrer_choix, promotion_courante
from ..rapports import exporter_excel, generer_rapport
from ..services import ajouter_cafes, annuler_fusion, annuler_operation, fusionner_clients
from .test_annulations import creer_employe


class PromotionsEtampesTests(TestCase):
    def setUp(self):
        self.jour = timezone.localdate()
        self.owner = creer_employe('owner-d5', 'Propriétaire')
        self.gerant = creer_employe('gerant-d5', 'Gérant')
        self.barista = creer_employe('barista-d5')
        self.s2 = Succursale.objects.create(nom='Deuxième')
        self.personne = Client.objects.create(nom_complet='Camille', telephone='d5', nombre_cafes_achetes=9)

    def promo(self, **kwargs):
        valeurs = dict(nom='Bonus', regime='bonus', date_debut=self.jour,
                       date_fin=self.jour + timedelta(days=14), reseau=True, etampes_par_achat=2)
        valeurs.update(kwargs)
        return Promotion.objects.create(**valeurs)

    def recurrente(self, **kwargs):
        valeurs = dict(frequence='hebdomadaire', jour_semaine=self.jour.weekday(), date_fin=None,
                       etampes_par_achat=3)
        valeurs.update(kwargs)
        return self.promo(**valeurs)

    def achat(self, nombre=1, succursale=1, personne=None):
        return ajouter_cafes(personne or self.personne, nombre, employe=self.owner, succursale_id=succursale)

    def rapport(self, acteur=None, ids=None, debut=None, fin=None, types=('achat',)):
        return generer_rapport(employe=acteur or self.owner, succursale_ids=ids or [1],
            date_debut=debut or self.jour, date_fin=fin or self.jour, types=types, precision='transaction')

    def test_etampes_communes_et_trace(self):
        promotion = self.promo()
        lignes = self.achat()
        self.personne.refresh_from_db()
        self.assertEqual((self.personne.nombre_cafes_achetes, self.personne.nombre_cafes_fidelite,
                          self.personne.nombre_cafes_gratuits), (10, 11, 1))
        achat = next(l for l in lignes if l.type_transaction == 'achat')
        self.assertEqual((achat.promotion_id, achat.etampes_bonus, achat.seuil_fidelite_applique), (promotion.pk, 1, 10))
        compteur = CompteurPromotion.objects.get(client=self.personne, promotion=promotion)
        self.assertEqual((compteur.etampes_bonus, compteur.progression, compteur.cafes_gratuits), (1, 0, 0))

    def test_remplacement_local_sans_cumul_et_choix_fige(self):
        recurrence = self.recurrente()
        limitee = self.promo(priorite_recurrence='limitee')
        enregistrer_choix(limitee.pk, 1, 'recurrente', employe=self.gerant)
        lignes = self.achat()
        self.assertEqual({l.promotion_id for l in lignes}, {recurrence.pk})
        self.assertEqual(lignes[0].variation_fidelite, 3)
        self.assertEqual(promotion_courante(self.s2.pk), limitee)
        with self.assertRaises(ValidationError):
            enregistrer_choix(limitee.pk, 1, 'limitee', employe=self.gerant)
        limitee.date_debut += timedelta(days=1)
        with self.assertRaises(ValidationError):
            limitee.save()

    def test_defaut_reseau_herite_et_exception_locale(self):
        recurrence = self.recurrente()
        limitee = self.promo(priorite_recurrence='recurrente')
        future = Succursale.objects.create(nom='Future')
        self.assertEqual(promotion_courante(future.pk), recurrence)
        enregistrer_choix(limitee.pk, 1, 'limitee', employe=self.gerant)
        self.assertEqual(promotion_courante(1), limitee)
        self.assertEqual(promotion_courante(future.pk), recurrence)

    def test_recurrente_retenue_suspend_limitee_aussi_les_autres_jours(self):
        self.recurrente(jour_semaine=(self.jour.weekday() + 1) % 7)
        self.promo(priorite_recurrence='recurrente')
        self.assertIsNone(promotion_courante(1))

    def test_reprise_apres_fin_et_arret_anticipe(self):
        recurrence = self.recurrente()
        limitee = self.promo(date_fin=self.jour, priorite_recurrence='limitee')
        self.assertEqual(promotion_courante(1), limitee)
        with patch('django.utils.timezone.localdate', return_value=self.jour + timedelta(days=7)):
            self.assertEqual(promotion_courante(1), recurrence)
        annuler_promotion(limitee.pk, employe=self.owner)
        self.assertEqual(promotion_courante(1), recurrence)

    def test_recurrence_hors_jour_et_arret_hors_jour(self):
        recurrence = self.recurrente(jour_semaine=(self.jour.weekday() + 1) % 7)
        self.assertIsNone(promotion_courante(1))
        self.assertTrue(annuler_promotion(recurrence.pk, employe=self.owner))

    def test_refus_conflits_et_choix_manquant(self):
        self.recurrente()
        with self.assertRaisesMessage(ValidationError, 'explicitement'):
            self.promo()
        with self.assertRaises(ValidationError):
            self.recurrente()
        self.promo(priorite_recurrence='limitee')
        with self.assertRaises(ValidationError):
            self.promo(priorite_recurrence='recurrente')

    def test_recurrences_jours_distincts_autorisees(self):
        premiere = self.recurrente()
        self.recurrente(jour_semaine=(self.jour.weekday() + 1) % 7)
        self.assertEqual(promotion_courante(1), premiere)

    def test_dates_inclusives_et_debut_passe_refuse(self):
        with self.assertRaises(ValidationError):
            self.promo(date_debut=self.jour - timedelta(days=1))
        p = self.promo(date_fin=self.jour)
        self.assertEqual(promotion_courante(1), p)
        with patch('django.utils.timezone.localdate', return_value=self.jour + timedelta(days=1)):
            self.assertIsNone(promotion_courante(1))

    def test_modification_apres_utilisation(self):
        p = self.recurrente()
        self.achat()
        for champ, valeur in (('etampes_par_achat', 4), ('jour_semaine', (self.jour.weekday() + 1) % 7),
                              ('reseau', False), ('date_fin', self.jour)):
            setattr(p, champ, valeur)
            with self.assertRaises(ValidationError):
                p.save()
            p.refresh_from_db()
        p.nom = 'Nom corrigé'
        p.save()

    def test_prepaye_sans_bonus_ni_figement_du_choix(self):
        self.recurrente()
        limitee = self.promo(priorite_recurrence='limitee')
        lignes = ajouter_cafes(self.personne, 1, 'prepaye', employe=self.owner, succursale_id=1)
        self.assertIsNone(lignes[0].promotion_id)
        lignes = ajouter_cafes(self.personne, 3, 'utilise', employe=self.owner, succursale_id=1)
        self.assertIsNone(lignes[0].promotion_id)
        self.assertFalse(TransactionCafe.objects.filter(etampes_bonus__gt=0).exists())
        self.assertFalse(CompteurPromotion.objects.filter(client=self.personne).exists())
        self.assertFalse(limitee.est_utilisee())
        self.assertFalse(self.rapport().promotions)
        limitee.etampes_par_achat = 4
        limitee.save()
        enregistrer_choix(limitee.pk, 1, 'recurrente', employe=self.gerant)

    def test_consommation_mixte_trace_seulement_achat_et_recompense(self):
        promo = self.promo(etampes_par_achat=3)
        ajouter_cafes(self.personne, 1, 'prepaye', employe=self.owner, succursale_id=1)
        lignes = ajouter_cafes(self.personne, 12, 'utilise', employe=self.owner, succursale_id=1)
        self.assertEqual(
            [(l.type_transaction, l.quantite, l.promotion_id, l.etampes_bonus, l.seuil_fidelite_applique)
             for l in lignes],
            [('utilise', 11, None, 0, None), ('achat', 1, promo.pk, 2, 10), ('gratuit', 1, promo.pk, 0, None)],
        )
        self.assertEqual(self.rapport().promotions[0].net, 2)
        self.assertEqual(annuler_operation(lignes[0].pk, self.owner), 3)
        self.personne.refresh_from_db()
        self.assertEqual((self.personne.nombre_cafes_prepayes, self.personne.nombre_cafes_gratuits,
                          self.personne.nombre_cafes_fidelite), (10, 1, 9))
        self.assertEqual(self.rapport().promotions[0].net, 0)

    def test_rapport_reseau_regroupe_les_bonus_sans_doubler_les_cafes(self):
        self.promo(etampes_par_achat=3)
        self.achat(2)
        autre = self.achat(3, succursale=self.s2.pk)
        annuler_operation(autre[0].pk, self.owner)
        couts = self.rapport(ids=[1, self.s2.pk]).promotions
        self.assertEqual(len(couts), 3)
        global_ = next(c for c in couts if c.succursale.startswith('Global'))
        self.assertEqual((global_.accordees, global_.annulees, global_.net, global_.equivalent),
                         (10, 6, 4, Decimal('0.4')))
        self.assertCountEqual([c.net for c in couts if c is not global_], [4, 0])

    def test_annulation_apres_consommation_sans_dette_et_idempotente(self):
        p = self.promo()
        lignes = self.achat()
        ajouter_cafes(self.personne, 1, 'utilise', employe=self.owner, succursale_id=1)
        self.assertEqual(annuler_operation(lignes[0].pk, self.owner), 2)
        self.assertEqual(annuler_operation(lignes[0].pk, self.owner), 0)
        self.personne.refresh_from_db()
        self.assertEqual((self.personne.nombre_cafes_fidelite, self.personne.nombre_cafes_gratuits), (9, 0))
        self.assertEqual(CompteurPromotion.objects.get(client=self.personne, promotion=p).etampes_bonus, 0)

    def test_recompense_reste_apres_arret(self):
        p = self.promo()
        self.achat()
        annuler_promotion(p.pk, employe=self.owner)
        ajouter_cafes(self.personne, 1, 'utilise', employe=self.owner, succursale_id=1)
        self.personne.refresh_from_db()
        self.assertEqual((self.personne.nombre_cafes_gratuits, self.personne.nombre_cafes_achetes), (0, 10))

    def test_fusion_et_annulation_conservent_suivi_bonus(self):
        p = self.promo()
        autre = Client.objects.create(nom_complet='Alex', telephone='d5-autre')
        self.achat(2)
        self.achat(3, personne=autre)
        fusion = fusionner_clients(self.personne.pk, autre.pk, employe=self.owner)
        self.assertEqual(CompteurPromotion.objects.get(client=autre, promotion=p).etampes_bonus, 5)
        annuler_fusion(fusion.pk, employe=self.owner)
        self.assertEqual(CompteurPromotion.objects.get(client=self.personne, promotion=p).etampes_bonus, 2)
        self.assertEqual(CompteurPromotion.objects.get(client=autre, promotion=p).etampes_bonus, 3)

    def test_rapport_bonus_independant_types_et_seuil_historique(self):
        self.promo()
        self.achat(5)
        ParametresCafe.objects.filter(pk=1).update(cafes_pour_gratuite=20)
        rapport = self.rapport(types=('prepaye',))
        global_ = next(c for c in rapport.promotions if c.succursale.startswith('Global'))
        self.assertEqual((global_.accordees, global_.annulees, global_.net, global_.equivalent), (5, 0, 5, Decimal('0.5')))
        self.assertEqual(rapport.total, 0)
        classeur = load_workbook(exporter_excel(rapport))
        self.assertIn('Promotions', classeur.sheetnames)
        self.assertEqual(classeur['Promotions'].cell(2, 8).value, 0.5)

    def test_annulation_rapport_periode_ulterieure(self):
        self.promo()
        lignes = self.achat(2)
        demain = self.jour + timedelta(days=1)
        instant = timezone.now() + timedelta(days=1)
        with patch('django.utils.timezone.now', return_value=instant):
            annuler_operation(lignes[0].pk, self.owner)
        cout = self.rapport(debut=demain, fin=demain).promotions[0]
        self.assertEqual((cout.accordees, cout.annulees, cout.net, cout.equivalent), (0, 2, -2, Decimal('-0.2')))

    def test_permissions_rapport_et_choix_local(self):
        self.promo()
        self.achat()
        self.achat(succursale=self.s2.pk)
        couts = self.rapport(acteur=self.gerant).promotions
        self.assertTrue(all(str(self.s2) not in c.succursale for c in couts))
        with self.assertRaises(PermissionDenied):
            self.rapport(acteur=self.gerant, ids=[self.s2.pk])
        p = Promotion.objects.first()
        with self.assertRaises(PermissionDenied):
            enregistrer_choix(p.pk, self.s2.pk, 'limitee', employe=self.gerant)
        with self.assertRaises(PermissionDenied):
            enregistrer_choix(p.pk, 1, 'limitee', employe=self.barista)

    def test_creation_admin_locale_et_post_forge(self):
        self.client.force_login(self.gerant)
        url = reverse('admin:CafeDolbeau_promotion_add')
        self.assertEqual(self.client.get(url).status_code, 200)
        donnees = dict(nom='Locale', date_debut=self.jour.isoformat(), date_fin=self.jour.isoformat(),
                       frequence='periode', etampes_par_achat=2, succursales=[1])
        self.assertEqual(self.client.post(url, donnees).status_code, 302)
        p = Promotion.objects.get(nom='Locale')
        self.assertEqual(p.regime, 'bonus')
        self.assertFalse(p.reseau)
        donnees.update(nom='Forgée', succursales=[self.s2.pk])
        self.assertEqual(self.client.post(url, donnees).status_code, 200)
        self.assertFalse(Promotion.objects.filter(nom='Forgée').exists())
        donnees.update(reseau=True, succursales=[])
        self.assertEqual(self.client.post(url, donnees).status_code, 200)
        self.assertFalse(Promotion.objects.filter(nom='Forgée').exists())
        self.assertTrue(annuler_promotion(p.pk, employe=self.gerant))

    def test_admin_choix_reseau_sans_droit_modifier_reseau(self):
        self.recurrente()
        p = self.promo(priorite_recurrence='limitee')
        self.client.force_login(self.gerant)
        self.assertEqual(self.client.get(reverse('admin:CafeDolbeau_promotion_change', args=[p.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('admin:CafeDolbeau_promotion_change', args=[p.pk]),
                                         {'nom': 'Forgée'}).status_code, 403)
        url = reverse('admin:CafeDolbeau_choixpromotion_add')
        reponse = self.client.post(url, {'promotion': p.pk, 'succursale': 1, 'choix': 'recurrente'})
        self.assertEqual(reponse.status_code, 302)
        self.assertEqual(promotion_courante(1).frequence, 'hebdomadaire')

    def test_formulaire_recurrence_sans_jour_ne_provoque_pas_erreur_serveur(self):
        self.promo(priorite_recurrence='limitee')
        self.client.force_login(self.owner)
        reponse = self.client.post(reverse('admin:CafeDolbeau_promotion_add'), dict(
            nom='Incomplète', frequence='hebdomadaire', etampes_par_achat=2, reseau=True,
            date_debut=self.jour.isoformat()))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'jour')
        self.assertFalse(Promotion.objects.filter(nom='Incomplète').exists())

    def test_conflit_detecte_a_enregistrement_retourne_message_et_rollback(self):
        self.client.force_login(self.owner)
        url = reverse('admin:CafeDolbeau_promotion_add')
        modeladmin = admin.site._registry[Promotion]
        with patch.object(modeladmin, 'save_model', side_effect=ValidationError('Choix utilisé entre-temps.')):
            reponse = self.client.post(url, dict(nom='Conflit', frequence='periode', etampes_par_achat=2,
                reseau=True, date_debut=self.jour.isoformat(), date_fin=self.jour.isoformat()), follow=True)
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'Choix utilisé entre-temps.')
        self.assertFalse(Promotion.objects.filter(nom='Conflit').exists())

    def test_regime_historique_ne_se_melange_pas(self):
        ancien = Promotion.objects.create(nom='Ancienne', cafes_pour_gratuite=3,
            date_debut=self.jour, date_fin=self.jour + timedelta(days=14))
        ancien.succursales.add(Succursale.objects.get(pk=1))
        with self.assertRaises(ValidationError):
            self.recurrente()
        self.achat(3)
        self.assertTrue(self.rapport().promotions[0].historique)
        self.assertEqual(CompteurPromotion.objects.get(promotion=ancien).cafes_gratuits, 1)
        lignes = ajouter_cafes(self.personne, 1, 'utilise', employe=self.owner, succursale_id=1)
        self.assertEqual((lignes[0].promotion_id, lignes[0].variation_gratuits_promotion), (ancien.pk, -1))

    def test_depassement_etampes_annule_operation(self):
        self.promo(etampes_par_achat=2147483647)
        with self.assertRaises(ValidationError):
            self.achat(2)
        self.assertFalse(TransactionCafe.objects.exists())
        self.assertFalse(CompteurPromotion.objects.exists())


class MigrationPromotionsEtampesTests(TransactionTestCase):
    def test_preserve_anciens_soldes_et_promotions(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        old = [('CafeDolbeau', '0020_annulation_promotions')]
        executor.migrate(old)
        try:
            apps = executor.loader.project_state(old).apps
            p = apps.get_model('CafeDolbeau', 'Promotion').objects.create(nom='Livrée', cafes_pour_gratuite=3,
                    date_debut=timezone.localdate(), date_fin=timezone.localdate())
            client = apps.get_model('CafeDolbeau', 'Client').objects.create(nom_complet='Ancien', telephone='migration',
                    nombre_cafes_achetes=12, nombre_cafes_fidelite=9, nombre_cafes_gratuits=2)
            apps.get_model('CafeDolbeau', 'CompteurPromotion').objects.create(promotion=p, client=client,
                                                                           progression=2, cafes_gratuits=4)
        finally:
            MigrationExecutor(connection).migrate(latest)
        p = Promotion.objects.get(pk=p.pk)
        client = Client.objects.get(pk=client.pk)
        compteur = CompteurPromotion.objects.get(promotion=p, client=client)
        self.assertEqual((p.regime, p.cafes_pour_gratuite), ('historique', 3))
        self.assertEqual((client.nombre_cafes_fidelite, client.nombre_cafes_gratuits), (9, 2))
        self.assertEqual((compteur.progression, compteur.cafes_gratuits, compteur.etampes_bonus), (2, 4, 0))


class ConcurrenceEtampesTests(TransactionTestCase):
    def test_achats_concurrents_bonus_et_recompense(self):
        if connection.vendor != 'postgresql':
            self.skipTest('Verrouillage PostgreSQL requis.')
        owner = creer_employe('owner-concurrent-d5', 'Propriétaire')
        client = Client.objects.create(nom_complet='Concurrent', telephone='concurrent-d5', nombre_cafes_achetes=8)
        Promotion.objects.create(nom='Double', regime='bonus', reseau=True, etampes_par_achat=2,
                                 date_debut=timezone.localdate(), date_fin=timezone.localdate())
        barriere = Barrier(2)
        def achat():
            close_old_connections()
            try:
                barriere.wait(timeout=10)
                ajouter_cafes(client, 1, employe=owner, succursale_id=1)
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: achat(), range(2)))
        client.refresh_from_db()
        self.assertEqual((client.nombre_cafes_fidelite, client.nombre_cafes_gratuits), (12, 1))
        self.assertEqual(CompteurPromotion.objects.get(client=client).etampes_bonus, 2)
