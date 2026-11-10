# tools/build_modele_passation_excel.py
"""Build a printable A4 passation form aligned with the RaLab5 screen."""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.pagebreak import Break
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Modele_Passation_RaLab5.xlsx"

NAVY = "003170"
INK = "1E293B"
MUTED = "64748B"
LINE = "94A3B8"
HAIR = "E2E8F0"
AMBER = "FFF7ED"
SOFT = "F8FAFC"
WHITE = "FFFFFF"
PAGE_BUDGET = 700

thin = Side(style="thin", color=LINE)
thick = Side(style="medium", color=NAVY)
hair = Side(style="hair", color="CBD5E1")
none = Side(style=None)

font_title = Font(name="Calibri", size=22, bold=True, color=NAVY)
font_intro = Font(name="Calibri", size=10, italic=True, color=MUTED)
font_section = Font(name="Calibri", size=13, bold=True, color=NAVY)
font_label = Font(name="Calibri", size=10, bold=True, color=INK)
font_hint = Font(name="Calibri", size=9, italic=True, color=MUTED)
font_check = Font(name="Calibri", size=12, color=INK)
font_small = Font(name="Calibri", size=9, color=INK)
font_table = Font(name="Calibri", size=10, bold=True, color=NAVY)
font_doc = Font(name="Calibri", size=11, color=INK)
font_box = Font(name="Calibri", size=16, color=INK)
font_guide = Font(name="Calibri", size=11, color="CBD5E1")
font_family = Font(name="Calibri", size=11, bold=True, color=INK)
font_suite = Font(name="Calibri", size=10, bold=True, color=NAVY)

fill_soft = PatternFill("solid", fgColor=SOFT)
fill_amber = PatternFill("solid", fgColor=AMBER)
fill_white = PatternFill("solid", fgColor=WHITE)
fill_head = PatternFill("solid", fgColor="E8EEF6")

left = Alignment(horizontal="left", vertical="center", wrap_text=True)
left_top = Alignment(horizontal="left", vertical="top", wrap_text=True)
center = Alignment(horizontal="center", vertical="center", wrap_text=True)

DOCUMENTS = [
    ("CCTP", False),
    ("Plans", False),
    ("Plan de situation  — obligatoire", True),
    ("Itinéraire", False),
    ("Planning travaux", False),
    ("Mémoire technique", False),
    ("Programme essais", False),
    ("Études existantes", False),
    ("Rapports géotechniques", False),
    ("CR de passation", False),
    ("Variantes", False),
    ("Documents marché", False),
    ("Autre", False),
    ("Autre", False),
]

PRESTATIONS = [
    "Intervention terrain",
    "Essais terrain",
    "Prélèvements / échantillons",
    "Essais laboratoire",
    "Étude technique",
    "Mission G3",
    "Essais externes",
    "Équipements spécifiques",
    "Ressources humaines",
]


class Form:
    def __init__(self, ws):
        self.ws = ws
        self.row = 1
        self.page_h = 0
        self.pages = []

    def add(self, height, painter):
        painter(self.row)
        self.ws.row_dimensions[self.row].height = height
        self.page_h += height
        self.row += 1

    def gap(self, height=8):
        row = self.row

        def painter(r):
            return r

        self.add(height, painter)
        return row

    def page_break(self):
        last = self.row - 1
        self.ws.row_breaks.append(Break(id=last, man=True, max=16383))
        self.pages.append(self.page_h)
        self.page_h = 0


def box(left_side=None, right_side=None, top_side=None, bottom_side=None):
    return Border(
        left=left_side or none,
        right=right_side or none,
        top=top_side or none,
        bottom=bottom_side or none,
    )


def paint_range(ws, row, c1, c2, value=None, font=None, fill=None, align=None, border=None):
    ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
    for col in range(c1, c2 + 1):
        cell = ws.cell(row, col)
        if fill is not None:
            cell.fill = fill
        if border is not None:
            cell.border = border
        if align is not None:
            cell.alignment = align
    cell = ws.cell(row, c1)
    if value is not None:
        cell.value = value
    if font is not None:
        cell.font = font
    return cell


