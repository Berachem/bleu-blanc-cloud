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
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import yaml
from pydantic import BaseModel, Field, HttpUrl

from bleublanccloud.cibles.annuaire import (
    ServiceAnnuaire,
    choisir_service_principal,
    telecharger_services,
)
from bleublanccloud.configuration import DOSSIER_REFERENTIELS
from bleublanccloud.modeles import Organisation

PIVOT_SDIS = "sdis"
SOURCE = "annuaire:sdis"
SOURCE_COMPLEMENT = "referentiel:sdis_complements.yaml"
CHEMIN_COMPLEMENTS = DOSSIER_REFERENTIELS / "sdis_complements.yaml"

# Liens de redirection parfois déclarés comme « site » dans l'annuaire (ex. campagne de
# recrutement de volontaires) : analyser ce service à la place du SDIS fausserait la note.
HOTES_REDIRECTION = ("api-engagement.beta.gouv.fr",)


class ComplementSdis(BaseModel):
    """Site officiel d'un SDIS absent de l'annuaire, avec sa source (sdis_complements.yaml)."""

    departement: str = Field(pattern=r"^(\d{2}|2[AB]|97\d)$")
    site_web: HttpUrl
    sources: list[HttpUrl] = Field(min_length=1)
    remarque: str | None = None
    a_verifier: bool = True


def charger_complements(chemin: Path = CHEMIN_COMPLEMENTS) -> dict[str, ComplementSdis]:
    donnees = yaml.safe_load(chemin.read_text(encoding="utf-8")) or []
    complements = [ComplementSdis.model_validate(entree) for entree in donnees]
    return {c.departement: c for c in complements}


def est_redirection(url: str) -> bool:
    hote = (urlsplit(url).hostname or "").lower()
    return any(hote == h or hote.endswith(f".{h}") for h in HOTES_REDIRECTION)


def sans_redirection(service: ServiceAnnuaire) -> ServiceAnnuaire:
    """Le service, sans les liens de redirection parmi ses sites."""
    return service.model_copy(
        update={"sites": [s for s in service.sites if not est_redirection(s)]}
    )


def departement_depuis_insee(code_insee: str | None) -> str | None:
    """Département d'une commune : « 01053 » → « 01 », « 2A004 » → « 2A », « 97411 » → « 974 »."""
    if not code_insee or len(code_insee) != 5:
        return None
    return code_insee[:3] if code_insee.startswith("97") else code_insee[:2]


def slug_sdis(departement: str) -> str:
    return f"sdis-{departement.lower()}"


def construire_sdis(
    services: list[ServiceAnnuaire], complements: dict[str, ComplementSdis] | None = None
) -> tuple[list[Organisation], list[str]]:
    """Une organisation par département (le service principal avec site web, si l'annuaire en
    liste plusieurs). Les liens de redirection ne comptent pas comme site ; à défaut de site
    dans l'annuaire, le complément sourcé du département est utilisé. Renvoie aussi les
    services écartés (sans département ou sans site), pour l'aperçu de la commande."""
    complements = complements or {}
    par_departement: dict[str, list[ServiceAnnuaire]] = defaultdict(list)
    ecartes: list[str] = []
    for service in map(sans_redirection, services):
        departement = departement_depuis_insee(service.code_insee_commune)
        if departement is None:
            ecartes.append(f"{service.nom} (commune inconnue)")
            continue
        par_departement[departement].append(service)
    organisations: list[Organisation] = []
    for departement, candidats in sorted(par_departement.items()):
        principal = choisir_service_principal(candidats) or candidats[0]
        complement = complements.get(departement)
        if principal.site_principal:
            site, source = principal.site_principal, SOURCE
        elif complement:
            site, source = str(complement.site_web), SOURCE_COMPLEMENT
        else:
            ecartes.append(f"{principal.nom} (dép. {departement}, sans site web)")
            continue
        organisations.append(
            Organisation(
                slug=slug_sdis(departement),
                nom=principal.nom,
                type="sdis",
                code_commune=principal.code_insee_commune,
                departement=departement,
                site_web=site,
                source=source,
            )
        )
    return organisations, ecartes


async def telecharger_sdis(client: httpx.AsyncClient) -> list[ServiceAnnuaire]:
    """Tous les services de type « sdis » de l'annuaire (champs utiles seulement)."""
    return await telecharger_services(client, PIVOT_SDIS)
