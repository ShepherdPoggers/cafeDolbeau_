"""Compteurs promotionnels et instantanés, utilisés sous les verrous des clients."""
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from datetime import date

from .models import ChoixPromotion, CompteurPromotion, Promotion, Succursale


LIMITE = 2147483647


def verifier_planification(promotion, succursales):
    if promotion.annulee_le or not promotion.date_debut:
        return
    if promotion.frequence == Promotion.Frequence.HEBDOMADAIRE and promotion.jour_semaine is None:
        raise ValidationError("Choisissez le jour de la récurrence.")
    autres = Promotion.objects.filter(annulee_le__isnull=True).exclude(pk=promotion.pk)
    if not promotion.reseau:
        ids = list(succursales)
        if not ids:
            return
        autres = autres.filter(Q(reseau=True) | Q(affectations__succursale_id__in=ids))
    autres = autres.filter(Q(date_fin__isnull=True) | Q(date_fin__gte=promotion.date_debut))
    if promotion.date_fin:
        autres = autres.filter(date_debut__lte=promotion.date_fin)
    for autre in autres.distinct():
        debut = max(promotion.date_debut, autre.date_debut)
        fin = min(promotion.date_fin or date.max, autre.date_fin or date.max)
        jours = {p.jour_semaine for p in (promotion, autre) if p.frequence == Promotion.Frequence.HEBDOMADAIRE}
        if len(jours) > 1:
            continue
        if jours:
            decalage = (next(iter(jours)) - debut.weekday()) % 7
            if (fin - debut).days < decalage:
                continue
        if promotion.regime == Promotion.Regime.HISTORIQUE or autre.regime == Promotion.Regime.HISTORIQUE:
            raise ValidationError("Une autre promotion est déjà prévue à ces dates dans une succursale choisie.")
        if promotion.frequence == autre.frequence:
            raise ValidationError("Deux promotions de même fréquence ne peuvent pas s’appliquer simultanément.")
        limitee = promotion if promotion.frequence == Promotion.Frequence.PERIODE else autre
        if not limitee.priorite_recurrence:
            raise ValidationError("Choisissez explicitement la promotion limitée ou récurrente pour cette période.")


def promotions_applicables(succursale_id, *, verrouiller=False):
    jour = timezone.localdate()
    promotions = Promotion.objects.filter(
        Q(reseau=True) | Q(affectations__succursale_id=succursale_id),
        Q(date_fin__isnull=True) | Q(date_fin__gte=jour),
        date_debut__lte=jour, annulee_le__isnull=True,
    ).filter(Q(frequence=Promotion.Frequence.PERIODE) | Q(jour_semaine=jour.weekday()))
    # DISTINCT n’est pas compatible avec FOR UPDATE; dédoublonner après verrouillage.
    if verrouiller:
        promotions = promotions.select_for_update(of=("self",))
    return list(promotions)


def promotion_courante(succursale_id, *, verrouiller=False):
    if verrouiller:
        Succursale.objects.select_for_update().get(pk=succursale_id)
    promotions = promotions_applicables(succursale_id, verrouiller=verrouiller)
    # Une promotion réseau peut produire plusieurs lignes via ses affectations.
    promotions = list({p.pk: p for p in promotions}.values())
    if not promotions:
        return None
    historiques = [p for p in promotions if p.regime == Promotion.Regime.HISTORIQUE]
    if historiques:
        if len(promotions) != 1:
            raise ValidationError("Les deux régimes de promotion ne peuvent pas être appliqués ensemble.")
        return historiques[0]
    limitees = [p for p in promotions if p.frequence == Promotion.Frequence.PERIODE]
    recurrentes = [p for p in promotions if p.frequence == Promotion.Frequence.HEBDOMADAIRE]
    if len(limitees) > 1 or len(recurrentes) > 1:
        raise ValidationError("La planification contient plusieurs promotions incompatibles.")
    if not limitees:
        return recurrentes[0]
    limitee = limitees[0]
    local = ChoixPromotion.objects.filter(promotion=limitee, succursale_id=succursale_id).first()
    choix = local.choix if local else limitee.priorite_recurrence
    if choix == Promotion.Priorite.RECURRENTE:
        return recurrentes[0] if recurrentes else None
    if recurrentes and not choix:
        raise ValidationError("Le choix entre les promotions n’est pas configuré.")
    return limitee


def figer_choix_promotion(succursale_id):
    for promotion in {p.pk: p for p in promotions_applicables(succursale_id)}.values():
        if promotion.regime == Promotion.Regime.BONUS and promotion.frequence == Promotion.Frequence.PERIODE:
            choix, _ = ChoixPromotion.objects.get_or_create(
                promotion=promotion, succursale_id=succursale_id,
                defaults={"choix": promotion.priorite_recurrence or Promotion.Priorite.LIMITEE},
            )
            ChoixPromotion.objects.filter(pk=choix.pk, utilise_le__isnull=True).update(utilise_le=timezone.now())


def enregistrer_choix(promotion_id, succursale_id, choix, *, employe):
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from .models import Employe
    from .permissions import PERMISSION_GERANT, verifier_acces_succursale
    with transaction.atomic():
        acteur = Employe.objects.get(pk=employe.pk)
        if not acteur.is_active or not acteur.has_perm(PERMISSION_GERANT):
            raise PermissionDenied
        verifier_acces_succursale(acteur, succursale_id)
        Succursale.objects.select_for_update().get(pk=succursale_id)
        promotion = Promotion.objects.select_for_update().get(pk=promotion_id)
        local = ChoixPromotion.objects.filter(promotion=promotion, succursale_id=succursale_id).first()
        if local is None:
            local = ChoixPromotion(promotion=promotion, succursale_id=succursale_id)
        local.choix, local.modifie_par = choix, acteur
        local.save()
        return local


