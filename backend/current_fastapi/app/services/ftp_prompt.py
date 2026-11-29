"""Prompt manuel FTP. RaLab5 ne contacte pas Copilot."""
from __future__ import annotations

from app.services.ftp_document_depot import FtpDocumentError

PROMPT_VERSION = "ralab5.ftp.prompt.v1"
SCHEMA_VERSION = "ralab5.ftp.import.v2"

_SHAPE = """{
  "schema_version": "ralab5.ftp.import.v2",
  "prompt_version": "ralab5.ftp.prompt.v1",
  "document": {
    "revision_id": 0,
    "nom_original": "",
    "empreinte_sha256": "",
    "famille_code": null,
    "indice": null,
    "date_emission": null
  },
  "produits": [
    {
      "temp_id": "P1",
      "designation": "",
      "reference": "",
      "famille_code": null,
      "categorie": null,
      "fabricant": null,
      "fournisseur": null,
      "sites": [],
      "domaines_emploi": [],
      "formulations": [
        {"temp_id": "F1", "designation": "", "laboratoire_formulateur": null, "sites": []}
      ]
    }
  ],
  "resultats": [
    {
      "produit_temp_id": "P1",
      "formulation_temp_id": null,
      "parametre_code": "",
      "libelle": "",
      "nature": "mesure",
      "type_donnee": "numerique",
      "presence": "connue",
      "operateur": "egal",
      "valeur": null,
      "valeur_min": null,
      "valeur_max": null,
      "valeur_texte": null,
      "valeur_bool": null,
      "unite_originale": "",
      "conditions": [{"libelle": "", "valeur": "", "unite": ""}],
      "methode": "",
      "norme": "",
      "page": null,
      "emplacement": ""
    }
  ],
  "series": [],
  "laboratoires_essais": [{"nom": "", "portee": "essai"}],
  "auteurs": [],
  "organisations_emettrices": [],
  "avertissements": [],
  "contradictions": [{"sujet": "", "detail": ""}]
}"""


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
            "- N'invente aucune valeur, aucun acteur, aucune date, aucune norme.",
            "- N'extrapole pas et ne convertis aucune unité.",
            "- Ne déduis aucune propriété d'un logo.",
            "- Conserve la valeur originale et l'unité originale.",
            "- Une valeur absente a presence = absente et toutes les valeurs nulles. Ne mets pas zéro.",
            "- Une exigence, une limite ou un minimum n'est pas une mesure. Utilise nature = mesure, exigence, minimale, maximale, nominale ou information.",
            "- Indique la page et, si tu la vois, le tableau ou l'emplacement.",
            "- Distingue le laboratoire formulateur du fabricant. Le formulateur va dans formulations.laboratoire_formulateur. Le laboratoire d'essai va dans laboratoires_essais avec portee = essai.",
            "- Signale les contradictions dans contradictions et les informations inconnues dans avertissements.",
            "- N'ajoute pas de champ confiance. La confiance n'est pas une validation.",
            "- Ne calcule pas et ne vérifie pas l'empreinte SHA-256. Recopie la référence fournie par RaLab.",
            "- Plusieurs produits et plusieurs formulations sont permis.",
            "- Un résultat peut être numérique, texte, classification, booléen ou intervalle.",
            "- Une série multidimensionnelle va dans series, avec ses axes et ses points.",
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
        "MODÈLE JSON OBLIGATOIRE",
        _SHAPE,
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
