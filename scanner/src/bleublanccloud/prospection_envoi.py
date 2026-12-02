"""Envoi programmé des mails de la prospection badge « Note A » (classeur privé).

Lancé par `bbcloud prospection envoyer` (timer systemd du mardi au jeudi, 9 h 05) :

1. relit la boîte de réception (IMAP) : une réponse d'une mairie passe sa ligne en
   « Réponse reçue », un message de non-distribution en « Adresse introuvable » ;
2. envoie au plus le quota du jour (rodage puis croisière), avec une pause aléatoire de
   quelques minutes entre deux mails : premiers envois, puis une relance unique après le délai ;
3. note la date d'envoi (ou de relance) et le statut dans le classeur après CHAQUE mail.

Seules les lignes « À contacter » (premier mail) et « Envoyé » (relance) sont concernées :
« Pas intéressé », « Réponse reçue », « Ne plus contacter », « Badge intégré »… ne reçoivent
plus rien. Une réponse qui demande à ne plus être contacté passe la ligne en « Ne plus
contacter » et ajoute la commune, l'adresse et son domaine à la liste d'opposition privée
(prospection_opposition), vérifiée avant chaque envoi, indépendamment du classeur.
Les adresses ne quittent jamais le serveur : ni journal détaillé, ni publication.
"""

from __future__ import annotations

import contextlib
import email.utils
import imaplib
import random
import re
import smtplib
import ssl
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.parser import BytesParser
from email.policy import default as politique_defaut
from pathlib import Path
from string import Template
from typing import Any, Literal

from bleublanccloud.analyse.score import VERSION_METHODO, note_depuis_score
from bleublanccloud.prospection import (
    ADRESSE_FONCTIONNELLE,
    ADRESSE_UTILISEE,
    CONTACT_NOMINATIF,
    DATE_ENVOI,
    DATE_RELANCE,
    _openpyxl,
)
from bleublanccloud.prospection_opposition import (
    STATUT_OPPOSITION,
    ListeOpposition,
    ajouter_opposition,
    charger_opposition,
    demande_opposition,
    entrees_pour,
)
from bleublanccloud.stockage.base import PointEnregistre

DOSSIER_MODELES = Path(__file__).resolve().parent / "courriels"
COLONNES_REQUISES = (
    DATE_ENVOI,
    "Commune",
    "Score",
    "E-mail de contact",
    "Statut",
    DATE_RELANCE,
    "Slug",
)
MOTIF_ADRESSE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,63}$", re.IGNORECASE)
MOTIF_REBOND = re.compile(r"mailer-daemon|postmaster|mail delivery", re.IGNORECASE)
# Réponses automatiques (accusé de réception, absence) : ce ne sont pas de vraies réponses
MOTIF_AUTOMATIQUE = re.compile(
    r"^(r[ée]ponse automatique|accus[ée] de r[ée]ception|absence"
    r"|automatic reply|auto(matic)?[- ]?reply|out of office)",
    re.IGNORECASE,
)
MOIS_IMAP = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
TypeEnvoi = Literal["premier", "felicitations", "relance", "redirection"]
ORDRE_ENVOIS: dict[str, int] = {"relance": 0, "redirection": 0, "felicitations": 1, "premier": 2}
FENETRE_PASSAGE_A_JOURS = 90
"""Passage en A plus ancien : le mail habituel est envoyé (« vient d'obtenir » serait faux)."""


class ClasseurInvalide(RuntimeError):
    """Le classeur ne contient pas les colonnes attendues."""


@dataclass(frozen=True)
class Reglages:
    """Paramètres d'expédition (le mot de passe n'est jamais stocké ici)."""

    adresse: str
    nom: str
    url_site: str
    nombre_a: int
    nombre_analysees: int
    quota_rodage: int = 10
    quota_croisiere: int = 25
    seuil_rodage: int = 50
    delai_relance_jours: int = 14
    pause_min_s: float = 180
    pause_max_s: float = 360

    @property
    def domaine_site(self) -> str:
        return self.url_site.removeprefix("https://").removeprefix("http://").rstrip("/")


