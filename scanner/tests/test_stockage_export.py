"""Tests du stockage SQLite, de l'export statique, des schémas et des alternatives."""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bleublanccloud.analyse.alternatives import choisir_alternatives
from bleublanccloud.analyse.score import VERSION_METHODO, calculer_score
from bleublanccloud.cli import app
from bleublanccloud.export.demonstration import generer_demonstration
from bleublanccloud.export.schemas import ecrire_schema, schema_donnees_site
from bleublanccloud.export.site_statique import domaine_organisation, exporter
from bleublanccloud.modeles import (
    Constat,
    EntreeIndex,
    MetaExport,
    Organisation,
    OrganisationExport,
    RapportIA,
    ResultatScan,
    Retrait,
)
from bleublanccloud.referentiels import Referentiels
from bleublanccloud.stockage.base import Base


def organisation(slug: str = "exempleville-99999", **champs: object) -> Organisation:
    donnees: dict[str, object] = {
        "slug": slug,
        "nom": "Commune d'Exempleville",
        "type": "commune",
        "code_commune": "99999",
        "departement": "33",
        "region": "75",
        "population": 48_200,
        "site_web": "https://www.exempleville.fr/",
        "source": "test",
    }
    donnees.update(champs)
    return Organisation.model_validate(donnees)


def resultat(domaine: str = "exempleville.fr", jour: int = 1) -> ResultatScan:
    constats = [
        Constat(sonde="ip", categorie="hebergement", cle="hebergeur", valeur="51.91.0.1",
                fournisseur_id="ovhcloud", niveau="A", preuve={"ip": "51.91.0.1"}),
        Constat(sonde="dns", categorie="messagerie", cle="mx", valeur="v.mail.protection.outlook.com",  # noqa: E501
                fournisseur_id="microsoft", niveau="D"),
        Constat(sonde="dns", categorie="dns", cle="ns", valeur="dns10.ovh.net",
                fournisseur_id="ovhcloud", niveau="A"),
        Constat(sonde="http", categorie="services_tiers", cle="script_tiers", valeur="YouTube",
                fournisseur_id="google", niveau="D",
                preuve={"regle": "youtube", "type_service": "videos"}),
        Constat(sonde="http", categorie="mesure_audience", cle="cookie", valeur="Google Analytics",
                fournisseur_id="google", niveau="D",
                preuve={"regle": "google-analytics", "type_service": "analytique"}),
    ]  # fmt: skip
    date = datetime(2026, 9, jour, 3, tzinfo=UTC)
    return ResultatScan(
        domaine=domaine,
        debut=date,
        fin=date,
        statut="termine",
        sondes_reussies=["dns", "http"],
        constats=constats,
    )


@pytest.fixture
def base() -> Base:
    with Base(":memory:") as b:
        yield b  # type: ignore[misc]


def test_migrations_idempotentes(tmp_path: Path) -> None:
    chemin = tmp_path / "donnees" / "test.db"
    with Base(chemin) as b:
        assert b.migrer() == []
    with Base(chemin) as b:
        versions = [r["version"] for r in b.connexion.execute("SELECT version FROM migrations")]
    assert versions == [
        "001_initial", "002_demandes", "003_photos", "004_recalcul", "005_contours",
        "006_universites", "007_hopitaux", "008_sdis", "009_etat",
    ]  # fmt: skip


