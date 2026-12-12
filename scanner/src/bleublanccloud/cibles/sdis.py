"""Services d'incendie et de secours (SDIS, SDMIS du Rhône…), d'après l'API « Annuaire de
l'administration et des services publics » (DILA), voir ADR-0007.

Source officielle et tenue à jour : un SDIS par département, avec le site web déclaré dans
l'annuaire. Comme pour les autres imports, seuls le nom, le type, le site web et la commune
sont demandés : jamais d'adresse électronique ni de téléphone.

Le code de type « sdis » (champ `pivot`) est celui du référentiel de l'annuaire ; s'il ne
renvoie rien, la commande le signale au lieu d'enregistrer une liste vide.
"""

from __future__ import annotations

from collections import defaultdict

import httpx

from bleublanccloud.cibles.annuaire import (
    ServiceAnnuaire,
    choisir_service_principal,
    telecharger_services,
)
from bleublanccloud.modeles import Organisation

PIVOT_SDIS = "sdis"
SOURCE = "annuaire:sdis"


def departement_depuis_insee(code_insee: str | None) -> str | None:
    """Département d'une commune : « 01053 » → « 01 », « 2A004 » → « 2A », « 97411 » → « 974 »."""
    if not code_insee or len(code_insee) != 5:
        return None
    return code_insee[:3] if code_insee.startswith("97") else code_insee[:2]


def slug_sdis(departement: str) -> str:
    return f"sdis-{departement.lower()}"


def construire_sdis(services: list[ServiceAnnuaire]) -> tuple[list[Organisation], list[str]]:
    """Une organisation par département (le service principal avec site web, si l'annuaire en
    liste plusieurs). Renvoie aussi les services écartés (sans département ou sans site), pour
    l'aperçu de la commande."""
    par_departement: dict[str, list[ServiceAnnuaire]] = defaultdict(list)
    ecartes: list[str] = []
    for service in services:
        departement = departement_depuis_insee(service.code_insee_commune)
        if departement is None:
            ecartes.append(f"{service.nom} (commune inconnue)")
            continue
        par_departement[departement].append(service)
    organisations: list[Organisation] = []
    for departement, candidats in sorted(par_departement.items()):
        principal = choisir_service_principal(candidats)
        if principal is None or not principal.site_principal:
            ecartes.append(f"{candidats[0].nom} (dép. {departement}, sans site web)")
            continue
        organisations.append(
            Organisation(
                slug=slug_sdis(departement),
                nom=principal.nom,
                type="sdis",
                code_commune=principal.code_insee_commune,
                departement=departement,
                site_web=principal.site_principal,
                source=SOURCE,
            )
        )
    return organisations, ecartes


async def telecharger_sdis(client: httpx.AsyncClient) -> list[ServiceAnnuaire]:
    """Tous les services de type « sdis » de l'annuaire (champs utiles seulement)."""
    return await telecharger_services(client, PIVOT_SDIS)
