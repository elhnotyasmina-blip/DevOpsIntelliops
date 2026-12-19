"""Politique déterministe de routage des notifications de l'Agent 3."""

from app.contracts.analyse import Analyse, Criticality
from app.contracts.event import Environment
from app.contracts.notification import Channel


class RoutingPolicy:
    """Sélectionne les canaux selon l'environnement et la criticité."""

    def select_channels(
        self,
        analyse: Analyse,
    ) -> tuple[Channel, ...]:
        """Retourne les canaux sélectionnés dans un ordre déterministe."""

        if analyse.environment == Environment.PRODUCTION:
            if analyse.criticality == Criticality.CRITICAL:
                return (
                    Channel.DASHBOARD,
                    Channel.EMAIL,
                    Channel.TEAMS,
                )

            if analyse.criticality == Criticality.HIGH:
                return (
                    Channel.DASHBOARD,
                    Channel.EMAIL,
                )

        if analyse.environment == Environment.STAGING:
            if analyse.criticality in (
                Criticality.HIGH,
                Criticality.CRITICAL,
            ):
                return (
                    Channel.DASHBOARD,
                    Channel.EMAIL,
                )

        return (Channel.DASHBOARD,)
