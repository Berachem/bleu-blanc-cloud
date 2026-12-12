"""Interface en ligne de commande « bbcloud »."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import httpx
import typer
from rich.console import Console
from rich.table import Table

from bleublanccloud import __version__
from bleublanccloud.analyse.score import VERSION_METHODO, ScoreImpossible, calculer_score
from bleublanccloud.configuration import (
    DOSSIER_TELECHARGEMENTS,
    RACINE_PROJET,
    obtenir_parametres,
)
from bleublanccloud.modeles import Constat, ResultatScan, Score
from bleublanccloud.referentiels import referentiels_par_defaut
from bleublanccloud.stockage.base import Base

if TYPE_CHECKING:
    from bleublanccloud.analyse.couverture import CouvertureObservatoire
    from bleublanccloud.statistiques import Compte, Progressions, Statistiques

app = typer.Typer(
    help="Bleu Blanc Cloud — observatoire de la souveraineté numérique.",
    no_args_is_help=True,
)
app_referentiels = typer.Typer(help="Référentiels : fournisseurs, plages IP, base ASN.")
app.add_typer(app_referentiels, name="referentiels")
app_cibles = typer.Typer(help="Organisations à analyser (import, liste, ajout manuel).")
app.add_typer(app_cibles, name="cibles")
app_campagne = typer.Typer(help="Campagnes de scan.")
app.add_typer(app_campagne, name="campagne")
app_rapports = typer.Typer(help="Rapports rédigés par l'IA (Mistral).")
app.add_typer(app_rapports, name="rapports")
app_demandes = typer.Typer(
    help="Analyses sur demande (tickets « Analyser mon site » sur Codeberg)."
)
app.add_typer(app_demandes, name="demandes")
app_scores = typer.Typer(help="Scores : recalcul sans rescanner, couverture de l'observatoire.")
app.add_typer(app_scores, name="scores")
app_simulations = typer.Typer(help="Simulateur « Et si… ? » : dépendances et images de partage.")
app.add_typer(app_simulations, name="simulations")
app_prospection = typer.Typer(
    help="Prospection privée (badge « Note A ») : fichiers locaux, jamais publiés."
)
app.add_typer(app_prospection, name="prospection")

console = Console()
console_erreur = Console(stderr=True)

COULEURS_NIVEAUX = {
    "A": "bold white on #003399",
    "B": "bold white on #3A6BD6",
    "C": "bold black on #FFCC00",
    "D": "bold black on #F08A24",
    "E": "bold white on #ED2939",
    "inconnu": "bold white on grey42",
}
LIBELLES_CATEGORIES = {
    "hebergement": "Hébergement",
    "messagerie": "Messagerie",
    "dns": "DNS",
    "suites_saas": "Suites et SaaS",
    "services_tiers": "Services tiers",
    "mesure_audience": "Mesure d'audience",
    "informatif": "Informatif",
}


@app.callback()
def principal(
    verbeux: Annotated[bool, typer.Option("--verbeux", "-v", help="Journal détaillé.")] = False,
) -> None:
    """Bleu Blanc Cloud — observatoire de la souveraineté numérique."""
    logging.basicConfig(
        level=logging.INFO if verbeux else logging.WARNING,
        format="%(levelname)s %(name)s : %(message)s",
    )


@app.command()
def version() -> None:
    """Affiche la version du scanner."""
    console.print(f"bbcloud {__version__}")


# --------------------------------------------------------------------------- #
# Scan unitaire
# --------------------------------------------------------------------------- #


def _badge(niveau: str) -> str:
    return f"[{COULEURS_NIVEAUX.get(niveau, '')}] {niveau} [/]"


def _nom_fournisseur(constat: Constat) -> str:
    if constat.fournisseur_id is None:
        return "[grey50]non identifié[/]"
    fournisseur = referentiels_par_defaut().fournisseurs.get(constat.fournisseur_id)
    return fournisseur.nom if fournisseur else constat.fournisseur_id


def afficher_resultat(resultat: ResultatScan) -> None:
    """Affichage lisible d'un résultat de scan."""
    console.rule(f"[bold]{resultat.domaine}[/] — statut : {resultat.statut}")
    tableau = Table(show_lines=False, expand=True)
    tableau.add_column("Catégorie", style="bold")
    tableau.add_column("Constat")
    tableau.add_column("Valeur", overflow="fold")
    tableau.add_column("Fournisseur")
    tableau.add_column("Niveau", justify="center")
    ordre = list(LIBELLES_CATEGORIES)
    for constat in sorted(resultat.constats, key=lambda c: ordre.index(c.categorie)):
        niveau = _badge(constat.niveau) if constat.categorie != "informatif" else ""
        tableau.add_row(
            LIBELLES_CATEGORIES[constat.categorie],
            constat.cle,
            constat.valeur,
            _nom_fournisseur(constat) if constat.categorie != "informatif" else "",
            niveau,
        )
    console.print(tableau)
    infos = resultat.informations
    if infos.bureau_enregistrement:
        console.print(f"Bureau d'enregistrement : {infos.bureau_enregistrement}")
    if infos.autorite_certification:
        console.print(f"Autorité de certification : {infos.autorite_certification}")
    if infos.fournisseurs_secnumcloud:
        console.print(
            "Fournisseurs proposant une offre qualifiée SecNumCloud : "
            + ", ".join(infos.fournisseurs_secnumcloud)
        )
    for erreur in resultat.erreurs:
        console.print(f"[yellow]⚠ {erreur}[/]")


def afficher_score(score: Score) -> None:
    """Affichage du score global et du détail par catégorie."""
    tableau = Table(title=f"Méthodologie v{score.version_methodo}", expand=True)
    tableau.add_column("Catégorie", style="bold")
    tableau.add_column("Poids", justify="right")
    tableau.add_column("Score", justify="right")
    tableau.add_column("Explication", overflow="fold")
    for detail in score.detail:
        tableau.add_row(
            detail.libelle,
            f"{detail.poids_effectif:.0f} %" if detail.evaluable else "—",
            f"{detail.score:.0f}/100" if detail.score is not None else "n. é.",
            detail.explication,
        )
    console.print(tableau)
    provisoire = " [yellow](provisoire)[/]" if score.provisoire else ""
    console.print(
        f"Score global : [bold]{score.score_global}/100[/]  Note : {_badge(score.note)}"
        f"{provisoire}  Couverture : {score.couverture:.0f} %\n"
    )
    if score.provisoire:
        console.print(
            "[yellow]Plus de 30 % du poids applicable n'a pas pu être évalué (fournisseurs "
            "inconnus ou données indisponibles) : la note est provisoire.[/]"
        )
    console.print(
        "[grey50]Le score ne reflète que l'empreinte externe et visible publiquement, "
        "pas les outils internes.[/]"
    )


@app.command()
def scanner(
    domaine: Annotated[str, typer.Argument(help="Domaine ou URL, ex. berachem.dev")],
    sortie_json: Annotated[bool, typer.Option("--json", help="Sortie JSON.")] = False,
    enregistrer: Annotated[
        bool, typer.Option("--enregistrer", help="Enregistre le scan dans la base SQLite.")
    ] = False,
) -> None:
    """Scan passif unitaire d'un domaine (DNS, IP, HTTP, TLS, RDAP) et calcul du score."""
    from bleublanccloud.scan import CibleInvalide, contexte_reseau, scanner_domaine

    parametres = obtenir_parametres()

    async def executer() -> ResultatScan:
        async with contexte_reseau(parametres, referentiels_par_defaut()) as contexte:
            return await scanner_domaine(domaine, contexte)

    try:
        resultat = asyncio.run(executer())
    except CibleInvalide as erreur:
        console_erreur.print(f"[red]Cible invalide : {erreur}[/]")
        raise typer.Exit(code=2) from erreur

    score: Score | None
    try:
        score = calculer_score(resultat.constats, resultat.sondes_reussies)
    except ScoreImpossible:
        score = None

    if enregistrer:
        with Base(parametres.base_sqlite) as base:
            scan_id = base.enregistrer_scan(None, resultat, score, VERSION_METHODO)
        console_erreur.print(f"Scan enregistré (n° {scan_id}) dans {parametres.base_sqlite}")

    if sortie_json:
        donnees = resultat.model_dump(mode="json")
        donnees["score"] = score.model_dump(mode="json") if score else None
        typer.echo(json.dumps(donnees, ensure_ascii=False, indent=2))
    else:
        afficher_resultat(resultat)
        if score is not None:
            afficher_score(score)
        else:
            console.print("[yellow]Score impossible : aucune catégorie évaluable.[/]")


# --------------------------------------------------------------------------- #
# Cibles
# --------------------------------------------------------------------------- #


@app_cibles.command("universites")
def cibles_universites(
    enregistrer: Annotated[
        bool,
        typer.Option(
            "--enregistrer",
            help="Ajoute les universités à la base (sinon : simple aperçu, rien n'est écrit).",
        ),
    ] = False,
) -> None:
    """Universités publiques (open data du ministère de l'Enseignement supérieur, ADR-0006).
    Par défaut, affiche un aperçu sans rien enregistrer : la campagne hebdomadaire analysant
    toutes les organisations enregistrées, « --enregistrer » est le point de contrôle."""
    from bleublanccloud.cibles.universites import construire_universites, telecharger_universites

    parametres = obtenir_parametres()

    async def telecharger() -> Any:
        async with httpx.AsyncClient(
            headers={"User-Agent": parametres.user_agent}, timeout=120, follow_redirects=True
        ) as client:
            return await telecharger_universites(client)

    try:
        enregistrements = asyncio.run(telecharger())
    except httpx.HTTPError as erreur:
        console_erreur.print(f"[red]Données de l'enseignement supérieur injoignables : {erreur}[/]")
        raise typer.Exit(code=1) from erreur
    universites = construire_universites(enregistrements)
    if not universites:
        champs = sorted(enregistrements[0]) if enregistrements else []
        console_erreur.print(
            f"[red]Aucune université publique reconnue parmi {len(enregistrements)} "
            f"établissement(s). Champs disponibles : {', '.join(champs)}[/]"
        )
        raise typer.Exit(code=1)
    tableau = Table(title=f"{len(universites)} université(s) publique(s)")
    for colonne in ("Nom", "Dép.", "Site"):
        tableau.add_column(colonne)
    for universite in universites:
        tableau.add_row(universite.nom, universite.departement or "?", universite.site_web or "—")
    console.print(tableau)
    sans_site = sum(1 for u in universites if not u.site_web)
    if not enregistrer:
        console.print(
            f"[yellow]Aperçu seulement ({sans_site} sans site) : relancez avec --enregistrer "
            "pour les ajouter à la base (elles seront analysées par la prochaine campagne).[/]"
        )
        return
    with Base(parametres.base_sqlite) as base:
        regions = {code: parent for code, (_, parent) in base.territoires("departement").items()}
        for universite in universites:
            universite.region = regions.get(universite.departement or "")
            base.enregistrer_organisation(universite)
    console.print(
        f"[green]✓[/] {len(universites)} université(s) enregistrée(s) ({sans_site} sans site). "
        "Conseillé : « bbcloud campagne lancer --type universite --limite 10 » "
        "pour vérifier l'attribution."
    )


