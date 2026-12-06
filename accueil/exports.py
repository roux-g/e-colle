"""Exports de tableaux en CSV et en Excel (.xlsx), lisibles tels quels par Excel et LibreOffice.

CSV « à la française » : Excel ouvre un CSV avec les réglages régionaux du poste, sans rien
demander. Pour un poste réglé en français, il faut :
- l'encodage UTF-8 **avec BOM** (sans lui, Excel lit le fichier en Windows-1252 : « Zoë » devient
  « ZoÃ« ») ;
- le point-virgule comme séparateur (la virgule met toute la ligne dans la première colonne) ;
- la virgule décimale (« 12.5 » serait lu comme du texte, voire comme une date : 14.8 → 14 août).
Le fichier Excel, lui, contient de vrais nombres et ne dépend d'aucun réglage : c'est le format
recommandé pour retravailler les données.

Dans les deux cas, un texte qui commence par =, +, -, @ n'est jamais interprété comme une formule.
"""
import csv
import re
from io import BytesIO, StringIO

from django.http import HttpResponse
from django.utils.http import content_disposition_header
from unidecode import unidecode

TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_DEBUT_DE_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def nom_de_fichier(*morceaux, extension):
    """« resultats_MPSI_mathematiques_S1-S30.csv » : morceaux non vides, sans accents ni caractères
    interdits dans un nom de fichier (/, *, guillemets…)."""
    propres = []
    for morceau in morceaux:
        texte = re.sub(r"[^A-Za-z0-9-]+", "-", unidecode(str(morceau))).strip("-")
        if texte:
            propres.append(texte)
    return "{}.{}".format("_".join(propres) or "export", extension)


def _piece_jointe(contenu, type_, nom):
    reponse = HttpResponse(contenu, content_type=type_)
    reponse["Content-Disposition"] = content_disposition_header(True, nom)
    return reponse


def texte_cellule(valeur):
    """Texte d'une cellule, neutralisé s'il ressemble à une formule (apostrophe en tête, que les
    tableurs n'affichent pas)."""
    texte = str(valeur)
    return "'" + texte if texte.startswith(_DEBUT_DE_FORMULE) else texte


def _cellule_csv(valeur):
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        return "oui" if valeur else "non"
    if isinstance(valeur, int):
        return str(valeur)
    if isinstance(valeur, float):
        return "{:.2f}".format(valeur).replace(".", ",")
    return texte_cellule(" ".join(str(valeur).split()))


def contenu_csv(entetes, lignes):
    """Contenu d'un fichier CSV (octets) : UTF-8 avec BOM, « ; », virgule décimale. Valeurs :
    None (case vide), entier, nombre à virgule (arrondi à deux décimales) ou texte (sur une
    seule ligne, neutralisé s'il ressemble à une formule)."""
    tampon = StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow([_cellule_csv(v) for v in entetes])
    for ligne in lignes:
        ecrivain.writerow([_cellule_csv(v) for v in ligne])
    return tampon.getvalue().encode("utf-8-sig")


def reponse_csv(nom, entetes, lignes):
    """Fichier CSV (voir contenu_csv) en pièce jointe, sous le nom `nom`."""
    return _piece_jointe(contenu_csv(entetes, lignes), "text/csv; charset=utf-8", nom)


def lire_csv(fichier):
    """Lignes (listes de textes) d'un fichier CSV déposé, quel que soit le tableur qui l'a
    enregistré : UTF-8 avec ou sans BOM, sinon Windows-1252 (« CSV » d'Excel en français) ;
    séparateur « ; » ou « , », deviné d'après la première ligne. Les exports d'e-colle utilisent
    « ; » depuis la version 3 ; les fichiers plus anciens utilisaient « , »."""
    octets = fichier.read()
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252", errors="replace")
    premiere = texte.split("\n", 1)[0]
    separateur = ";" if premiere.count(";") > premiere.count(",") else ","
    return list(csv.reader(StringIO(texte, newline=""), delimiter=separateur))