@dataclass(frozen=True)
class PassageA:
    """La commune vient d'obtenir la note A : dernière note différente et sa date."""

    note_avant: str
    date_avant: date
    date_passage: date


@dataclass
class Destinataire:
    rang: int
    slug: str
    commune: str
    score: int
    courriel: str | None
    statut: str
    date_envoi: date | None
    date_relance: date | None
    passage_a: PassageA | None = None
    contact_nominatif: str | None = None
    adresse_utilisee: str | None = None
    adresse_fonctionnelle: str | None = None

    def _ciblees(self) -> list[str]:
        """Adresses valides d'une personne ou d'un service, par ordre de priorité."""
        return [
            a
            for a in (self.contact_nominatif, self.adresse_fonctionnelle)
            if a and MOTIF_ADRESSE.match(a)
        ]

    @property
    def adresse_envoi(self) -> str | None:
        """Contact nominatif, puis adresse fonctionnelle (service communication, numérique…),
        puis adresse générique de la mairie."""
        ciblees = self._ciblees()
        if ciblees:
            return ciblees[0]
        if self.courriel and MOTIF_ADRESSE.match(self.courriel):
            return self.courriel
        return None

    @property
    def adresse_contactee(self) -> str | None:
        """Adresse du premier mail : celle notée à l'envoi ; pour un mail parti avant que
        l'adresse ne soit notée, l'adresse générique (seule utilisée à l'époque)."""
        if self.date_envoi:
            return self.adresse_utilisee or self.courriel
        return self.adresse_envoi

    @property
    def ciblee(self) -> bool:
        """Le mail part (ou est parti) vers une personne ou un service, et non vers l'accueil
        de la mairie."""
        adresse = (self.adresse_contactee or "").lower()
        return bool(adresse) and adresse in (a.lower() for a in self._ciblees())

    @property
    def redirection_possible(self) -> str | None:
        """Premier mail parti à l'accueil, et une personne ou un service connu depuis :
        l'adresse vers laquelle rediriger la relance."""
        if self.ciblee:
            return None
        contactee = (self.adresse_contactee or "").lower()
        return next((a for a in self._ciblees() if a.lower() != contactee), None)


@dataclass(frozen=True)
class MessageRecu:
    """Résumé d'un message de la boîte de réception (pour repérer réponses et rebonds)."""

    expediteur: str
    sujet: str
    date: date | None
    corps: str = ""
    automatique: bool = False


@dataclass
class Bilan:
    reponses: list[str] = field(default_factory=list)
    rebonds: list[str] = field(default_factory=list)
    envoyes: list[tuple[str, TypeEnvoi]] = field(default_factory=list)
    erreurs: list[tuple[str, str]] = field(default_factory=list)
    oppositions: list[str] = field(default_factory=list)
    quota: int = 0
    copies_ratees: int = 0


# --------------------------------------------------------------------------- #
# Lecture du classeur
# --------------------------------------------------------------------------- #


def _en_date(valeur: Any) -> date | None:
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str) and valeur.strip():
        for format_date in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(valeur.strip(), format_date).date()
            except ValueError:
                continue
    return None


def colonnes(feuille: Any) -> dict[str, int]:
    """Numéro de colonne de chaque intitulé ; erreur claire si le classeur est trop ancien."""
    numeros = {str(c.value): c.column for c in feuille[1] if c.value}
    manquantes = [c for c in COLONNES_REQUISES if c not in numeros]
    if manquantes:
        raise ClasseurInvalide(
            f"colonnes absentes du classeur : {', '.join(manquantes)}. Relancez d'abord "
            "« uv run --with openpyxl bbcloud prospection badge » (le suivi est conservé)."
        )
    return numeros