def test_migration_002_conserve_les_donnees(tmp_path: Path) -> None:
    """La reconstruction de « organisations » ne supprime aucun scan (clés étrangères)."""
    import sqlite3

    from bleublanccloud.stockage.base import DOSSIER_MIGRATIONS

    chemin = tmp_path / "ancienne.db"
    connexion = sqlite3.connect(chemin)
    connexion.execute("PRAGMA foreign_keys = ON")
    connexion.executescript((DOSSIER_MIGRATIONS / "001_initial.sql").read_text())
    connexion.execute("CREATE TABLE migrations (version TEXT PRIMARY KEY, appliquee_le TEXT)")
    connexion.execute("INSERT INTO migrations VALUES ('001_initial', '2026-09-01')")
    connexion.execute(
        "INSERT INTO organisations (id, slug, nom, type, source, cree_le) "
        "VALUES (7, 'ville-00001', 'Ville', 'commune', 'test', '2026-09-01')"
    )
    connexion.execute(
        "INSERT INTO scans (organisation_id, domaine, debut, statut, version_methodo) "
        "VALUES (7, 'ville.fr', '2026-09-01T03:00:00+00:00', 'termine', '1.2')"
    )
    connexion.commit()
    connexion.close()

    with Base(chemin) as b:
        assert b.connexion.execute("SELECT COUNT(*) FROM scans").fetchone()[0] == 1
        assert b.organisation_par_slug("ville-00001") is not None
        assert b.connexion.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert b.connexion.execute("PRAGMA foreign_key_check").fetchall() == []
        # Le nouveau type est accepté, un type inconnu toujours refusé
        b.enregistrer_organisation(
            organisation("site-demande-fr", type="sur_demande", source="demande")
        )
        with pytest.raises(sqlite3.IntegrityError):
            b.connexion.execute(
                "INSERT INTO organisations (slug, nom, type, source, cree_le) "
                "VALUES ('x', 'x', 'inconnu', 'x', 'x')"
            )
        # La cascade fonctionne toujours après la reconstruction
        b.connexion.execute("DELETE FROM organisations WHERE id = 7")
        assert b.connexion.execute("SELECT COUNT(*) FROM scans").fetchone()[0] == 0


def test_organisation_upsert(base: Base) -> None:
    identifiant = base.enregistrer_organisation(organisation())
    meme = base.enregistrer_organisation(organisation(population=50_000, site_web=None))
    assert identifiant == meme
    enregistree = base.organisation_par_slug("exempleville-99999")
    assert enregistree is not None
    assert enregistree.organisation.population == 50_000
    # Un site web absent lors d'une mise à jour ne doit pas effacer le précédent
    assert enregistree.organisation.site_web == "https://www.exempleville.fr/"
    assert base.organisation_par_slug("inconnue") is None


def test_organisations_tri_et_filtre(base: Base) -> None:
    base.enregistrer_organisation(organisation("a", population=10))
    base.enregistrer_organisation(organisation("b", population=1000))
    base.enregistrer_organisation(organisation("c", population=None, site_web=None))
    assert [o.organisation.slug for o in base.organisations()] == ["b", "a", "c"]
    assert [o.organisation.slug for o in base.organisations(avec_site=True, limite=1)] == ["b"]


def test_scan_aller_retour(base: Base) -> None:
    org_id = base.enregistrer_organisation(organisation())
    res = resultat()
    score = calculer_score(res.constats, res.sondes_reussies)
    scan_id = base.enregistrer_scan(org_id, res, score, VERSION_METHODO)
    relu = base.scan(scan_id)
    assert relu is not None
    assert relu.resultat == res
    assert relu.score == score
    assert base.scan(9999) is None


def test_dernier_scan_et_historique(base: Base) -> None:
    org_id = base.enregistrer_organisation(organisation())
    for jour in (1, 8, 15):
        res = resultat(jour=jour)
        base.enregistrer_scan(org_id, res, calculer_score(res.constats), VERSION_METHODO)
    base.enregistrer_scan(org_id, resultat(jour=22), None, VERSION_METHODO)
    dernier = base.dernier_scan(org_id)
    assert dernier is not None and dernier.resultat.debut.day == 15
    sans_score = base.dernier_scan(org_id, avec_score=False)
    assert sans_score is not None and sans_score.score is None
    assert len(base.historique_scores(org_id)) == 3


def test_rapports_ia_cache(base: Base) -> None:
    org_id = base.enregistrer_organisation(organisation())
    scan_id = base.enregistrer_scan(org_id, resultat(), None, VERSION_METHODO)
    rapport = RapportIA(resume_decideur="Résumé.", points_forts=[], risques=[], plan_migration=[])
    base.enregistrer_rapport(scan_id, "empreinte", "modele", "1.0", None, erreur="invalide")
    assert base.rapport_en_cache("empreinte", "modele", "1.0") is None
    base.enregistrer_rapport(scan_id, "empreinte", "modele", "1.0", rapport, jetons=(100, 50))
    cache = base.rapport_en_cache("empreinte", "modele", "1.0")
    assert cache is not None and cache.contenu == rapport
    assert base.rapport_en_cache("empreinte", "autre-modele", "1.0") is None
    assert base.rapport_du_scan(scan_id) is not None


