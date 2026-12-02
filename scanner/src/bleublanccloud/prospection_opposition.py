"""Liste d'opposition de la prospection : communes, adresses et domaines qui ne veulent plus
recevoir de message (« Nous souhaitons ne plus recevoir de message de votre part »).

Fichier texte PRIVÉ sur le serveur (donnees/prive/opposition.txt, jamais versionné ni publié),
une entrée par ligne : slug de commune, adresse e-mail ou domaine, suivie d'un commentaire
facultatif après « # » (date, motif). Elle est lue avant CHAQUE envoi et ne dépend pas du
classeur : une régénération du classeur ou une nouvelle adresse trouvée ne peut pas la
contourner. Une entrée n'est jamais retirée automatiquement.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from bleublanccloud.prospection_envoi import Destinataire

NOM_FICHIER: Final = "opposition.txt"
STATUT_OPPOSITION: Final = "Ne plus contacter"

# Messageries grand public : on bloque l'adresse, jamais le domaine entier
WEBMAILS: Final = frozenset(
    {
        "gmail.com", "orange.fr", "wanadoo.fr", "free.fr", "laposte.net", "sfr.fr",
        "outlook.fr", "outlook.com", "hotmail.fr", "hotmail.com", "live.fr", "yahoo.fr",
        "yahoo.com", "icloud.com", "bbox.fr", "neuf.fr",
    }
)  # fmt: skip

# Formulations d'une demande d'opposition dans une réponse (sujet ou corps)
MOTIF_OPPOSITION: Final = re.compile(
    r"ne\s+(?:plus|pas)\s+(?:recevoir|être\s+(?:contacté|sollicité)|nous\s+(?:écrire|"
    r"contacter|solliciter|envoyer))"
    r"|d[ée]sinscri"
    r"|d[ée]sabonn"
    r"|retire[rz]?\s+(?:nous|notre\s+adresse|cette\s+adresse)\s+de\s+vos"
    r"|plus\s+(?:aucun|de)\s+(?:mails?|messages?|courriels?|sollicitations?)"
    r"|^\s*stop\s*$",
    re.IGNORECASE | re.MULTILINE,
)


# Début de la citation du message d'origine dans une réponse : tout ce qui suit est ignoré
MOTIF_CITATION: Final = re.compile(
    r"^\s*(?:le\s.{0,120}a\s+écrit\s*:|on\s.{0,120}wrote\s*:|-{2,}\s*(?:message\s+d'origine|"
    r"original\s+message)|de\s*:\s|from\s*:\s|envoyé\s*:\s|sent\s*:\s)",
    re.IGNORECASE | re.MULTILINE,
)
# Nos propres phrases (proposition de désinscription des mails), parfois recopiées sans « > »
PHRASES_DES_MAILS: Final = ("si vous préférez ne plus recevoir de message de ma part",)


def texte_de_la_reponse(texte: str) -> str:
    """Texte écrit par l'expéditeur : sans la citation du mail d'origine (lignes « > »,
    « Le … a écrit : », « De : »…) ni nos propres phrases recopiées."""
    debut = MOTIF_CITATION.search(texte)
    if debut:
        texte = texte[: debut.start()]
    lignes = [ligne for ligne in texte.splitlines() if not ligne.lstrip().startswith(">")]
    propre = "\n".join(lignes)
    for phrase in PHRASES_DES_MAILS:
        propre = re.sub(re.escape(phrase), " ", propre, flags=re.IGNORECASE)
    return propre


def demande_opposition(texte: str) -> bool:
    """Le message demande-t-il à ne plus être contacté ? Seul le texte écrit par
    l'expéditeur compte (la citation de notre mail, qui propose la désinscription, est
    ignorée)."""
    return bool(MOTIF_OPPOSITION.search(texte_de_la_reponse(texte)))


def _normaliser(entree: str) -> str:
    return entree.strip().lower().strip("<>").strip()


def domaine(adresse: str) -> str:
    return _normaliser(adresse).rsplit("@", 1)[-1]


@dataclass(frozen=True)
class ListeOpposition:
    entrees: frozenset[str] = frozenset()

    def __len__(self) -> int:
        return len(self.entrees)

    def adresse_bloquee(self, adresse: str | None) -> bool:
        if not adresse or "@" not in adresse:
            return False
        adresse = _normaliser(adresse)
        return adresse in self.entrees or domaine(adresse) in self.entrees

    def bloque(self, destinataire: Destinataire) -> bool:
        """Commune (slug) opposée, ou l'une de ses adresses connues bloquée (adresse exacte
        ou domaine entier)."""
        if _normaliser(destinataire.slug) in self.entrees:
            return True
        adresses = (
            destinataire.courriel,
            destinataire.contact_nominatif,
            destinataire.adresse_fonctionnelle,
            destinataire.adresse_utilisee,
        )
        return any(self.adresse_bloquee(a) for a in adresses)


def charger_opposition(chemin: Path) -> ListeOpposition:
    """Liste du fichier (vide s'il n'existe pas encore)."""
    if not chemin.is_file():
        return ListeOpposition()
    entrees = set()
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        entree = _normaliser(ligne.split("#", 1)[0])
        if entree:
            entrees.add(entree)
    return ListeOpposition(frozenset(entrees))


def entrees_pour(slug: str, adresse: str | None) -> list[str]:
    """Entrées à ajouter pour une réponse d'opposition : la commune, l'adresse de l'expéditeur
    et son domaine (sauf messagerie grand public)."""
    entrees = [slug]
    if adresse and "@" in adresse:
        entrees.append(_normaliser(adresse))
        if domaine(adresse) not in WEBMAILS:
            entrees.append(domaine(adresse))
    return entrees


def ajouter_opposition(
    chemin: Path, entrees: Iterable[str], motif: str, jour: date | None = None
) -> list[str]:
    """Ajoute les entrées absentes (fichier créé au besoin, droits restreints) ; renvoie les
    entrées réellement ajoutées."""
    actuelle = charger_opposition(chemin)
    nouvelles = []
    for entree in entrees:
        entree = _normaliser(entree)
        if entree and entree not in actuelle.entrees and entree not in nouvelles:
            nouvelles.append(entree)
    if not nouvelles:
        return []
    jour = jour or date.today()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    neuf = not chemin.exists()
    with chemin.open("a", encoding="utf-8") as fichier:
        if neuf:
            fichier.write(
                "# Liste d'opposition de la prospection (PRIVÉE : jamais versionnée ni publiée).\n"
                "# Une entrée par ligne : slug de commune, adresse e-mail ou domaine.\n"
            )
        for entree in nouvelles:
            fichier.write(f"{entree}  # {jour.isoformat()} {motif}\n")
    if neuf:
        chemin.chmod(0o600)
    return nouvelles
