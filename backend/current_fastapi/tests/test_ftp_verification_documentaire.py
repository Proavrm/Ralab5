"""Une métadonnée documentaire ne devient pas un paramètre technique."""
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_verification import _require_ready

import pytest


def test_une_metadonnee_documentaire_n_exige_pas_de_parametre():
    _require_ready({"resolution": "documentaire"}, "Date étude")


def test_une_ligne_en_attente_bloque_la_publication():
    with pytest.raises(FtpDocumentError):
        _require_ready({"resolution": "attente"}, "ITSR")