def test_territoires_et_retraits(base: Base) -> None:
    base.enregistrer_territoire("departement", "33", "Gironde", "75")
    base.enregistrer_territoire("departement", "33", "Gironde", "75")
    assert base.territoires("departement") == {"33": ("Gironde", "75")}
    base.synchroniser_retraits({"a.fr": Retrait(domaine="a.fr", date_demande="2026-01-01")})
    assert base.connexion.execute("SELECT COUNT(*) FROM retraits").fetchone()[0] == 1


def test_statistiques_inconnus(base: Base) -> None:
    res = resultat()
    res.constats.append(
        Constat(sonde="ip", categorie="hebergement", cle="hebergeur", valeur="192.0.2.1",
                niveau="inconnu", preuve={"asn": 64500, "nom_as": "PETIT HEBERGEUR"})
    )  # fmt: skip
    res.constats.append(
        Constat(
            sonde="dns", categorie="dns", cle="ns", valeur="ns1.prestataire.fr", niveau="inconnu"
        )
    )
    base.enregistrer_scan(None, res, None, VERSION_METHODO)
    stats = base.statistiques_inconnus()
    assert ("hebergement", "AS64500 PETIT HEBERGEUR", 1) in stats
    assert ("dns", "prestataire.fr", 1) in stats


def _inconnu(categorie: str, valeur: str, **preuve: object) -> Constat:
    cle = {"hebergement": "hebergeur", "messagerie": "mx", "dns": "ns"}[categorie]
    return Constat(
        sonde="dns", categorie=categorie, cle=cle, valeur=valeur, niveau="inconnu", preuve=preuve
    )  # type: ignore[arg-type]


def test_statistiques_inconnus_dernier_scan_par_organisation(base: Base) -> None:
    premiere = base.enregistrer_organisation(organisation("premiere-00001"))
    seconde = base.enregistrer_organisation(organisation("seconde-00002", nom="Seconde"))

    # Première organisation : trois scans successifs, seul le plus récent compte
    for jour, asn in ((1, 64500), (8, 64500), (15, 64501)):
        res = resultat(jour=jour)
        res.constats = [_inconnu("messagerie", f"mx{jour}.exemple.fr", asn=asn, nom_as="AS TEST")]
        base.enregistrer_scan(premiere, res, None, VERSION_METHODO)
    # Seconde organisation : deux MX dans le même AS, comptés une seule fois
    res = resultat("seconde.fr", jour=15)
    res.constats = [
        _inconnu("messagerie", "mx1.seconde.fr", asn=64501, nom_as="AS TEST"),
        _inconnu("messagerie", "mx2.seconde.fr", asn=64501, nom_as="AS TEST"),
        _inconnu("dns", "ns1.hebergeur-inconnu.fr"),
    ]
    base.enregistrer_scan(seconde, res, None, VERSION_METHODO)
    # Scan unitaire sans organisation : le plus récent pour ce domaine seulement
    for jour, asn in ((2, 64502), (3, 64503)):
        res = resultat("unitaire.fr", jour=jour)
        res.constats = [_inconnu("hebergement", "192.0.2.1", asn=asn, nom_as="UNITAIRE")]
        base.enregistrer_scan(None, res, None, VERSION_METHODO)

    assert base.statistiques_inconnus() == [
        ("messagerie", "AS64501 AS TEST", 2),
        ("dns", "hebergeur-inconnu.fr", 1),
        ("hebergement", "AS64503 UNITAIRE", 1),
    ]
    assert base.statistiques_inconnus(limite=1) == [("messagerie", "AS64501 AS TEST", 2)]


# --------------------------------------------------------------------------- #
# Alternatives et export
# --------------------------------------------------------------------------- #