@app_cibles.command("hopitaux")
def cibles_hopitaux(
    enregistrer: Annotated[
        bool,
        typer.Option(
            "--enregistrer",
            help="Ajoute les hôpitaux à la base (sinon : simple aperçu, rien n'est écrit).",
        ),
    ] = False,
) -> None:
    """CHU, CHR et supports de GHT publics (liste sourcée referentiels/hopitaux.yaml, ADR-0006).
    Par défaut, affiche un aperçu sans rien enregistrer ; « --enregistrer » est le point de
    contrôle."""
    from bleublanccloud.cibles.hopitaux import charger_hopitaux, construire_hopitaux

    parametres = obtenir_parametres()
    hopitaux = charger_hopitaux()
    organisations = construire_hopitaux(hopitaux)
    a_verifier = sum(1 for h in hopitaux if h.a_verifier)
    tableau = Table(title=f"{len(organisations)} hôpital(aux) public(s)")
    for colonne in ("Nom", "Dép.", "Site"):
        tableau.add_column(colonne)
    for organisation in organisations:
        tableau.add_row(organisation.nom, organisation.departement or "?", organisation.site_web)
    console.print(tableau)
    if a_verifier:
        console.print(f"[yellow]{a_verifier} entrée(s) encore marquée(s) « a_verifier ».[/]")
    if not enregistrer:
        console.print(
            "[yellow]Aperçu seulement : relancez avec --enregistrer pour les ajouter à la base "
            "(ils seront analysés par la prochaine campagne).[/]"
        )
        return
    with Base(parametres.base_sqlite) as base:
        regions = {code: parent for code, (_, parent) in base.territoires("departement").items()}
        for organisation in organisations:
            organisation.region = regions.get(organisation.departement or "")
            base.enregistrer_organisation(organisation)
    console.print(
        f"[green]✓[/] {len(organisations)} hôpital(aux) enregistré(s). "
        "Conseillé : « bbcloud campagne lancer --type hopital --limite 10 » "
        "pour vérifier l'attribution."
    )


@app_cibles.command("etat")
def cibles_etat(
    enregistrer: Annotated[
        bool,
        typer.Option(
            "--enregistrer",
            help="Ajoute les sites de l'État à la base (sinon : simple aperçu, rien n'est écrit).",
        ),
    ] = False,
) -> None:
    """Sites de l'État : ministères, grands services en ligne et opérateurs nationaux (liste
    sourcée referentiels/etat.yaml, ADR-0008). Par défaut, affiche un aperçu sans rien
    enregistrer ; « --enregistrer » est le point de contrôle."""
    from bleublanccloud.cibles.etat import charger_sites_etat, construire_sites_etat

    parametres = obtenir_parametres()
    sites = charger_sites_etat()
    organisations = construire_sites_etat(sites)
    categories = {s.slug: s.categorie.replace("_", " ") for s in sites}
    tableau = Table(title=f"{len(organisations)} site(s) de l'État")
    for colonne in ("Catégorie", "Nom", "Site"):
        tableau.add_column(colonne)
    for organisation in organisations:
        tableau.add_row(categories[organisation.slug], organisation.nom, organisation.site_web)
    console.print(tableau)
    a_verifier = sum(1 for s in sites if s.a_verifier)
    if a_verifier:
        console.print(f"[yellow]{a_verifier} entrée(s) encore marquée(s) « a_verifier ».[/]")
    if not enregistrer:
        console.print(
            "[yellow]Aperçu seulement : relancez avec --enregistrer pour les ajouter à la base "
            "(ils seront analysés par la prochaine campagne).[/]"
        )
        return
    with Base(parametres.base_sqlite) as base:
        for organisation in organisations:
            base.enregistrer_organisation(organisation)
    console.print(
        f"[green]✓[/] {len(organisations)} site(s) de l'État enregistré(s). "
        "Conseillé : « bbcloud campagne lancer --type etat --limite 10 » "
        "pour vérifier l'attribution."
    )


@app_cibles.command("sdis")
def cibles_sdis(
    enregistrer: Annotated[
        bool,
        typer.Option(
            "--enregistrer",
            help="Ajoute les SDIS à la base (sinon : simple aperçu, rien n'est écrit).",
        ),
    ] = False,
) -> None:
    """Services d'incendie et de secours (SDIS), d'après l'Annuaire de l'administration
    (ADR-0007). Par défaut, affiche un aperçu sans rien enregistrer ; « --enregistrer » est le
    point de contrôle."""
    from bleublanccloud.cibles.sdis import (
        PIVOT_SDIS,
        SOURCE_COMPLEMENT,
        charger_complements,
        construire_sdis,
        telecharger_sdis,
    )

    parametres = obtenir_parametres()

    async def telecharger() -> Any:
        async with httpx.AsyncClient(
            headers={"User-Agent": parametres.user_agent}, timeout=120, follow_redirects=True
        ) as client:
            return await telecharger_sdis(client)

    try:
        services = asyncio.run(telecharger())
    except httpx.HTTPError as erreur:
        console_erreur.print(f"[red]Annuaire de l'administration injoignable : {erreur}[/]")
        raise typer.Exit(code=1) from erreur
    if not services:
        console_erreur.print(
            f"[red]Aucun service de type « {PIVOT_SDIS} » dans l'annuaire : vérifier le code "
            "de type (champ pivot) dans la documentation de l'API.[/]"
        )
        raise typer.Exit(code=1)
    complements = charger_complements()
    organisations, ecartes = construire_sdis(services, complements)
    tableau = Table(title=f"{len(organisations)} SDIS ({len(services)} service(s) dans l'annuaire)")
    for colonne in ("Dép.", "Nom", "Site"):
        tableau.add_column(colonne)
    for organisation in organisations:
        site = organisation.site_web or "—"
        if organisation.source == SOURCE_COMPLEMENT:
            site += " (complément sourcé)"
        tableau.add_row(organisation.departement or "?", organisation.nom, site)
    console.print(tableau)
    a_verifier = [
        o.departement
        for o in organisations
        if o.source == SOURCE_COMPLEMENT and complements[o.departement or ""].a_verifier
    ]
    if a_verifier:
        console.print(
            f"[yellow]Compléments encore marqués « a_verifier » (sdis_complements.yaml) : "
            f"{', '.join(d or '?' for d in a_verifier)}.[/]"
        )
    for ecarte in ecartes:
        console.print(f"[yellow]Écarté : {ecarte}[/]")
    if not enregistrer:
        console.print(
            "[yellow]Aperçu seulement : vérifiez la liste, puis relancez avec --enregistrer "
            "pour les ajouter à la base (ils seront analysés par la prochaine campagne).[/]"
        )
        return
    with Base(parametres.base_sqlite) as base:
        regions = {code: parent for code, (_, parent) in base.territoires("departement").items()}
        for organisation in organisations:
            organisation.region = regions.get(organisation.departement or "")
            base.enregistrer_organisation(organisation)
    console.print(
        f"[green]✓[/] {len(organisations)} SDIS enregistré(s). "
        "Conseillé : « bbcloud campagne lancer --type sdis --limite 10 » "
        "pour vérifier l'attribution."
    )


@app_cibles.command("importer")
def cibles_importer(
    population_min: Annotated[
        int, typer.Option("--population-min", help="Population minimale des communes.")
    ] = 10_000,
    types: Annotated[
        str, typer.Option("--types", help="Types à importer, séparés par des virgules.")
    ] = "commune,departement,region",
    sans_contours: Annotated[
        bool,
        typer.Option("--sans-contours", help="Ne télécharge pas les contours des communes."),
    ] = False,
) -> None:
    """Importe communes, départements et régions (API Annuaire + geo.api.gouv.fr), puis les
    contours des communes qui n'en ont pas encore (carte de situation des fiches)."""
    from bleublanccloud.cibles.importation import (
        bilan_mairies,
        construire_organisations,
        enregistrer_import,
        telecharger_donnees,
    )

    parametres = obtenir_parametres()
    liste_types = [t.strip() for t in types.split(",") if t.strip()]

    async def telecharger() -> Any:
        async with httpx.AsyncClient(
            headers={"User-Agent": parametres.user_agent}, timeout=120, follow_redirects=True
        ) as client:
            return await telecharger_donnees(client, liste_types)

    try:
        donnees = asyncio.run(telecharger())
    except httpx.HTTPError as erreur:
        console_erreur.print(f"[red]Téléchargement impossible : {erreur}[/]")
        raise typer.Exit(code=1) from erreur
    organisations = construire_organisations(donnees, population_min, liste_types)
    if "commune" in liste_types:
        bilan = bilan_mairies(donnees, population_min)
        console.print(f"Mairies trouvées dans l'annuaire : [bold]{bilan.trouvees}[/]")
        if bilan.sans_code_insee:
            console.print(f"  [yellow]dont {bilan.sans_code_insee} sans code INSEE exploitable[/]")
        console.print(
            f"Mairies rapprochées d'une commune ≥ {population_min} hab. : "
            f"[bold]{bilan.rapprochees}[/] / {bilan.communes_retenues} commune(s)"
        )
        console.print(f"Mairies avec site web : [bold]{bilan.avec_site_web}[/]")
        if bilan.trouvees == 0:
            console.print(
                "[yellow]⚠ Aucune mairie reçue de l'annuaire : vérifiez l'URL de l'API "
                "et le filtre « pivot like » (bbcloud -v cibles importer).[/]"
            )
    with Base(parametres.base_sqlite) as base:
        rapport = enregistrer_import(base, donnees, organisations)
    console.print(
        f"[green]✓[/] {rapport.organisations} organisation(s) importée(s), "
        f"dont {rapport.avec_site} avec un site web connu."
    )
    if rapport.sans_site:
        console.print(f"[yellow]{len(rapport.sans_site)} sans site web[/] (non analysables).")
    if "commune" in liste_types and not sans_contours:
        # Étape secondaire : son échec n'annule pas l'import (les fiches gardent leur
        # illustration, les contours seront redemandés au prochain import)
        try:
            _mettre_a_jour_contours(forcer=False)
        except (httpx.HTTPError, OSError) as erreur:
            console_erreur.print(f"[yellow]⚠ Contours des communes non mis à jour : {erreur}[/]")


