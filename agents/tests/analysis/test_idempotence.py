"""Idempotence : un même origin_id n'est accepté qu'une fois."""

from app.agents.analysis.idempotence import DepotIdempotenceMemoire


def test_premier_passage_est_nouveau() -> None:
    depot = DepotIdempotenceMemoire()

    assert depot.marquer("gitlab:pipeline:48213") is True


def test_second_passage_est_un_doublon() -> None:
    depot = DepotIdempotenceMemoire()
    depot.marquer("gitlab:pipeline:48213")

    assert depot.marquer("gitlab:pipeline:48213") is False


def test_deux_origin_id_differents_sont_independants() -> None:
    depot = DepotIdempotenceMemoire()
    depot.marquer("gitlab:pipeline:48213")

    assert depot.marquer("gitlab:pipeline:48214") is True
