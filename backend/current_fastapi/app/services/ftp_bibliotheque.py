"""Bibliothèque documentaire FTP.

Une ligne représente un produit ou une référence, jamais chaque révision.
La dernière version publiée reste la seule FTP sélectionnable. Les références
sans FTP et les documents en traitement restent visibles, sans devenir une
source technique publiée.
"""
from __future__ import annotations

from datetime import date

from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_documentary_validity import documented_interval, validity_state

_FROM = "àâäáéèêëïîôöùûüçñÀÂÄÁÉÈÊËÏÎÔÖÙÛÜÇÑ"
_TO = "aaaaeeeeiioouuucn" * 2
_STATUTS = {"all", "published", "pending", "catalogue", "revision", "archived"}
_DIMENSIONS = {"family", "category", "type", "site", "organisation", "catalogue"}
_ID_PREFIXES = ("produit:", "reference:", "revision:")


def _fold(value: str) -> str:
    return str(value or "").translate(str.maketrans(_FROM, _TO)).lower()


def _fold_sql(expression: str) -> str:
    return f"lower(translate(coalesce({expression}, ''), '{_FROM}', '{_TO}'))"


def _type_lateral() -> str:
    return f"""
        LEFT JOIN LATERAL (
            SELECT t.code, t.libelle, t.categorie_id
            FROM referentiel.type_produit t
            LEFT JOIN referentiel.type_produit_synonyme syn ON syn.type_produit_id = t.id
            WHERE ref.type_produit_id = t.id
               OR {_fold_sql('t.code')} = {_fold_sql('ref.categorie')}
               OR {_fold_sql('syn.libelle')} = {_fold_sql('ref.categorie')}
            ORDER BY CASE WHEN ref.type_produit_id IS NOT NULL AND ref.type_produit_id = t.id THEN 0 ELSE 1 END, t.id
            LIMIT 1
        ) tp ON true
    """


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ids(value) -> list[str]:
    found = []
    for part in str(value or "").split(","):
        token = part.strip()
        prefix, _, number = token.partition(":")
        if f"{prefix}:" in _ID_PREFIXES and number.isdigit():
            found.append(token)
        if len(found) == 8:
            break
    return found


def _filters(raw: dict | None) -> dict:
    source = raw or {}
    statut = str(source.get("statut") or "all")
    if statut not in _STATUTS:
        statut = "all"
    return {
        "q": _fold(source.get("q") or ""),
        "famille": str(source.get("famille") or "").strip(),
        "categorie": str(source.get("categorie") or "").strip(),
        "type": str(source.get("type") or "").strip(),
        "site": _int(source.get("site")),
        "organisation": _int(source.get("organisation")),
        "catalogue": _int(source.get("catalogue")),
        "statut": statut,
        "ids": _ids(source.get("ids")),
    }


def _where(filters: dict, alias: str = "") -> tuple[str, list]:
    column = (lambda name: f"{alias}.{name}" if alias else name)
    if filters["ids"]:
        return f"{column('id')} = ANY(%s)", [filters["ids"]]
    clauses = ["TRUE"]
    params: list = []
    if filters["famille"]:
        clauses.append(f"{column('famille_code')} = %s")
        params.append(filters["famille"])
    if filters["categorie"]:
        clauses.append(f"{_fold_sql(column('categorie_code'))} = {_fold_sql('%s')}")
        params.append(filters["categorie"])
    if filters["type"]:
        clauses.append(f"{_fold_sql(column('type_code'))} = {_fold_sql('%s')}")
        params.append(filters["type"])
    if filters["site"]:
        clauses.append(f"(%s = ANY({column('site_ids')}) OR {column('site_id')} = %s)")
        params.extend([filters["site"], filters["site"]])
    if filters["organisation"]:
        clauses.append(f"(%s = ANY({column('organisation_ids')}) OR {column('organisation_id')} = %s)")
        params.extend([filters["organisation"], filters["organisation"]])
    if filters["catalogue"]:
        clauses.append(f"(%s = ANY({column('catalogue_ids')}) OR {column('catalogue_id')} = %s)")
        params.extend([filters["catalogue"], filters["catalogue"]])
    if filters["q"]:
        clauses.append(f"{column('recherche')} LIKE %s")
        params.append(f"%{filters['q']}%")
    statut = filters["statut"]
    if statut == "published":
        clauses.append(f"{column('statut')} IN ('published', 'revision', 'suspended')")
    elif statut == "all":
        clauses.append(f"{column('statut')} <> 'archived'")
    else:
        clauses.append(f"{column('statut')} = %s")
        params.append(statut)
    return " AND ".join(clauses), params