def lire_tableau(fichier, garder_vides=False):
    """Lignes (listes de textes) d'un fichier déposé : classeur Excel (.xlsx, première feuille ;
    dates écrites jj/mm/aaaa, nombres entiers sans « ,0 ») ou fichier CSV (`lire_csv`). Les lignes
    entièrement vides sont retirées, sauf avec `garder_vides` (elles séparent alors des blocs, comme
    les groupes de l'import des groupes de colle)."""
    debut = fichier.read(4)
    fichier.seek(0)
    if debut == b"PK":  # archive zip : classeur .xlsx
        from datetime import date, datetime
        from openpyxl import load_workbook
        classeur = load_workbook(fichier, read_only=True, data_only=True)
        lignes = []
        for valeurs in classeur.worksheets[0].iter_rows(values_only=True):
            ligne = []
            for valeur in valeurs:
                if valeur is None:
                    valeur = ""
                elif isinstance(valeur, (datetime, date)):
                    valeur = valeur.strftime("%d/%m/%Y")
                elif isinstance(valeur, float) and valeur.is_integer():
                    valeur = str(int(valeur))
                ligne.append(str(valeur).strip())
            lignes.append(ligne)
        classeur.close()
    else:
        lignes = [[valeur.strip() for valeur in ligne] for ligne in lire_csv(fichier)]
    if garder_vides:
        return lignes
    return [ligne for ligne in lignes if any(ligne)]


def _titre_feuille(texte):
    # 31 caractères au plus, sans : \ / ? * [ ]
    return re.sub(r"[:\\/?*\[\]]", " ", texte).strip()[:31] or "Feuille1"


def reponse_xlsx(nom, entetes, lignes, feuille="Feuille1", titre="", colonnes_fixes=0, formats=None,
                 fusions=None, gras=None):
    """Fichier Excel en pièce jointe : en-tête en gras avec filtres, figé avec les `colonnes_fixes`
    premières colonnes, largeurs ajustées. `formats` : {indice de colonne: format de nombre}
    (par exemple « 0.00 » ; Excel l'affiche avec la virgule sur un poste français).
    `fusions` : cases fusionnées verticalement, (ligne, colonne, nombre de lignes), indices à partir
    de 0 dans `lignes` (seule la valeur de la première case est gardée) ; `gras` : indices des
    lignes à écrire en gras (totaux)."""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    classeur = Workbook()
    page = classeur.active
    page.title = _titre_feuille(feuille)
    if titre:
        classeur.properties.title = titre
    formats = formats or {}
    largeurs = [len(str(e)) for e in entetes]
    for j, entete in enumerate(entetes, start=1):
        cellule = page.cell(row=1, column=j, value=str(entete))
        cellule.data_type = "s"
        cellule.font = Font(bold=True)
        cellule.fill = PatternFill("solid", fgColor="EEF1F8")
        cellule.alignment = Alignment(horizontal="center")
    for i, ligne in enumerate(lignes, start=2):
        for j, valeur in enumerate(ligne, start=1):
            if valeur is None:
                continue
            if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
                cellule = page.cell(row=i, column=j, value=valeur)
                if j - 1 in formats:
                    cellule.number_format = formats[j - 1]
                texte = "{:.2f}".format(valeur) if isinstance(valeur, float) else str(valeur)
            else:
                texte = ILLEGAL_CHARACTERS_RE.sub("", " ".join(str(valeur).split()))
                cellule = page.cell(row=i, column=j, value=texte)
                cellule.data_type = "s"  # jamais une formule, même si le texte commence par =
            if j > colonnes_fixes:
                cellule.alignment = Alignment(horizontal="center")
            largeurs[j - 1] = max(largeurs[j - 1], len(texte))
    for i in gras or ():
        for cellule in page[i + 2]:
            cellule.font = Font(bold=True)
    for ligne, colonne, nombre in fusions or ():
        if nombre > 1:
            page.merge_cells(start_row=ligne + 2, start_column=colonne + 1, end_row=ligne + 1 + nombre, end_column=colonne + 1)
            page.cell(row=ligne + 2, column=colonne + 1).alignment = Alignment(
                horizontal="left" if colonne < colonnes_fixes else "center", vertical="center")
    for j, largeur in enumerate(largeurs, start=1):
        page.column_dimensions[get_column_letter(j)].width = min(max(largeur + 2, 6), 40)
    page.freeze_panes = page.cell(row=2, column=colonnes_fixes + 1)
    if entetes:
        page.auto_filter.ref = "A1:{}{}".format(get_column_letter(len(entetes)), len(lignes) + 1)
    tampon = BytesIO()
    classeur.save(tampon)
    return _piece_jointe(tampon.getvalue(), TYPE_XLSX, nom)