def lire_destinataires(
    feuille: Any, passages_a: Mapping[str, PassageA] | None = None
) -> list[Destinataire]:
    numero = colonnes(feuille)
    destinataires: list[Destinataire] = []
    for rang in range(2, feuille.max_row + 1):

        def valeur(intitule: str, rang: int = rang) -> Any:
            return feuille.cell(rang, numero[intitule]).value

        slug = valeur("Slug")
        if not slug:
            continue
        courriel = str(valeur("E-mail de contact") or "").strip() or None

        def facultative(intitule: str, rang: int = rang) -> str | None:
            # Colonnes ajoutées après coup : un classeur plus ancien peut ne pas les avoir
            if intitule not in numero:
                return None
            return str(feuille.cell(rang, numero[intitule]).value or "").strip() or None

        destinataires.append(
            Destinataire(
                rang=rang,
                slug=str(slug),
                commune=str(valeur("Commune") or ""),
                score=int(valeur("Score") or 0),
                courriel=courriel,
                statut=str(valeur("Statut") or ""),
                date_envoi=_en_date(valeur(DATE_ENVOI)),
                date_relance=_en_date(valeur(DATE_RELANCE)),
                passage_a=(passages_a or {}).get(str(slug)),
                contact_nominatif=facultative(CONTACT_NOMINATIF),
                adresse_utilisee=facultative(ADRESSE_UTILISEE),
                adresse_fonctionnelle=facultative(ADRESSE_FONCTIONNELLE),
            )
        )
    return destinataires


def detecter_passage_a(
    points: Sequence[PointEnregistre],
    jour: date,
    fenetre_jours: int = FENETRE_PASSAGE_A_JOURS,
) -> PassageA | None:
    """La commune est-elle passée en A récemment ? Les analyses (recalculées avec les règles
    actuelles) se terminent par une suite de notes A, précédée d'une autre note, et la
    première de ces notes A date de moins de `fenetre_jours`."""
    comparables = sorted(
        (p for p in points if p.version_methodo == VERSION_METHODO), key=lambda p: p.debut
    )
    if not comparables or note_depuis_score(comparables[-1].score) != "A":
        return None
    rang = len(comparables) - 1
    while rang > 0 and note_depuis_score(comparables[rang - 1].score) == "A":
        rang -= 1
    if rang == 0:
        return None  # toujours notée A : pas de passage
    avant, passage = comparables[rang - 1], comparables[rang]
    if (jour - passage.debut.date()).days > fenetre_jours:
        return None
    return PassageA(
        note_avant=note_depuis_score(avant.score),
        date_avant=avant.debut.date(),
        date_passage=passage.debut.date(),
    )


# --------------------------------------------------------------------------- #
# Règles d'envoi
# --------------------------------------------------------------------------- #


def quota_du_jour(destinataires: Iterable[Destinataire], reglages: Reglages, jour: date) -> int:
    """Rodage (10 par jour) tant que moins de 50 premiers mails sont partis, puis croisière.
    Les envois déjà faits aujourd'hui (relance comprise) sont déduits."""
    liste = list(destinataires)
    deja = sum(1 for d in liste if d.date_envoi)
    plafond = reglages.quota_rodage if deja < reglages.seuil_rodage else reglages.quota_croisiere
    aujourd_hui = sum(1 for d in liste if d.date_envoi == jour) + sum(
        1 for d in liste if d.date_relance == jour
    )
    return max(0, plafond - aujourd_hui)