def _mettre_a_jour_contours(forcer: bool) -> None:
    """Contours des communes cibles (geo.api.gouv.fr, un par code INSEE, simplifiés)."""
    from datetime import UTC, datetime

    from bleublanccloud.cibles.contours import mettre_a_jour_contours

    parametres = obtenir_parametres()
    with Base(parametres.base_sqlite) as base:
        codes = base.codes_communes_cibles()

        async def executer() -> Any:
            async with httpx.AsyncClient(
                headers={"User-Agent": parametres.user_agent},
                timeout=parametres.delai_expiration_s * 3,
                follow_redirects=False,
            ) as client:
                return await mettre_a_jour_contours(
                    base, client, codes, datetime.now(UTC), forcer=forcer
                )

        bilan = asyncio.run(executer())
    console.print(
        f"[green]✓[/] Contours des communes : {bilan.telecharges} téléchargé(s), "
        f"{bilan.deja_presents} déjà présent(s), {len(bilan.introuvables)} introuvable(s), "
        f"{len(bilan.erreurs)} en erreur."
    )
    for ligne in (bilan.introuvables + bilan.erreurs)[:20]:
        console.print(f"[yellow]•[/] {ligne}")
    if bilan.erreurs:
        console.print("Les contours manquants seront redemandés au prochain import.")


@app_cibles.command("contours")
def cibles_contours(
    forcer: Annotated[
        bool, typer.Option("--forcer", help="Retélécharge aussi les contours déjà présents.")
    ] = False,
) -> None:
    """Télécharge le contour des communes cibles qui n'en ont pas encore (carte de situation
    des fiches ; source geo.api.gouv.fr / IGN, licence Etalab 2.0)."""
    _mettre_a_jour_contours(forcer=forcer)


@app_cibles.command("lister")
def cibles_lister(
    limite: Annotated[int, typer.Option("--limite", help="Nombre maximal de lignes.")] = 50,
) -> None:
    """Liste les organisations enregistrées."""
    parametres = obtenir_parametres()
    with Base(parametres.base_sqlite) as base:
        organisations = base.organisations(limite=limite)
    tableau = Table(expand=True)
    for colonne in ("Slug", "Nom", "Type", "Département", "Population", "Site web"):
        tableau.add_column(colonne)
    for enregistree in organisations:
        o = enregistree.organisation
        tableau.add_row(
            o.slug, o.nom, o.type, o.departement or "", str(o.population or ""), o.site_web or ""
        )
    console.print(tableau)


@app_cibles.command("ajouter")
def cibles_ajouter(
    nom: Annotated[str, typer.Option("--nom", help="Nom affiché.")],
    site_web: Annotated[str, typer.Option("--site", help="URL du site web.")],
    type_organisation: Annotated[
        str, typer.Option("--type", help="commune, departement…")
    ] = "autre",
    departement: Annotated[str | None, typer.Option("--departement")] = None,
    population: Annotated[int | None, typer.Option("--population")] = None,
) -> None:
    """Ajoute manuellement une organisation (ex. un domaine de test autorisé)."""
    from bleublanccloud.cibles.importation import slugifier
    from bleublanccloud.modeles import Organisation

    parametres = obtenir_parametres()
    organisation = Organisation(
        slug=slugifier(nom),
        nom=nom,
        type=type_organisation,
        departement=departement,
        population=population,
        site_web=site_web,
        source="ajout manuel",
    )
    with Base(parametres.base_sqlite) as base:
        base.enregistrer_organisation(organisation)
    console.print(f"[green]✓[/] {nom} ajoutée (slug : {organisation.slug}).")


# --------------------------------------------------------------------------- #
# Campagne
# --------------------------------------------------------------------------- #


@app_campagne.command("lancer")
def campagne_lancer(
    limite: Annotated[
        int | None, typer.Option("--limite", help="Nombre maximal d'organisations.")
    ] = None,
    organisation: Annotated[
        str | None, typer.Option("--organisation", help="Slug d'une seule organisation.")
    ] = None,
    type_organisation: Annotated[
        str | None,
        typer.Option(
            "--type",
            help="Seulement ce type d'organisation (commune, universite, hopital, sdis, etat…).",
        ),
    ] = None,
    simulation: Annotated[
        bool, typer.Option("--dry-run", help="Liste les cibles sans aucune requête réseau.")
    ] = False,
    oui: Annotated[
        bool, typer.Option("--oui", help="Ne demande pas de confirmation (timer systemd).")
    ] = False,
) -> None:
    """Scanne les organisations enregistrées et enregistre leurs scores."""
    from typing import get_args

    from bleublanccloud.modeles import TypeOrganisation

    types_valides = get_args(TypeOrganisation)
    if type_organisation is not None and type_organisation not in types_valides:
        console_erreur.print(
            f"[red]Type inconnu : {type_organisation} (attendu : {', '.join(types_valides)})[/]"
        )
        raise typer.Exit(code=2)
    from rich.progress import Progress

    from bleublanccloud.campagne import lancer_campagne, preparer_cibles
    from bleublanccloud.scan import contexte_reseau

    parametres = obtenir_parametres()
    referentiels = referentiels_par_defaut()
    with Base(parametres.base_sqlite) as base:
        base.synchroniser_retraits(referentiels.retraits)
        if organisation:
            unique = base.organisation_par_slug(organisation)
            if unique is None:
                console_erreur.print(f"[red]Organisation inconnue : {organisation}[/]")
                raise typer.Exit(code=2)
            candidates = [unique]
        else:
            candidates = base.organisations(avec_site=True)
        if type_organisation is not None:
            candidates = [c for c in candidates if c.organisation.type == type_organisation]
        cibles, ignorees = preparer_cibles(candidates, referentiels.est_retire, limite)
        console.print(f"{len(cibles)} organisation(s) à analyser, {len(ignorees)} ignorée(s).")
        for ligne in ignorees[:10]:
            console.print(f"  [grey50]• {ligne}[/]")
        if simulation:
            for cible in cibles[:20]:
                console.print(f"  • {cible.organisation.organisation.nom} → {cible.domaine}")
            if len(cibles) > 20:
                console.print(f"  … et {len(cibles) - 20} autre(s).")
            console.print("[yellow]Simulation : aucune requête n'a été envoyée.[/]")
            return
        if not cibles:
            return
        if not oui and not typer.confirm(
            f"Lancer l'analyse passive de {len(cibles)} domaine(s) réel(s) ?", default=False
        ):
            raise typer.Abort()

        async def executer() -> Any:
            async with contexte_reseau(parametres, referentiels) as contexte:
                with Progress(console=console) as barre:
                    tache = barre.add_task("Scan", total=len(cibles))
                    return await lancer_campagne(
                        base,
                        contexte,
                        cibles,
                        progression=lambda *_: barre.advance(tache),
                    )

        rapport = asyncio.run(executer())
    repartition = " · ".join(f"{note} : {n}" for note, n in sorted(rapport.notes.items()))
    console.print(
        f"[green]✓[/] {rapport.scannees}/{rapport.prevues} scannée(s), "
        f"{rapport.notees} notée(s). {repartition}"
    )
    for erreur in rapport.erreurs[:20]:
        console.print(f"[yellow]⚠ {erreur}[/]")


# --------------------------------------------------------------------------- #
# Rapports IA
# --------------------------------------------------------------------------- #


