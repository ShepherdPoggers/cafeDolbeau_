from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from ..models import ChoixPromotion, CompteurPromotion, Employe, Promotion, PromotionSuccursale, Succursale, verifier_periodes_promotion
from ..permissions import est_proprietaire, peut_gerer_promotion, succursales_autorisees, PERMISSION_GERANT
from ..promotions import annuler_promotion, enregistrer_choix, promotion_courante


def verifier_affectations(promotion, identifiants):
    verifier_periodes_promotion(promotion, identifiants)
    if promotion.pk and (promotion.annulee_le or promotion.est_utilisee()):
        actuelles = set(promotion.succursales.values_list("pk", flat=True))
        if set(identifiants) != actuelles:
            raise ValidationError("Les succursales d’une promotion utilisée sont figées.")


class PromotionForm(forms.ModelForm):
    succursales = forms.ModelMultipleChoiceField(queryset=Succursale.objects.all(), required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Promotion
        fields = ("nom", "etampes_par_achat", "frequence", "jour_semaine", "date_debut", "date_fin",
                  "reseau", "succursales", "priorite_recurrence", "cafes_pour_gratuite")
        widgets = {champ: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}) for champ in ("date_debut", "date_fin")}

    def __init__(self, *args, employe=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.employe = employe
        if not self.instance.pk:
            self.instance.regime = Promotion.Regime.BONUS
        if employe and "succursales" in self.fields:
            self.fields["succursales"].queryset = succursales_autorisees(employe)
        if self.instance.regime == Promotion.Regime.HISTORIQUE:
            for champ in ("etampes_par_achat", "frequence", "jour_semaine", "reseau", "priorite_recurrence"):
                self.fields.pop(champ, None)
        else:
            self.fields.pop("cafes_pour_gratuite", None)
        if self.instance.pk and "succursales" in self.fields:
            self.initial["succursales"] = self.instance.succursales.all()

    def clean(self):
        donnees = super().clean()
        ids = donnees.get("succursales")
        if ids is not None:
            if not donnees.get("reseau") and not ids.exists():
                self.add_error("succursales", "Choisissez au moins une succursale ou tout le réseau.")
            if donnees.get("reseau") and ids.exists():
                self.add_error("succursales", "Pour le réseau, ne sélectionnez pas de succursales individuelles.")
            if self.employe and not est_proprietaire(self.employe):
                if donnees.get("reseau") or ids.count() != 1:
                    raise ValidationError("Un gérant gère une promotion locale dans un seul café autorisé.")
        if donnees.get("date_debut") and ids is not None:
            with transaction.atomic():
                list(Succursale.objects.order_by("pk").select_for_update())
                promotion = Promotion(pk=self.instance.pk, annulee_le=self.instance.annulee_le, nom=donnees.get("nom", ""),
                                      cafes_pour_gratuite=donnees.get("cafes_pour_gratuite", self.instance.cafes_pour_gratuite),
                                      regime=self.instance.regime, frequence=donnees.get("frequence", self.instance.frequence),
                                      jour_semaine=donnees.get("jour_semaine"), reseau=donnees.get("reseau", False),
                                      priorite_recurrence=donnees.get("priorite_recurrence", ""),
                                      date_debut=donnees["date_debut"], date_fin=donnees.get("date_fin"))
                verifier_affectations(promotion, ids.values_list("pk", flat=True))
        return donnees

    def _save_m2m(self):
        with transaction.atomic():
            list(Succursale.objects.order_by("pk").select_for_update())
            promotion = Promotion.objects.select_for_update().get(pk=self.instance.pk)
            choisies = set(self.cleaned_data["succursales"].values_list("pk", flat=True))
            verifier_affectations(promotion, choisies)
            promotion.affectations.exclude(succursale_id__in=choisies).delete()
            actuelles = set(promotion.succursales.values_list("pk", flat=True))
            for identifiant in sorted(choisies - actuelles):
                PromotionSuccursale.objects.create(promotion=promotion, succursale_id=identifiant)


class AnnulationPromotionForm(forms.Form):
    motif = forms.CharField(label="Motif (facultatif)", max_length=500, required=False, widget=forms.Textarea)


class ConflitsDePlanification:
    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as erreur:
            # La transaction du ModelAdmin a déjà été annulée : aucun enregistrement partiel.
            self.message_user(request, "La planification a changé : " + " ".join(erreur.messages), messages.ERROR)
            return redirect(request.path)


class AdministrationProprietaire(ConflitsDePlanification, admin.ModelAdmin):
    def has_module_permission(self, request):
        return est_proprietaire(request.user)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Promotion)
