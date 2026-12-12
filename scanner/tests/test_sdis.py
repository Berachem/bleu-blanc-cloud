"""Import des services d'incendie et de secours (SDIS) depuis l'Annuaire de l'administration,
sans réseau (réponses simulées avec respx), voir ADR-0007."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from bleublanccloud.cibles.annuaire import URL_EXPORT, ServiceAnnuaire
from bleublanccloud.cibles.sdis import (
    SOURCE_COMPLEMENT,
    ComplementSdis,
    charger_complements,
    construire_sdis,
    departement_depuis_insee,
    est_redirection,
    slug_sdis,
)
from bleublanccloud.cli import app
from bleublanccloud.stockage.base import DOSSIER_MIGRATIONS, Base


def enregistrement(nom: str, insee: str, site: str | None) -> dict[str, str]:
    """Enregistrement au format réel de l'annuaire (listes JSON sérialisées en texte)."""
    return {
        "nom": nom,
        "code_insee_commune": insee,
        "site_internet": json.dumps([{"libelle": "", "valeur": site}] if site else []),
        "pivot": json.dumps([{"type_service_local": "sdis", "code_insee_commune": [insee]}]),
    }


ENREGISTREMENTS = [
    enregistrement(
        "Service départemental d'incendie et de secours - Exempleville",
        "44109",
        "https://sdis.example/",
    ),
    enregistrement("SDIS fictif de Corse", "2A004", "https://sdis-corse.example/"),
    enregistrement("SDIS fictif d'outre-mer", "97411", "https://sdis-om.example/"),
    enregistrement("SDIS sans site", "33063", None),
    # Une mairie renvoyée par le filtre approximatif « like » : écartée (type non confirmé)
    {
        "nom": "Mairie - Exempleville",
        "code_insee_commune": "44109",
        "site_internet": json.dumps([{"libelle": "", "valeur": "https://mairie.example/"}]),
        "pivot": json.dumps([{"type_service_local": "mairie", "code_insee_commune": ["44109"]}]),
    },
]


def service(nom: str, insee: str | None, sites: list[str]) -> ServiceAnnuaire:
    return ServiceAnnuaire(nom=nom, pivots=["sdis"], sites=sites, code_insee_commune=insee)


@pytest.mark.parametrize(
    ("insee", "attendu"),
    [
        ("01053", "01"),
        ("2A004", "2A"),
        ("2B033", "2B"),
        ("97411", "974"),
        (None, None),
        ("123", None),
    ],
)
def test_departement_depuis_insee(insee: str | None, attendu: str | None) -> None:
    assert departement_depuis_insee(insee) == attendu


def test_un_sdis_par_departement_avec_site() -> None:
    organisations, ecartes = construire_sdis(
        [
            service("SDIS - Antenne nord", "44001", ["https://antenne.example/"]),
            service("SDIS de Loire-Atlantique", "44109", ["https://sdis44.example/"]),
            service("SDIS sans site", "33063", []),
            service("SDIS sans commune", None, ["https://x.example/"]),
        ]
    )
    assert [(o.slug, o.nom, o.site_web) for o in organisations] == [
        ("sdis-44", "SDIS de Loire-Atlantique", "https://sdis44.example/")
    ]
    assert all(o.type == "sdis" and o.departement == "44" for o in organisations)
    assert len(ecartes) == 2
    assert slug_sdis("2A") == "sdis-2a"


@respx.mock
def test_apercu_puis_enregistrement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chemin = tmp_path / "base.db"
    monkeypatch.setenv("CHEMIN_BASE_SQLITE", str(chemin))
    with Base(chemin) as base:
        base.enregistrer_territoire("departement", "44", "Loire-Atlantique", "52")
    respx.get(URL_EXPORT).mock(return_value=httpx.Response(200, json=ENREGISTREMENTS))
    lanceur = CliRunner()

    apercu = lanceur.invoke(app, ["cibles", "sdis"])
    assert apercu.exit_code == 0, apercu.output
    assert "Aperçu seulement" in apercu.output
    assert "SDIS sans site" in apercu.output  # écarté et signalé
    with Base(chemin) as base:
        assert base.organisations() == []  # rien n'est écrit sans --enregistrer

    resultat = lanceur.invoke(app, ["cibles", "sdis", "--enregistrer"])
    assert resultat.exit_code == 0, resultat.output
    with Base(chemin) as base:
        par_slug = {o.organisation.slug: o.organisation for o in base.organisations()}
    assert sorted(par_slug) == ["sdis-2a", "sdis-44", "sdis-974"]
    assert par_slug["sdis-44"].type == "sdis"
    assert par_slug["sdis-44"].region == "52"
    assert par_slug["sdis-974"].departement == "974"


