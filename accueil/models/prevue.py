from django.db import models


class CollePrevue(models.Model):
    """Colle prévue par un colleur, sans note (lot 1d : semaines modèles). Créée en dupliquant une
    semaine du tableau des notes, elle sert d'aide-mémoire : ce n'est ni une note (elle ne compte
    ni dans le ramassage, ni dans les moyennes, et n'est visible ni des élèves ni de l'application
    mobile), ni une colle du colloscope. Noter la colle crée les notes et supprime la colle prévue.

    Les élèves sont ceux du groupe (`groupe`), ou à défaut la liste `eleves` (colle sans groupe), plus
    `fictifs` élèves fictifs (notes sans élève) : la duplication d'une semaine (colleur/prevues.py)
    remplace par des élèves fictifs les élèves qui ne forment pas un groupe complet."""
    colleur = models.ForeignKey("Colleur", related_name="collesprevues", on_delete=models.CASCADE)
    classe = models.ForeignKey("Classe", related_name="+", on_delete=models.CASCADE)
    matiere = models.ForeignKey("Matiere", related_name="+", on_delete=models.CASCADE)
    semaine = models.ForeignKey("Semaine", related_name="+", on_delete=models.CASCADE)
    jour = models.PositiveSmallIntegerField()
    heure = models.PositiveSmallIntegerField()  # minutes depuis minuit, comme Note.heure
    groupe = models.ForeignKey("Groupe", related_name="+", null=True, blank=True, on_delete=models.SET_NULL)
    eleves = models.ManyToManyField("Eleve", related_name="+", blank=True)
    fictifs = models.PositiveSmallIntegerField(default=0)  # nombre d'élèves fictifs

    class Meta:
        ordering = ["semaine__lundi", "jour", "heure"]

    def __str__(self):
        return "{} {} semaine {} jour {} {}h{:02d}".format(self.colleur_id, self.matiere_id, self.semaine_id, self.jour,
                                                           self.heure // 60, self.heure % 60)


class DecalageGroupes(models.Model):
    """Réglage de la duplication d'une semaine (lot 1d) : de combien de numéros les groupes
    avancent d'une semaine de colle à la suivante, pour un colleur, une classe et une matière."""
    colleur = models.ForeignKey("Colleur", related_name="+", on_delete=models.CASCADE)
    classe = models.ForeignKey("Classe", related_name="+", on_delete=models.CASCADE)
    matiere = models.ForeignKey("Matiere", related_name="+", on_delete=models.CASCADE)
    decalage = models.SmallIntegerField(default=1)

    class Meta:
        unique_together = ("colleur", "classe", "matiere")