class PromotionAdmin(AdministrationProprietaire):
    form = PromotionForm
    change_form_template = "admin/CafeDolbeau/promotion/change_form.html"
    readonly_fields = ("annulee_le", "annulee_par", "motif_annulation")
    list_display = ("id", "nom", "regime", "frequence", "etampes_par_achat", "reseau", "date_debut", "date_fin", "etat", "lien_annuler")
    list_filter = ("regime", "frequence", "annulee_le", "date_debut", "date_fin")
    search_fields = ("nom",)
    actions = None

    def get_fields(self, request, obj=None):
        communs = ("nom", "date_debut", "date_fin", "succursales")
        if obj and obj.regime == Promotion.Regime.HISTORIQUE:
            return (*communs, "cafes_pour_gratuite", *self.readonly_fields)
        return (*communs, "etampes_par_achat", "frequence", "jour_semaine", "reseau",
                "priorite_recurrence", *self.readonly_fields)

    def has_module_permission(self, request):
        return request.user.is_active and request.user.has_perm(PERMISSION_GERANT)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if est_proprietaire(request.user):
            return qs
        return qs.filter(regime=Promotion.Regime.BONUS).filter(
            Q(reseau=True) | Q(succursales__in=succursales_autorisees(request.user))).distinct()

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request) and (obj is None or peut_gerer_promotion(request.user, obj))

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        class FormulaireActeur(base):
            def __init__(self, *args, **kw):
                super().__init__(*args, employe=request.user, **kw)
        return FormulaireActeur

    @admin.display(description="État")
    def etat(self, obj):
        if obj.annulee_le:
            return "Arrêtée définitivement"
        if not obj.en_cours():
            return "Prévue" if obj.date_debut > timezone.localdate() else "Terminée"
        if obj.frequence == Promotion.Frequence.HEBDOMADAIRE:
            return f"Récurrente — {obj.get_jour_semaine_display()} (remplacement local possible)"
        return "Période en cours"

    def get_urls(self):
        return [path("<int:object_id>/annuler/", self.admin_site.admin_view(self.annuler_view),
                     name="CafeDolbeau_promotion_annuler"), *super().get_urls()]

    @admin.display(description="Annulation")
    def lien_annuler(self, obj):
        if obj.annulee_le:
            return "Annulée"
        if obj.en_cours():
            return format_html('<a href="{}">Annuler la promotion</a>',
                               reverse("admin:CafeDolbeau_promotion_annuler", args=[obj.pk]))
        return "—"

    def change_view(self, request, object_id, form_url="", extra_context=None):
        objet = self.get_object(request, object_id)
        contexte = {**(extra_context or {}), "annulation_promotion": None}
        if objet and objet.en_cours() and peut_gerer_promotion(request.user, objet):
            contexte["annulation_promotion"] = reverse("admin:CafeDolbeau_promotion_annuler", args=[objet.pk])
        if objet:
            cafes = succursales_autorisees(request.user)
            if not objet.reseau:
                cafes = cafes.filter(pk__in=objet.succursales.values_list("pk", flat=True))
            applications = []
            for cafe in cafes:
                actuelle = promotion_courante(cafe.pk)
                etat = self.etat(objet)
                if objet.en_cours():
                    if actuelle and actuelle.pk == objet.pk:
                        etat = "Appliquée"
                    elif objet.frequence == Promotion.Frequence.PERIODE:
                        etat = "Non retenue pendant cette période"
                    elif objet.jour_semaine == timezone.localdate().weekday():
                        etat = "Suspendue temporairement"
                applications.append((cafe, etat))
            contexte["applications_locales"] = applications
            contexte["choix_local_url"] = reverse("admin:CafeDolbeau_choixpromotion_changelist")
        return super().change_view(request, object_id, form_url, contexte)

    @method_decorator(require_http_methods(["GET", "POST"]))
    def annuler_view(self, request, object_id):
        promotion = get_object_or_404(Promotion, pk=object_id)
        if not peut_gerer_promotion(request.user, promotion):
            raise PermissionDenied
        formulaire = AnnulationPromotionForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and formulaire.is_valid():
            try:
                modifiee = annuler_promotion(promotion.pk, employe=request.user, motif=formulaire.cleaned_data["motif"])
            except ValidationError as erreur:
                formulaire.add_error(None, erreur)
            else:
                self.message_user(request, "La promotion est annulée." if modifiee else "Cette promotion est déjà annulée.", messages.SUCCESS)
                return redirect("admin:CafeDolbeau_promotion_change", promotion.pk)
        contexte = {
            **self.admin_site.each_context(request), "opts": self.opts,
            "title": "Annuler la promotion", "promotion": promotion, "form": formulaire,
            "annulation_possible": promotion.en_cours(),
        }
        return TemplateResponse(request, "admin/CafeDolbeau/promotion/confirmer_annulation.html", contexte)

    def save_model(self, request, obj, form, change):
        acteur = Employe.objects.get(pk=request.user.pk)
        list(Succursale.objects.order_by("pk").select_for_update())
        if not est_proprietaire(acteur):
            ids = set(form.cleaned_data["succursales"].values_list("pk", flat=True))
            if (not acteur.is_active or not acteur.has_perm(PERMISSION_GERANT) or obj.reseau
                or obj.regime != Promotion.Regime.BONUS or len(ids) != 1
                or not ids.issubset(set(succursales_autorisees(acteur).values_list("pk", flat=True)))
                or (change and not peut_gerer_promotion(acteur, Promotion.objects.get(pk=obj.pk)))):
                raise PermissionDenied
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return est_proprietaire(request.user) and (obj is None or (not obj.annulee_le and not obj.est_utilisee()))