@app_rapports.command("generer")
def rapports_generer(
    maximum: Annotated[
        int | None, typer.Option("--max", help="Nombre maximal de rapports à générer.")
    ] = None,
    simulation: Annotated[
        bool, typer.Option("--dry-run", help="Estime les appels et le coût, sans appel à l'API.")
    ] = False,
    oui: Annotated[bool, typer.Option("--oui", help="Ne demande pas de confirmation.")] = False,
) -> None:
    """Génère les rapports IA des derniers scans (cache : aucun appel si rien n'a changé)."""
    from rich.progress import Progress

    from bleublanccloud.ia.client_mistral import (
        ClientMistral,
        GenerateurRapports,
        construire_messages,
        estimer,
    )
    from bleublanccloud.ia.generation import appliquer_cache, generer_rapports, planifier

    parametres = obtenir_parametres()
    referentiels = referentiels_par_defaut()
    modele = parametres.mistral_modele
    with Base(parametres.base_sqlite) as base:
        plan = planifier(base, referentiels, modele)
        taches = plan.a_generer[:maximum] if maximum is not None else plan.a_generer
        estimation = estimer(
            [construire_messages(t.demande, referentiels.fournisseurs) for t in taches],
            parametres.mistral_prix_entree_par_m,
            parametres.mistral_prix_sortie_par_m,
        )
        console.print(
            f"Modèle : {modele} · {plan.deja_a_jour} rapport(s) à jour · "
            f"{len(plan.depuis_cache)} réutilisable(s) depuis le cache · "
            f"{len(plan.a_generer)} à générer"
            + (f" (limité à {len(taches)})" if maximum is not None else "")
        )
        console.print(f"Estimation : {estimation.en_texte()}")
        if simulation:
            console.print("[yellow]Simulation : aucun appel à l'API n'a été effectué.[/]")
            return
        appliquer_cache(base, plan, modele)
        if not taches:
            console.print("[green]✓[/] Rien à générer.")
            return
        if parametres.mistral_api_key is None:
            console_erreur.print("[red]MISTRAL_API_KEY manquante dans le fichier .env.[/]")
            raise typer.Exit(code=1)
        if not oui and not typer.confirm(f"Générer {len(taches)} rapport(s) ?", default=False):
            raise typer.Abort()
        generateur = GenerateurRapports(
            client=ClientMistral(
                parametres.mistral_api_key.get_secret_value(), parametres.mistral_serveur
            ),
            modele=modele,
            fournisseurs=referentiels.fournisseurs,
            alternatives_connues=referentiels.alternatives,
        )

        async def executer() -> Any:
            with Progress(console=console) as barre:
                tache_barre = barre.add_task("Rapports", total=len(taches))
                return await generer_rapports(
                    base, taches, generateur, progression=lambda _: barre.advance(tache_barre)
                )

        bilan = asyncio.run(executer())
    cout = (
        bilan.jetons_entree * parametres.mistral_prix_entree_par_m
        + bilan.jetons_sortie * parametres.mistral_prix_sortie_par_m
    ) / 1_000_000
    console.print(
        f"[green]✓[/] {bilan.generes} rapport(s) générés, {len(bilan.en_erreur)} en erreur, "
        f"{bilan.appels} appel(s), coût réel ≈ {cout:.4f} $."
    )
    for erreur in bilan.en_erreur[:20]:
        console.print(f"[yellow]⚠ {erreur}[/]")


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #


@app.command()
def exporter(
    vers: Annotated[
        Path, typer.Option("--vers", help="Dossier de sortie (site/public/donnees).")
    ] = RACINE_PROJET / "site" / "public" / "donnees",
) -> None:
    """Exporte les fichiers JSON statiques du site (dernier scan noté de chaque organisation)."""
    from bleublanccloud.export.site_statique import exporter as exporter_site

    parametres = obtenir_parametres()
    with Base(parametres.base_sqlite) as base:
        rapport = exporter_site(base, referentiels_par_defaut(), vers)
    console.print(
        f"[green]✓[/] {rapport.nombre_organisations} organisation(s) exportée(s) vers {vers}"
    )
    if rapport.fichiers_supprimes:
        console.print(f"{rapport.fichiers_supprimes} ancien(s) fichier(s) supprimé(s).")
    for ignoree in rapport.ignorees:
        console.print(f"[yellow]Ignorée :[/] {ignoree}")


# --------------------------------------------------------------------------- #
# Scores : recalcul et couverture
# --------------------------------------------------------------------------- #


def _editeurs_ia(stats: Any) -> str:
    """« openai : 3, mistral-ai : 1 » ou « aucun »."""
    par_editeur = sorted(stats.domaines_verifies_ia_par_editeur.items(), key=lambda e: -e[1])
    return ", ".join(f"{editeur} : {nombre}" for editeur, nombre in par_editeur) or "aucun"


def _pourcentage(valeur: float) -> str:
    return f"{valeur:.1f}".replace(".", ",") + " %"


def afficher_couverture(couverture: CouvertureObservatoire, titre: str) -> None:
    """Part du poids encore inconnue sur l'ensemble de l'observatoire, par catégorie."""
    from bleublanccloud.analyse.score import LIBELLES, POIDS

    if couverture.nombre_organisations == 0:
        console.print("[yellow]Aucun scan noté dans l'observatoire.[/]")
        return
    console.print(f"[bold]{titre}[/] — {couverture.nombre_organisations} organisation(s)")
    console.print(
        f"  Poids inconnu (fournisseur non identifié) : "
        f"[bold]{_pourcentage(couverture.part_inconnue)}[/]"
    )
    console.print(
        f"  Poids indisponible (site ou DNS injoignable) : "
        f"{_pourcentage(couverture.part_indisponible)}"
    )
    console.print(f"  Poids évalué : {_pourcentage(couverture.part_evaluee)}")
    console.print(
        f"  Notes provisoires (plus de 30 % non évalué) : {couverture.nombre_provisoires} "
        f"({_pourcentage(100 * couverture.nombre_provisoires / couverture.nombre_organisations)})"
    )
    tableau = Table(expand=True)
    tableau.add_column("Catégorie")
    tableau.add_column("Poids", justify="right")
    tableau.add_column("Inconnue", justify="right")
    tableau.add_column("Indisponible", justify="right")
    tableau.add_column("Sans objet", justify="right")
    for categorie, compte in couverture.par_categorie.items():
        applicable = compte.applicable or 1
        tableau.add_row(
            LIBELLES[categorie],
            f"{POIDS[categorie]:.0f}",
            f"{compte.inconnu} ({_pourcentage(100 * compte.inconnu / applicable)})",
            f"{compte.indisponible} ({_pourcentage(100 * compte.indisponible / applicable)})",
            str(compte.sans_objet),
        )
    console.print(tableau)


@app_scores.command("recalculer")
def scores_recalculer(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Simule le recalcul sans rien écrire.")
    ] = False,
    tous: Annotated[
        bool,
        typer.Option("--tous", help="Recalcule tout l'historique, pas seulement le dernier scan."),
    ] = False,
) -> None:
    """Réattribue les constats enregistrés avec les référentiels courants et recalcule les
    scores, sans rescanner (à lancer après une mise à jour de fournisseurs.yaml)."""
    from bleublanccloud.recalcul import recalculer_scores

    parametres = obtenir_parametres()
    referentiels = referentiels_par_defaut()
    with Base(parametres.base_sqlite) as base:
        bilan = recalculer_scores(base, referentiels, appliquer=not dry_run, tous=tous)
        noms = {e.id: e.organisation.nom for e in base.organisations()}
    prefixe = "[yellow]Simulation :[/] " if dry_run else "[green]✓[/] "
    console.print(
        f"{prefixe}{bilan.scans_examines} scan(s) examiné(s), {bilan.scans_modifies} "
        f"{'à mettre' if dry_run else 'mis'} à jour, {bilan.constats_modifies} constat(s) "
        f"réattribué(s), {len(bilan.notes_modifiees)} note(s) modifiée(s)."
    )
    if bilan.scores_impossibles:
        console.print(f"[yellow]{bilan.scores_impossibles} scan(s) sans catégorie évaluable.[/]")
    if bilan.changements:
        tableau = Table(title="Principales évolutions", expand=True)
        tableau.add_column("Organisation ou domaine")
        tableau.add_column("Avant", justify="right")
        tableau.add_column("Après", justify="right")
        tableau.add_column("Constats", justify="right")
        tri = sorted(
            bilan.changements,
            key=lambda c: (-abs(c.nouveau_score - c.ancien_score), -c.constats_modifies),
        )
        for changement in tri[:25]:
            nom = noms.get(changement.organisation_id or -1, changement.domaine)
            provisoire = {True: " (prov.)", False: ""}
            tableau.add_row(
                nom,
                f"{changement.ancien_score} {changement.ancienne_note}"
                f"{provisoire[changement.ancien_provisoire]}",
                f"{changement.nouveau_score} {changement.nouvelle_note}"
                f"{provisoire[changement.nouveau_provisoire]}",
                str(changement.constats_modifies),
            )
        console.print(tableau)
    afficher_couverture(bilan.couverture_avant, "Couverture avant")
    afficher_couverture(bilan.couverture_apres, "Couverture après")
    if bilan.rapports_obsoletes:
        console.print(
            f"[yellow]{bilan.rapports_obsoletes} rapport(s) IA décrivent d'anciens constats"
            f"{' et seront' if dry_run else ' :'} retirés du site jusqu'à leur régénération "
            "(« bbcloud rapports generer --dry-run » pour estimer le coût).[/]"
        )
    if not dry_run and bilan.scans_modifies:
        console.print("Pensez à exporter puis publier le site (« bbcloud publier »).")


@app_scores.command("couverture")
def scores_couverture() -> None:
    """Part du poids des catégories encore inconnue sur l'ensemble de l'observatoire."""
    from bleublanccloud.recalcul import couverture_observatoire

    parametres = obtenir_parametres()
    with Base(parametres.base_sqlite) as base:
        couverture = couverture_observatoire(base, referentiels_par_defaut())
    afficher_couverture(couverture, "Couverture de l'observatoire")


@app_demandes.command("traiter")
def demandes_traiter() -> None:
    """Traite les tickets ouverts : validation, analyse, publication et réponse."""
    from rich.markup import escape

    from bleublanccloud.demandes.execution import traiter_demandes
    from bleublanccloud.demandes.forge import ErreurForge
    from bleublanccloud.verrou import verrou_exclusif

    parametres = obtenir_parametres()
    if parametres.codeberg_jeton is None:
        console.print("[yellow]CODEBERG_JETON absent du fichier .env : aucune demande traitée.[/]")
        return
    with verrou_exclusif(parametres.verrou) as obtenu:
        if not obtenu:
            console.print(
                "Une autre tâche Bleu Blanc Cloud (campagne, mise à jour) est en cours : "
                "traitement reporté au prochain passage."
            )
            return
        referentiels = referentiels_par_defaut()
        with Base(parametres.base_sqlite) as base:
            try:
                bilan = asyncio.run(traiter_demandes(parametres, referentiels, base))
            except ErreurForge as erreur:
                console_erreur.print(f"[red]Codeberg injoignable : {escape(str(erreur))}[/]")
                raise typer.Exit(code=1) from None
    console.print(
        f"{bilan.lues} demande(s) ouverte(s) · {len(bilan.traitees)} traitée(s) · "
        f"{len(bilan.refusees)} refusée(s) · {len(bilan.erreurs)} en erreur"
    )
    for numero in bilan.traitees:
        console.print(f"[green]✓[/] ticket #{numero} traité")
    for numero, code in bilan.refusees:
        console.print(f"[yellow]✗[/] ticket #{numero} refusé ({escape(code)})")
    for numero, raison in bilan.erreurs:
        console.print(f"[red]⚠[/] ticket #{numero} : {escape(raison)}")
    if bilan.reponses_en_attente:
        console.print(
            f"[yellow]Réponses reportées au prochain passage : {bilan.reponses_en_attente}[/]"
        )
    if bilan.auteurs_effaces:
        console.print(
            f"{bilan.auteurs_effaces} compte(s) de demandeur effacé(s) (plus de 30 jours)"
        )
    if bilan.publication is False:
        raise typer.Exit(code=1)