def test_choisir_alternatives(referentiels: Referentiels) -> None:
    res = resultat()
    score = calculer_score(res.constats)
    ids = [a.id for a in choisir_alternatives(score, res.constats, referentiels.alternatives)]
    assert "peertube" in ids  # vidéos
    assert "matomo-auto-heberge" in ids  # mesure d'audience
    assert "suite-territoriale" in ids  # messagerie
    assert not any(referentiels.alternatives[i].categorie == "hebergement" for i in ids)


def test_alternatives_cdn_prioritaire(referentiels: Referentiels) -> None:
    constats = [
        Constat(sonde="ip", categorie="hebergement", cle="cdn", valeur="104.16.1.1",
                fournisseur_id="cloudflare", niveau="C"),
    ]  # fmt: skip
    score = calculer_score(constats, ["dns"])
    ids = [a.id for a in choisir_alternatives(score, constats, referentiels.alternatives)]
    assert ids[0] == "bunny-cdn"


def test_exporter(base: Base, referentiels: Referentiels, tmp_path: Path) -> None:
    base.enregistrer_territoire("departement", "33", "Gironde", "75")
    base.enregistrer_territoire("region", "75", "Nouvelle-Aquitaine")
    org_id = base.enregistrer_organisation(organisation())
    res = resultat()
    base.enregistrer_scan(org_id, res, calculer_score(res.constats), VERSION_METHODO)
    sans_scan = base.enregistrer_organisation(organisation("sans-scan", nom="Sans scan"))
    assert sans_scan
    (tmp_path / "organisations").mkdir()
    (tmp_path / "organisations" / "ancienne.json").write_text("{}")

    rapport = exporter(base, referentiels, tmp_path)
    assert rapport.nombre_organisations == 1
    assert rapport.fichiers_supprimes == 1

    meta = MetaExport.model_validate_json((tmp_path / "meta.json").read_text())
    assert meta.nombre_organisations == 1 and meta.version_methodo == VERSION_METHODO
    index = [
        EntreeIndex.model_validate(e) for e in json.loads((tmp_path / "index.json").read_text())
    ]
    assert [e.slug for e in index] == ["exempleville-99999"]
    detail = OrganisationExport.model_validate_json(
        (tmp_path / "organisations" / "exempleville-99999.json").read_text()
    )
    assert detail.departement_nom == "Gironde"
    assert detail.region_nom == "Nouvelle-Aquitaine"
    assert set(detail.fournisseurs) == {"ovhcloud", "microsoft", "google"}
    assert detail.fournisseurs["microsoft"].niveau == "D"
    assert detail.alternatives
    departements = json.loads((tmp_path / "departements.json").read_text())
    assert departements[0]["code"] == "33" and departements[0]["nombre_organisations"] == 1
    assert len(json.loads((tmp_path / "alternatives.json").read_text())) == len(
        referentiels.alternatives
    )
    texte = (tmp_path / "organisations" / "exempleville-99999.json").read_text()
    assert "@" not in texte.replace("@context", "")  # aucune adresse e-mail exportée


def test_exporter_ignore_les_retraits(
    base: Base, referentiels: Referentiels, tmp_path: Path
) -> None:
    org_id = base.enregistrer_organisation(organisation())
    res = resultat()
    base.enregistrer_scan(org_id, res, calculer_score(res.constats), VERSION_METHODO)
    avec_retrait = dataclasses.replace(
        referentiels,
        retraits={"exempleville.fr": Retrait(domaine="exempleville.fr", date_demande="2026-01-01")},
    )
    rapport = exporter(base, avec_retrait, tmp_path)
    assert rapport.nombre_organisations == 0
    assert rapport.ignorees == ["exempleville-99999 (retrait demandé)"]


def test_domaine_organisation() -> None:
    assert domaine_organisation(organisation()) == "exempleville.fr"
    assert domaine_organisation(organisation(site_web=None)) is None
    assert domaine_organisation(organisation(site_web="pas une url")) is None


def test_schema_donnees_site(tmp_path: Path) -> None:
    schema = schema_donnees_site()
    assert {"MetaExport", "EntreeIndex", "OrganisationExport", "Constat", "Score"} <= set(
        schema["$defs"]
    )
    chemin = ecrire_schema(tmp_path)
    assert json.loads(chemin.read_text())["title"] == "DonneesSite"