def type_envoi(
    destinataire: Destinataire, jour: date, reglages: Reglages, relances: bool
) -> TypeEnvoi | None:
    """Premier mail, relance unique, ou rien.

    La relance n'est envoyée qu'à une personne ou un service : relancer l'accueil d'une mairie
    ne fait qu'ouvrir un nouveau dossier dans son outil de suivi des demandes. Si le premier
    mail est parti à l'accueil et qu'une personne ou un service est connu depuis, la relance
    lui est envoyée (« redirection »), une seule fois.
    """
    if not destinataire.adresse_envoi:
        return None
    if destinataire.statut == "À contacter" and destinataire.date_envoi is None:
        return "felicitations" if destinataire.passage_a else "premier"
    relance_due = (
        relances
        and destinataire.statut == "Envoyé"
        and destinataire.date_envoi is not None
        and destinataire.date_relance is None
        and jour - destinataire.date_envoi >= timedelta(days=reglages.delai_relance_jours)
    )
    if relance_due and destinataire.ciblee:
        return "relance"
    if relance_due and destinataire.redirection_possible:
        return "redirection"
    return None


def planifier(
    destinataires: list[Destinataire],
    jour: date,
    reglages: Reglages,
    relances: bool,
    maximum: int,
    opposition: ListeOpposition | None = None,
) -> list[tuple[Destinataire, TypeEnvoi]]:
    """Relances d'abord (elles sont dues), puis félicitations (tant que c'est d'actualité),
    puis premiers mails dans l'ordre du classeur. Toute commune, adresse ou domaine de la
    liste d'opposition est écarté, quel que soit son statut dans le classeur."""
    opposition = opposition or ListeOpposition()
    candidats = [
        (d, t)
        for d in destinataires
        if not opposition.bloque(d) and (t := type_envoi(d, jour, reglages, relances))
    ]
    candidats.sort(key=lambda c: (ORDRE_ENVOIS[c[1]], c[0].rang))
    return candidats[:maximum]


# --------------------------------------------------------------------------- #
# Réponses et rebonds
# --------------------------------------------------------------------------- #


def _domaine(adresse: str) -> str:
    return adresse.rsplit("@", 1)[-1].lower().strip(">").strip()


def analyser_boite(
    messages: Iterable[MessageRecu],
    destinataires: Iterable[Destinataire],
    ignorer: str | None = None,
    expediteurs: dict[str, str] | None = None,
) -> dict[str, str]:
    """Nouveau statut par slug : « Réponse reçue », « Ne plus contacter » ou « Adresse
    introuvable ». Pour « Ne plus contacter », l'adresse de l'expéditeur est notée dans
    `expediteurs` (slug → adresse) si le dictionnaire est fourni.

    Réponse : message reçu après l'envoi, venant du domaine de l'adresse contactée, ou dont
    l'objet cite la commune et « la note A » (réponse depuis une autre adresse).
    Rebond : message de non-distribution qui cite l'adresse contactée.
    Opposition : réponse qui demande à ne plus être contactée (« ne plus recevoir »,
    « désinscrire »…), y compris après une première réponse ; elle l'emporte sur « Réponse
    reçue ».
    Ignorés : réponses automatiques (accusé de réception, absence) et messages de l'adresse
    d'envoi elle-même (mails de test).
    """
    suivis = [
        d
        for d in destinataires
        if (d.adresse_utilisee or d.courriel)
        and d.date_envoi
        and d.statut in ("Envoyé", "Relancé", "Réponse reçue")
    ]
    statuts: dict[str, str] = {}
    for message in messages:
        expediteur = email.utils.parseaddr(message.expediteur)[1].lower()
        rebond = bool(MOTIF_REBOND.search(message.expediteur))
        if (ignorer and expediteur == ignorer.lower()) or (message.automatique and not rebond):
            continue
        for d in suivis:
            contactee = d.adresse_utilisee or d.courriel
            assert contactee and d.date_envoi
            if message.date and message.date < d.date_envoi:
                continue
            if rebond:
                if contactee.lower() in message.corps.lower():
                    statuts[d.slug] = "Adresse introuvable"
                continue
            meme_domaine = expediteur and _domaine(expediteur) == _domaine(contactee)
            sujet = message.sujet.lower()
            objet = d.commune.lower() in sujet and "la note a" in sujet
            if not (meme_domaine or objet) or statuts.get(d.slug) == "Adresse introuvable":
                continue
            if demande_opposition(f"{message.sujet}\n{message.corps}"):
                statuts[d.slug] = STATUT_OPPOSITION
                if expediteurs is not None and expediteur:
                    expediteurs[d.slug] = expediteur
            elif d.statut != "Réponse reçue" and statuts.get(d.slug) != STATUT_OPPOSITION:
                statuts[d.slug] = "Réponse reçue"
    return statuts


