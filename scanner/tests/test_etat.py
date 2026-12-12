"""Import des sites de l'État (liste sourcée, sans réseau), voir ADR-0008."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bleublanccloud.cibles.etat import SiteEtat, charger_sites_etat, construire_sites_etat
from bleublanccloud.cli import app
from bleublanccloud.stockage.base import DOSSIER_MIGRATIONS, Base


def site(slug: str = "etat-exemple", site_web: str = "https://exemple.example/") -> SiteEtat:
    return SiteEtat.model_validate(
        {
            "slug": slug,
            "nom": "Ministère de l'Exemple",
            "categorie": "ministere",
            "site_web": site_web,
            "sources": [site_web],
        }
    )


def test_liste_reelle_valide_et_sourcee() -> None:
    sites = charger_sites_etat()
    assert len(sites) >= 25
    assert all(s.sources for s in sites)
    assert {s.categorie for s in sites} == {"ministere", "service_en_ligne", "operateur"}
    organisations = construire_sites_etat(sites)  # aucun slug ni site en double
    assert len(organisations) == len(sites)
    assert all(o.type == "etat" and o.departement is None for o in organisations)


def test_slug_et_site_en_double_refuses() -> None:
    with pytest.raises(ValueError, match="slug en double"):
        construire_sites_etat([site(), site()])
    with pytest.raises(ValueError, match="site en double"):
        construire_sites_etat(
            [site("etat-a"), site("etat-b", site_web="https://www.exemple.example/")]
        )


@pytest.mark.parametrize("slug", ["exemple", "etat-", "etat-Majuscule", "etat-a--b"])
def test_slug_invalide_refuse(slug: str) -> None:
    with pytest.raises(ValueError):
        site(slug)


def test_apercu_puis_enregistrement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chemin = tmp_path / "base.db"
    monkeypatch.setenv("CHEMIN_BASE_SQLITE", str(chemin))
    lanceur = CliRunner()

    apercu = lanceur.invoke(app, ["cibles", "etat"])
    assert apercu.exit_code == 0, apercu.output
    assert "Aperçu seulement" in apercu.output
    with Base(chemin) as base:
        assert base.organisations() == []  # rien n'est écrit sans --enregistrer

    resultat = lanceur.invoke(app, ["cibles", "etat", "--enregistrer"])
    assert resultat.exit_code == 0, resultat.output
    with Base(chemin) as base:
        par_slug = {o.organisation.slug: o.organisation for o in base.organisations()}
    assert len(par_slug) == len(charger_sites_etat())
    assert par_slug["etat-impots"].type == "etat"
    assert par_slug["etat-impots"].departement is None


def test_migration_009_conserve_organisations_et_accepte_etat(tmp_path: Path) -> None:
    chemin = tmp_path / "ancienne.db"
    connexion = sqlite3.connect(chemin)
    connexion.execute("CREATE TABLE migrations (version TEXT PRIMARY KEY, appliquee_le TEXT)")
    for fichier in sorted(DOSSIER_MIGRATIONS.glob("00[1-8]_*.sql")):
        connexion.executescript(fichier.read_text(encoding="utf-8"))
        connexion.execute("INSERT INTO migrations VALUES (?, '2026-12-01')", (fichier.stem,))
    connexion.execute(
        "INSERT INTO organisations (id, slug, nom, type, source, cree_le) "
        "VALUES (1, 'sdis-44', 'SDIS 44', 'sdis', 'test', '2026-12-01')"
    )
    connexion.execute(
        "INSERT INTO scans (id, organisation_id, domaine, debut, statut, version_methodo) "
        "VALUES (7, 1, 'sdis.example', '2026-12-01T00:00:00', 'termine', '1.2')"
    )
    connexion.commit()
    connexion.close()

    with Base(chemin) as base:  # applique la migration 009
        assert [o.organisation.slug for o in base.organisations()] == ["sdis-44"]
        assert base.connexion.execute("SELECT COUNT(*) FROM scans").fetchone()[0] == 1
        assert base.connexion.execute("PRAGMA foreign_key_check").fetchall() == []
        base.connexion.execute(
            "INSERT INTO organisations (slug, nom, type, source, cree_le) "
            "VALUES ('etat-x', 'Site X', 'etat', 'test', '2026-12-01')"
        )