def contexte_promotion(client, succursale_id):
    promotion = promotion_courante(succursale_id)
    if promotion is None:
        return None
    compteur = CompteurPromotion.objects.filter(client=client, promotion=promotion).first()
    return {
        "id": promotion.pk, "nom": promotion.nom, "seuil": promotion.cafes_pour_gratuite,
        "fin": promotion.date_fin.isoformat() if promotion.date_fin else None,
        "bonus": promotion.regime == Promotion.Regime.BONUS,
        "etampes_par_achat": promotion.etampes_par_achat,
        "etampes_bonus": compteur.etampes_bonus if compteur else 0,
        "recurrence": promotion.get_jour_semaine_display() if promotion.frequence == Promotion.Frequence.HEBDOMADAIRE else "",
        "progression": compteur.progression if compteur else 0,
        "gratuits": compteur.cafes_gratuits if compteur else 0,
    }


def instantane_promotions(client):
    return {
        str(ligne.promotion_id): ([ligne.progression, ligne.cafes_gratuits, ligne.etampes_bonus]
            if ligne.promotion.regime == Promotion.Regime.BONUS else [ligne.progression, ligne.cafes_gratuits])
        for ligne in CompteurPromotion.objects.filter(client=client).select_related("promotion").order_by("promotion_id")
    }


def fusionner_compteurs(source, destination):
    avant_source, avant_destination = instantane_promotions(source), instantane_promotions(destination)
    resultat = dict(avant_destination)
    seuils = dict(Promotion.objects.filter(pk__in=avant_source).values_list("pk", "cafes_pour_gratuite"))
    for identifiant, valeurs in avant_source.items():
        progression, gratuits = valeurs[:2]
        if len(valeurs) == 3:
            bonus = valeurs[2] + resultat.get(identifiant, [0, 0, 0])[2]
            if bonus > LIMITE:
                raise ValidationError("La fusion dépasse la limite des étampes bonus.")
            resultat[identifiant] = [0, 0, bonus]
            continue
        progression_destination, gratuits_destination = resultat.get(identifiant, [0, 0])
        total_gratuits = gratuits + gratuits_destination
        if total_gratuits > LIMITE:
            raise ValidationError("La fusion dépasse la limite des cafés promotionnels.")
        resultat[identifiant] = [(progression + progression_destination) % seuils[int(identifiant)], total_gratuits]
    restaurer_compteurs(destination, resultat)
    return avant_source, avant_destination, resultat


def restaurer_compteurs(client, instantane):
    CompteurPromotion.objects.filter(client=client).exclude(promotion_id__in=instantane).delete()
    for identifiant, valeurs in instantane.items():
        progression, gratuits = valeurs[:2]
        CompteurPromotion.objects.update_or_create(
            client=client, promotion_id=int(identifiant),
            defaults={"progression": progression, "cafes_gratuits": gratuits,
                      "etampes_bonus": valeurs[2] if len(valeurs) == 3 else 0},
        )


def effets_annulation_promotion(client, lignes):
    """Inverse les effets enregistrés ; une promotion expirée reste inutilisable."""
    effets = {}
    for ligne in lignes:
        if ligne.promotion_id and ligne.promotion.regime == Promotion.Regime.HISTORIQUE:
            progression, gratuits = effets.get(ligne.promotion_id, (0, 0))
            effets[ligne.promotion_id] = (
                progression + ligne.variation_progression_promotion,
                gratuits + ligne.variation_gratuits_promotion,
            )
    resultat = []
    for identifiant, (progression, gratuits) in effets.items():
        compteur = CompteurPromotion.objects.filter(client=client, promotion_id=identifiant).select_related("promotion").first()
        if compteur is None:
            raise ValidationError("Le compteur de cette promotion est introuvable.")
        resultat.append((compteur, (compteur.progression - progression) % compteur.promotion.cafes_pour_gratuite,
                         max(0, compteur.cafes_gratuits - gratuits)))
    if any(gratuits > LIMITE for _, _, gratuits in resultat):
        raise ValidationError("L’annulation dépasse la limite des cafés promotionnels.")
    return resultat


def annuler_promotion(promotion_id, *, employe, motif=""):
    """Arrêt définitif, sérialisé avec les achats et la planification."""
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from .models import Employe
    from .permissions import peut_gerer_promotion

    if not isinstance(motif, str) or len(motif.strip()) > 500:
        raise ValidationError("Le motif doit contenir au maximum 500 caractères.")
    with transaction.atomic():
        acteur = Employe.objects.get(pk=employe.pk)
        list(Succursale.objects.order_by("pk").select_for_update())
        promotion = Promotion.objects.select_for_update().get(pk=promotion_id)
        if not peut_gerer_promotion(acteur, promotion):
            raise PermissionDenied
        if promotion.annulee_le:
            return False
        jour = timezone.localdate()
        if not promotion.en_cours(jour):
            raise ValidationError("Seule une promotion en cours peut être annulée.")
        Promotion.objects.filter(pk=promotion.pk).update(
            annulee_le=timezone.now(), annulee_par=acteur, motif_annulation=motif.strip(),
        )
        LogEntry.objects.log_actions(
            user_id=acteur.pk, queryset=[promotion], action_flag=CHANGE,
            change_message="Annulation immédiate de la promotion." + (" Motif : " + motif.strip() if motif.strip() else ""),
        )
        return True