def section(form, text):
    def painter(row):
        paint_range(
            form.ws,
            row,
            1,
            12,
            text,
            font_section,
            fill_soft,
            Alignment(horizontal="left", vertical="center", indent=1),
            box(bottom_side=thick),
        )

    form.add(24, painter)


def suite(form):
    def painter(row):
        paint_range(
            form.ws,
            row,
            1,
            7,
            "FICHE DE PASSATION  —  suite",
            font_suite,
            fill_white,
            left,
            box(bottom_side=thick),
        )
        paint_range(
            form.ws,
            row,
            8,
            12,
            "Chantier :",
            font_label,
            fill_white,
            left,
            box(bottom_side=thin),
        )

    form.add(20, painter)


def write_line(form, c1, c2, value=None, font=None, height=22):
    def painter(row, c1=c1, c2=c2, value=value, font=font):
        paint_range(form.ws, row, c1, c2, value, font or font_guide, fill_white, left, box(bottom_side=thin))

    form.add(height, painter)


def label(form, c1, c2, text, height=22):
    def painter(row, c1=c1, c2=c2, text=text):
        paint_range(form.ws, row, c1, c2, text, font_label, fill_white, left)

    form.add(height, painter)


def pair(form, left_label, right_label, height=24):
    def painter(row):
        paint_range(form.ws, row, 1, 3, left_label, font_label, fill_white, left)
        paint_range(form.ws, row, 4, 6, None, font_guide, fill_white, left, box(bottom_side=thin))
        paint_range(form.ws, row, 7, 9, right_label, font_label, fill_white, left)
        paint_range(form.ws, row, 10, 12, None, font_guide, fill_white, left, box(bottom_side=thin))

    form.add(height, painter)


def full(form, text, height=24, lines=1):
    def painter(row):
        paint_range(form.ws, row, 1, 3, text, font_label, fill_white, left)
        paint_range(form.ws, row, 4, 12, None, font_guide, fill_white, left, box(bottom_side=thin))

    for _ in range(lines):
        form.add(height, painter)


def checks(form, text, height=22):
    if len(text) > 78:
        raise ValueError(f"Ligne trop longue pour l'impression ({len(text)}): {text}")

    def painter(row, text=text):
        paint_range(form.ws, row, 1, 12, text, font_check, fill_white, Alignment(horizontal="left", vertical="center", wrap_text=False))

    form.add(height, painter)


def hint(form, text, height=16):
    def painter(row, text=text):
        paint_range(form.ws, row, 1, 12, text, font_hint, fill_white, left)

    form.add(height, painter)


def lined_box(form, n_lines, line_h=22):
    start = form.row
    for index in range(n_lines):
        def painter(row, index=index, start=start, n_lines=n_lines):
            top_side = thin if index == 0 else none
            bottom_side = thin if index == n_lines - 1 else hair
            for col in range(1, 13):
                cell = form.ws.cell(row, col, "")
                cell.border = box(
                    thin if col == 1 else none,
                    thin if col == 12 else none,
                    top_side,
                    bottom_side,
                )
                cell.alignment = left_top

        form.add(line_h, painter)


