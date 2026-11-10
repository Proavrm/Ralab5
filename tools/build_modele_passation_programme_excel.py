# tools/build_modele_passation_programme_excel.py
"""Build the RaLab5 passation workbook used to fill data and report it later."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.page import PageMargins

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Modele_Passation_Programme_RaLab5.xlsx"

NAVY = "003170"
NAVY_SOFT = "E8EEF6"
YELLOW = "FFF4CC"
GRAY = "F3F4F6"
AMBER = "FEF3C7"
WHITE = "FFFFFF"
LINE = "D0D7E2"
MUTED = "64748B"
TEXT = "172033"

thin = Border(
    left=Side(style="thin", color=LINE),
    right=Side(style="thin", color=LINE),
    top=Side(style="thin", color=LINE),
    bottom=Side(style="thin", color=LINE),
)
fill_navy = PatternFill("solid", fgColor=NAVY)
fill_soft = PatternFill("solid", fgColor=NAVY_SOFT)
fill_input = PatternFill("solid", fgColor=YELLOW)
fill_gray = PatternFill("solid", fgColor=GRAY)
fill_amber = PatternFill("solid", fgColor=AMBER)
fill_white = PatternFill("solid", fgColor=WHITE)
font_title = Font(name="Calibri", size=16, bold=True, color=WHITE)
font_sub = Font(name="Calibri", size=10, color="E2E8F0")
font_header = Font(name="Calibri", size=10, bold=True, color=WHITE)
font_label = Font(name="Calibri", size=11, color=TEXT)
font_key = Font(name="Calibri", size=9, color=MUTED)
font_input = Font(name="Calibri", size=11, color=TEXT)
font_hint = Font(name="Calibri", size=9, italic=True, color=MUTED)
font_small = Font(name="Calibri", size=10, color=TEXT)
center = Alignment(horizontal="center", vertical="center", wrap_text=True)
left_mid = Alignment(horizontal="left", vertical="center", wrap_text=True)
left_top = Alignment(horizontal="left", vertical="top", wrap_text=True)

SOURCES = [
    "Bureau d'études",
    "Cellule AO",
    "Agence travaux",
    "Réunion chantier",
    "Transmission interne",
    "Autre",
]
OPERATIONS = [
    "Terrassement",
    "Géotechnique",
    "Route",
    "Béton",
    "Ouvrage",
    "Multimétiers",
    "Autre",
]
PHASES = [
    "AO gagné",
    "Préparation",
    "Démarrage chantier",
    "Exécution",
    "Phase complémentaire",
]
PRIORITIES = ["Basse", "Normale", "Haute", "Critique"]
ACTION_STATUS = ["À lancer", "En cours", "Bloquée", "Terminée"]
NEED_STATUS = ["À confirmer", "Requis", "Optionnel", "Hors périmètre", "Annulé"]
OUI_NON = ["Oui", "Non"]
DOCUMENTS = [
    ("CCTP", ""),
    ("Plans", ""),
    ("Plan de situation", "Obligatoire dans RaLab. Déposer le fichier plus tard sur cette ligne."),
    ("Itinéraire", "Dans RaLab, cette ligne est créée avec le plan de situation."),
    ("Planning travaux", ""),
    ("Mémoire technique", ""),
    ("Programme essais", ""),
    ("Études existantes", ""),
    ("Rapports géotechniques", ""),
    ("CR de passation", ""),
    ("Variantes", ""),
    ("Documents marché", ""),
]
DOCUMENT_TYPES = [name for name, _note in DOCUMENTS] + ["Autre"]
PRESTATIONS = [
    ("Intervention terrain", "INTERVENTION_TERRAIN", "TERRAIN"),
    ("Essais terrain", "ESSAIS_TERRAIN", "TERRAIN"),
    ("Prélèvements / échantillons", "PRELEVEMENTS_ECHANTILLONS", "PRELEVEMENTS"),
    ("Essais laboratoire", "ESSAIS_LABO", "LABORATOIRE"),
    ("Étude technique", "ETUDE_TECHNIQUE", "ETUDE"),
    ("Mission G3", "MISSION_G3", "G3"),
    ("Essais externes", "ESSAIS_EXTERNES", "EXTERNE"),
    ("Équipements spécifiques", "EQUIPEMENTS_SPECIFIQUES", "MOYENS"),
    ("Ressources humaines", "RESSOURCES_HUMAINES", "RESSOURCES"),
]


def apply_page(ws, landscape=False):
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.page_setup.horizontalCentered = True
    ws.page_margins = PageMargins(left=0.5, right=0.5, top=0.6, bottom=0.6, header=0.25, footer=0.25)
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 110
    ws.sheet_properties.tabColor = NAVY


def paint_banner(ws, last_col, title, subtitle):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col)
    c1 = ws.cell(1, 1, title)
    c1.font = font_title
    c1.fill = fill_navy
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    c2 = ws.cell(2, 1, subtitle)
    c2.font = font_sub
    c2.fill = fill_navy
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    for col in range(1, last_col + 1):
        ws.cell(1, col).fill = fill_navy
        ws.cell(2, col).fill = fill_navy
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 32
    ws.row_dimensions[3].height = 8
    ws.freeze_panes = "A5"
    ws.print_title_rows = "1:4"
    ws.sheet_view.view = "normal"


def style_header_row(ws, row, last_col):
    ws.row_dimensions[row].height = 22
    for col in range(1, last_col + 1):
        cell = ws.cell(row, col)
        cell.font = font_header
        cell.fill = fill_navy
        cell.alignment = center
        cell.border = thin


def style_key_row(ws, row, last_col):
    ws.row_dimensions[row].height = 18
    for col in range(1, last_col + 1):
        cell = ws.cell(row, col)
        cell.font = font_key
        cell.fill = fill_gray
        cell.alignment = center
        cell.border = thin


def input_cell(cell, value=None, align=None):
    if value is not None:
        cell.value = value
    cell.font = font_input
    cell.fill = fill_input
    cell.alignment = align or left_mid
    cell.border = thin


def gray_cell(cell, value=None):
    if value is not None:
        cell.value = value
    cell.font = font_key
    cell.fill = fill_gray
    cell.alignment = left_mid
    cell.border = thin


def label_cell(cell, value):
    cell.value = value
    cell.font = font_label
    cell.fill = fill_white
    cell.alignment = left_mid
    cell.border = thin


def add_list_validation(ws, formula, cells, title):
    dv = DataValidation(
        type="list",
        formula1=formula,
        allow_blank=True,
        showDropDown=False,
        showErrorMessage=True,
        showInputMessage=True,
    )
    dv.error = "Choisissez une valeur de la liste."
    dv.errorTitle = title
    dv.prompt = "Liste identique à RaLab5."
    dv.promptTitle = title
    dv.add(cells)
    ws.add_data_validation(dv)


def build_listes(wb):
    ws = wb.create_sheet("_Listes")
    columns = {
        1: ("source", SOURCES),
        2: ("operation_type", OPERATIONS),
        3: ("phase_operation", PHASES),
        4: ("priorite", PRIORITIES),
        5: ("statut_action", ACTION_STATUS),
        6: ("request_status", NEED_STATUS),
        7: ("oui_non", OUI_NON),
        8: ("document_type", DOCUMENT_TYPES),
    }
    for col, (name, values) in columns.items():
        ws.cell(1, col, name)
        for i, value in enumerate(values, start=2):
            ws.cell(i, col, value)
        ref = f"_Listes!${get_column_letter(col)}$2:${get_column_letter(col)}${1 + len(values)}"
        wb.defined_names.add(DefinedName(name, attr_text=ref))

    ws.cell(1, 10, "need_label")
    ws.cell(1, 11, "need_code")
    ws.cell(1, 12, "domain_code")
    for i, (label, code, domain) in enumerate(PRESTATIONS, start=2):
        ws.cell(i, 10, label)
        ws.cell(i, 11, code)
        ws.cell(i, 12, domain)
    last = 1 + len(PRESTATIONS)
    wb.defined_names.add(DefinedName("prestation", attr_text=f"_Listes!$J$2:$J${last}"))
    wb.defined_names.add(DefinedName("prestation_table", attr_text=f"_Listes!$J$2:$L${last}"))
    ws.sheet_state = "veryHidden"


def build_mode_emploi(wb):
    ws = wb.create_sheet("Mode_emploi", 0)
    apply_page(ws, landscape=False)
    ws.sheet_properties.tabColor = "64748B"
    paint_banner(
        ws,
        2,
        "Modèle de passation RaLab5",
        "À remplir pendant la réunion, puis à reporter dans RaLab. Les cellules jaunes sont les champs du programme.",
    )
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 110
    rows = [
        ("Pour quoi", "Une feuille par bloc de la fiche Passation : A Identité, B Contexte, C Documents, D Vigilance, E Prestations RST, F Actions, G Synthèse."),
        ("Une passation", "Dupliquez ce fichier pour chaque réunion. Nom suggéré : Passation_Chantier_AAAA-MM-JJ.xlsx"),
        ("Où écrire", "Uniquement les cellules jaunes. Le gris est le nom du champ dans RaLab5 : ne pas le modifier, il sert au report."),
        ("Listes", "Les menus déroulants reprennent les valeurs du programme (origine, type d'opération, phase, priorité, statut, prestations, documents)."),
        ("Affaire", "La référence d'affaire sert à retrouver l'affaire dans RaLab. Si l'affaire n'existe pas encore, créez-la d'abord, puis reportez la passation."),
        ("Documents", "Le plan de situation est obligatoire. Notez le fichier local dans « Fichier local ». Le dépôt du fichier se fait plus tard dans RaLab, sur la colonne Version."),
        ("Prestations", "Les neuf familles du programme sont déjà listées. Remplissez la description seulement pour celles qui sont utiles. Une ligne sans description ne sera pas reprise."),
        ("Actions", "Une ligne compte seulement si la colonne Action est remplie."),
        ("Impression", "La fiche papier à emmener en réunion est l'autre classeur : Fiche de passation, dans Modele_Passation_RaLab5.xlsx."),
        ("Report", "Ce classeur ne se charge pas tout seul dans RaLab. Le report se fera ensuite, champ par champ, grâce à la colonne « Champ programme »."),
    ]
    style_header_row(ws, 4, 2)
    ws.cell(4, 1, "Point")
    ws.cell(4, 2, "Consigne")
    for i, (title, text) in enumerate(rows):
        row = 5 + i
        label_cell(ws.cell(row, 1), title)
        ws.cell(row, 1).font = Font(name="Calibri", size=11, bold=True, color=NAVY)
        ws.cell(row, 1).fill = fill_soft
        input_cell(ws.cell(row, 2), text, left_top)
        ws.cell(row, 2).fill = fill_white
        ws.row_dimensions[row].height = 36
    legend_row = 16
    ws.row_dimensions[legend_row].height = 22
    ws.cell(legend_row, 1, "Jaune = à remplir").fill = fill_input
    ws.cell(legend_row, 1).font = font_small
    ws.cell(legend_row, 1).border = thin
    ws.cell(legend_row, 2, "Gris = champ technique RaLab5, à ne pas modifier. Ambre = pièce obligatoire.").fill = fill_gray
    ws.cell(legend_row, 2).font = font_small
    ws.cell(legend_row, 2).border = thin
    ws.row_dimensions[17].height = 22
    ws.merge_cells("A17:B17")
    note = ws.cell(17, 1, "Langue des libellés : français, comme l'écran Passation. Les noms de champs restent ceux du programme.")
    note.font = font_hint
    note.alignment = left_mid
    ws.freeze_panes = "A5"
    ws.print_area = "A1:B17"
    ws.sheet_view.showGridLines = False


def build_form(wb, name, title, subtitle, fields, tab):
    ws = wb.create_sheet(name)
    apply_page(ws, landscape=False)
    ws.sheet_properties.tabColor = tab
    last_col = 4
    paint_banner(ws, last_col, title, subtitle)
    headers = ["Libellé", "Champ programme", "Valeur", "Indication"]
    for col, header in enumerate(headers, start=1):
        ws.cell(4, col, header)
    style_header_row(ws, 4, last_col)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["C"].width = 62
    ws.column_dimensions["D"].width = 46
    for i, field in enumerate(fields):
        row = 5 + i
        label_cell(ws.cell(row, 1), field["label"])
        gray_cell(ws.cell(row, 2), field["key"])
        value = field.get("value", "")
        cell = ws.cell(row, 3, value if value != "" else None)
        input_cell(cell, align=left_top if field.get("tall") else left_mid)
        if field.get("format"):
            cell.number_format = field["format"]
        hint = ws.cell(row, 4, field.get("hint", ""))
        hint.font = font_hint
        hint.alignment = left_mid
        hint.border = thin
        hint.fill = fill_amber if field.get("required") else fill_white
        ws.row_dimensions[row].height = field.get("height", 22)
        if field.get("list"):
            add_list_validation(ws, f"={field['list']}", f"C{row}", field["label"])
    ws.print_area = f"A1:D{4 + len(fields)}"
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = None
    return ws


def build_documents(wb):
    ws = wb.create_sheet("C_Documents")
    apply_page(ws, landscape=True)
    ws.sheet_properties.tabColor = "0F766E"
    headers = ["Document", "Reçu", "Version", "Date réception", "Commentaire", "Fichier local", "Indication"]
    keys = ["document_type", "is_received", "version", "document_date", "comment", "", ""]
    paint_banner(
        ws,
        len(headers),
        "C — Documents reçus / attendus",
        "Pièces nécessaires pour le lancement. Le plan de situation est obligatoire. Le fichier lui-même sera déposé plus tard dans RaLab.",
    )
    for col, header in enumerate(headers, start=1):
        ws.cell(4, col, header)
        ws.cell(5, col, keys[col - 1])
    style_header_row(ws, 4, len(headers))
    style_key_row(ws, 5, len(headers))
    widths = [28, 12, 22, 18, 36, 42, 42]
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    extra = 4
    total = len(DOCUMENTS) + extra
    first = 6
    for i in range(total):
        row = first + i
        ws.row_dimensions[row].height = 28
        if i < len(DOCUMENTS):
            name, note = DOCUMENTS[i]
            input_cell(ws.cell(row, 1), name)
            input_cell(ws.cell(row, 2), "Non", center)
            for col in (3, 5, 6):
                input_cell(ws.cell(row, col))
            date_cell = ws.cell(row, 4)
            input_cell(date_cell)
            date_cell.number_format = "YYYY-MM-DD"
            hint = ws.cell(row, 7, note)
            hint.font = font_hint
            hint.alignment = left_mid
            hint.border = thin
            if name == "Plan de situation":
                for col in range(1, 8):
                    if col != 7:
                        ws.cell(row, col).fill = fill_amber
                hint.fill = fill_amber
            else:
                hint.fill = fill_white
        else:
            for col in range(1, 7):
                input_cell(ws.cell(row, col), align=center if col in (2, 4) else left_mid)
            ws.cell(row, 4).number_format = "YYYY-MM-DD"
            hint = ws.cell(row, 7, "Ligne libre. Choisir le type, ou Autre.")
            hint.font = font_hint
            hint.alignment = left_mid
            hint.border = thin
    last = first + total - 1
    add_list_validation(ws, "=document_type", f"A{first}:A{last}", "Document")
    add_list_validation(ws, "=oui_non", f"B{first}:B{last}", "Reçu")
    ws.freeze_panes = "A6"
    ws.print_area = f"A1:G{last}"
    ws.auto_filter.ref = None


def build_prestations(wb):
    ws = wb.create_sheet("E_Prestations")
    apply_page(ws, landscape=True)
    ws.sheet_properties.tabColor = "3B6D11"
    headers = [
        "Famille",
        "Libellé affiché",
        "Code",
        "Domaine",
        "Description / résultat attendu",
        "Volume estimé",
        "Statut",
        "Préparer une demande",
        "Notes passation",
    ]
    keys = [
        "need_label",
        "need_label_override",
        "need_code",
        "domain_code",
        "description",
        "quantity",
        "request_status",
        "create_demande",
        "notes",
    ]
    paint_banner(
        ws,
        len(headers),
        "E — Prestations RST à prévoir",
        "Cadrage seulement. Le détail technique et l'affectation se feront dans Préparation. Une ligne sans description ne sera pas reprise.",
    )
    for col, header in enumerate(headers, start=1):
        ws.cell(4, col, header)
        ws.cell(5, col, keys[col - 1])
    style_header_row(ws, 4, len(headers))
    style_key_row(ws, 5, len(headers))
    widths = [32, 32, 30, 16, 46, 18, 18, 22, 32]
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    extra = 4
    total = len(PRESTATIONS) + extra
    first = 6
    for i in range(total):
        row = first + i
        ws.row_dimensions[row].height = 36
        if i < len(PRESTATIONS):
            label, _code, _domain = PRESTATIONS[i]
            input_cell(ws.cell(row, 1), label)
            input_cell(ws.cell(row, 7), "À confirmer", center)
            input_cell(ws.cell(row, 8), "Oui", center)
        else:
            input_cell(ws.cell(row, 1))
            input_cell(ws.cell(row, 7), align=center)
            input_cell(ws.cell(row, 8), align=center)
        input_cell(ws.cell(row, 2))
        code = ws.cell(row, 3, f'=IF(A{row}="","",IFERROR(VLOOKUP(A{row},prestation_table,2,FALSE),""))')
        domain = ws.cell(row, 4, f'=IF(A{row}="","",IFERROR(VLOOKUP(A{row},prestation_table,3,FALSE),""))')
        gray_cell(code)
        gray_cell(domain)
        code.alignment = center
        domain.alignment = center
        for col in (5, 6, 9):
            input_cell(ws.cell(row, col), align=left_top if col in (5, 9) else left_mid)
    last = first + total - 1
    add_list_validation(ws, "=prestation", f"A{first}:A{last}", "Prestation")
    add_list_validation(ws, "=request_status", f"G{first}:G{last}", "Statut")
    add_list_validation(ws, "=oui_non", f"H{first}:H{last}", "Demande")
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = None
    ws.print_area = f"A1:I{last}"


def build_actions(wb):
    ws = wb.create_sheet("F_Actions")
    apply_page(ws, landscape=True)
    ws.sheet_properties.tabColor = "B45309"
    headers = ["Action", "Responsable", "Échéance", "Priorité", "Statut", "Commentaire"]
    keys = ["action_label", "responsable", "echeance", "priorite", "statut", "commentaire"]
    paint_banner(
        ws,
        len(headers),
        "F — Actions à lancer",
        "Plan d'actions opérationnel. Une ligne est reprise seulement si Action est remplie.",
    )
    for col, header in enumerate(headers, start=1):
        ws.cell(4, col, header)
        ws.cell(5, col, keys[col - 1])
    style_header_row(ws, 4, len(headers))
    style_key_row(ws, 5, len(headers))
    widths = [42, 24, 16, 14, 16, 42]
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    first = 6
    total = 18
    for i in range(total):
        row = first + i
        ws.row_dimensions[row].height = 24
        for col in range(1, 7):
            input_cell(ws.cell(row, col), align=center if col in (3, 4, 5) else left_mid)
        ws.cell(row, 3).number_format = "YYYY-MM-DD"
    last = first + total - 1
    add_list_validation(ws, "=priorite", f"D{first}:D{last}", "Priorité")
    add_list_validation(ws, "=statut_action", f"E{first}:E{last}", "Statut")
    ws.freeze_panes = "A6"
    ws.print_area = f"A1:F{last}"
    ws.auto_filter.ref = None


def main():
    wb = Workbook()
    default = wb.active
    wb.remove(default)
    build_listes(wb)
    build_mode_emploi(wb)
    build_form(
        wb,
        "A_Identite",
        "A — Identité",
        "Rattachement affaire et informations de cadrage. Cellules jaunes uniquement.",
        [
            {"label": "Référence affaire", "key": "affaire_reference", "required": True, "hint": "Texte de la liste « Affaire liée » dans RaLab (référence — chantier). Sert à retrouver l'affaire à l'import.", "height": 32},
            {"label": "Date de passation", "key": "date_passation", "format": "YYYY-MM-DD", "hint": "Date de la réunion."},
            {"label": "Date prévue début travaux", "key": "date_debut_travaux_prevue", "format": "YYYY-MM-DD", "hint": "Si elle est déjà sur l'affaire, RaLab la montre en lecture seule."},
            {"label": "N° étude", "key": "numero_etude", "hint": ""},
            {"label": "N° affaire NGE", "key": "numero_affaire_nge", "hint": ""},
            {"label": "Chantier", "key": "chantier", "hint": ""},
            {"label": "Adresse ouvrage", "key": "adresse_ouvrage", "tall": True, "height": 36, "hint": "Champ de l'affaire, partagé. Rue et numéro."},
            {"label": "Site (commune / CP)", "key": "site", "hint": "Champ de l'affaire. Avec l'adresse, sert au plan de situation."},
            {"label": "Client", "key": "client", "hint": "Peut différer du maître d'ouvrage."},
            {"label": "Maître d'ouvrage", "key": "maitre_ouvrage", "hint": ""},
            {"label": "Maître d'œuvre", "key": "maitre_oeuvre", "hint": ""},
            {"label": "Entreprise responsable", "key": "entreprise_responsable", "hint": ""},
            {"label": "Agence", "key": "agence", "hint": ""},
            {"label": "Responsable / pilote", "key": "responsable", "hint": "Champ historique de la fiche actuelle."},
        ],
        "1D4ED8",
    )
    build_form(
        wb,
        "B_Contexte",
        "B — Contexte & origine",
        "Source, type d'opération et contexte marché.",
        [
            {"label": "Origine de la passation", "key": "source", "list": "source", "hint": ""},
            {"label": "Type d'opération", "key": "operation_type", "list": "operation_type", "hint": ""},
            {"label": "Phase chantier", "key": "phase_operation", "list": "phase_operation", "hint": ""},
            {"label": "Interlocuteurs principaux", "key": "interlocuteurs_principaux", "tall": True, "height": 72, "hint": "Texte libre, comme à l'écran."},
            {"label": "Description générale", "key": "description_generale", "tall": True, "height": 96, "hint": ""},
            {"label": "Contexte marché", "key": "contexte_marche", "tall": True, "height": 72, "hint": ""},
        ],
        "1D4ED8",
    )
    build_documents(wb)
    build_form(
        wb,
        "D_Vigilance",
        "D — Points de vigilance / contraintes",
        "Risques et points de suivi.",
        [
            {"label": "Points de vigilance", "key": "points_sensibles", "tall": True, "height": 180, "hint": "Texte libre."},
        ],
        "B45309",
    )
    build_prestations(wb)
    build_actions(wb)
    build_form(
        wb,
        "G_Synthese",
        "G — Synthèse & notes",
        "Conclusion et éléments complémentaires.",
        [
            {"label": "Synthèse", "key": "synthese", "tall": True, "height": 220, "hint": ""},
            {"label": "Notes complémentaires", "key": "notes", "tall": True, "height": 90, "hint": ""},
        ],
        "334155",
    )
    order = [
        "Mode_emploi",
        "A_Identite",
        "B_Contexte",
        "C_Documents",
        "D_Vigilance",
        "E_Prestations",
        "F_Actions",
        "G_Synthese",
        "_Listes",
    ]
    for index, name in enumerate(order):
        wb.move_sheet(name, offset=index - wb.sheetnames.index(name))
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True
    wb.properties.title = "Modèle de passation RaLab5"
    wb.properties.creator = "RaLab5"
    wb.properties.subject = "Saisie de passation alignée sur l'écran RaLab5"
    wb.active = wb["A_Identite"]
    wb.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
