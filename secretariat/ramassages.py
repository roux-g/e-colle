"""Ramassages des heures de colle (page « Ramassage » du secrétariat) : période couverte et
fichiers PDF, CSV et Excel de chaque ramassage.

Un ramassage enregistre un décompte cumulé (table Decompte : heures par colleur, classe, matière et
mois, jusqu'à sa date de fin) ; ses fichiers donnent la différence avec le ramassage précédent
(`depuis_debut` : tout depuis le début de l'année), éventuellement détaillée par mois (`par_mois`).
Quatre présentations (TYPES), chacune en trois formats (FORMATS). Les PDF sont ceux de la version
d'origine (`pdf_effectif` ci-dessous, `mixte.mixte` pour les autres) ; les CSV et Excel sont tirés
des mêmes tableaux (heures en nombres décimaux : 10 h 30 → 10,5).
"""
from datetime import timedelta

from django.db.models import Max, Min
from django.http import Http404, HttpResponse
from reportlab.platypus import Table, TableStyle

from accueil.exports import nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.models import Ramassage, Semaine
from accueil.models.matiere import afficheur_noms
from mixte.mixte import mixteRamassagePdfParClasse, mixteRamassagePdfParColleur
from pdf.pdf import easyPdf

PAR_COLLEUR, PAR_EFFECTIF, PAR_CLASSE, PAR_CLASSE_TOTAUX = "colleur", "effectif", "classe", "totaux"
TYPES = [(PAR_COLLEUR, "Par colleur"), (PAR_EFFECTIF, "Par année/effectif"), (PAR_CLASSE, "Par classe"),
         (PAR_CLASSE_TOTAUX, "Par classe avec totaux")]
FORMATS = [("pdf", "PDF"), ("csv", "CSV"), ("xlsx", "Excel")]
NOMS_FICHIERS = {PAR_COLLEUR: "par-colleur", PAR_EFFECTIF: "par-annee-effectif", PAR_CLASSE: "par-classe",
                 PAR_CLASSE_TOTAUX: "par-classe-totaux"}
LISTE_MOIS = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre",
              "Novembre", "Décembre"]
LISTE_GRADES = ["inconnu", "certifié", "bi-admissible", "agrégé", "chaire sup"]


def precedent(ramassage):
    """Ramassage qui précède `ramassage` (None pour le premier)."""
    return Ramassage.objects.filter(moisFin__lt=ramassage.moisFin).order_by('-moisFin').first()


def periode(ramassage, depuis_debut=False):
    """(premier jour, dernier jour) des colles comptées : du lendemain du ramassage précédent (ou
    du début de l'année) à la date de fin du ramassage."""
    avant = None if depuis_debut else precedent(ramassage)
    if avant:
        debut = avant.moisFin + timedelta(days=1)
    else:
        debut = Semaine.objects.aggregate(Min('lundi'))['lundi__min'] or ramassage.moisFin
    return debut, ramassage.moisFin


def heures(minutes):
    return int(minutes) / 60


# ---------- tableaux des fichiers CSV et Excel : (en-têtes, lignes, lignes en gras) ----------

def tableau_effectif(ramassage, par_mois, depuis_debut):
    """Une ligne par matière et colleur (et mois), une colonne par catégorie année/effectif."""
    decomptes, effectifs = Ramassage.objects.decompteRamassage(ramassage, csv=True, parClasse=False,
                                                               parMois=par_mois, full=depuis_debut)
    entetes = (["Matière", "Établissement", "Grade", "Nom", "Prénom"] + (["Mois"] if par_mois else [])
               + ["{}è. ann. {}".format(annee, effectif) for annee, effectif in effectifs])
    lignes, nom_matiere = [], afficheur_noms()  # le décompte regroupe sur le nom en minuscules
    for ligne in decomptes:
        if par_mois:
            matiere, etablissement, grade, nom, prenom, _, mois, minutes = ligne
        else:
            matiere, etablissement, grade, nom, prenom, _, minutes = ligne
        lignes.append([nom_matiere(matiere), etablissement.title(), LISTE_GRADES[grade], nom.upper(), prenom.title()]
                      + ([LISTE_MOIS[mois % 12 + 1]] if par_mois else [])
                      + [heures(minutes[i]) for i in range(len(effectifs))])
    return entetes, lignes, set()