@app_demandes.command("analyser")
def demandes_analyser(
    domaine: Annotated[str, typer.Argument(help="Domaine demandé, ex. mairie-exemple.fr")],
    publier: Annotated[
        bool, typer.Option("--publier/--sans-publier", help="Publie le site ensuite.")
    ] = True,
) -> None:
    """Analyse sur demande reçue par e-mail : mêmes contrôles de sécurité, même fiche et même
    réutilisation (moins de 7 jours) qu'un ticket Codeberg. À vous de vérifier que la demande
    concerne le site du demandeur ou celui d'un organisme public."""
    from rich.markup import escape

    from bleublanccloud.demandes.execution import analyser_demande_directe, publier_site
    from bleublanccloud.demandes.reponses import MESSAGES_REFUS
    from bleublanccloud.demandes.traitement import ErreurTechnique, Refus
    from bleublanccloud.verrou import verrou_exclusif

    parametres = obtenir_parametres()
    with verrou_exclusif(parametres.verrou) as obtenu:
        if not obtenu:
            console.print("Une autre tâche Bleu Blanc Cloud est en cours : réessayez plus tard.")
            raise typer.Exit(code=1)
        with Base(parametres.base_sqlite) as base:
            try:
                analyse = asyncio.run(
                    analyser_demande_directe(parametres, referentiels_par_defaut(), base, domaine)
                )
            except Refus as refus:
                raison = MESSAGES_REFUS.get(refus.code, refus.code)
                console.print(f"[yellow]✗ Demande refusée ({refus.code}) :[/] {escape(raison)}")
                raise typer.Exit(code=2) from None
            except ErreurTechnique as erreur:
                console_erreur.print(f"[red]Analyse impossible : {escape(str(erreur))}[/]")
                raise typer.Exit(code=1) from None
        publiee = asyncio.run(publier_site()) if publier else None
    provisoire = " (provisoire)" if analyse.provisoire else ""
    origine = "analyse de moins de 7 jours réutilisée" if analyse.reutilisee else "nouvelle analyse"
    console.print(
        f"[green]✓[/] {escape(analyse.hote)} : note {analyse.note}{provisoire}, "
        f"{analyse.score}/100 ({origine})"
    )
    console.print(f"Fiche : {analyse.url_fiche}")
    if publiee is False:
        console_erreur.print("[red]Publication du site impossible : voir les journaux.[/]")
        raise typer.Exit(code=1)
    if publiee is None:
        console.print("Site non publié (--sans-publier) : lancez « bbcloud publier ».")
    console.print(
        "\nRéponse à envoyer :\n"
        f"Bonjour,\n\nL'analyse de {analyse.hote} est en ligne : {analyse.url_fiche}\n"
        f"Note {analyse.note}{provisoire} ({analyse.score}/100). Le score ne reflète que "
        "l'empreinte externe et visible publiquement du site (DNS et pages publiques) ; il est "
        "indicatif. Une question ou une correction ? Il suffit de répondre à ce message.",
        highlight=False,
    )


@app_demandes.command("lister")
def demandes_lister() -> None:
    """Liste les demandes ouvertes et le verdict de validation (lecture seule, aucun scan)."""
    from rich.markup import escape

    from bleublanccloud.demandes.forge import ClientForge, ErreurForge
    from bleublanccloud.demandes.tickets import Ticket, case_cochee, extraire_domaine
    from bleublanccloud.demandes.validation import DomaineRefuse, valider_domaine

    parametres = obtenir_parametres()
    if parametres.codeberg_jeton is None:
        console_erreur.print("[red]CODEBERG_JETON absent du fichier .env.[/]")
        raise typer.Exit(code=1)
    jeton = parametres.codeberg_jeton

    async def lire() -> list[Ticket]:
        async with ClientForge(parametres.depot_demandes, jeton, parametres.codeberg_api) as forge:
            return [t for t in await forge.tickets_ouverts() if t.est_demande]

    try:
        tickets = asyncio.run(lire())
    except ErreurForge as erreur:
        console_erreur.print(f"[red]Codeberg injoignable : {escape(str(erreur))}[/]")
        raise typer.Exit(code=1) from None
    tableau = Table(title=f"Demandes ouvertes sur {parametres.depot_demandes}", expand=True)
    tableau.add_column("Ticket", justify="right")
    tableau.add_column("Compte")
    tableau.add_column("Domaine validé")
    tableau.add_column("Case cochée")
    for ticket in tickets:
        try:
            domaine = valider_domaine(extraire_domaine(ticket))
        except DomaineRefuse as refus:
            domaine = f"refusé ({refus.code})"
        tableau.add_row(
            f"#{ticket.numero}",
            escape(ticket.auteur),
            escape(domaine),
            "oui" if case_cochee(ticket) else "non",
        )
    console.print(tableau)


# --------------------------------------------------------------------------- #
# Statistiques de l'observatoire
# --------------------------------------------------------------------------- #

_LIBELLES_ETATS = {
    "A": "A",
    "B": "B",
    "C": "C",
    "D": "D",
    "inconnu": "Fournisseur inconnu",
    "indisponible": "Données indisponibles",
    "sans_objet": "Sans objet",
}


def _effectif(nombre: int, total: int) -> str:
    return f"{nombre} ({_pourcentage(100 * nombre / total)})" if total else str(nombre)


def _provisoires(compte: Compte) -> str:
    """Notes provisoires d'un chiffre : nombre et part (affichage de « bbcloud stats »)."""
    if not compte.nombre:
        return "—"
    return f"{compte.provisoires} ({_pourcentage(compte.part_provisoire)})"


def _score(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.1f}".replace(".", ",")


def afficher_progressions(progressions: Progressions, lignes: int = 10) -> None:
    """Évolution des scores sur la période (historique, notes provisoires écartées)."""
    console.print()
    console.print(
        f"[bold]Évolution sur les {progressions.jours} derniers jours[/] "
        f"(depuis le {progressions.debut:%d/%m/%Y})"
    )
    ecartees = (
        f"écartées : {progressions.trop_recentes} analysée(s) depuis moins de "
        f"{progressions.jours} jours, {progressions.provisoires} note(s) provisoire(s)"
    )
    if not progressions.comparees:
        console.print(f"  Pas encore assez d'historique pour comparer ({ecartees}).")
        return
    hausses, baisses, nouvelles = (
        progressions.en_hausse,
        progressions.en_baisse,
        progressions.nouvelles_a,
    )
    communes = sum(1 for p in hausses if p.type == "commune")
    console.print(
        f"  [green]▲ {len(hausses)} en progression[/] (dont {communes} commune(s), "
        f"{len(nouvelles)} nouvellement notée(s) A) · [red]▼ {len(baisses)} en recul[/] · "
        f"= {progressions.stables} stable(s), sur {len(progressions.comparees)} comparée(s)"
    )
    console.print(f"  [dim]({ecartees})[/]")
    for titre, liste in (("Plus fortes progressions", hausses), ("Plus forts reculs", baisses)):
        if not liste:
            continue
        tableau = Table(title=titre, expand=True)
        tableau.add_column("Organisation")
        tableau.add_column("Avant", justify="right")
        tableau.add_column("Aujourd'hui", justify="right")
        tableau.add_column("Écart", justify="right")
        for p in liste[:lignes]:
            tableau.add_row(
                p.nom,
                f"{p.score_avant} {p.note_avant}",
                f"{p.score_apres} {p.note_apres}",
                f"{p.variation:+d}",
            )
        console.print(tableau)