def _availability_ready(connection) -> bool:
    row = connection.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel'
          AND table_name = 'version_technique'
          AND column_name = 'disponibilite'
        """
    ).fetchone()
    return row is not None


def _entries_sql(availability: bool = False) -> str:
    fold = _fold_sql
    return f"""
    WITH current_version AS (
        SELECT DISTINCT ON (produit_id)
            produit_id, id AS version_id, formulation_id, date_technique, date_publication,
            {"COALESCE(disponibilite, 'disponible')" if availability else "'disponible'"} AS disponibilite
        FROM referentiel.version_technique
        WHERE statut = 'publiee'
        ORDER BY produit_id, numero DESC
    ),
    archived_version AS (
        SELECT DISTINCT ON (v.produit_id)
            v.produit_id, v.id AS version_id, v.formulation_id, v.date_technique, v.date_publication,
            {"COALESCE(v.disponibilite, 'disponible')" if availability else "'disponible'"} AS disponibilite
        FROM referentiel.version_technique v
        WHERE v.statut = 'archivee'
          AND NOT EXISTS (
              SELECT 1 FROM referentiel.version_technique pub
              WHERE pub.produit_id = v.produit_id AND pub.statut = 'publiee'
          )
        ORDER BY v.produit_id, v.numero DESC
    ),
    entries AS (
        SELECT * FROM (
            {_product_select(fold, "current")}
            UNION ALL
            {_product_select(fold, "archived")}
            UNION ALL
            {_reference_select(fold)}
            UNION ALL
            {_orphan_select(fold)}
        ) raw
    )
    """


def _product_select(fold, kind: str) -> str:
    version = "current_version" if kind == "current" else "archived_version"
    base_statut = """
        CASE
            WHEN pending.revision_id IS NOT NULL OR EXISTS (
                SELECT 1 FROM referentiel.version_technique ouvert
                WHERE ouvert.produit_id = p.id AND ouvert.statut IN ('brouillon', 'a_verifier')
            ) THEN 'revision'
            ELSE 'published'
        END
    """ if kind == "current" else "'archived'"
    statut = f"""
        CASE
            WHEN COALESCE(v.disponibilite, 'disponible') = 'suspendue' THEN 'suspended'
            ELSE {base_statut}
        END
    """
    selectable = "COALESCE(v.disponibilite, 'disponible') = 'disponible'" if kind == "current" else "FALSE"
    note = """
        CASE
            WHEN COALESCE(v.disponibilite, 'disponible') = 'suspendue'
                THEN 'FTP suspendue. Elle reste consultable et n''est pas proposée aux modules consommateurs.'
            WHEN pending.revision_id IS NOT NULL OR EXISTS (
                SELECT 1 FROM referentiel.version_technique ouvert
                WHERE ouvert.produit_id = p.id AND ouvert.statut IN ('brouillon', 'a_verifier')
            ) THEN 'FTP en vigueur. Une nouvelle révision est en cours de traitement.'
            ELSE 'FTP en vigueur.'
        END
    """ if kind == "current" else "'Document retiré du référentiel publié. L''original est conservé.'"
    return f"""
        SELECT
            'produit:' || p.id::text AS id,
            'produit' AS kind,
            {statut} AS statut,
            {selectable} AS selectable,
            COALESCE(ref.code, '') AS code,
            COALESCE(NULLIF(btrim(ref.appellation_francaise), ''), p.nom) AS nom,
            CASE
                WHEN NULLIF(btrim(ref.appellation_francaise), '') IS NOT NULL
                 AND btrim(ref.appellation_francaise) <> btrim(p.nom)
                THEN p.nom
                ELSE ''
            END AS designation_documentaire,
            c.libelle AS categorie,
            c.code AS categorie_code,
            COALESCE(tp.libelle, '') AS type_libelle,
            COALESCE(tp.code, '') AS type_code,
            COALESCE(NULLIF(btrim(ref.categorie), ''), '') AS libelle_source,
            f.libelle AS famille,
            f.code AS famille_code,
            COALESCE(org.libelle, '') AS organisation_nom,
            org.id AS organisation_id,
            COALESCE(site.nom, '') AS site_nom,
            site.id AS site_id,
            COALESCE(cat.titre, '') AS catalogue_nom,
            cat.id AS catalogue_id,
            ref.id AS reference_id,
            p.id AS produit_id,
            v.version_id AS version_id,
            COALESCE(v.formulation_id, formule.id) AS formulation_id,
            publiee_rev.id AS revision_id,
            publiee_rev.document_id AS document_id,
            pending.revision_id AS reprise_revision_id,
            pending.document_id AS reprise_document_id,
            COALESCE(brouillon.numero, '') AS numero,
            COALESCE(to_char(v.date_technique, 'YYYY-MM-DD'), to_char(v.date_publication::date, 'YYYY-MM-DD'), '') AS date_document,
            COALESCE(publiee_rev.nom_original, pending.nom_original, '') AS fichier,
            {note} AS note,
            {fold("concat_ws(' ', p.nom, ref_codes.codes, ref_text.texte, f.libelle, f.code, c.libelle, c.code, org.libelle, site_noms.noms, cat_titres.titres, publiee_rev.nom_original, brouillon.numero)")} AS recherche,
            COALESCE(sites.ids, ARRAY[]::bigint[]) AS site_ids,
            COALESCE(organisations.ids, ARRAY[]::bigint[]) AS organisation_ids,
            COALESCE(catalogues.ids, ARRAY[]::bigint[]) AS catalogue_ids
        FROM referentiel.produit p
        JOIN {version} v ON v.produit_id = p.id
        JOIN referentiel.categorie c ON c.id = p.categorie_id
        JOIN referentiel.famille f ON f.id = c.famille_id
        LEFT JOIN LATERAL (
            SELECT r.id, r.code, r.categorie, r.type_produit_id, r.site_id, r.catalogue_id, r.appellation_francaise
            FROM referentiel.reference_production r
            WHERE r.produit_id = p.id
            ORDER BY r.code, r.id
            LIMIT 1
        ) ref ON true
        {_type_lateral()}
        LEFT JOIN LATERAL (
            SELECT string_agg(r.code, ' ' ORDER BY r.code) AS codes
            FROM referentiel.reference_production r
            WHERE r.produit_id = p.id
        ) ref_codes ON true
        LEFT JOIN LATERAL (
            SELECT string_agg(concat_ws(' ', r.appellation_francaise, r.designation_commerciale, r.appellation_europeenne), ' ') AS texte
            FROM referentiel.reference_production r
            WHERE r.produit_id = p.id
        ) ref_text ON true
        LEFT JOIN LATERAL (
            SELECT array_agg(DISTINCT lien.site_id) AS ids
            FROM (
                SELECT r.site_id FROM referentiel.reference_production r
                WHERE r.produit_id = p.id AND r.site_id IS NOT NULL
                UNION
                SELECT ps.site_id FROM referentiel.produit_site ps WHERE ps.produit_id = p.id
            ) lien
        ) sites ON true
        LEFT JOIN LATERAL (
            SELECT s.id, s.nom
            FROM referentiel.site s
            WHERE s.id = ANY(COALESCE(sites.ids, ARRAY[]::bigint[]))
            ORDER BY s.nom
            LIMIT 1
        ) site ON true
        LEFT JOIN LATERAL (
            SELECT string_agg(s.nom, ' ' ORDER BY s.nom) AS noms
            FROM referentiel.site s
            WHERE s.id = ANY(COALESCE(sites.ids, ARRAY[]::bigint[]))
        ) site_noms ON true
        LEFT JOIN LATERAL (
            SELECT array_agg(DISTINCT r.catalogue_id) AS ids
            FROM referentiel.reference_production r
            WHERE r.produit_id = p.id
        ) catalogues ON true
        LEFT JOIN LATERAL (
            SELECT cata.id, cata.titre, cata.organisation_id
            FROM referentiel.catalogue_production cata
            WHERE cata.id = ANY(COALESCE(catalogues.ids, ARRAY[]::bigint[]))
            ORDER BY cata.titre
            LIMIT 1
        ) cat ON true
        LEFT JOIN LATERAL (
            SELECT string_agg(cata.titre, ' ' ORDER BY cata.titre) AS titres
            FROM referentiel.catalogue_production cata
            WHERE cata.id = ANY(COALESCE(catalogues.ids, ARRAY[]::bigint[]))
        ) cat_titres ON true
        LEFT JOIN LATERAL (
            SELECT array_agg(DISTINCT lien.organisation_id) AS ids
            FROM (
                SELECT po.organisation_id
                FROM referentiel.produit_organisation po
                WHERE po.produit_id = p.id
                UNION
                SELECT so.organisation_id
                FROM referentiel.site_organisation so
                WHERE so.site_id = ANY(COALESCE(sites.ids, ARRAY[]::bigint[]))
                UNION
                SELECT cata.organisation_id
                FROM referentiel.catalogue_production cata
                WHERE cata.id = ANY(COALESCE(catalogues.ids, ARRAY[]::bigint[]))
                  AND cata.organisation_id IS NOT NULL
            ) lien
        ) organisations ON true
        LEFT JOIN LATERAL (
            SELECT o.id,
                   CASE WHEN btrim(o.sigle) <> '' THEN o.sigle ELSE o.nom END AS libelle
            FROM referentiel.organisation o
            WHERE o.id = ANY(COALESCE(organisations.ids, ARRAY[]::bigint[]))
            ORDER BY o.nom
            LIMIT 1
        ) org ON true
        LEFT JOIN LATERAL (
            SELECT r.id, r.document_id, r.nom_original
            FROM referentiel.revision_version rv
            JOIN referentiel.revision_documentaire r ON r.id = rv.revision_id
            WHERE rv.version_id = v.version_id
            ORDER BY r.id DESC
            LIMIT 1
        ) publiee_rev ON true
        LEFT JOIN LATERAL (
            SELECT rev.id AS revision_id, rev.document_id, rev.nom_original
            FROM referentiel.reference_production r
            JOIN referentiel.document_lien lien ON lien.reference_id = r.id
            JOIN referentiel.revision_documentaire rev ON rev.id = lien.revision_id
            JOIN referentiel.document doc ON doc.id = rev.document_id
            LEFT JOIN LATERAL (
                SELECT e.statut FROM referentiel.extraction e
                WHERE e.revision_id = rev.id
                ORDER BY e.id DESC
                LIMIT 1
            ) extraction ON true
            WHERE r.produit_id = p.id
              AND doc.usage = 'ftp'
              AND COALESCE(extraction.statut, 'recue') <> 'ecartee'
              AND NOT EXISTS (
                  SELECT 1
                  FROM referentiel.revision_version rv
                  JOIN referentiel.version_technique vt ON vt.id = rv.version_id
                  WHERE rv.revision_id = rev.id AND vt.statut = 'publiee'
              )
            ORDER BY rev.id DESC
            LIMIT 1
        ) pending ON true
        LEFT JOIN LATERAL (
            SELECT NULLIF(btrim(COALESCE(
                contenu #>> '{{identification,numero_document}}',
                contenu #>> '{{identification,numero_ftp}}',
                ''
            )), '') AS numero
            FROM referentiel.verification_brouillon b
            WHERE publiee_rev.id IS NOT NULL AND b.revision_id = publiee_rev.id
            ORDER BY b.enregistre_le DESC
            LIMIT 1
        ) brouillon ON true
        LEFT JOIN LATERAL (
            SELECT id FROM referentiel.formulation
            WHERE produit_id = p.id
            ORDER BY id
            LIMIT 1
        ) formule ON true
    """


def _reference_select(fold) -> str:
    return f"""
        SELECT
            'reference:' || ref.id::text,
            'reference',
            CASE WHEN pending.revision_id IS NOT NULL THEN 'pending' ELSE 'catalogue' END,
            FALSE,
            ref.code,
            COALESCE(
                NULLIF(btrim(ref.designation_commerciale), ''),
                NULLIF(btrim(ref.appellation_francaise), ''),
                NULLIF(btrim(ref.appellation_europeenne), ''),
                ref.code
            ),
            '',
            COALESCE(classe.libelle, ''),
            COALESCE(classe.code, ''),
            COALESCE(tp.libelle, ''),
            COALESCE(tp.code, ''),
            COALESCE(ref.categorie, ''),
            COALESCE(classe_fam.libelle, fam.libelle, ''),
            COALESCE(classe_fam.code, fam.code, ''),
            COALESCE(org.libelle, ''),
            org.id,
            COALESCE(site.nom, ''),
            site.id,
            catalogue.titre,
            catalogue.id,
            ref.id,
            ref.produit_id,
            NULL::bigint,
            NULL::bigint,
            pending.revision_id,
            pending.document_id,
            pending.revision_id,
            pending.document_id,
            '',
            COALESCE(to_char(ref.date_etude, 'YYYY-MM-DD'), ''),
            COALESCE(pending.nom_original, ''),
            CASE
                WHEN pending.revision_id IS NOT NULL
                    THEN 'Document en cours de traitement. Aucune FTP en vigueur.'
                WHEN ref.produit_id IS NOT NULL
                    THEN 'FTP de base. Le document original n''est pas déposé. Elle n''est pas publiée.'
                ELSE 'Référence de production sans FTP. Aucune caractéristique technique n''est créée à partir du catalogue.'
            END,
            {fold("concat_ws(' ', ref.code, ref.designation_commerciale, ref.appellation_francaise, ref.appellation_europeenne, ref.famille, ref.categorie, fam.libelle, fam.code, site.nom, org.libelle, catalogue.titre, pending.nom_original)")},
            CASE WHEN ref.site_id IS NULL THEN ARRAY[]::bigint[] ELSE ARRAY[ref.site_id] END,
            CASE WHEN org.id IS NULL THEN ARRAY[]::bigint[] ELSE ARRAY[org.id] END,
            ARRAY[catalogue.id]
        FROM referentiel.reference_production ref
        JOIN referentiel.catalogue_production catalogue ON catalogue.id = ref.catalogue_id
        LEFT JOIN referentiel.site site ON site.id = ref.site_id
        LEFT JOIN LATERAL (
            SELECT f.code, f.libelle
            FROM referentiel.famille f
            WHERE {_fold_sql('f.code')} = {_fold_sql('ref.famille')}
               OR {_fold_sql('f.libelle')} = {_fold_sql('ref.famille')}
            ORDER BY f.libelle
            LIMIT 1
        ) fam_direct ON true
        LEFT JOIN LATERAL (
            SELECT f.code, f.libelle
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE {_fold_sql('c.code')} = {_fold_sql('ref.famille')}
               OR {_fold_sql('c.libelle')} = {_fold_sql('ref.famille')}
            ORDER BY f.libelle
            LIMIT 1
        ) fam_via ON true
        LEFT JOIN LATERAL (
            SELECT COALESCE(fam_direct.code, fam_via.code) AS code,
                   COALESCE(fam_direct.libelle, fam_via.libelle) AS libelle
        ) fam ON true
        LEFT JOIN LATERAL (
            SELECT c.code, c.libelle
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE fam.code IS NOT NULL
              AND f.code = fam.code
              AND ({_fold_sql('c.code')} = {_fold_sql('ref.categorie')}
                   OR {_fold_sql('c.libelle')} = {_fold_sql('ref.categorie')})
            ORDER BY c.libelle
            LIMIT 1
        ) cat_match ON true
        {_type_lateral()}
        LEFT JOIN referentiel.categorie classe ON classe.id = COALESCE(ref.categorie_id, tp.categorie_id)
        LEFT JOIN referentiel.famille classe_fam ON classe_fam.id = classe.famille_id
        LEFT JOIN LATERAL (
            SELECT o.id,
                   CASE WHEN btrim(o.sigle) <> '' THEN o.sigle ELSE o.nom END AS libelle
            FROM referentiel.organisation o
            WHERE o.id = COALESCE(
                catalogue.organisation_id,
                (
                    SELECT so.organisation_id
                    FROM referentiel.site_organisation so
                    WHERE so.site_id = ref.site_id
                    ORDER BY CASE so.role WHEN 'exploitant' THEN 0 ELSE 1 END, so.organisation_id
                    LIMIT 1
                ),
                site.organisation_id
            )
        ) org ON true
        LEFT JOIN LATERAL (
            SELECT rev.id AS revision_id, rev.document_id, rev.nom_original
            FROM referentiel.document_lien lien
            JOIN referentiel.revision_documentaire rev ON rev.id = lien.revision_id
            JOIN referentiel.document doc ON doc.id = rev.document_id
            LEFT JOIN LATERAL (
                SELECT e.statut FROM referentiel.extraction e
                WHERE e.revision_id = rev.id
                ORDER BY e.id DESC
                LIMIT 1
            ) extraction ON true
            WHERE lien.reference_id = ref.id
              AND doc.usage = 'ftp'
              AND COALESCE(extraction.statut, 'recue') <> 'ecartee'
              AND NOT EXISTS (
                  SELECT 1
                  FROM referentiel.revision_version rv
                  JOIN referentiel.version_technique vt ON vt.id = rv.version_id
                  WHERE rv.revision_id = rev.id AND vt.statut = 'publiee'
              )
            ORDER BY rev.id DESC
            LIMIT 1
        ) pending ON true
        WHERE ref.produit_id IS NULL
           OR NOT EXISTS (
                SELECT 1 FROM referentiel.version_technique v
                WHERE v.produit_id = ref.produit_id
           )
    """


def _orphan_select(fold) -> str:
    return f"""
        SELECT
            'revision:' || rev.id::text,
            'document',
            'pending',
            FALSE,
            '',
            COALESCE(NULLIF(btrim(doc.titre), ''), rev.nom_original),
            '',
            '',
            '',
            '',
            '',
            '',
            COALESCE(fam.libelle, ''),
            COALESCE(fam.code, ''),
            COALESCE(org.libelle, ''),
            org.id,
            COALESCE(site.nom, ''),
            site.id,
            COALESCE(catalogue.titre, ''),
            catalogue.id,
            NULL::bigint,
            NULL::bigint,
            NULL::bigint,
            NULL::bigint,
            rev.id,
            doc.id,
            rev.id,
            doc.id,
            '',
            COALESCE(to_char(rev.date_emission, 'YYYY-MM-DD'), ''),
            rev.nom_original,
            'Document en cours de traitement. Aucune FTP en vigueur.',
            {fold("concat_ws(' ', doc.titre, rev.nom_original, fam.libelle, fam.code, org.libelle, site.nom, catalogue.titre)")},
            CASE WHEN lien.site_id IS NULL THEN ARRAY[]::bigint[] ELSE ARRAY[lien.site_id] END,
            CASE WHEN org.id IS NULL THEN ARRAY[]::bigint[] ELSE ARRAY[org.id] END,
            CASE WHEN catalogue.id IS NULL THEN ARRAY[]::bigint[] ELSE ARRAY[catalogue.id] END
        FROM referentiel.revision_documentaire rev
        JOIN referentiel.document doc ON doc.id = rev.document_id
        LEFT JOIN referentiel.famille fam ON fam.id = doc.famille_id
        LEFT JOIN LATERAL (
            SELECT l.site_id, l.organisation_id, l.catalogue_id
            FROM referentiel.document_lien l
            WHERE l.revision_id = rev.id
            ORDER BY l.id
            LIMIT 1
        ) lien ON true
        LEFT JOIN referentiel.site site ON site.id = lien.site_id
        LEFT JOIN referentiel.catalogue_production catalogue ON catalogue.id = lien.catalogue_id
        LEFT JOIN LATERAL (
            SELECT o.id,
                   CASE WHEN btrim(o.sigle) <> '' THEN o.sigle ELSE o.nom END AS libelle
            FROM referentiel.organisation o
            WHERE o.id = COALESCE(lien.organisation_id, catalogue.organisation_id, site.organisation_id)
        ) org ON true
        LEFT JOIN LATERAL (
            SELECT e.statut FROM referentiel.extraction e
            WHERE e.revision_id = rev.id
            ORDER BY e.id DESC
            LIMIT 1
        ) extraction ON true
        WHERE doc.usage = 'ftp'
          AND COALESCE(extraction.statut, 'recue') <> 'ecartee'
          AND NOT EXISTS (
              SELECT 1 FROM referentiel.revision_version rv
              WHERE rv.revision_id = rev.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM referentiel.document_lien l
              WHERE l.revision_id = rev.id AND l.reference_id IS NOT NULL
          )
          AND NOT EXISTS (
              SELECT 1 FROM referentiel.document_lien l
              WHERE l.revision_id = rev.id
                AND l.nature = 'catalogue_production'
                AND l.reference_id IS NULL
          )
    """


_COLUMNS = (
    "id", "kind", "statut", "selectable", "code", "nom", "designation_documentaire",
    "categorie", "categorie_code",
    "type_libelle", "type_code", "libelle_source",
    "famille", "famille_code", "organisation", "organisation_id", "site", "site_id",
    "catalogue", "catalogue_id", "reference_id", "produit_id", "version_id",
    "formulation_id", "revision_id", "document_id", "reprise_revision_id",
    "reprise_document_id", "numero", "date", "fichier", "note",
)


def _optional_int(value):
    if value in (None, ""):
        return None
    return int(value)


def _entry(row) -> dict:
    values = list(row)
    item = {}
    for index, name in enumerate(_COLUMNS):
        value = values[index]
        if name in {
            "organisation_id", "site_id", "catalogue_id", "reference_id", "produit_id",
            "version_id", "formulation_id", "revision_id", "document_id",
            "reprise_revision_id", "reprise_document_id",
        }:
            item[name] = _optional_int(value)
        elif name == "selectable":
            item[name] = bool(value)
        else:
            item[name] = "" if value is None else value
    item["selectable"] = item["statut"] in {"published", "revision"} and item["selectable"]
    item["traitement"] = {
        "published": "publiee",
        "revision": "verification",
        "pending": "verification",
        "archived": "retiree",
    }.get(item["statut"], "brouillon")
    item["disponibilite"] = {
        "archived": "retiree",
        "suspended": "suspendue",
    }.get(item["statut"], "disponible")
    item["validite"] = "non_renseignee"
    return item


def _attach_validity(connection, entries: list[dict]) -> None:
    """Lit d'abord les dates de la version publiée. Le brouillon ne sert qu'aux fiches historiques sans dates."""
    today = date.today().isoformat()
    version_ids = [int(item["version_id"]) for item in entries if item.get("version_id")]
    stored = {}
    if version_ids:
        found = connection.execute(
            """
            SELECT id, debut_validite, fin_validite
            FROM referentiel.version_technique
            WHERE id = ANY(%s)
            """,
            (version_ids,),
        ).fetchall()
        stored = {int(row[0]): row for row in found}
    revisions = [
        int(item["revision_id"])
        for item in entries
        if item.get("revision_id") and not (item.get("version_id") and stored.get(int(item["version_id"])) and stored[int(item["version_id"])][2])
    ]
    texts = {}
    if revisions:
        found = connection.execute(
            """
            SELECT DISTINCT ON (brouillon.revision_id)
                   brouillon.revision_id,
                   COALESCE(item->'original'->>'valeur_texte', item->'original'->>'valeur', '')
            FROM referentiel.verification_brouillon brouillon
            CROSS JOIN LATERAL jsonb_array_elements(COALESCE(brouillon.contenu->'resultats', '[]'::jsonb)) item
            WHERE brouillon.revision_id = ANY(%s)
              AND lower(COALESCE(item->'original'->>'libelle', '')) LIKE '%%engagement du producteur%%'
            ORDER BY brouillon.revision_id, brouillon.enregistre_le DESC, brouillon.extraction_id DESC
            """,
            (revisions,),
        ).fetchall()
        texts = {int(item[0]): item[1] for item in found}
    for item in entries:
        version = stored.get(int(item["version_id"])) if item.get("version_id") else None
        fin = "" if version is None or version[2] is None else version[2].isoformat()
        debut = "" if version is None or version[1] is None else version[1].isoformat()
        text = texts.get(int(item["revision_id"])) if item.get("revision_id") else ""
        if fin:
            item["engagement_texte"] = text or ""
            item["debut_validite"] = debut
            item["fin_validite"] = fin
            item["validite"] = validity_state(fin=fin, today=today)
        else:
            bounds = documented_interval(text or "")
            item["engagement_texte"] = text or ""
            item["debut_validite"] = bounds["debut"]
            item["fin_validite"] = bounds["fin"]
            item["validite"] = validity_state(fin=bounds["fin"], today=today) if text else "non_renseignee"
        if item["validite"] == "expiree":
            item["selectable"] = False


def library_entries(connection, raw: dict | None = None) -> dict:
    filters = _filters(raw or {})
    limit = max(1, min(_int((raw or {}).get("limit"), 40), 80))
    offset = max(0, _int((raw or {}).get("offset"), 0))
    where, params = _where(filters)
    rows = connection.execute(
        _entries_sql(_availability_ready(connection))
        + f"""
        SELECT id, kind, statut, selectable, code, nom, designation_documentaire, categorie, categorie_code,
               type_libelle, type_code, libelle_source,
               famille, famille_code, organisation_nom, organisation_id, site_nom, site_id,
               catalogue_nom, catalogue_id, reference_id, produit_id, version_id,
               formulation_id, revision_id, document_id, reprise_revision_id,
               reprise_document_id, numero, date_document, fichier, note,
               count(*) OVER() AS total
        FROM entries
        WHERE {where}
        ORDER BY lower(code), lower(nom), id
        LIMIT %s OFFSET %s
        """,
        (*params, limit, offset),
    ).fetchall()
    total = int(rows[0][-1]) if rows else 0
    if not rows and offset:
        counted = connection.execute(
            _entries_sql(_availability_ready(connection)) + f"SELECT count(*) FROM entries WHERE {where}",
            params,
        ).fetchone()
        total = int(counted[0] if counted else 0)
    entries = [_entry(row) for row in rows]
    _attach_validity(connection, entries)
    return {
        "entrees": entries,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def library_facets(connection, dimension: str, raw: dict | None = None) -> dict:
    if dimension not in _DIMENSIONS:
        raise FtpDocumentError("Parcours de bibliothèque inconnu.")
    filters = _filters(raw or {})
    where, params = _where(filters, "e")
    include_empty = str((raw or {}).get("avec_vides") or "") in {"1", "true", "oui"}
    if dimension == "family":
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT e.famille_code, max(e.famille), count(*)
            FROM entries e
            WHERE {where} AND e.famille_code <> ''
            GROUP BY e.famille_code
            ORDER BY max(e.famille)
            """,
            params,
        ).fetchall()
        entries = [
            {"id": None, "code": row[0], "libelle": row[1], "nombre": int(row[2])}
            for row in rows
        ]
    elif dimension == "category":
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT (array_agg(e.categorie_code ORDER BY e.categorie_code))[1],
                   (array_agg(e.categorie ORDER BY e.categorie))[1],
                   count(*)
            FROM entries e
            WHERE {where} AND e.categorie_code <> ''
            GROUP BY {_fold_sql('e.categorie_code')}
            ORDER BY 2
            """,
            params,
        ).fetchall()
        entries = [
            {"id": None, "code": row[0], "libelle": row[1], "nombre": int(row[2])}
            for row in rows
        ]
    elif dimension == "type":
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT (array_agg(e.type_code ORDER BY e.type_code))[1],
                   (array_agg(e.type_libelle ORDER BY e.type_libelle))[1],
                   count(*)
            FROM entries e
            WHERE {where} AND e.type_code <> ''
            GROUP BY {_fold_sql('e.type_code')}
            ORDER BY 2
            """,
            params,
        ).fetchall()
        entries = [
            {"id": None, "code": row[0], "libelle": row[1], "nombre": int(row[2])}
            for row in rows
        ]
    elif dimension == "site":
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT s.id,
                   CASE
                       WHEN btrim(COALESCE(o.sigle, '')) <> '' THEN o.sigle || ' · ' || s.nom
                       WHEN btrim(COALESCE(o.nom, '')) <> '' THEN o.nom || ' · ' || s.nom
                       ELSE s.nom
                   END,
                   count(e.id),
                   s.organisation_id,
                   s.type_site
            FROM referentiel.site s
            LEFT JOIN referentiel.organisation o ON o.id = s.organisation_id
            LEFT JOIN entries e ON s.id = ANY(e.site_ids) AND ({where})
            WHERE s.actif IS TRUE
            GROUP BY s.id, s.nom, o.sigle, o.nom, s.organisation_id, s.type_site
            HAVING %s OR count(e.id) > 0
            ORDER BY 2
            """,
            (*params, include_empty),
        ).fetchall()
        entries = []
        for row in rows:
            label = row[1]
            if row[4] == "carriere" and "carrière" not in str(label):
                label = f"{label} · carrière (granulats)"
            entries.append({
                "id": int(row[0]),
                "code": str(int(row[0])),
                "libelle": label,
                "nombre": int(row[2]),
                "organisation_id": None if row[3] is None else int(row[3]),
            })
    elif dimension == "organisation":
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT o.id,
                   CASE WHEN btrim(o.sigle) <> '' THEN o.sigle ELSE o.nom END,
                   count(e.id)
            FROM referentiel.organisation o
            LEFT JOIN entries e ON o.id = ANY(e.organisation_ids) AND ({where})
            WHERE EXISTS (
                SELECT 1 FROM referentiel.site_organisation so WHERE so.organisation_id = o.id
                UNION ALL
                SELECT 1 FROM referentiel.catalogue_production c WHERE c.organisation_id = o.id
                UNION ALL
                SELECT 1 FROM referentiel.produit_organisation po WHERE po.organisation_id = o.id
                UNION ALL
                SELECT 1 FROM referentiel.site s WHERE s.organisation_id = o.id
            )
            GROUP BY o.id, o.sigle, o.nom
            HAVING %s OR count(e.id) > 0
            ORDER BY 2
            """,
            (*params, include_empty),
        ).fetchall()
        entries = [
            {"id": int(row[0]), "code": str(int(row[0])), "libelle": row[1], "nombre": int(row[2])}
            for row in rows
        ]
    else:
        rows = connection.execute(
            _entries_sql(_availability_ready(connection))
            + f"""
            SELECT c.id, c.titre, count(e.id)
            FROM referentiel.catalogue_production c
            LEFT JOIN entries e ON c.id = ANY(e.catalogue_ids) AND ({where})
            GROUP BY c.id, c.titre
            HAVING %s OR count(e.id) > 0
            ORDER BY c.titre
            """,
            (*params, include_empty),
        ).fetchall()
        entries = [
            {"id": int(row[0]), "code": str(int(row[0])), "libelle": row[1], "nombre": int(row[2])}
            for row in rows
        ]
    return {"dimension": dimension, "entrees": entries}