def _decoder(valeur: str | None) -> str:
    return str(make_header(decode_header(valeur or "")))


def lire_boite(imap: Any, depuis: date) -> list[MessageRecu]:
    """Messages de la boîte de réception depuis une date (lecture seule, sans les marquer lus)."""
    imap.select("INBOX", readonly=True)
    # Format IMAP en anglais, quelle que soit la langue du serveur (« 05-Nov-2026 »)
    critere = f"{depuis.day:02d}-{MOIS_IMAP[depuis.month - 1]}-{depuis.year}"
    statut, donnees = imap.search(None, "SINCE", critere)
    if statut != "OK" or not donnees or not donnees[0]:
        return []
    messages: list[MessageRecu] = []
    for numero in donnees[0].split():
        statut, parties = imap.fetch(numero, "(BODY.PEEK[])")
        brut = next((p[1] for p in parties or [] if isinstance(p, tuple)), None)
        if statut != "OK" or not brut:
            continue
        lu = BytesParser(policy=politique_defaut).parsebytes(brut)
        horodatage = lu.get("Date")
        try:
            jour = email.utils.parsedate_to_datetime(horodatage).date() if horodatage else None
        except (TypeError, ValueError):
            jour = None
        corps = lu.get_body(preferencelist=("plain", "html"))
        texte = corps.get_content() if corps is not None else ""
        # Les rapports de non-distribution joignent souvent le message d'origine
        if MOTIF_REBOND.search(str(lu.get("From", ""))):
            texte += " ".join(
                str(p.get_payload(decode=False)) for p in lu.walk() if not p.is_multipart()
            )
        sujet = _decoder(lu.get("Subject"))
        automatique = (
            str(lu.get("Auto-Submitted", "no")).lower() != "no"
            or bool(lu.get("X-Autoreply") or lu.get("X-Autorespond"))
            or str(lu.get("Precedence", "")).lower() in ("auto_reply", "bulk", "junk")
            or bool(
                MOTIF_AUTOMATIQUE.search(
                    re.sub(r"^\s*(re|tr|fwd?)\s*:\s*", "", sujet, flags=re.IGNORECASE)
                )
            )
        )
        messages.append(
            MessageRecu(
                expediteur=_decoder(lu.get("From")),
                sujet=sujet,
                date=jour,
                corps=texte,
                automatique=automatique,
            )
        )
    return messages


# Noms usuels du dossier des messages envoyés (Apple Mail crée « Sent Messages », Roundcube
# « Sent », Outlook « Sent Items »…), comparés au dernier niveau du chemin (« INBOX.Sent »)
NOMS_ENVOYES = ("sent", "sent messages", "sent items", "envoyés", "éléments envoyés")


def dossier_envoyes(lignes: Iterable[Any]) -> str | None:
    """Dossier « Envoyés » d'après la réponse IMAP LIST : drapeau \\Sent, sinon nom usuel.

    Le nom est rendu tel que le serveur l'a écrit (avec ses guillemets s'il en a), pour
    l'ajout IMAP.
    """
    candidats: list[tuple[int, str]] = []
    for ligne in lignes:
        texte = ligne.decode(errors="replace") if isinstance(ligne, bytes) else str(ligne)
        trouve = re.search(r'\(([^)]*)\) (?:"([^"]*)"|NIL) (.+)$', texte)
        if not trouve:
            continue
        drapeaux, separateur, dossier = trouve.group(1), trouve.group(2), trouve.group(3).strip()
        if "\\Sent" in drapeaux:
            return dossier
        nom = dossier.strip('"')
        dernier = nom.rsplit(separateur, 1)[-1] if separateur else nom
        if dernier.lower() in NOMS_ENVOYES:
            candidats.append((NOMS_ENVOYES.index(dernier.lower()), dossier))
    return min(candidats)[1] if candidats else None


