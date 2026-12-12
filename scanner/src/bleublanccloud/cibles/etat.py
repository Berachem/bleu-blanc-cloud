"""Sites de l'État (ministères, grands services en ligne, opérateurs nationaux), d'après la
liste tenue à la main `referentiels/etat.yaml` (une source par site), voir ADR-0008.

Organisations nationales : aucun département ni région (pas de carte de situation, hors des
moyennes par territoire).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, HttpUrl

from bleublanccloud.configuration import DOSSIER_REFERENTIELS
from bleublanccloud.modeles import Organisation

CHEMIN_ETAT = DOSSIER_REFERENTIELS / "etat.yaml"
SOURCE = "referentiel:etat.yaml"


class SiteEtat(BaseModel):
    slug: str = Field(pattern=r"^etat-[a-z0-9]+(?:-[a-z0-9]+)*$")
    nom: str
    categorie: Literal["ministere", "service_en_ligne", "operateur"]
    site_web: HttpUrl
    sources: list[HttpUrl] = Field(min_length=1)
    remarque: str | None = None
    a_verifier: bool = True


def charger_sites_etat(chemin: Path = CHEMIN_ETAT) -> list[SiteEtat]:
    donnees = yaml.safe_load(chemin.read_text(encoding="utf-8")) or []
    return [SiteEtat.model_validate(entree) for entree in donnees]


def construire_sites_etat(sites: list[SiteEtat]) -> list[Organisation]:
    """Une organisation par site ; un slug ou un site en double est une erreur de la liste."""
    organisations: dict[str, Organisation] = {}
    domaines: set[str] = set()
    for site in sites:
        if site.slug in organisations:
            raise ValueError(f"etat.yaml : slug en double « {site.slug} »")
        domaine = (site.site_web.host or "").removeprefix("www.")
        if domaine in domaines:
            raise ValueError(f"etat.yaml : site en double « {domaine} »")
        domaines.add(domaine)
        organisations[site.slug] = Organisation(
            slug=site.slug,
            nom=site.nom,
            type="etat",
            site_web=str(site.site_web),
            source=SOURCE,
        )
    return sorted(organisations.values(), key=lambda o: o.slug)