def test_demonstration(referentiels: Referentiels) -> None:
    organisations = generer_demonstration(referentiels)
    notes = {o.score.note for o in organisations}
    assert notes == {"A", "B", "C", "D", "E"}
    assert all(o.domaine.endswith(".example") for o in organisations)
    assert all(o.slug.endswith("-demo") for o in organisations)
    for o in organisations:
        for etape in o.rapport_ia.contenu.plan_migration if o.rapport_ia else []:
            assert etape.alternative_id is None or etape.alternative_id in referentiels.alternatives


def test_cli_export_demo_schemas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHEMIN_BASE_SQLITE", str(tmp_path / "base.db"))
    from bleublanccloud import configuration

    configuration.obtenir_parametres.cache_clear()
    lanceur = CliRunner()
    assert lanceur.invoke(app, ["demo", "--vers", str(tmp_path / "demo")]).exit_code == 0
    assert (tmp_path / "demo" / "meta.json").exists()
    assert lanceur.invoke(app, ["schemas", "--vers", str(tmp_path / "types")]).exit_code == 0
    resultat_export = lanceur.invoke(app, ["exporter", "--vers", str(tmp_path / "export")])
    assert resultat_export.exit_code == 0, resultat_export.output
    assert "0 organisation" in resultat_export.output
    configuration.obtenir_parametres.cache_clear()


def test_exporter_recalcule_un_score_d_une_ancienne_methodologie(
    base: Base, referentiels: Referentiels, tmp_path: Path
) -> None:
    org_id = base.enregistrer_organisation(organisation())
    res = resultat()
    res.constats = [
        Constat(sonde="ip", categorie="hebergement", cle="hebergeur", valeur="192.0.2.1",
                niveau="inconnu"),
        Constat(sonde="dns", categorie="messagerie", cle="mx", valeur="mx.ovh.net",
                fournisseur_id="ovhcloud", niveau="A"),
        Constat(sonde="dns", categorie="dns", cle="ns", valeur="ns.inconnu.fr", niveau="inconnu"),
    ]  # fmt: skip
    ancien = calculer_score(res.constats).model_copy(update={"version_methodo": "1.0"})
    ancien = ancien.model_copy(update={"provisoire": False, "couverture": 100.0})
    base.enregistrer_scan(org_id, res, ancien, "1.0")

    exporter(base, referentiels, tmp_path)
    detail = OrganisationExport.model_validate_json(
        (tmp_path / "organisations" / "exempleville-99999.json").read_text()
    )
    assert detail.score.version_methodo == VERSION_METHODO
    assert detail.score.provisoire and detail.score.couverture == 65.0
    [entree] = json.loads((tmp_path / "index.json").read_text())
    assert entree["note_provisoire"] is True


def test_export_fiches_sur_demande_hors_statistiques(
    base: Base, referentiels: Referentiels, tmp_path: Path
) -> None:
    base.enregistrer_territoire("departement", "33", "Gironde", "75")
    commune = base.enregistrer_organisation(organisation())
    res = resultat()
    base.enregistrer_scan(commune, res, calculer_score(res.constats), VERSION_METHODO)
    demande = base.enregistrer_organisation(
        organisation("sur-demande-exemple-fr", nom="exemple.fr", type="sur_demande",
                     departement="33", site_web="https://exemple.fr/", source="demande")
    )  # fmt: skip
    res_demande = resultat("exemple.fr", jour=20)
    base.enregistrer_scan(demande, res_demande, calculer_score(res_demande.constats), "1.2")

    exporter(base, referentiels, tmp_path)
    meta = MetaExport.model_validate_json((tmp_path / "meta.json").read_text())
    assert (meta.nombre_organisations, meta.nombre_sur_demande) == (1, 1)
    # La date de campagne ne suit pas les analyses sur demande
    assert meta.date_campagne == res.debut
    index = json.loads((tmp_path / "index.json").read_text())
    assert {e["slug"]: e["type"] for e in index} == {
        "exempleville-99999": "commune",
        "sur-demande-exemple-fr": "sur_demande",
    }
    [gironde] = json.loads((tmp_path / "departements.json").read_text())
    assert gironde["nombre_organisations"] == 1
    assert (tmp_path / "organisations" / "sur-demande-exemple-fr.json").exists()