def copier_dans_envoyes(imap: Any, message: EmailMessage) -> bool:
    """Copie le mail dans le dossier « Envoyés » (pour le voir dans Mail sur le Mac)."""
    statut, lignes = imap.list()
    if statut != "OK":
        return False
    nom = dossier_envoyes(lignes or [])
    if not nom:
        return False
    statut, _ = imap.append(nom, "\\Seen", imaplib.Time2Internaldate(time.time()), bytes(message))
    return bool(statut == "OK")


# --------------------------------------------------------------------------- #
# Composition
# --------------------------------------------------------------------------- #


def _nombre(valeur: int) -> str:
    """1162 → « 1 162 » (espace insécable fine, usage français)."""
    return f"{valeur:,}".replace(",", " ")


MOIS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip


def _date_longue(jour: date) -> str:
    """« 5 juillet 2026 » (sans dépendre de la langue du serveur)."""
    return f"{jour.day} {MOIS[jour.month - 1]} {jour.year}"


def _modele(nom: str) -> Template:
    return Template((DOSSIER_MODELES / nom).read_text(encoding="utf-8"))


DEMANDE_NOMINATIVE = (
    "Si cela vous intéresse, je peux vous envoyer le badge « Note A » à afficher sur votre "
    "site (une simple image, sans cookie ni traceur) : un « oui » en réponse suffit."
)
DEMANDE_GENERIQUE = (
    "Pourriez-vous transmettre ce message à la personne en charge du numérique ou de la "
    "communication ? Je peux lui envoyer le badge « Note A » à afficher sur votre site (une "
    "simple image, sans cookie ni traceur)."
)


def sujet_du_mail(destinataire: Destinataire, genre: TypeEnvoi) -> str:
    """Objets sobres, sans emoji : un emoji fait souvent classer le mail en lettre
    d'information par les outils de suivi des demandes des mairies."""
    if genre == "felicitations":
        return f"{destinataire.commune} passe à la note A en souveraineté numérique"
    if genre == "relance":
        return f"Rappel : {destinataire.commune} obtient la note A en souveraineté numérique"
    if genre == "redirection":
        return f"{destinataire.commune} obtient la note A en souveraineté numérique"
    return f"{destinataire.commune} obtient la note A en souveraineté numérique"


def composer(
    destinataire: Destinataire,
    genre: TypeEnvoi,
    reglages: Reglages,
    a: str | None = None,
) -> EmailMessage:
    """Mail en texte simple, sans mise en page, image ni lien de suivi : il ressemble à un
    message écrit à la main, ce qui évite le classement en « lettre d'information »."""
    valeurs = {
        "commune": destinataire.commune,
        "score": str(destinataire.score),
        "nombre_a": _nombre(reglages.nombre_a),
        "nombre_analysees": _nombre(reglages.nombre_analysees),
        "url_fiche": f"{reglages.url_site}/organisation/{destinataire.slug}/",
        "url_site": reglages.url_site,
        "domaine_site": reglages.domaine_site,
        "date_envoi": f"{destinataire.date_envoi:%d/%m/%Y}" if destinataire.date_envoi else "",
        "note_avant": destinataire.passage_a.note_avant if destinataire.passage_a else "",
        "date_avant": _date_longue(destinataire.passage_a.date_avant)
        if destinataire.passage_a
        else "",
        "demande": DEMANDE_NOMINATIVE
        if destinataire.ciblee or genre == "redirection"
        else DEMANDE_GENERIQUE,
    }
    message = EmailMessage()
    message["Subject"] = sujet_du_mail(destinataire, genre)
    message["From"] = email.utils.formataddr((reglages.nom, reglages.adresse))
    destinataire_mail = (
        destinataire.redirection_possible if genre == "redirection" else destinataire.adresse_envoi
    )
    message["To"] = a or destinataire_mail or ""
    message["Reply-To"] = reglages.adresse
    message["Date"] = email.utils.formatdate(localtime=True)
    message["Message-ID"] = email.utils.make_msgid(domain=_domaine(reglages.adresse))
    message["List-Unsubscribe"] = (
        f"<mailto:{reglages.adresse}?subject=Ne%20plus%20recevoir%20de%20message>"
    )
    message.set_content(_modele(f"{genre}.txt").substitute(valeurs))
    return message