def afficher_statistiques(stats: Statistiques) -> None:
    from bleublanccloud.analyse.score import LIBELLES

    total = stats.ensemble.compte.nombre
    console.print(
        f"[bold]Chiffres clés de l'observatoire[/] — {total} organisation(s), dernier scan noté "
        "de chacune"
    )
    if stats.premier_scan and stats.dernier_scan:
        console.print(f"  Scans du {stats.premier_scan:%d/%m/%Y} au {stats.dernier_scan:%d/%m/%Y}")
    console.print(
        f"  Score moyen : [bold]{_score(stats.ensemble.score_moyen)}/100[/] "
        f"(note {stats.ensemble.note_moyenne})"
    )
    console.print(
        f"  Notes provisoires (plus de 30 % du poids non évalué) : "
        f"{_provisoires(stats.ensemble.compte)}"
    )
    console.print(
        "  [dim]Colonne « Provisoires » : notes provisoires parmi l'effectif de la ligne.[/]"
    )

    tableau = Table(title="Répartition des notes", expand=True)
    tableau.add_column("Note")
    tableau.add_column("Organisations", justify="right")
    tableau.add_column("Provisoires", justify="right")
    for note, compte in stats.notes.items():
        tableau.add_row(note, _effectif(compte.nombre, total), _provisoires(compte))
    console.print(tableau)

    for categorie, etats in stats.niveaux.items():
        tableau = Table(title=f"{LIBELLES[categorie]} : niveau retenu", expand=True)
        tableau.add_column("Niveau")
        tableau.add_column("Organisations", justify="right")
        tableau.add_column("Provisoires", justify="right")
        for etat, compte in etats.items():
            if compte.nombre:
                tableau.add_row(
                    _LIBELLES_ETATS[etat], _effectif(compte.nombre, total), _provisoires(compte)
                )
        console.print(tableau)

    titres: dict[str, str] = {"toutes": "toutes catégories notées"}
    titres.update(LIBELLES.items())
    for cle, liste in stats.fournisseurs.items():
        if not liste:
            continue
        tableau = Table(title=f"Fournisseurs les plus présents ({titres[cle]})", expand=True)
        tableau.add_column("Fournisseur")
        tableau.add_column("Niveau", justify="center")
        tableau.add_column("Organisations", justify="right")
        tableau.add_column("Provisoires", justify="right")
        for present in liste:
            tableau.add_row(
                present.nom,
                _badge(present.niveau),
                _effectif(present.compte.nombre, total),
                _provisoires(present.compte),
            )
        console.print(tableau)

    for titre, groupes in (
        ("Moyenne par région", stats.regions),
        ("Moyenne par tranche de population (communes)", stats.tranches_population),
    ):
        if not groupes:
            continue
        tableau = Table(title=titre, expand=True)
        tableau.add_column("Groupe")
        tableau.add_column("Organisations", justify="right")
        tableau.add_column("Score moyen", justify="right")
        tableau.add_column("Note", justify="center")
        tableau.add_column("Provisoires", justify="right")
        for groupe in groupes:
            tableau.add_row(
                groupe.libelle,
                str(groupe.moyenne.compte.nombre),
                _score(groupe.moyenne.score_moyen),
                groupe.moyenne.note_moyenne or "—",
                _provisoires(groupe.moyenne.compte),
            )
        console.print(tableau)

    total = stats.ensemble.compte.nombre or 1
    ia = stats.assistants_ia
    console.print(
        f"[bold]Assistants IA repérés sur les sites[/] : {ia.nombre} organisation(s) "
        f"({_pourcentage(100 * ia.nombre / total)}), dont "
        f"{stats.assistants_ia_cloud_act.nombre} chez un fournisseur soumis au Cloud Act ; "
        "domaines vérifiés auprès d'un éditeur d'IA : "
        f"{stats.domaines_verifies_ia.nombre} ({_editeurs_ia(stats)}). "
        "Seul l'usage visible de l'extérieur est compté "
        "(l'IA utilisée en interne ne laisse pas de trace publique)."
    )
    for outil, nombre in sorted(stats.assistants_ia_par_outil.items(), key=lambda e: -e[1]):
        console.print(f"  · {outil} : {nombre}")

    grandes = stats.grandes_collectivites
    notees_a = stats.grandes_collectivites_a
    console.print(
        f"[bold]Collectivités de plus de 100 000 habitants notées A[/] : {len(notees_a)} sur "
        f"{grandes.nombre} (notes provisoires : {sum(g.provisoire for g in notees_a)} parmi les "
        f"notées A, {_provisoires(grandes)} sur l'ensemble des plus de 100 000 habitants)"
    )
    if not notees_a:
        return
    tableau = Table(expand=True)
    tableau.add_column("Collectivité")
    tableau.add_column("Population", justify="right")
    tableau.add_column("Score", justify="right")
    tableau.add_column("Provisoire", justify="center")
    for grande in notees_a:
        tableau.add_row(
            grande.nom,
            f"{grande.population:,}".replace(",", "\u202f"),
            str(grande.score),
            "oui" if grande.provisoire else "",
        )
    console.print(tableau)