@admin.register(CompteurPromotion)
class CompteurPromotionAdmin(AdministrationProprietaire):
    list_display = ("client", "promotion", "progression", "cafes_gratuits", "etampes_bonus")
    list_filter = ("promotion",)
    search_fields = ("client__nom_complet",)
    readonly_fields = ("client", "promotion", "progression", "cafes_gratuits", "etampes_bonus")
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ChoixPromotion)
class ChoixPromotionAdmin(ConflitsDePlanification, admin.ModelAdmin):
    fields = ("promotion", "succursale", "choix", "utilise_le", "modifie_par")
    readonly_fields = ("utilise_le", "modifie_par")
    list_display = ("promotion", "succursale", "choix", "utilise_le", "modifie_par")
    actions = None

    def has_module_permission(self, request):
        return request.user.is_active and request.user.has_perm(PERMISSION_GERANT)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request) and (obj is None or obj.utilise_le is None)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).filter(succursale__in=succursales_autorisees(request.user))

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        accessibles = succursales_autorisees(request.user)
        if db_field.name == "succursale":
            kwargs["queryset"] = accessibles
        elif db_field.name == "promotion":
            kwargs["queryset"] = Promotion.objects.filter(regime=Promotion.Regime.BONUS,
                frequence=Promotion.Frequence.PERIODE, annulee_le__isnull=True).filter(
                    Q(reseau=True) | Q(succursales__in=accessibles)).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        resultat = enregistrer_choix(obj.promotion_id, obj.succursale_id, obj.choix, employe=request.user)
        obj.pk, obj.modifie_par = resultat.pk, resultat.modifie_par