def tableau_classe(ramassage, totaux, par_mois, depuis_debut):
    """Une ligne par classe, matière et colleur (et mois) ; avec `totaux`, une ligne « total
    <matière> » après chaque matière et « total <classe> » après chaque classe (en gras dans
    Excel), séparées par des lignes vides."""
    decomptes = Ramassage.objects.decompteRamassage(ramassage, csv=True, parClasse=True, parMois=par_mois,
                                                    full=depuis_debut)
    entetes = ["Classe", "Matière", "Établissement", "Grade", "Nom", "Prénom"] + (["Mois"] if par_mois else []) + ["Heures"]
    vide = [None] * len(entetes)
    lignes, gras = [], set()
    nom_matiere = afficheur_noms()  # le décompte regroupe sur le nom en minuscules

    def ligne_total(texte, colonne, minutes):
        gras.add(len(lignes) + (1 if colonne else 0))
        if colonne:  # total d'une matière : entouré de lignes vides
            lignes.extend([vide, [classe_nom, texte] + [None] * (len(entetes) - 3) + [heures(minutes)], vide])
        else:
            lignes.extend([[texte] + [None] * (len(entetes) - 2) + [heures(minutes)], vide, vide])

    precedente = None  # (classe, matière) de la ligne précédente
    total_classe = total_matiere = 0
    classe_nom = matiere_nom = None
    for decompte in decomptes:
        classe_id, nom_classe, matiere = decompte[0], decompte[1], decompte[3]
        if totaux and precedente and precedente != (classe_id, matiere):
            ligne_total("total {}".format(nom_matiere(matiere_nom)), 1, total_matiere)
            total_classe, total_matiere = total_classe + total_matiere, 0
            if precedente[0] != classe_id:
                ligne_total("total {}".format(classe_nom), 0, total_classe)
                total_classe = 0
        minutes = int(decompte[-1])
        lignes.append([nom_classe, nom_matiere(matiere), decompte[4].title(), LISTE_GRADES[decompte[5]], decompte[6].upper(),
                       decompte[7].title()] + ([LISTE_MOIS[decompte[9] % 12 + 1]] if par_mois else []) + [heures(minutes)])
        total_matiere += minutes
        precedente, classe_nom, matiere_nom = (classe_id, matiere), nom_classe, matiere
    if totaux and precedente:
        ligne_total("total {}".format(nom_matiere(matiere_nom)), 1, total_matiere)
        ligne_total("total {}".format(classe_nom), 0, total_classe + total_matiere)
    return entetes, lignes, gras


def tableau_colleur(ramassage, par_mois, depuis_debut):
    """Une ligne par colleur, matière et classe (et mois)."""
    decomptes = Ramassage.objects.decompteRamassage(ramassage, csv=True, parClasse=True, parMois=par_mois,
                                                    full=depuis_debut, parColleur=True)
    entetes = ["Nom", "Prénom", "Établissement", "Grade", "Matière", "Classe"] + (["Mois"] if par_mois else []) + ["Heures"]
    lignes, nom_matiere = [], afficheur_noms()  # le décompte regroupe sur le nom en minuscules
    # nom, prénom, id du colleur, établissement, grade, matière, id et nom de la classe, année, (mois), minutes
    for decompte in decomptes:
        lignes.append([decompte[0].upper(), decompte[1].title(), decompte[3].title(), LISTE_GRADES[decompte[4]],
                       nom_matiere(decompte[5]), decompte[7]] + ([LISTE_MOIS[decompte[9] % 12 + 1]] if par_mois else [])
                      + [heures(decompte[-1])])
    return entetes, lignes, set()


