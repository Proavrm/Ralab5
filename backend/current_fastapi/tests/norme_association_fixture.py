"""Association normative de test. N'écrit pas le référentiel officiel."""
from __future__ import annotations

from app.core.database import connect_db
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema
from app.repositories.norme_referentiel_repository import NormeReferentielRepository
from app.services.norme_associations import configuration, replace_configuration


def _align_sequence(connection, table: str) -> None:
    connection.execute(
        f"SELECT setval(pg_get_serial_sequence('core.{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 1), true)"
    )


def ensure_principal_association(essai_code: str, *, code: str | None = None, edition_date: str = "2010-09-01") -> dict:
    repository = NormeReferentielRepository()
    canonical = code or f"ZZ-{essai_code}-DOC01"
    connection = connect_db()
    try:
        current = configuration(connection, essai_code)
        if current.get("principal") and current["principal"].get("edition_id"):
            return current["principal"]
        for table in (
            "qualite_normes",
            "qualite_norme_editions",
            "qualite_essai_references_historique",
            "qualite_methodologie_normes",
        ):
            try:
                _align_sequence(connection, table)
            except Exception:
                connection.rollback()
        connection.commit()
        existing = connection.execute(
            "SELECT id FROM qualite_normes WHERE canonical_code = ?",
            (canonical,),
        ).fetchone()
    finally:
        connection.close()
    if existing:
        norme_id = int(existing["id"])
        norme = repository.get(norme_id) or {}
        editions = norme.get("editions") if isinstance(norme.get("editions"), list) else []
        edition = editions[0] if editions else repository.create_edition(
            norme_id,
            EditionWriteSchema(issue_date=edition_date, lifecycle="publiee", declared_lifecycle="publiee"),
        )
    else:
        norme = repository.create(NormeCreateSchema(canonical_code=canonical, title=f"Norme de test {essai_code}"))
        norme_id = int(norme["uid"])
        edition = repository.create_edition(
            norme_id,
            EditionWriteSchema(issue_date=edition_date, lifecycle="publiee", declared_lifecycle="publiee"),
        )
    repository.set_reference_edition(norme_id, edition["uid"])
    connection = connect_db()
    try:
        replace_configuration(
            connection,
            essai_code,
            principal_norme_id=norme_id,
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable-test",
            justification=f"Association de test {essai_code}",
        )
        connection.commit()
        return configuration(connection, essai_code)["principal"]
    finally:
        connection.close()