# --------------------------------------------------------------------------- #
# Exécution
# --------------------------------------------------------------------------- #


def executer(
    chemin: Path,
    reglages: Reglages,
    envoyer: Callable[[EmailMessage], None],
    *,
    jour: date | None = None,
    relances: bool = True,
    maximum: int | None = None,
    messages_recus: list[MessageRecu] | None = None,
    apres_envoi: Callable[[EmailMessage], bool] | None = None,
    attendre: Callable[[float], None] = time.sleep,
    passages_a: Mapping[str, PassageA] | None = None,
    chemin_opposition: Path | None = None,
) -> Bilan:
    """Met à jour les statuts (réponses, rebonds, oppositions), puis envoie le quota du jour.

    Le classeur est enregistré après chaque mail : une coupure ne fait jamais renvoyer un
    mail déjà parti.
    """
    jour = jour or date.today()
    classeur = _openpyxl().load_workbook(chemin)
    feuille = classeur["Communes A"]
    numero = colonnes(feuille)
    destinataires = lire_destinataires(feuille, passages_a)
    bilan = Bilan()

    if messages_recus:
        expediteurs: dict[str, str] = {}
        for slug, statut in analyser_boite(
            messages_recus, destinataires, ignorer=reglages.adresse, expediteurs=expediteurs
        ).items():
            d = next(x for x in destinataires if x.slug == slug)
            feuille.cell(d.rang, numero["Statut"]).value = statut
            d.statut = statut
            if statut == STATUT_OPPOSITION:
                bilan.oppositions.append(slug)
                if chemin_opposition:
                    ajouter_opposition(
                        chemin_opposition,
                        entrees_pour(slug, expediteurs.get(slug)),
                        f"demande d'opposition reçue ({d.commune})",
                        jour,
                    )
                if "Notes" in numero:
                    cellule = feuille.cell(d.rang, numero["Notes"])
                    mention = f"Opposition reçue le {jour.isoformat()} : ne plus contacter"
                    cellule.value = f"{cellule.value} · {mention}" if cellule.value else mention
            elif statut == "Adresse introuvable":
                bilan.rebonds.append(slug)
            else:
                bilan.reponses.append(slug)
        classeur.save(chemin)

    opposition = charger_opposition(chemin_opposition) if chemin_opposition else None
    bilan.quota = quota_du_jour(destinataires, reglages, jour)
    limite = bilan.quota if maximum is None else min(bilan.quota, maximum)
    plan = planifier(destinataires, jour, reglages, relances, limite, opposition)
    for position, (d, genre) in enumerate(plan):
        message = composer(d, genre, reglages)
        try:
            envoyer(message)
        except (smtplib.SMTPException, OSError) as erreur:
            bilan.erreurs.append((d.slug, type(erreur).__name__))
            if isinstance(erreur, smtplib.SMTPRecipientsRefused):
                feuille.cell(d.rang, numero["Statut"]).value = "Adresse introuvable"
                classeur.save(chemin)
                continue
            break  # serveur indisponible ou authentification refusée : on s'arrête là
        if genre in ("premier", "felicitations"):
            feuille.cell(d.rang, numero[DATE_ENVOI]).value = datetime.combine(
                jour, datetime.min.time()
            )
            feuille.cell(d.rang, numero["Statut"]).value = "Envoyé"
            if ADRESSE_UTILISEE in numero:
                feuille.cell(d.rang, numero[ADRESSE_UTILISEE]).value = message["To"]
            if genre == "felicitations" and d.passage_a and "Notes" in numero:
                cellule = feuille.cell(d.rang, numero["Notes"])
                mention = f"Mail « nouvelle note A » ({d.passage_a.note_avant} → A)"
                cellule.value = f"{cellule.value} · {mention}" if cellule.value else mention
        else:
            feuille.cell(d.rang, numero[DATE_RELANCE]).value = datetime.combine(
                jour, datetime.min.time()
            )
            feuille.cell(d.rang, numero["Statut"]).value = "Relancé"
            if genre == "redirection" and "Notes" in numero:
                cellule = feuille.cell(d.rang, numero["Notes"])
                mention = f"Relance redirigée vers {message['To']} (premier mail à l'accueil)"
                cellule.value = f"{cellule.value} · {mention}" if cellule.value else mention
        classeur.save(chemin)
        bilan.envoyes.append((d.slug, genre))
        if apres_envoi:
            # La copie dans « Envoyés » est un confort : jamais bloquante, mais comptée
            copie = False
            with contextlib.suppress(imaplib.IMAP4.error, OSError):
                copie = apres_envoi(message)
            if not copie:
                bilan.copies_ratees += 1
        if position < len(plan) - 1:
            attendre(random.uniform(reglages.pause_min_s, reglages.pause_max_s))
    return bilan