@app.command()
def stats(
    image: Annotated[
        Path | None,
        typer.Option(
            "--image",
            help="Image PNG de la carte (défaut : donnees/stats/carte-departements.png).",
        ),
    ] = None,
    sans_image: Annotated[
        bool, typer.Option("--sans-image", help="Ne génère pas l'image de la carte.")
    ] = False,
    fichier_json: Annotated[
        Path | None,
        typer.Option("--json", help="Écrit aussi les chiffres dans ce fichier JSON."),
    ] = None,
    jours: Annotated[
        int,
        typer.Option("--jours", min=1, help="Période des progressions (en jours, défaut : 30)."),
    ] = 30,
) -> None:
    """Chiffres clés de l'observatoire et carte de France par département (PNG 1080 × 1080).

    Calculés sur le dernier scan noté de chaque organisation, hors analyses sur demande ;
    chaque chiffre indique sa part de notes provisoires.
    """
    from bleublanccloud.export.carte_png import DonneeDepartement, dessiner_carte
    from bleublanccloud.statistiques import progressions_observatoire, statistiques_observatoire

    parametres = obtenir_parametres()
    with Base(parametres.base_sqlite) as base:
        resultat = statistiques_observatoire(base, referentiels_par_defaut())
        progressions = progressions_observatoire(base, jours)
    if resultat.ensemble.compte.nombre == 0:
        console.print("[yellow]Aucun scan noté dans l'observatoire.[/]")
        raise typer.Exit(code=1)
    afficher_statistiques(resultat)
    afficher_progressions(progressions)

    if fichier_json is not None:
        fichier_json.parent.mkdir(parents=True, exist_ok=True)
        donnees = {**resultat.en_dict(), "progressions": progressions.en_dict()}
        fichier_json.write_text(
            json.dumps(donnees, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]✓[/] Chiffres écrits dans {fichier_json}")
    if not sans_image:
        chemin = image or parametres.base_sqlite.parent / "stats" / "carte-departements.png"
        carte = dessiner_carte(
            {
                g.code: DonneeDepartement(g.moyenne.note_moyenne, g.moyenne.compte.part_provisoire)
                for g in resultat.departements
            },
            nombre_organisations=resultat.ensemble.compte.nombre,
            part_provisoire=resultat.ensemble.compte.part_provisoire,
            dernier_scan=resultat.dernier_scan,
            domaine_site=parametres.domaine_site,
        )
        carte.enregistrer(chemin)
        console.print(f"[green]✓[/] Carte des départements (1080 × 1080) : {chemin}")


@app_simulations.command("exporter")
def simulations_exporter(
    vers: Annotated[
        Path | None,
        typer.Option(help="Fichier JSON (défaut : donnees/stats/simulations.json)."),
    ] = None,
    images: Annotated[
        Path | None,
        typer.Option(
            help="Dossier des images de partage des préréglages "
            "(défaut : site/public/partage/simulateur)."
        ),
    ] = None,
) -> None:
    """Dépendances de chaque collectivité (dernier scan noté) et images 1200 × 630 des
    préréglages. Aucune information de vulnérabilité : uniquement les fournisseurs publics."""
    from bleublanccloud.export.image_simulation import dessiner_partage
    from bleublanccloud.export.site_statique import organisations_a_exporter
    from bleublanccloud.simulation import (
        agreger,
        construire_export,
        date_donnees,
        ecrire_export,
        fournisseurs_tombes,
        lire_prereglages,
    )

    parametres = obtenir_parametres()
    referentiels = referentiels_par_defaut()
    with Base(parametres.base_sqlite) as base:
        organisations, _ = organisations_a_exporter(base, referentiels)
        noms_regions = {code: nom for code, (nom, _) in base.territoires("region").items()}
    export = construire_export(organisations, referentiels, noms_regions)
    chemin = vers or parametres.base_sqlite.parent / "stats" / "simulations.json"
    ecrire_export(chemin, export)
    console.print(
        f"[green]✓[/] {export['meta']['nombre_collectivites']} collectivité(s), "
        f"{len(export['fournisseurs'])} fournisseur(s) : {chemin}"
    )
    if not export["collectivites"]:
        console.print("[yellow]Aucune collectivité notée : pas d'image de partage.[/]")
        return
    dossier_images = images or RACINE_PROJET / "site" / "public" / "partage" / "simulateur"
    for prereglage in lire_prereglages():
        tombes = fournisseurs_tombes(export, prereglage["scenario"], prereglage["fournisseur"])
        resultat = agreger(export["collectivites"], tombes)
        image = dessiner_partage(
            prereglage, resultat, date_donnees(export), parametres.domaine_site
        )
        image.enregistrer(dossier_images / f"{prereglage['slug']}.png")
        console.print(
            f"  {prereglage['slug']} : {resultat['touchees']} collectivité(s) touchée(s), "
            f"{resultat['sites_hors_ligne']} site(s) hors ligne"
        )
    console.print(f"[green]✓[/] Images de partage : {dossier_images}")


@app_prospection.command("badge")
def prospection_badge(
    vers: Annotated[
        Path | None,
        typer.Option(help="Classeur Excel (défaut : donnees/prive/prospection-badge.xlsx)."),
    ] = None,
) -> None:
    """Classeur PRIVÉ des communes notées A (non provisoire) avec l'adresse de contact publique
    de leur mairie (Annuaire de l'administration). Relancer conserve le suivi déjà saisi.
    Nécessite openpyxl : uv run --with openpyxl bbcloud prospection badge"""
    from bleublanccloud.export.site_statique import entree_index, organisations_a_exporter
    from bleublanccloud.prospection import (
        communes_a_contacter,
        construire_lignes,
        ecrire_classeur,
        lire_suivi,
        telecharger_mairies,
    )

    parametres = obtenir_parametres()
    chemin = vers or parametres.base_sqlite.parent / "prive" / "prospection-badge.xlsx"
    with Base(parametres.base_sqlite) as base:
        organisations, _ = organisations_a_exporter(base, referentiels_par_defaut())
    communes = communes_a_contacter(entree_index(o) for o in organisations)
    if not communes:
        console.print("[yellow]Aucune commune notée A (non provisoire) dans la base.[/]")
        raise typer.Exit(code=0)

    async def telecharger() -> Any:
        async with httpx.AsyncClient(
            headers={"User-Agent": parametres.user_agent}, timeout=180, follow_redirects=True
        ) as client:
            return await telecharger_mairies(client)

    try:
        suivi = lire_suivi(chemin)
        mairies = asyncio.run(telecharger())
        lignes = construire_lignes(communes, mairies, suivi)
        ecrire_classeur(chemin, lignes, f"https://{parametres.domaine_site}")
    except RuntimeError as erreur:
        console_erreur.print(f"[red]{erreur}[/]")
        raise typer.Exit(code=1) from erreur
    except httpx.HTTPError as erreur:
        console_erreur.print(f"[red]Annuaire injoignable : {erreur}[/]")
        raise typer.Exit(code=1) from erreur
    trouvees = sum(1 for ligne in lignes if ligne.courriel)
    console.print(
        f"[green]✓[/] {len(lignes)} commune(s) notée(s) A, {trouvees} adresse(s) trouvée(s) "
        f"dans l'annuaire, {len(suivi)} ligne(s) de suivi conservée(s) : {chemin}"
    )
    console.print("[yellow]Fichier privé : ne pas le committer ni le publier.[/]")


@app_prospection.command("adresses")
def prospection_adresses(
    vers: Annotated[
        Path | None,
        typer.Option(help="Classeur Excel (défaut : donnees/prive/prospection-badge.xlsx)."),
    ] = None,
    limite: Annotated[int, typer.Option(help="Nombre maximal de sites visités.")] = 100,
) -> None:
    """Cherche sur le site officiel de chaque commune encore à contacter une adresse de
    SERVICE (communication@, numerique@, dsi@…), jamais une adresse de personne. Analyse
    passive et polie (robots.txt, 1 requête par seconde, 5 pages par site). Résultat écrit
    dans le classeur PRIVÉ. Nécessite openpyxl : uv run --with openpyxl …"""
    from bleublanccloud.prospection_adresses import chercher_adresse, completer_classeur
    from bleublanccloud.prospection_envoi import ClasseurInvalide
    from bleublanccloud.sondes.http import ClientWebPoli

    parametres = obtenir_parametres()
    chemin = vers or parametres.base_sqlite.parent / "prive" / "prospection-badge.xlsx"
    if not chemin.exists():
        console_erreur.print(f"[red]Classeur introuvable : {chemin}[/]")
        raise typer.Exit(code=1)

    async def executer() -> tuple[int, int]:
        client = ClientWebPoli(parametres, referentiels_par_defaut())
        try:
            return await completer_classeur(
                chemin, lambda domaine: chercher_adresse(domaine, client), limite=limite
            )
        finally:
            await client.fermer()

    try:
        cherchees, trouvees = asyncio.run(executer())
    except ClasseurInvalide as erreur:
        console_erreur.print(f"[red]{erreur}[/]")
        raise typer.Exit(code=1) from erreur
    console.print(
        f"[green]✓[/] {cherchees} site(s) visité(s), {trouvees} adresse(s) fonctionnelle(s) "
        f"trouvée(s) : {chemin}"
    )
    console.print("[yellow]Fichier privé : ne pas le committer ni le publier.[/]")


def _chiffres_observatoire() -> tuple[int, int]:
    """(notées A, analysées) : mêmes chiffres que la page /classements/ (hors analyses sur
    demande), notes provisoires comprises."""
    from bleublanccloud.export.site_statique import organisations_a_exporter

    with Base(obtenir_parametres().base_sqlite) as base:
        organisations, _ = organisations_a_exporter(base, referentiels_par_defaut())
    observatoire = [o for o in organisations if o.type != "sur_demande"]
    return sum(1 for o in observatoire if o.score.note == "A"), len(observatoire)


@app_prospection.command("opposer")
def prospection_opposer(
    entrees: Annotated[
        list[str],
        typer.Argument(help="Slug de commune, adresse e-mail ou domaine (plusieurs possibles)."),
    ],
    motif: Annotated[
        str, typer.Option("--motif", help="Motif noté dans la liste.")
    ] = "demande d'opposition",
    vers: Annotated[
        Path | None,
        typer.Option(help="Liste d'opposition (défaut : donnees/prive/opposition.txt)."),
    ] = None,
) -> None:
    """Ajoute des communes, adresses ou domaines à la liste d'opposition PRIVÉE : plus aucun
    mail de prospection ne leur est envoyé, quel que soit le classeur. Exemple :
    bbcloud prospection opposer villiers-sur-marne-94079 mairie-villiers94.com"""
    from bleublanccloud.prospection_opposition import NOM_FICHIER, ajouter_opposition

    chemin = vers or obtenir_parametres().base_sqlite.parent / "prive" / NOM_FICHIER
    ajoutees = ajouter_opposition(chemin, entrees, motif)
    if ajoutees:
        console.print(f"[green]✓[/] Ajouté à la liste d'opposition : {', '.join(ajoutees)}")
    else:
        console.print("[yellow]Déjà présent dans la liste d'opposition : rien à ajouter.[/]")


@app_prospection.command("envoyer")
def prospection_envoyer(
    vers: Annotated[
        Path | None,
        typer.Option(help="Classeur Excel (défaut : donnees/prive/prospection-badge.xlsx)."),
    ] = None,
    simulation: Annotated[
        bool,
        typer.Option(
            "--simulation",
            help="N'envoie rien : écrit les prochains mails dans donnees/prive/apercus/.",
        ),
    ] = False,
    test: Annotated[
        str | None,
        typer.Option(
            "--test",
            help="Envoie le prochain mail à CETTE adresse seulement (classeur inchangé).",
        ),
    ] = None,
    maximum: Annotated[
        int | None, typer.Option("--maximum", min=0, help="Plafond pour cette exécution.")
    ] = None,
    relances: Annotated[
        bool, typer.Option("--relances/--sans-relances", help="Relance unique après le délai.")
    ] = True,
) -> None:
    """Envoie les mails de la prospection badge au rythme prévu (timer bbcloud-prospection) :
    statuts mis à jour depuis la boîte de réception (réponses, rebonds), puis quota du jour,
    avec une pause de quelques minutes entre deux mails. Classeur enregistré après chaque mail.
    Nécessite openpyxl : uv run --with openpyxl bbcloud prospection envoyer"""
    import imaplib
    from datetime import date, timedelta

    from bleublanccloud.prospection_envoi import (
        ClasseurInvalide,
        Connexion,
        Reglages,
        apercus,
        composer,
        copier_dans_envoyes,
        executer,
        lire_boite,
        lire_destinataires,
        planifier,
    )
    from bleublanccloud.verrou import verrou_exclusif

    parametres = obtenir_parametres()
    chemin = vers or parametres.base_sqlite.parent / "prive" / "prospection-badge.xlsx"
    if not chemin.exists():
        console_erreur.print(
            f"[red]Classeur introuvable : {chemin}[/]\n"
            "Générez-le avec : uv run --with openpyxl bbcloud prospection badge"
        )
        raise typer.Exit(code=1)
    from bleublanccloud.prospection_opposition import NOM_FICHIER, charger_opposition

    chemin_opposition = chemin.parent / NOM_FICHIER
    console.print(f"Liste d'opposition : {len(charger_opposition(chemin_opposition))} entrée(s).")
    if not parametres.courriel_adresse:
        console_erreur.print("[red]COURRIEL_ADRESSE manquante dans .env.[/]")
        raise typer.Exit(code=1)
    nombre_a, nombre_analysees = _chiffres_observatoire()
    passages_a = _passages_a(chemin)
    if not nombre_analysees:
        console_erreur.print("[red]Aucune organisation notée dans la base.[/]")
        raise typer.Exit(code=1)
    reglages = Reglages(
        adresse=parametres.courriel_adresse,
        nom=parametres.courriel_nom,
        url_site=parametres.url_site,
        nombre_a=nombre_a,
        nombre_analysees=nombre_analysees,
        quota_rodage=parametres.prospection_quota_rodage,
        quota_croisiere=parametres.prospection_quota_croisiere,
        seuil_rodage=parametres.prospection_seuil_rodage,
        delai_relance_jours=parametres.prospection_delai_relance_jours,
        pause_min_s=parametres.prospection_pause_min_s,
        pause_max_s=max(parametres.prospection_pause_min_s, parametres.prospection_pause_max_s),
    )
    console.print(f"Chiffres du mail : {nombre_a} notées A sur {nombre_analysees} analysées.")

    try:
        if simulation:
            dossier = chemin.parent / "apercus"
            fichiers = apercus(
                chemin,
                reglages,
                dossier,
                nombre=maximum or 5,
                passages_a=passages_a,
                chemin_opposition=chemin_opposition,
            )
            for fichier in fichiers:
                console.print(f"  {fichier.name}")
            console.print(
                f"[green]✓[/] {len(fichiers)} aperçu(s) dans {dossier} (rien n'a été envoyé)."
            )
            return

        if not parametres.courriel_mot_de_passe:
            console_erreur.print("[red]COURRIEL_MOT_DE_PASSE manquant dans .env.[/]")
            raise typer.Exit(code=1)
        connexion = Connexion(
            smtp_hote=parametres.smtp_hote,
            smtp_port=parametres.smtp_port,
            imap_hote=parametres.imap_hote,
            imap_port=parametres.imap_port,
            identifiant=parametres.courriel_adresse,
            mot_de_passe=parametres.courriel_mot_de_passe.get_secret_value(),
        )

        def envoyer(message: Any) -> None:
            # Une connexion par mail : les pauses de plusieurs minutes la feraient expirer
            with connexion.smtp() as serveur:
                serveur.send_message(message)

        if test:
            from bleublanccloud.prospection import _openpyxl

            feuille = _openpyxl().load_workbook(chemin)["Communes A"]
            prochains = planifier(
                lire_destinataires(feuille, passages_a),
                date.today(),
                reglages,
                True,
                1,
                charger_opposition(chemin_opposition),
            )
            if not prochains:
                console.print("[yellow]Aucun mail à envoyer aujourd'hui.[/]")
                return
            destinataire, genre = prochains[0]
            message = composer(destinataire, genre, reglages, a=test)
            del message["Subject"]
            message["Subject"] = f"[TEST] 🏅 {destinataire.commune} obtient la note A"
            envoyer(message)
            console.print(f"[green]✓[/] Test envoyé à {test} ({destinataire.commune}).")
            return

        with verrou_exclusif(chemin.with_suffix(".verrou")) as obtenu:
            if not obtenu:
                console.print("[yellow]Un envoi est déjà en cours : rien à faire.[/]")
                return
            feuille = _openpyxl_feuille(chemin)
            dates = [d.date_envoi for d in lire_destinataires(feuille) if d.date_envoi]
            recus = []
            if dates:
                try:
                    with connexion.imap() as boite:
                        recus = lire_boite(boite, min(dates) - timedelta(days=1))
                except (OSError, imaplib.IMAP4.error) as erreur:  # boîte injoignable : on envoie
                    console_erreur.print(f"[yellow]⚠ Boîte de réception illisible : {erreur}[/]")

            def copier(message: Any) -> bool:
                with connexion.imap() as boite:
                    return copier_dans_envoyes(boite, message)

            bilan = executer(
                chemin,
                reglages,
                envoyer,
                relances=relances,
                maximum=maximum,
                messages_recus=recus,
                apres_envoi=copier,
                passages_a=passages_a,
                chemin_opposition=chemin_opposition,
            )
    except ClasseurInvalide as erreur:
        console_erreur.print(f"[red]{erreur}[/]")
        raise typer.Exit(code=1) from erreur
    except RuntimeError as erreur:
        console_erreur.print(f"[red]{erreur}[/]")
        raise typer.Exit(code=1) from erreur

    if bilan.reponses:
        console.print(f"📬 {len(bilan.reponses)} réponse(s) reçue(s) : {', '.join(bilan.reponses)}")
    if bilan.oppositions:
        console.print(
            f"🚫 {len(bilan.oppositions)} demande(s) d'opposition enregistrée(s), plus aucun "
            f"mail : {', '.join(bilan.oppositions)}"
        )
    if bilan.copies_ratees:
        console_erreur.print(
            f"[yellow]⚠ {bilan.copies_ratees} mail(s) envoyé(s) mais non copié(s) dans « Envoyés » "
            "(dossier introuvable dans la boîte) : les envois restent valables.[/]"
        )
    if bilan.rebonds:
        console.print(
            f"↩ {len(bilan.rebonds)} adresse(s) introuvable(s) : {', '.join(bilan.rebonds)}"
        )
    genres = [genre for _, genre in bilan.envoyes]
    console.print(
        f"[green]✓[/] {genres.count('premier')} premier(s) mail(s), "
        f"{genres.count('felicitations')} félicitation(s) (nouvelle note A) et "
        f"{genres.count('relance')} relance(s) envoyé(s) (quota du jour : {bilan.quota})."
    )
    if bilan.erreurs:
        console_erreur.print(
            f"[red]✗ {len(bilan.erreurs)} échec(s) : "
            + ", ".join(f"{slug} ({nature})" for slug, nature in bilan.erreurs)
            + "[/]"
        )
        raise typer.Exit(code=1)


def _passages_a(chemin: Path) -> dict[str, Any]:
    """Communes du classeur passées en A récemment (historique de la base) : elles reçoivent
    le mail « Bravo, vous venez d'obtenir la note A » à la place du mail habituel."""
    from datetime import date

    from bleublanccloud.prospection_envoi import (
        ClasseurInvalide,
        detecter_passage_a,
        lire_destinataires,
    )

    try:
        destinataires = lire_destinataires(_openpyxl_feuille(chemin))
    except ClasseurInvalide:
        return {}  # classeur trop ancien : l'erreur détaillée est affichée plus loin
    passages: dict[str, Any] = {}
    with Base(obtenir_parametres().base_sqlite) as base:
        for destinataire in destinataires:
            enregistree = base.organisation_par_slug(destinataire.slug)
            if enregistree is None:
                continue
            passage = detecter_passage_a(base.historique_scores(enregistree.id), date.today())
            if passage:
                passages[destinataire.slug] = passage
    return passages


def _openpyxl_feuille(chemin: Path) -> Any:
    from bleublanccloud.prospection import _openpyxl

    return _openpyxl().load_workbook(chemin, read_only=False)["Communes A"]


@app.command()
def publier() -> None:
    """Export des données, construction du site et publication sur Codeberg Pages."""
    import subprocess

    script = RACINE_PROJET / "deploy" / "publier.sh"
    resultat = subprocess.run(["bash", str(script)], check=False)
    raise typer.Exit(code=resultat.returncode)


@app.command()
def demo(
    vers: Annotated[
        Path, typer.Option("--vers", help="Dossier de sortie des données fictives.")
    ] = RACINE_PROJET / "site" / "src" / "donnees-demo",
) -> None:
    """Génère les données de démonstration FICTIVES utilisées par le site en développement."""
    from bleublanccloud.export.demonstration import generer_demonstration, noms_departements_demo
    from bleublanccloud.export.site_statique import ecrire_export

    referentiels = referentiels_par_defaut()
    organisations = generer_demonstration(referentiels)
    ecrire_export(
        vers,
        organisations,
        noms_departements_demo(),
        referentiels,
        donnees_demonstration=True,
    )
    for organisation in organisations:
        console.print(
            f"{_badge(organisation.score.note)} {organisation.score.score_global:>3} "
            f"{organisation.nom}"
        )
    console.print(f"[green]✓[/] {len(organisations)} organisations fictives écrites dans {vers}")


@app.command()
def schemas(
    vers: Annotated[
        Path, typer.Option("--vers", help="Dossier de sortie des schémas JSON.")
    ] = RACINE_PROJET / "site" / "src" / "types",
) -> None:
    """Écrit le schéma JSON du contrat de données (types TypeScript du site)."""
    from bleublanccloud.export.schemas import ecrire_schema

    chemin = ecrire_schema(vers)
    console.print(f"[green]✓[/] schéma écrit : {chemin}")


# --------------------------------------------------------------------------- #
# Référentiels
# --------------------------------------------------------------------------- #


@app_referentiels.command("maj")
def referentiels_maj() -> None:
    """Télécharge les plages IP des clouds, la base ASN, l'amorçage RDAP et vérifie la liste
    SecNumCloud."""
    from bleublanccloud.referentiels.telechargement import (
        RapportMiseAJour,
        telecharger_base_asn,
        telecharger_bootstrap_rdap,
        telecharger_plages_cloud,
        verifier_secnumcloud,
    )

    parametres = obtenir_parametres()
    rapport = RapportMiseAJour()
    jeton = parametres.ipinfo_token.get_secret_value() if parametres.ipinfo_token else None

    async def executer() -> None:
        async with httpx.AsyncClient(
            headers={"User-Agent": parametres.user_agent},
            timeout=60,
            follow_redirects=True,
        ) as client:
            await telecharger_plages_cloud(client, DOSSIER_TELECHARGEMENTS, rapport)
            await telecharger_base_asn(client, jeton, parametres.base_asn, rapport)
            await telecharger_bootstrap_rdap(client, DOSSIER_TELECHARGEMENTS, rapport)
            await verifier_secnumcloud(
                client, list(referentiels_par_defaut().fournisseurs.values()), rapport
            )

    asyncio.run(executer())
    for source, nombre in rapport.plages_par_source.items():
        console.print(f"[green]✓[/] plages {source} : {nombre}")
    if rapport.base_asn:
        console.print(f"[green]✓[/] base ASN : {rapport.base_asn}")
    if rapport.bootstrap_rdap:
        console.print("[green]✓[/] amorçage RDAP")
    for remarque in rapport.secnumcloud:
        console.print(f"[yellow]SecNumCloud :[/] {remarque}")
    for erreur in rapport.erreurs:
        console.print(f"[yellow]⚠ {erreur}[/]")


@app_referentiels.command("inconnus")
def referentiels_inconnus(
    limite: Annotated[int, typer.Option("--limite")] = 30,
) -> None:
    """Hébergeurs, MX et DNS non identifiés les plus fréquents (pour enrichir le référentiel).

    Les adresses annoncées par un opérateur de transit (transitaires.yaml) sont listées à
    part : elles ne désignent pas l'hébergeur réel et ne doivent pas être ajoutées comme
    fournisseurs.
    """
    parametres = obtenir_parametres()
    asn_transit = [a for t in referentiels_par_defaut().transitaires.values() for a in t.asn]
    with Base(parametres.base_sqlite) as base:
        statistiques = base.statistiques_inconnus(limite, asn_transit)
        transit = base.statistiques_transit(asn_transit, limite)
    titres = [
        ("Fournisseurs non référencés (dernier scan de chaque organisation)", statistiques),
        ("Origines indéterminées : réseaux de transit (à ne pas ajouter)", transit),
    ]
    for titre, lignes in titres:
        if not lignes and titre.startswith("Origines"):
            continue
        tableau = Table(title=titre, expand=True)
        tableau.add_column("Catégorie")
        tableau.add_column("ASN ou domaine")
        tableau.add_column("Organisations", justify="right")
        for categorie, cle, nombre in lignes:
            tableau.add_row(LIBELLES_CATEGORIES.get(categorie, categorie), cle, str(nombre))
        console.print(tableau)
    console.print(
        "[dim]Après un ajout dans fournisseurs.yaml, « bbcloud scores recalculer » met à jour "
        "les constats enregistrés sans rescanner.[/]"
    )


@app_referentiels.command("verifier")
def referentiels_verifier() -> None:
    """Valide les référentiels YAML et liste les faits encore à vérifier."""
    referentiels = referentiels_par_defaut()
    a_verifier = [f for f in referentiels.fournisseurs.values() if f.a_verifier]
    console.print(
        f"[green]✓[/] {len(referentiels.fournisseurs)} fournisseurs, "
        f"{len(referentiels.regles)} règles, {len(referentiels.alternatives)} alternatives, "
        f"{len(referentiels.transitaires)} transitaires, {len(referentiels.retraits)} retraits."
    )
    console.print(f"{len(a_verifier)} fournisseurs marqués « a_verifier ».")
    for fournisseur in a_verifier:
        if fournisseur.remarque:
            console.print(f"  • [bold]{fournisseur.nom}[/] : {fournisseur.remarque}")


if __name__ == "__main__":
    app()