def fichier(ramassage, type_, format_, par_mois=False, depuis_debut=False):
    """Réponse HTTP : fichier `format_` (pdf, csv, xlsx) du ramassage, présenté selon `type_`."""
    par_mois, depuis_debut = int(bool(par_mois)), int(bool(depuis_debut))
    if format_ == "pdf":
        if type_ == PAR_COLLEUR:
            return mixteRamassagePdfParColleur(ramassage, par_mois, depuis_debut)
        if type_ == PAR_EFFECTIF:
            return pdf_effectif(ramassage, par_mois, depuis_debut)
        if type_ in (PAR_CLASSE, PAR_CLASSE_TOTAUX):
            return mixteRamassagePdfParClasse(ramassage, int(type_ == PAR_CLASSE_TOTAUX), par_mois, depuis_debut, colleur=False)
        raise Http404
    if type_ == PAR_COLLEUR:
        entetes, lignes, gras = tableau_colleur(ramassage, par_mois, depuis_debut)
    elif type_ == PAR_EFFECTIF:
        entetes, lignes, gras = tableau_effectif(ramassage, par_mois, depuis_debut)
    elif type_ in (PAR_CLASSE, PAR_CLASSE_TOTAUX):
        entetes, lignes, gras = tableau_classe(ramassage, type_ == PAR_CLASSE_TOTAUX, par_mois, depuis_debut)
    else:
        raise Http404
    debut, fin = periode(ramassage, depuis_debut)
    nom = nom_de_fichier("ramassage", NOMS_FICHIERS[type_], "par-mois" if par_mois else "", debut.isoformat(),
                         fin.isoformat(), extension=format_)
    if format_ == "csv":
        return reponse_csv(nom, entetes, lignes)
    if format_ == "xlsx":
        premiere_heure = 5 + par_mois if type_ == PAR_EFFECTIF else len(entetes) - 1
        return reponse_xlsx(nom, entetes, lignes, feuille="Ramassage",
                            titre="Ramassage des colles du {} au {}".format(debut.strftime("%d/%m/%Y"), fin.strftime("%d/%m/%Y")),
                            colonnes_fixes=premiere_heure, formats={j: "0.00" for j in range(premiere_heure, len(entetes))},
                            gras=gras)
    raise Http404


# ---------- PDF par année/effectif (code d'origine, déplacé de secretariat/views.py) ----------