def test_campagne_ignore_les_fiches_sur_demande(base: Base) -> None:
    from bleublanccloud.campagne import preparer_cibles

    base.enregistrer_organisation(organisation())
    base.enregistrer_organisation(
        organisation("sur-demande-exemple-fr", type="sur_demande",
                     site_web="https://exemple.fr/", source="demande")
    )  # fmt: skip
    cibles, _ = preparer_cibles(base.organisations(), lambda _: False)
    assert [c.domaine for c in cibles] == ["exempleville.fr"]


# --------------------------------------------------------------------------- #
# Historique des scores (courbe d'évolution des fiches)
# --------------------------------------------------------------------------- #


def _scan_a(base: Base, org_id: int, jour: int, heure: int = 3, score: int | None = None) -> int:
    res = resultat(jour=jour)
    res.debut = res.fin = datetime(2026, 9, jour, heure, tzinfo=UTC)
    calcule = calculer_score(res.constats)
    if score is not None:
        calcule = calcule.model_copy(update={"score_global": score})
    return base.enregistrer_scan(org_id, res, calcule, VERSION_METHODO)


def test_historique_scores_points(base: Base) -> None:
    org_id = base.enregistrer_organisation(organisation())
    premier = _scan_a(base, org_id, 1, score=40)
    _scan_a(base, org_id, 8)
    points = base.historique_scores(org_id)
    assert points[0].scan_id == premier
    assert points[0].score == 40
    assert points[0].debut == datetime(2026, 9, 1, 3, tzinfo=UTC)
    assert points[0].version_methodo == VERSION_METHODO
    assert points[0].provisoire is False


def test_export_historique_un_point_par_jour(
    base: Base, referentiels: Referentiels, tmp_path: Path
) -> None:
    org_id = base.enregistrer_organisation(organisation())
    _scan_a(base, org_id, 1, score=40)
    _scan_a(base, org_id, 8, heure=3, score=45)
    _scan_a(base, org_id, 8, heure=9, score=52)  # même jour : seul le dernier compte
    # Score d'une ancienne méthodologie : écarté (non comparable)
    ancien = resultat(jour=3)
    score_ancien = calculer_score(ancien.constats).model_copy(update={"version_methodo": "1.0"})
    base.enregistrer_scan(org_id, ancien, score_ancien, "1.0")
    _scan_a(base, org_id, 15)

    exporter(base, referentiels, tmp_path)
    detail = OrganisationExport.model_validate_json(
        (tmp_path / "organisations" / "exempleville-99999.json").read_text()
    )
    assert [p.date.day for p in detail.historique] == [1, 8, 15]
    assert [p.score for p in detail.historique][:2] == [40, 52]
    assert detail.historique[0].note == "D"  # note recalculée depuis le score (40)
    dernier = detail.historique[-1]
    assert (dernier.score, dernier.note) == (detail.score.score_global, detail.score.note)


def test_export_historique_une_seule_analyse(
    base: Base, referentiels: Referentiels, tmp_path: Path
) -> None:
    org_id = base.enregistrer_organisation(organisation())
    _scan_a(base, org_id, 1)
    exporter(base, referentiels, tmp_path)
    detail = OrganisationExport.model_validate_json(
        (tmp_path / "organisations" / "exempleville-99999.json").read_text()
    )
    assert len(detail.historique) == 1


def test_recalcul_de_tout_l_historique_bilan_limite_aux_scores_publies(
    base: Base, referentiels: Referentiels
) -> None:
    from bleublanccloud.recalcul import recalculer_scores

    org_id = base.enregistrer_organisation(organisation())
    _scan_a(base, org_id, 1, score=99)  # score enregistré périmé : sera recalculé
    _scan_a(base, org_id, 8, score=99)
    bilan = recalculer_scores(base, referentiels, appliquer=True, tous=True)
    assert bilan.scans_modifies == 2  # tout l'historique est remis à jour…
    assert len(bilan.changements) == 1  # …mais le bilan ne cite que le score publié
    assert all(p.score != 99 for p in base.historique_scores(org_id))