def apercus(
    chemin: Path,
    reglages: Reglages,
    dossier: Path,
    *,
    jour: date | None = None,
    nombre: int = 5,
    passages_a: Mapping[str, PassageA] | None = None,
    chemin_opposition: Path | None = None,
) -> list[Path]:
    """Mode simulation : écrit les prochains mails (.eml et .txt) sans rien envoyer ni modifier."""
    jour = jour or date.today()
    feuille = _openpyxl().load_workbook(chemin, read_only=False)["Communes A"]
    destinataires = lire_destinataires(feuille, passages_a)
    limite = min(nombre, quota_du_jour(destinataires, reglages, jour))
    dossier.mkdir(parents=True, exist_ok=True)
    fichiers: list[Path] = []
    for d, genre in planifier(
        destinataires,
        jour,
        reglages,
        True,
        limite,
        charger_opposition(chemin_opposition) if chemin_opposition else None,
    ):
        message = composer(d, genre, reglages)
        base = dossier / f"{d.slug}-{genre}"
        base.with_suffix(".eml").write_bytes(bytes(message))
        texte = message.get_body(preferencelist=("plain",))
        if texte is not None:
            base.with_suffix(".txt").write_text(
                f"À : {message['To']}\nObjet : {message['Subject']}\n\n{texte.get_content()}",
                encoding="utf-8",
            )
        fichiers.append(base.with_suffix(".eml"))
    return fichiers


@dataclass(frozen=True)
class Connexion:
    """Accès SMTP et IMAP de la boîte d'envoi (OVH MX Plan : ssl0.ovh.net, 465 et 993)."""

    smtp_hote: str
    smtp_port: int
    imap_hote: str
    imap_port: int
    identifiant: str
    mot_de_passe: str

    def smtp(self) -> smtplib.SMTP_SSL:
        serveur = smtplib.SMTP_SSL(
            self.smtp_hote, self.smtp_port, context=ssl.create_default_context(), timeout=60
        )
        serveur.login(self.identifiant, self.mot_de_passe)
        return serveur

    def imap(self) -> imaplib.IMAP4_SSL:
        boite = imaplib.IMAP4_SSL(
            self.imap_hote, self.imap_port, ssl_context=ssl.create_default_context(), timeout=60
        )
        boite.login(self.identifiant, self.mot_de_passe)
        return boite
