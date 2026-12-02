"""Liste d'opposition de la prospection : détection, blocage avant envoi, persistance."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bleublanccloud.cli import app
from bleublanccloud.prospection import lire_suivi
from bleublanccloud.prospection_envoi import MessageRecu, analyser_boite, executer
from bleublanccloud.prospection_opposition import (
    STATUT_OPPOSITION,
    ajouter_opposition,
    charger_opposition,
    demande_opposition,
    entrees_pour,
)
from tests.test_prospection_envoi import (
    JOUR,
    REGLAGES,
    FauxSmtp,
    a_contacter,
    classeur,
    destinataire,
)

VILLIERS = (
    "Bonjour,\n\nNous souhaitons ne plus recevoir de message de votre part.\n\n"
    "Cordialement,\n\nM. X\nService courrier\nMairie de Villiers-sur-Marne"
)
NOTRE_MAIL = (
    "Si vous préférez ne plus recevoir de message de ma part, dites-le-moi simplement.\n"
    "Belle journée,\nBerachem Markria"
)


@pytest.mark.parametrize(
    "texte",
    [
        VILLIERS,
        "Merci de nous désinscrire de votre liste.",
        "Merci de ne plus nous contacter.",
        "STOP",
        "Plus de mails s'il vous plaît.",
        "Nous ne souhaitons pas être sollicités : merci de ne plus nous écrire.",
    ],
)
def test_demandes_d_opposition_reconnues(texte: str) -> None:
    assert demande_opposition(texte)


@pytest.mark.parametrize(
    "texte",
    [
        # Réponse positive qui cite notre mail (et sa phrase de désinscription)
        f"Oui, envoyez-nous le badge, merci !\n\nLe 10 nov. 2026, Berachem a écrit :\n{NOTRE_MAIL}",
        f"Avec plaisir pour le badge.\n> {NOTRE_MAIL}",
        f"Bonjour, je transmets au service communication.\n{NOTRE_MAIL}",
        "Merci, nous sommes ravis de cette note !",
    ],
)
def test_reponses_normales_non_confondues(texte: str) -> None:
    assert not demande_opposition(texte)


def test_liste_bloque_commune_adresse_et_domaine(tmp_path: Path) -> None:
    chemin = tmp_path / "prive" / "opposition.txt"
    ajouter_opposition(chemin, ["villiers-94079", "mairie-villiers94.com"], "test", JOUR)
    liste = charger_opposition(chemin)
    assert liste.bloque(destinataire(slug="villiers-94079"))
    # Domaine bloqué : toute adresse de la mairie, même trouvée plus tard
    assert liste.bloque(destinataire(courriel=None, contact_nominatif="dsi@mairie-villiers94.com"))
    assert not liste.bloque(destinataire())
    assert chemin.stat().st_mode & 0o777 == 0o600
    # Idempotent, et commentaires ignorés à la relecture
    assert ajouter_opposition(chemin, ["MAIRIE-VILLIERS94.COM"], "encore", JOUR) == []
    assert len(charger_opposition(chemin)) == 2


def test_webmail_jamais_bloque_en_entier() -> None:
    assert entrees_pour("x-12345", "mairie.x@orange.fr") == ["x-12345", "mairie.x@orange.fr"]
    assert entrees_pour("x-12345", "accueil@ville-x.fr") == [
        "x-12345",
        "accueil@ville-x.fr",
        "ville-x.fr",
    ]


def test_analyse_boite_opposition_l_emporte_et_suit_apres_reponse() -> None:
    envoye = destinataire(statut="Réponse reçue", date_envoi=date(2026, 11, 1))
    expediteurs: dict[str, str] = {}
    message = MessageRecu(
        expediteur="Service Courrier <courrier@mairie-nantes.example>",
        sujet="RE: Nantes passe à la note A",
        date=date(2026, 11, 5),
        corps=VILLIERS,
    )
    statuts = analyser_boite([message], [envoye], expediteurs=expediteurs)
    assert statuts == {"nantes-44109": STATUT_OPPOSITION}
    assert expediteurs == {"nantes-44109": "courrier@mairie-nantes.example"}
    # Une réponse ordinaire ne fait pas redescendre une ligne déjà « Réponse reçue »
    ordinaire = MessageRecu(
        expediteur="courrier@mairie-nantes.example",
        sujet="RE: Nantes",
        date=date(2026, 11, 5),
        corps="Merci !",
    )
    assert analyser_boite([ordinaire], [envoye]) == {}


def test_execution_enregistre_l_opposition_et_n_envoie_plus(tmp_path: Path) -> None:
    chemin = classeur(
        tmp_path,
        {
            "nantes-44109": {
                **a_contacter("contact@nantes.example"),
                "Statut": "Envoyé",
                "Date mail envoyé": datetime(2026, 10, 1),
            },
            "albi-81004": a_contacter("contact@albi.example"),
        },
    )
    opposition = chemin.parent / "opposition.txt"
    smtp = FauxSmtp()
    bilan = executer(
        chemin,
        REGLAGES,
        smtp,
        jour=JOUR,
        attendre=lambda _: None,
        chemin_opposition=opposition,
        messages_recus=[
            MessageRecu("contact@nantes.example", "RE: Nantes", date(2026, 10, 5), VILLIERS)
        ],
    )
    assert bilan.oppositions == ["nantes-44109"]
    assert [slug for slug, _ in bilan.envoyes] == ["albi-81004"]  # pas de relance à Nantes
    suivi = lire_suivi(chemin)
    assert suivi["nantes-44109"]["Statut"] == STATUT_OPPOSITION
    assert "Opposition reçue" in suivi["nantes-44109"]["Notes"]
    assert {"nantes-44109", "contact@nantes.example", "nantes.example"} <= set(
        charger_opposition(opposition).entrees
    )


def test_liste_prime_sur_le_classeur(tmp_path: Path) -> None:
    """Commune « À contacter » dans un classeur régénéré, mais dans la liste : aucun envoi."""
    chemin = classeur(tmp_path, {"albi-81004": a_contacter("contact@albi.example")})
    opposition = chemin.parent / "opposition.txt"
    ajouter_opposition(opposition, ["albi.example"], "test", JOUR)
    smtp = FauxSmtp()
    bilan = executer(
        chemin, REGLAGES, smtp, jour=JOUR, attendre=lambda _: None, chemin_opposition=opposition
    )
    assert bilan.envoyes == [] and smtp.envoyes == []


def test_cli_opposer(tmp_path: Path) -> None:
    chemin = tmp_path / "opposition.txt"
    lanceur = CliRunner()
    resultat = lanceur.invoke(
        app,
        [
            "prospection",
            "opposer",
            "villiers-94079",
            "mairie-villiers94.com",
            "--vers",
            str(chemin),
        ],
    )
    assert resultat.exit_code == 0, resultat.output
    assert charger_opposition(chemin).entrees == {"villiers-94079", "mairie-villiers94.com"}
    encore = lanceur.invoke(
        app, ["prospection", "opposer", "villiers-94079", "--vers", str(chemin)]
    )
    assert "Déjà présent" in encore.output