def page_identite(form):
    def title(row):
        paint_range(form.ws, row, 1, 12, "FICHE DE PASSATION", font_title, fill_white, Alignment(horizontal="left", vertical="center"))

    form.add(30, title)
    hint(form, "À remplir à la main pendant la réunion. Cocher les cases. Une fiche par passation.", 16)
    form.gap(6)
    section(form, "A  —  IDENTITÉ")
    form.gap(4)
    pair(form, "Date de passation", "N° étude")
    pair(form, "Début des travaux", "N° affaire NGE")
    full(form, "Référence affaire")
    full(form, "Chantier")
    full(form, "Adresse ouvrage", height=28)
    full(form, "Site (commune / CP)")
    pair(form, "Client", "Maître d'ouvrage")
    pair(form, "Maître d'œuvre", "Entreprise")
    pair(form, "Agence", "Responsable / pilote")
    form.gap(8)
    section(form, "B  —  CONTEXTE & ORIGINE")
    form.gap(2)
    hint(form, "Origine de la passation")
    checks(form, "☐  Bureau d'études      ☐  Cellule AO      ☐  Agence travaux")
    checks(form, "☐  Réunion chantier      ☐  Transmission interne      ☐  Autre")
    hint(form, "Type d'opération")
    checks(form, "☐  Terrassement      ☐  Géotechnique      ☐  Route      ☐  Béton")
    checks(form, "☐  Ouvrage      ☐  Multimétiers      ☐  Autre")
    hint(form, "Phase chantier")
    checks(form, "☐  AO gagné      ☐  Préparation      ☐  Démarrage chantier")
    checks(form, "☐  Exécution      ☐  Phase complémentaire")
    form.gap(4)
    hint(form, "Interlocuteurs principaux")
    lined_box(form, 3, 20)
    form.gap(4)
    hint(form, "Description générale")
    lined_box(form, 4, 20)


def page_documents(form):
    suite(form)
    form.gap(4)
    hint(form, "Contexte marché")
    lined_box(form, 3, 20)
    form.gap(4)
    section(form, "C  —  DOCUMENTS REÇUS / ATTENDUS")
    form.gap(2)
    hint(form, "Cocher Reçu si la pièce est là. Le plan de situation est obligatoire. L'itinéraire se note avec lui.")

    def header(row):
        headers = [(1, 4, "Document"), (5, 6, "Reçu"), (7, 8, "Version"), (9, 10, "Date"), (11, 12, "Commentaire")]
        for c1, c2, text in headers:
            paint_range(form.ws, row, c1, c2, text, font_table, fill_head, center, box(thin, thin, thin, thin))

    form.add(20, header)

    for name, required in DOCUMENTS:
        def painter(row, name=name, required=required):
            fill = fill_amber if required else fill_white
            font = Font(name="Calibri", size=11, bold=required, color=INK)
            paint_range(form.ws, row, 1, 4, name, font, fill, left, box(thin, thin, thin, thin))
            paint_range(form.ws, row, 5, 6, "☐", font_box, fill, center, box(thin, thin, thin, thin))
            paint_range(form.ws, row, 7, 8, None, font_doc, fill, left, box(thin, thin, thin, thin))
            paint_range(form.ws, row, 9, 10, None, font_doc, fill, center, box(thin, thin, thin, thin))
            paint_range(form.ws, row, 11, 12, None, font_doc, fill, left, box(thin, thin, thin, thin))

        form.add(22, painter)

    form.gap(8)
    section(form, "D  —  POINTS DE VIGILANCE / CONTRAINTES")
    form.gap(2)
    hint(form, "Risques, accès, délais, points à suivre.")
    lined_box(form, 7, 22)


def page_prestations(form):
    suite(form)
    form.gap(6)
    section(form, "E  —  PRESTATIONS RST À PRÉVOIR")
    form.gap(2)
    hint(form, "Cocher le statut. Demande = préparer une demande. Ne remplir que les prestations utiles.")
    hint(form, "Statut : À confirmer, Requis, Optionnel, Hors (hors périmètre), Annulé. Le détail technique se fera en Préparation.")

    for name in PRESTATIONS:
        def head(row, name=name):
            paint_range(form.ws, row, 1, 4, name, font_family, fill_head, left, box(thin, thin, thin, thin))
            paint_range(
                form.ws,
                row,
                5,
                12,
                "☐ À confirmer   ☐ Requis   ☐ Optionnel   ☐ Hors   ☐ Annulé",
                Font(name="Calibri", size=10, color=INK),
                fill_head,
                Alignment(horizontal="left", vertical="center", wrap_text=False),
                box(thin, thin, thin, thin),
            )

        form.add(22, head)

        def body(row):
            paint_range(form.ws, row, 1, 2, "☐ Demande", font_small, fill_white, left, box(thin, none, none, thin))
            paint_range(form.ws, row, 3, 8, "Description :", font_hint, fill_white, left, box(none, none, none, thin))
            paint_range(form.ws, row, 9, 12, "Volume :", font_hint, fill_white, left, box(none, thin, none, thin))

        form.add(28, body)