def pdf_effectif(ramassage, parMois=0, full=0):
    """Fichier PDF du ramassage par année/effectif."""
    LISTE_MOIS=["","Janvier","Février","Mars","Avril","Mai","Juin","Juillet","Août","Septembre","Octobre","Novembre","Décembre"]
    LISTE_MOIS_COURT=["jan","fev","mar","avr","mai","juin","juil","aou","sep","oct","nov","dec"]
    response = HttpResponse(content_type='application/pdf')
    if Ramassage.objects.filter(moisFin__lt=ramassage.moisFin).exists() and not full: #s'il existe un ramassage antérieur
        debut = Ramassage.objects.filter(moisFin__lt=ramassage.moisFin).aggregate(Max('moisFin'))['moisFin__max']+timedelta(days=1)
    else:
        debut = Semaine.objects.aggregate(Min('lundi'))['lundi__min']
    fin = ramassage.moisFin
    moisdebut = 12*debut.year+debut.month-1
    listeDecompte, effectifs = Ramassage.objects.decompteRamassage(ramassage, csv = False, parClasse = False, parMois=parMois, full = full)
    nomfichier="ramassage{}-{}-{}_{}-{}-{}.pdf".format(debut.year,debut.month,debut.day,fin.year,fin.month,fin.day)
    response['Content-Disposition'] = "attachment; filename={}".format(nomfichier)
    pdf = easyPdf(titre="Ramassage des colles du {} au {}".format(debut.strftime("%d/%m/%Y"),fin.strftime("%d/%m/%Y")),marge_x=30,marge_y=30)
    largeurcel=(pdf.format[0]-2*pdf.marge_x)/(9+parMois+len(effectifs))
    hauteurcel=30
    nbKolleurs=sum([z for x,y,z in listeDecompte])
    pdf.debutDePage()
    LIST_STYLE = TableStyle([('GRID',(0,0),(-1,-1),1,(0,0,0))
                                        ,('BACKGROUND',(0,0),(-1,0),(.6,.6,.6))
                                        ,('VALIGN',(0,0),(-1,-1),'MIDDLE')
                                        ,('ALIGN',(0,0),(-1,-1),'CENTRE')
                                        ,('FACE',(0,0),(-1,-1),"Helvetica-Bold")
                                        ,('SIZE',(0,0),(-1,-1),8)])
    data = [["Matière","Établissement","Grade","Colleur"] + (["Mois"] if parMois else []) + ["{}è. ann.\n{}".format(annee,effectif) for annee,effectif in effectifs]]+[[""]*(4+parMois+len(effectifs)) for i in range(min(23,nbKolleurs))] # on créé un tableau de la bonne taille, rempli de chaînes vides
    ligneMat=ligneEtab=ligneGrade=ligneColleur=ligneMois=1
    nom_matiere = afficheur_noms()  # le décompte regroupe sur le nom en minuscules
    for matiere, listeEtabs, nbEtabs in listeDecompte:
        data[ligneMat][0]=nom_matiere(matiere)
        if nbEtabs>1:
            LIST_STYLE.add('SPAN',(0,ligneMat),(0,min(ligneMat+nbEtabs-1,23)))
        ligneMat+=nbEtabs
        for etablissement, listeGrades, nbGrades in listeEtabs:
            data[ligneEtab][1]=etablissement.title()
            if nbGrades>1:
                LIST_STYLE.add('SPAN',(1,ligneEtab),(1,min(ligneEtab+nbGrades-1,23)))
            ligneEtab+=nbGrades
            for grade, listeColleurs, nbColleurs in listeGrades:
                data[ligneGrade][2]=grade
                if nbColleurs>1:
                    LIST_STYLE.add('SPAN',(2,ligneGrade),(2,min(ligneGrade+nbColleurs-1,23)))
                ligneGrade+=nbColleurs
                if parMois:
                    for colleur, listeMois, nbMois in listeColleurs:
                        data[ligneColleur][3]=colleur
                        if nbMois>1:
                            LIST_STYLE.add('SPAN',(3,ligneColleur),(3,min(ligneColleur+nbMois-1,23)))
                        ligneColleur+=nbMois
                        for moi, decomptes in listeMois:
                            if moi < moisdebut:
                                LIST_STYLE.add('TEXTCOLOR',(4,ligneMois),(4+len(effectifs),ligneMois),(1,0,0))
                            data[ligneMois][4]=LISTE_MOIS_COURT[moi%12]
                            for i in range(len(effectifs)):
                                data[ligneMois][i+5]="{:.2f}h".format(decomptes[i]/60).replace('.',',')
                            ligneMois+=1
                            if ligneMois==24 and nbKolleurs>23: # si le tableau prend toute une page (et qu'il doit continuer), on termine la page et on recommence un autre tableau
                                t=Table(data,colWidths=[2*largeurcel,3*largeurcel,largeurcel,3*largeurcel,largeurcel]+[largeurcel]*len(effectifs),rowHeights=min((1+nbKolleurs),24)*[hauteurcel])
                                t.setStyle(LIST_STYLE)
                                w,h=t.wrapOn(pdf,0,0)
                                t.drawOn(pdf,(pdf.format[0]-w)/2,pdf.y-h-hauteurcel/2)
                                pdf.finDePage()
                                # on redémarre sur une nouvelle page
                                pdf.debutDePage()
                                LIST_STYLE = TableStyle([('GRID',(0,0),(-1,-1),1,(0,0,0))
                                                ,('BACKGROUND',(0,0),(-1,0),(.6,.6,.6))
                                                ,('VALIGN',(0,0),(-1,-1),'MIDDLE')
                                                ,('ALIGN',(0,0),(-1,-1),'CENTRE')
                                                ,('FACE',(0,0),(-1,-1),"Helvetica-Bold")
                                                ,('SIZE',(0,0),(-1,-1),8)])
                                nbKolleurs-=23
                                data = [["Matière","Établissement","Grade","Colleur","Mois"]+["{}è. ann.\n{}".format(annee,effectif) for annee,effectif in effectifs]]+[[""]*(5+len(effectifs)) for i in range(min(23,nbKolleurs))] # on créé un tableau de la bonne taille, rempli de chaînes vides
                                ligneEtab-=23
                                ligneGrade-=23
                                ligneMat-=23
                                ligneColleur-=23
                                ligneMois=1
                                if ligneMat>1:
                                    data[1][0]=nom_matiere(matiere)
                                    if ligneMat>2:
                                        LIST_STYLE.add('SPAN',(0,1),(0,min(ligneMat-1,23)))
                                    if ligneEtab>1:
                                        data[1][1]=etablissement.title()
                                        if ligneEtab>2:
                                            LIST_STYLE.add('SPAN',(1,1),(1,min(ligneEtab-1,23)))
                                        if ligneGrade>1:
                                            data[1][2]=grade
                                            if ligneGrade>2:
                                                LIST_STYLE.add('SPAN',(2,1),(2,min(ligneGrade-1,23)))
                                            if ligneColleur>1:
                                                data[1][3]= colleur
                                                if ligneColleur>2:
                                                    LIST_STYLE.add('SPAN',(3,1),(3,min(ligneColleur-1,23)))
                else:
                    for colleur, decomptes in listeColleurs:
                        data[ligneColleur][3]=colleur
                        for i in range(len(effectifs)):
                            data[ligneColleur][i+4]="{:.2f}h".format(decomptes[i]/60).replace('.',',')
                        ligneColleur+=1
                        if ligneColleur==24 and nbKolleurs>23: # si le tableau prend toute une page (et qu'il doit continuer), on termine la page et on recommence un autre tableau
                            t=Table(data,colWidths=[2*largeurcel,3*largeurcel,largeurcel,3*largeurcel]+[largeurcel]*len(effectifs),rowHeights=min((1+nbKolleurs),24)*[hauteurcel])
                            t.setStyle(LIST_STYLE)
                            w,h=t.wrapOn(pdf,0,0)
                            t.drawOn(pdf,(pdf.format[0]-w)/2,pdf.y-h-hauteurcel/2)
                            pdf.finDePage()
                            # on redémarre sur une nouvelle page
                            pdf.debutDePage()
                            LIST_STYLE = TableStyle([('GRID',(0,0),(-1,-1),1,(0,0,0))
                                            ,('BACKGROUND',(0,0),(-1,0),(.6,.6,.6))
                                            ,('VALIGN',(0,0),(-1,-1),'MIDDLE')
                                            ,('ALIGN',(0,0),(-1,-1),'CENTRE')
                                            ,('FACE',(0,0),(-1,-1),"Helvetica-Bold")
                                            ,('SIZE',(0,0),(-1,-1),8)])
                            nbKolleurs-=23
                            data = [["Matière","Établissement","Grade","Colleur"]+["{}è. ann.\n{}".format(annee,effectif) for annee,effectif in effectifs]]+[[""]*(4+len(effectifs)) for i in range(min(23,nbKolleurs))] # on créé un tableau de la bonne taille, rempli de chaînes vides
                            ligneEtab-=23
                            ligneGrade-=23
                            ligneMat-=23
                            ligneColleur=1
                            if ligneMat>1:
                                data[1][0]=nom_matiere(matiere)
                                if ligneMat>2:
                                    LIST_STYLE.add('SPAN',(0,1),(0,min(ligneMat-1,23)))
                                if ligneEtab>1:
                                    data[1][1]=etablissement.title()
                                    if ligneEtab>2:
                                        LIST_STYLE.add('SPAN',(1,1),(1,min(ligneEtab-1,23)))
                                    if ligneGrade>1:
                                        data[1][2]=grade
                                        if ligneGrade>2:
                                            LIST_STYLE.add('SPAN',(2,1),(2,min(ligneGrade-1,23)))
    t=Table(data,colWidths=[2*largeurcel,3*largeurcel,largeurcel,3*largeurcel]+[largeurcel]*(parMois+len(effectifs)),rowHeights=min((1+nbKolleurs),24)*[hauteurcel])
    t.setStyle(LIST_STYLE)
    w,h=t.wrapOn(pdf,0,0)
    t.drawOn(pdf,(pdf.format[0]-w)/2,pdf.y-h-hauteurcel/2)
    pdf.finDePage()
    pdf.save()
    fichier = pdf.buffer.getvalue()
    pdf.buffer.close()
    response.write(fichier)
    return response