@respx.mock
def test_annuaire_vide_signale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHEMIN_BASE_SQLITE", str(tmp_path / "base.db"))
    respx.get(URL_EXPORT).mock(return_value=httpx.Response(200, json=[]))
    resultat = CliRunner().invoke(app, ["cibles", "sdis"])
    assert resultat.exit_code == 1


def test_migration_008_conserve_organisations_et_scans(tmp_path: Path) -> None:
    chemin = tmp_path / "ancienne.db"
    connexion = sqlite3.connect(chemin)
    connexion.execute("CREATE TABLE migrations (version TEXT PRIMARY KEY, appliquee_le TEXT)")
    for fichier in sorted(DOSSIER_MIGRATIONS.glob("00[1-7]_*.sql")):
        connexion.executescript(fichier.read_text(encoding="utf-8"))
        connexion.execute("INSERT INTO migrations VALUES (?, '2026-12-01')", (fichier.stem,))
    connexion.execute(
        "INSERT INTO organisations (id, slug, nom, type, source, cree_le) "
        "VALUES (1, 'chu-x', 'CHU X', 'hopital', 'test', '2026-12-01')"
    )
    connexion.execute(
        "INSERT INTO scans (id, organisation_id, domaine, debut, statut, version_methodo) "
        "VALUES (7, 1, 'chu.example', '2026-12-01T00:00:00', 'termine', '1.2')"
    )
    connexion.commit()
    connexion.close()

    with Base(chemin) as base:  # applique la migration 008
        assert [o.organisation.slug for o in base.organisations()] == ["chu-x"]
        assert base.connexion.execute("SELECT COUNT(*) FROM scans").fetchone()[0] == 1
        assert base.connexion.execute("PRAGMA foreign_key_check").fetchall() == []
        base.connexion.execute(
            "INSERT INTO organisations (slug, nom, type, source, cree_le) "
            "VALUES ('sdis-01', 'SDIS X', 'sdis', 'test', '2026-12-01')"
        )


REDIRECTION = "https://api.api-engagement.beta.gouv.fr/r/campaign/6798f79ca1/x"


def test_lien_de_redirection_ignore() -> None:
    assert est_redirection(REDIRECTION)
    assert not est_redirection("https://www.sdis01.fr/")
    organisations, ecartes = construire_sdis(
        [service("SDIS des Alpes fictives", "06088", [REDIRECTION])]
    )
    assert organisations == []  # jamais le service de redirection à la place du SDIS
    assert ecartes == ["SDIS des Alpes fictives (dép. 06, sans site web)"]


def test_complement_seulement_sans_site_dans_l_annuaire() -> None:
    complements = {
        d: ComplementSdis.model_validate(
            {
                "departement": d,
                "site_web": f"https://sdis{d}.example/",
                "sources": ["https://source.example/"],
            }
        )
        for d in ("06", "44")
    }
    organisations, ecartes = construire_sdis(
        [
            service("SDIS 06", "06088", [REDIRECTION]),
            service("SDIS 44", "44109", ["https://annuaire44.example/"]),
        ],
        complements,
    )
    par_dep = {o.departement: o for o in organisations}
    assert par_dep["06"].site_web == "https://sdis06.example/"
    assert par_dep["06"].source == SOURCE_COMPLEMENT
    assert par_dep["44"].site_web == "https://annuaire44.example/"  # l'annuaire prime
    assert ecartes == []


def test_complements_reels_valides_et_sources() -> None:
    complements = charger_complements()
    assert complements, "sdis_complements.yaml vide ou illisible"
    for departement, complement in complements.items():
        assert complement.departement == departement
        assert complement.sources
        assert not est_redirection(str(complement.site_web))