def page_actions(form):
    suite(form)
    form.gap(6)
    section(form, "F  —  ACTIONS À LANCER")
    form.gap(2)
    hint(form, "Priorité : B basse, N normale, H haute, C critique.    Statut : L à lancer, E en cours, B bloquée, T terminée.")
    hint(form, "Entourer la lettre. Une ligne vide ne compte pas.")

    def header(row):
        headers = [
            (1, 4, "Action"),
            (5, 6, "Responsable"),
            (7, 8, "Échéance"),
            (9, 9, "Prio."),
            (10, 10, "Statut"),
            (11, 12, "Commentaire"),
        ]
        for c1, c2, text in headers:
            paint_range(form.ws, row, c1, c2, text, font_table, fill_head, center, box(thin, thin, thin, thin))

    form.add(20, header)
    for _ in range(8):
        def painter(row):
            spans = [(1, 4), (5, 6), (7, 8), (9, 9), (10, 10), (11, 12)]
            guides = {9: "B  N  H  C", 10: "L  E  B  T"}
            for c1, c2 in spans:
                value = guides.get(c1)
                font = Font(name="Calibri", size=8, color="94A3B8") if value else font_doc
                align = center if c1 in (7, 9, 10) else left
                paint_range(form.ws, row, c1, c2, value, font, fill_white, align, box(thin, thin, thin, thin))

        form.add(24, painter)

    form.gap(8)
    section(form, "G  —  SYNTHÈSE & NOTES")
    form.gap(2)
    hint(form, "Synthèse")
    lined_box(form, 6, 20)
    form.gap(4)
    hint(form, "Notes complémentaires")
    lined_box(form, 4, 20)


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "Fiche"
    for index in range(1, 13):
        ws.column_dimensions[chr(64 + index)].width = 8.2

    form = Form(ws)
    page_identite(form)
    form.page_break()
    page_documents(form)
    form.page_break()
    page_prestations(form)
    form.page_break()
    page_actions(form)
    form.pages.append(form.page_h)

    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.scale = 100
    ws.page_setup.horizontalCentered = True
    ws.sheet_properties.pageSetUpPr.fitToPage = False
    ws.page_margins = PageMargins(left=0.5, right=0.5, top=0.45, bottom=0.5, header=0.2, footer=0.28)
    ws.oddFooter.left.text = "RaLab5 - Fiche de passation"
    ws.oddFooter.left.font = "Calibri"
    ws.oddFooter.left.size = 9
    ws.oddFooter.right.text = "Page &P / &N"
    ws.oddFooter.right.font = "Calibri"
    ws.oddFooter.right.size = 9
    ws.print_options.horizontalCentered = True
    ws.page_setup.horizontalCentered = True
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 110
    ws.sheet_view.view = "pageLayout"
    ws.print_area = f"A1:L{form.row - 1}"
    ws.sheet_properties.tabColor = NAVY
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    wb.properties.title = "Fiche de passation RaLab5"
    wb.properties.creator = "RaLab5"
    wb.properties.subject = "Fiche papier de passation, alignée sur l'écran RaLab5"

    for index, height in enumerate(form.pages, start=1):
        print(f"page {index}: {height} pt")
        if height > PAGE_BUDGET:
            raise SystemExit(f"Page {index} trop haute pour une A4 ({height} pt)")

    wb.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
