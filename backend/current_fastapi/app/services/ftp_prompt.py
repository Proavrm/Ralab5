"""Prompt manuel FTP. RaLab5 ne contacte pas Copilot."""
from __future__ import annotations

from app.services.ftp_contract import PROMPT_VERSION, SCHEMA_VERSION, contract_document
from app.services.ftp_document_depot import FtpDocumentError


def _revision(connection, revision_id: int) -> tuple:
    row = connection.execute(
        """
        SELECT r.id, r.nom_original, r.empreinte_sha256, d.confidentialite, d.famille_id, f.code
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        LEFT JOIN referentiel.famille f ON f.id = d.famille_id
        WHERE r.id = %s
        """,
        (revision_id,),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Document introuvable.")
    return row


def _parameters(connection, famille_code: str) -> list[str]:
    rows = connection.execute(
        """
        SELECT p.code, p.libelle, COALESCE(s.libelle, ''), COALESCE(u.symbole, '')
        FROM referentiel.parametre p
        JOIN referentiel.parametre_famille lien ON lien.parametre_id = p.id
        JOIN referentiel.famille f ON f.id = lien.famille_id
        LEFT JOIN referentiel.parametre_synonyme s ON s.parametre_id = p.id
        LEFT JOIN referentiel.unite u ON lower(u.grandeur) = lower(p.grandeur) AND u.grandeur <> ''
        WHERE f.code = %s
        ORDER BY p.code, s.libelle
        """,
        (famille_code,),
    ).fetchall()
    lines = []
    seen = set()
    for code, libelle, synonyme, unite in rows:
        key = (code, synonyme)
        if key in seen:
            continue
        seen.add(key)
        extra = f", synonyme {synonyme}" if synonyme else ""
        unit = f", unité {unite}" if unite else ""
        lines.append(f"- {code} : {libelle}{extra}{unit}")
    return lines


def build_prompt(connection, revision_id: int, famille_code: str = "") -> dict:
    revision = _revision(connection, int(revision_id))
    requested = str(famille_code or "").strip()
    family_state = "inconnue"
    catalogued = None
    if requested:
        found = connection.execute(
            "SELECT code, libelle FROM referentiel.famille WHERE code = %s",
            (requested,),
        ).fetchone()
        if found is None:
            family_state = "indiquee_absente"
        else:
            family_state = "connue"
            catalogued = found
    elif revision[5]:
        family_state = "connue"
        catalogued = (revision[5], revision[5])
        found = connection.execute(
            "SELECT code, libelle FROM referentiel.famille WHERE code = %s",
            (revision[5],),
        ).fetchone()
        if found is not None:
            catalogued = found
    parameters = _parameters(connection, catalogued[0]) if catalogued else []
    if family_state == "connue":
        focus = (
            f"FAMILLE PRÉSÉLECTIONNÉE : {catalogued[0]} — {catalogued[1]}.\n"
            "Extrais la famille et les informations techniques dans cette seule réponse. "
            "Ne demande pas une seconde analyse."
        )
    elif family_state == "indiquee_absente":
        focus = (
            f"FAMILLE INDIQUÉE PAR L'UTILISATEUR : {requested}. Elle n'est pas dans le catalogue RaLab.\n"
            "Identifie la famille écrite dans le document et extrais les informations dans cette seule réponse."
        )
    else:
        focus = (
            "PROMPT UNIVERSEL. La famille n'est pas connue.\n"
            "Identifie la famille et extrais les informations techniques dans cette seule réponse."
        )
    catalogue = "\n".join(parameters) if parameters else "Aucun paramètre catalogué pour cette famille. Laisse parametre_code vide et conserve le libellé du document."
    prompt = "\n\n".join([
        "Tu es un assistant d'extraction documentaire pour le référentiel FTP de RaLab5.",
        "L'utilisateur a joint le document lui-même. Tu ne reçois pas ce fichier par une API.",
        "Produis un seul objet JSON UTF-8, sans prose autour.",
        focus,
        "RÈGLES",
        "\n".join([
            "- N'invente aucune valeur, aucun acteur, aucune date, aucune norme, aucun taux de recyclage.",
            "- Famille, catégorie et type de produit sont trois niveaux. Le type peut rester vide. Ne transforme pas BB en BBSG, BBM ou BBTM.",
            "- Conserve le libellé documentaire original en plus de la classification.",
            "- Le niveau de formulation est une information distincte. La présence d'un tableau vide ne signifie pas que l'essai a été réalisé.",
            "- Une condition d'essai, un en-tête de tableau ou une abscisse de série n'est pas un résultat mesuré. Si la cellule est vide, presence vaut absente et valeur reste null.",
            "- Ne déduis pas une norme, une classe, un grade ou un taux d'agrégats d'enrobés d'une désignation générique.",
            "- N'extrapole pas et ne convertis aucune unité.",
            "- Ne déduis aucune propriété d'un logo.",
            "- Conserve la valeur originale et l'unité originale. Ne transforme aucune valeur technique.",
            "- Si presence vaut absente ou inconnue, operateur est null et valeur, valeur_min, valeur_max, valeur_texte et valeur_bool sont null. Ne mets pas zéro.",
            "- Une exigence, une limite ou un minimum n'est pas une mesure. Utilise uniquement une nature autorisée par le contrat.",
            "- Indique la page et, si tu la vois, le tableau ou l'emplacement.",
            "- Distingue le laboratoire formulateur du fabricant. Le formulateur va dans formulations.laboratoire_formulateur. Le laboratoire d'essai va dans laboratoires_essais avec portee = essai.",
            "- Signale les contradictions dans contradictions et les informations inconnues dans avertissements.",
            "- N'ajoute pas de champ confiance. La confiance n'est pas une validation.",
            "- Ne calcule pas et ne vérifie pas l'empreinte SHA-256. Recopie la référence fournie par RaLab.",
            "- Plusieurs produits et plusieurs formulations sont permis.",
            "- Un résultat suit le type numerique, texte, classification, booleen ou intervalle décrit dans le contrat.",
            "- Une série multidimensionnelle va dans series, avec famille_serie, axes, points et coordonnees décrits dans le contrat.",
            "- N'ajoute aucun champ hors du modèle.",
        ]),
        "CONTEXTE FOURNI PAR RALAB",
        f"- Identifiant de révision : {int(revision[0])}",
        f"- Nom original : {revision[1]}",
        f"- Empreinte documentaire attendue : {revision[2]}",
        f"- Famille présélectionnée : {catalogued[0] if catalogued else (requested or 'inconnue')}",
        f"- Version du prompt : {PROMPT_VERSION}",
        f"- Version du schéma : {SCHEMA_VERSION}",
        "PARAMÈTRES CATALOGUÉS POUR LA FAMILLE",
        catalogue,
        contract_document(),
        "Recopie revision_id, nom_original et empreinte_sha256 exactement comme dans le contexte.",
        "[L'utilisateur joint le PDF dans Copilot. RaLab5 ne le transmet pas.]",
    ])
    return {
        "prompt": prompt,
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "revision_id": int(revision[0]),
        "nom_original": revision[1],
        "empreinte_sha256": revision[2],
        "famille_code": catalogued[0] if catalogued else None,
        "famille_etat": family_state,
        "confidentialite": revision[3],
    }


def build_catalogue_prompt(connection, revision_id: int) -> dict:
    """Prompt manuel d'un catalogue de production. RaLab5 ne contacte pas Copilot."""
    revision = _revision(connection, int(revision_id))
    prompt = "\n\n".join([
        "Tu es un assistant d'extraction documentaire pour un catalogue de production RaLab5.",
        "L'utilisateur a joint le document lui-même. Tu ne reçois pas ce fichier par une API.",
        "Produis un seul objet JSON UTF-8, sans prose autour.",
        "Ce document est un catalogue de références de production, pas une fiche technique produit.",
        "N'extrais pas une FTP, une formulation publiée ni une version technique.",
        "RÈGLES",
        "\n".join([
            "- Extrais toutes les informations présentes dans le document. Ne fais aucune analyse technique, normative ou de conformité.",
            "- Préserve les intitulés, les valeurs, les unités et les conditions d'origine.",
            "- Conserve les divergences entre colonnes. Ne les corrige pas et ne les fusionne pas.",
            "- Une croix dans une colonne d'essai reste le texte de cette cellule. Ce n'est ni un résultat d'essai ni la preuve qu'un rapport existe.",
            "- Une cellule vide reste une chaîne vide. N'écris pas null, zéro ou « inconnu » à sa place. null est réservé à une information absente du document.",
            "- Un tiret « - » est une valeur écrite. Ne le remplace pas par une chaîne vide, par null, ni par zéro.",
            "- Lorsqu'une colonne est dédiée à une caractéristique, elle alimente le champ structuré. Exemple : la colonne Fraisat alimente taux_recyclage. Si une autre colonne donne une valeur différente, conserve-la dans informations sans la corriger.",
            "- Les légendes, définitions, notes et références normatives générales du catalogue vont dans informations à la racine. Ne les recopie pas dans chaque référence.",
            "- Les informations propres à une référence restent dans informations de cette référence.",
            "- N'invente aucune valeur, aucun émetteur, aucun site, aucune date, aucune norme.",
            "- Si une information est absente, laisse null. N'écris pas zéro, « inconnu » ni une valeur type.",
            "- Recopie la date d'édition au format AAAA-MM-JJ lorsqu'elle est écrite (exemple : 19 mars 2024 devient 2024-03-19). Recopie l'indice tel qu'il est écrit.",
            "- emetteur est l'organisation émettrice du catalogue, telle qu'elle est écrite. Un nom ou un sigle explicitement lisible dans un logo peut être proposé dans identification_proposee, à confirmer. Ne le recopie pas dans emetteur ni dans site.",
            "- Famille, catégorie et type de produit sont trois niveaux. Pour un catalogue d'enrobés : famille = Matériaux bitumineux, categorie = Enrobés, type = le sigle écrit (BB, BBSG, BBME, BBM, BBTM, GB, EME, BBDr, etc.). Ne range pas BB, BBSG ou GB dans famille.",
            "- designation est la désignation du produit lorsqu'elle n'est pas une codification normative. Ne la déduis pas.",
            "- Lorsque le document distingue une codification Norme française et une codification Norme européenne, recopie-les séparément dans designation_francaise et designation_europeenne. Exemple : « GB 0/14 CL 4 - 30% AE » reste française et « EB 14 ASSISE 50/70 30% AE » reste européenne.",
            "- Ne déduis pas une désignation européenne à partir d'une désignation française, ni l'inverse. Laisse le champ vide s'il n'est pas écrit.",
            "- N'impose pas ces deux codifications aux autres familles : laisse designation_francaise et designation_europeenne vides si le document ne les distingue pas.",
            "- designation_commerciale ne reçoit une valeur que si une désignation commerciale existe vraiment et diffère des codifications. N'y place pas la désignation européenne.",
            "- complement ne reçoit que de véritables informations complémentaires. N'y place pas une désignation française, européenne ou commerciale.",
            "- libelle_documentaire ne reçoit le libellé d'origine que s'il diffère du type de produit retenu. S'il répète BB, BBSG, GB ou un autre sigle, laisse-le vide. Ne transforme pas BB en BBSG.",
            "- site est le site de production des enrobés (centrale). Ce n'est pas la carrière d'origine des granulats. Laisse site vide si seule une carrière est écrite.",
            "- N'impose aucune caractéristique d'enrobé aux autres familles. Liant, grade et taux de recyclage restent vides s'ils ne sont pas écrits.",
            "- Ne déduis pas qu'une référence est disponible aujourd'hui.",
            "- Ne crée pas de fiche technique et ne recopie pas une FTP déjà connue.",
            "- Conserve le libellé du document. Ne convertis pas une unité et ne normalise pas un code.",
            "- Recopie chaque code de production intégralement, avec ses espaces, ses lettres, ses chiffres et ses suffixes. Ne le tronque pas et ne le fusionne pas avec un autre code.",
            "- Un site ou un émetteur non écrit n'est pas deviné. Seul un nom ou un sigle explicitement lisible peut être proposé, et seulement dans identification_proposee.",
            "- Les autres colonnes du document (dates de formulation, codes de provenance et légendes, origine des constituants, types et dosages de liants, pourcentages, essais mentionnés, observations, notes) vont dans informations. Chaque entrée garde intitule, valeur, unite et groupe.",
            "- N'analyse pas ces informations. Recopie-les.",
            "- Recopie revision_id, nom_original et empreinte_sha256 exactement comme dans le contexte.",
        ]),
        "CONTEXTE FOURNI PAR RALAB",
        f"- Identifiant de révision : {int(revision[0])}",
        f"- Nom original : {revision[1]}",
        f"- Empreinte documentaire attendue : {revision[2]}",
        "MODÈLE",
        "\n".join([
            "{",
            '  "revision_id": 0,',
            '  "nom_original": "",',
            '  "empreinte_sha256": "",',
            '  "titre": "",',
            '  "indice": "",',
            '  "date_edition": "",',
            '  "emetteur": "",',
            '  "identification_proposee": "",',
            '  "sites": [],',
            '  "informations": [{"intitule": "", "valeur": "", "unite": "", "groupe": ""}],',
            '  "references": [',
            "    {",
            '      "code": "",',
            '      "designation": "",',
            '      "designation_francaise": "",',
            '      "designation_europeenne": "",',
            '      "designation_commerciale": "",',
            '      "famille": "",',
            '      "categorie": "",',
            '      "type": "",',
            '      "libelle_documentaire": "",',
            '      "groupe": "",',
            '      "granularite": "",',
            '      "classe": "",',
            '      "liant": "",',
            '      "taux_recyclage": "",',
            '      "niveau_formulation": "",',
            '      "norme": "",',
            '      "complement": "",',
            '      "site": "",',
            '      "informations": [{"intitule": "", "valeur": "", "unite": "", "groupe": ""}]',
            "    }",
            "  ]",
            "}",
            "Les chaînes vides du modèle ne sont pas des valeurs à recopier : remplace-les seulement par ce qui est écrit dans le document.",
        ]),
        "[L'utilisateur joint le PDF dans Copilot. RaLab5 ne le transmet pas.]",
    ])
    return {
        "prompt": prompt,
        "revision_id": int(revision[0]),
        "nom_original": revision[1],
        "empreinte_sha256": revision[2],
        "confidentialite": revision[3],
    }
