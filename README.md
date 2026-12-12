<p align="center">
  <img src="site/public/favicon.svg" width="84" alt="">
</p>

<h1 align="center">Bleu Blanc Cloud</h1>

<p align="center">
  <strong>Observatoire indépendant et open source de la dépendance numérique des services publics français aux fournisseurs extra-européens.</strong>
</p>

<p align="center">
  <a href="https://bleublanccloud.fr">bleublanccloud.fr</a> ·
  <a href="docs/methodologie.md">Méthodologie</a> ·
  <a href="deploy/README.md">Déploiement</a> ·
  <a href="CONTRIBUTING.md">Contribuer</a> ·
  <a href="SECURITY.md">Sécurité</a>
</p>

<p align="center">
  <a href="https://github.com/Berachem/bleu-blanc-cloud/actions/workflows/qualite.yml"><img src="https://github.com/Berachem/bleu-blanc-cloud/actions/workflows/qualite.yml/badge.svg" alt="Qualité (lint, typage, tests)"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-EUPL--1.2-003399" alt="Licence EUPL-1.2"></a>
  <img src="https://img.shields.io/badge/python-3.12-003399" alt="Python 3.12">
  <img src="https://img.shields.io/badge/site-Astro%20statique-003399" alt="Site Astro statique">
  <img src="https://img.shields.io/badge/cookies%20%26%20traceurs-0-1f7a4d" alt="Aucun cookie ni traceur">
  <img src="https://img.shields.io/badge/son%20propre%20scan-note%20A-003399" alt="Note A sur son propre scan">
</p>

<p align="center">
  <img src="docs/images/accueil.png" alt="Page d'accueil de Bleu Blanc Cloud : « Nos services publics dépendent-ils du cloud américain ? »">
</p>

Où sont hébergés les sites des communes, des hôpitaux ou des universités ? Qui achemine leur messagerie ? Quels services tiers leurs pages chargent-elles ? Lorsque ces fournisseurs relèvent du **Cloud Act** américain ou d'une loi extraterritoriale équivalente, les données des habitants et des agents peuvent être réclamées par une autorité étrangère, en dehors du droit européen.

Bleu Blanc Cloud rend cette dépendance **visible, mesurable et vérifiable**, organisation par organisation, et propose des pistes concrètes vers des solutions françaises et européennes. Le score est **indicatif** : il ne décrit que l'empreinte technique externe et visible publiquement, jamais les outils internes. **Souveraineté ≠ sécurité** : une note mesure une dépendance, pas un niveau de protection.

> Projet personnel, sans aucun lien avec l'État, une administration ou l'Union européenne.

## Qui est analysé ?

<p align="center">
  <img src="docs/images/types.png" alt="Sept types d'organisations, chacun avec son pictogramme et sa couleur : villes, départements, régions, hôpitaux, universités, pompiers (SDIS) et sites de l'État">
</p>

| Type | Périmètre | Source |
|---|---|---|
| Villes, départements, régions | Communes de plus de 10 000 habitants et toutes les collectivités départementales et régionales | Annuaire de l'administration, geo.api.gouv.fr |
| Universités | Universités publiques ([ADR-0006](docs/adr/0006-universites-et-hopitaux-publics.md)) | Données ouvertes du ministère de l'Enseignement supérieur |
| Hôpitaux | CHU, CHR et établissements supports de GHT ([ADR-0006](docs/adr/0006-universites-et-hopitaux-publics.md)) | Liste sourcée `hopitaux.yaml` |
| Pompiers | Services d'incendie et de secours, un par département ([ADR-0007](docs/adr/0007-services-incendie-secours.md)) | Annuaire de l'administration |
| Sites de l'État | Ministères, grands services en ligne, opérateurs ([ADR-0008](docs/adr/0008-sites-etat.md)) | Liste sourcée `etat.yaml` |

## En images

Captures réalisées avec les **données de démonstration fictives** du dépôt (aucune organisation réelle).

| Explorer : carte et liste filtrable | Fiche d'une organisation |
|---|---|
| <img src="docs/images/explorer.png" alt="Carte de France des départements colorés par note moyenne et liste des organisations filtrable par type"> | <img src="docs/images/fiche.png" alt="Fiche d'une commune : note A, 100/100 et carte de situation"> |
| **Le détail, preuve à l'appui** | **Comparateur** |
| <img src="docs/images/fiche-detail.png" alt="Détail par catégorie avec barres de progression et fournisseurs identifiés avec leur niveau"> | <img src="docs/images/comparer.png" alt="Comparaison de deux communes, catégorie par catégorie"> |
| **Simulateur « Et si… ? »** | **Mode clair** |
| <img src="docs/images/simulateur.png" alt="Simulation : et si les acteurs soumis au Cloud Act coupaient l'accès ? Collectivités et habitants touchés"> | <img src="docs/images/fiche-clair.png" alt="Fiche d'une commune en mode clair, avec le fond de carte « Contours »"> |

<p align="center">
  <img src="docs/images/mobile.png" width="260" alt="Fiche d'une organisation sur mobile, en mode sombre">
  &nbsp;&nbsp;
  <img src="docs/images/mobile-clair.png" width="260" alt="Page d'accueil sur mobile, en mode clair">
</p>
<p align="center"><em>Pensé d'abord pour le mobile, en mode sombre comme en mode clair.</em></p>

## Fonctionnalités

| | |
|---|---|
| 🔎 **Analyse strictement passive** | À partir d'un nom de domaine : DNS (A, AAAA, CNAME, NS, MX, TXT, SPF, DMARC, CAA), réseau et opérateur de chaque adresse IP, jusqu'à cinq pages publiques (en-têtes, cookies, ressources tierces), certificat TLS et bureau d'enregistrement. Robot identifié, une requête par seconde et par domaine, respect de `robots.txt`. |
| 📚 **Attribution sourcée** | 220 fournisseurs, 125 règles de détection de services (mesure d'audience, polices, vidéos, cartes, captchas, suites bureautiques, envoi d'e-mails…) et 65 alternatives européennes ; chaque fait est accompagné d'au moins une source. |
| 🅰️ **Score de 0 à 100, note de A à E** | Méthodologie publique et versionnée ; chaque point retiré est justifié par un constat et sa preuve, avec la marge de progression vers la note A. |
| 🤖 **Rapports rédigés par Mistral** | Synthèse, risques et plan de migration limité aux alternatives du référentiel. L'IA ne calcule jamais le score ; chaque texte généré est signalé comme tel. |
| 🗺️ **Site 100 % statique** | Carte de France, pages par département et par région, fiches avec carte de situation zoomable, recherche instantanée tolérante aux fautes, comparateur, « Ça bouge » (progressions et flux RSS), chiffres clés prêts à citer, accessibilité (RGAA / WCAG 2.1 AA visés). |
| ⚡ **Simulateur « Et si… ? »** | Si un fournisseur tombe ou coupe l'accès (panne, ou coupure de tous les acteurs soumis au Cloud Act), combien de collectivités sont touchées et sur quels services. Totaux seulement, aucune information de vulnérabilité. |
| 🔌 **Serveur MCP** | Un assistant IA (Claude, Cursor…) interroge l'observatoire en lecture seule : recherche, fiche, classement, comparaison, fournisseurs, alternatives ([`mcp/`](mcp/README.md), page [/mcp](https://bleublanccloud.fr/mcp/)). |
| 📂 **Données ouvertes** | `organisations.csv` et `departements.csv` publiés à chaque campagne sous Licence Ouverte 2.0 ([`docs/donnees-ouvertes.md`](docs/donnees-ouvertes.md)). |
| 📈 **Évolution du score** | Courbe par fiche, toutes les analyses étant recalculées avec les règles actuelles pour comparer ce qui est comparable. |
| 🏅 **Badge « Note A »** | Badge SVG clair ou sombre relié à la fiche, sans traceur. |
| 🎓 **Dossiers pédagogiques** | « Souveraineté ≠ sécurité », dossiers Hôpitaux et Universités, kit « 5 questions à poser à votre prestataire » imprimable. |
| 📨 **Analyses sur demande** | Tout visiteur peut faire analyser son site via un ticket Codeberg, traité par le serveur sans aucun port entrant. |
| 🇪🇺 **Cohérent avec son sujet** | Aucun cookie, aucun traceur, aucune ressource externe hormis le fond de plan de l'IGN (désactivable) ; hébergé sur Codeberg Pages (Allemagne), DNS chez OVHcloud (France) ; note A sur son propre scan. |

## Architecture

```mermaid
flowchart LR
  subgraph Sources["Sources publiques"]
    A["Annuaire de l'administration<br/>geo.api.gouv.fr"]
    D["DNS · RDAP · plages IP des clouds<br/>base IP → ASN"]
    W["Sites des organisations<br/>(pages publiques)"]
  end

  subgraph Serveur["Serveur (conteneur LXC, aucun port entrant)"]
    S["Scanner « bbcloud »<br/>sondes passives → attribution → score"]
    B[("SQLite<br/>historique des scans")]
    M["Rapports IA<br/>(Mistral)"]
    E["Export JSON<br/>+ build Astro"]
  end

  C["Codeberg Pages<br/>bleublanccloud.fr"]
  T["Tickets Codeberg<br/>« Analyser mon site »"]
  V(("Visiteurs"))

  A --> S
  D --> S
  W --> S
  S --> B
  B --> M --> B
  B --> E -->|git push| C --> V
  T -.->|lus par l'API| S
```

| Dossier | Contenu |
|---|---|
| [`scanner/`](scanner/) | CLI Python `bbcloud` : import des cibles, sondes (DNS, IP/ASN, HTTP, TLS, RDAP), attribution, détection des services, score, rapports IA, stockage SQLite, export du contrat de données |
| [`site/`](site/) | Site Astro (sortie statique) : thème maison, carte SVG calculée au build, fiches, recherche |
| [`deploy/`](deploy/) | Services systemd, publication sur Codeberg Pages, installateur, [runbook](deploy/README.md) |
| [`docs/`](docs/) | [Méthodologie publique](docs/methodologie.md), [décisions d'architecture](docs/adr/) |

Les choix structurants sont documentés dans les ADR : [architecture](docs/adr/0001-architecture.md), [site statique](docs/adr/0002-site-statique.md), [illustration des fiches](docs/adr/0003-illustration-des-fiches.md), [domaine et redirections](docs/adr/0004-domaine-bleublanccloud-fr.md), [fond de plan IGN](docs/adr/0005-zoom-et-fond-de-plan-ign.md), [universités et hôpitaux](docs/adr/0006-universites-et-hopitaux-publics.md), [pompiers](docs/adr/0007-services-incendie-secours.md), [sites de l'État](docs/adr/0008-sites-etat.md).

## Démarrage rapide

Prérequis : [uv](https://docs.astral.sh/uv/) et Node.js ≥ 22.12.

```bash
git clone https://github.com/Berachem/bleu-blanc-cloud.git
cd bleu-blanc-cloud
cp .env.example .env

# Scanner
cd scanner
uv sync
uv run pytest                       # tests sans réseau (réponses enregistrées, respx)
uv run bbcloud scanner berachem.dev # scan unitaire d'un domaine de test

# Site, avec les données de démonstration fictives
cd ../site
npm install
npm run dev                         # http://localhost:4321
```

Pendant le développement, seuls `berachem.dev`, `example.org` et `example.com` sont analysés. Les campagnes sur de vrais domaines ne se lancent que volontairement (`bbcloud campagne lancer`, avec confirmation).

### Commandes principales

| Commande | Rôle |
|---|---|
| `bbcloud referentiels maj` | plages IP des clouds, base IP → ASN, amorçage RDAP |
| `bbcloud referentiels verifier` | validation des référentiels et liste des faits à vérifier |
| `bbcloud scanner <domaine> [--json]` | scan unitaire et score |
| `bbcloud cibles importer --population-min 10000` | communes, départements et régions |
| `bbcloud cibles universites` · `hopitaux` · `sdis` · `etat` `[--enregistrer]` | autres catégories : aperçu, puis ajout à la base |
| `bbcloud campagne lancer [--limite N] [--dry-run]` | campagne de scan (confirmation demandée) |
| `bbcloud scores recalculer [--dry-run]` | recalcul des scores après une mise à jour du référentiel, sans nouveau scan |
| `bbcloud rapports generer [--max N] [--dry-run]` | rapports IA, avec estimation du coût |
| `bbcloud simulations exporter` | dépendances par collectivité pour le simulateur et images de partage des préréglages (appelée par `publier`) |
| `bbcloud prospection badge [--vers FICHIER]` | classeur Excel **privé** des communes notées A (non provisoire) avec l'adresse de contact publique de leur mairie (Annuaire de l'administration), pour proposer le badge ; jamais commité ni publié (`uv run --with openpyxl …`) |
| `bbcloud prospection envoyer [--simulation] [--test ADRESSE]` | envoi programmé des mails de la prospection badge (timer `bbcloud-prospection`, activation manuelle) : quota quotidien, pause entre deux mails, relance unique, réponses et rebonds relevés dans la boîte, félicitations prioritaires aux communes qui viennent de passer en A |
| `bbcloud stats [--json FICHIER] [--image FICHIER] [--jours N]` | chiffres clés de l'observatoire (part des notes provisoires pour chaque chiffre), carte des départements en PNG 1080 × 1080, et progressions des N derniers jours (30 par défaut : collectivités en hausse, en recul, nouvellement notées A) |
| `bbcloud exporter --vers ../site/public/donnees` | fichiers JSON du site |
| `bbcloud publier` | export, build et publication sur Codeberg Pages |
| `bbcloud demandes traiter` | analyses sur demande (tickets Codeberg) |

La liste complète est donnée par `uv run bbcloud --help`. La mise en production (conteneur LXC Debian 12 sur Proxmox, Codeberg Pages, DNS, tâches planifiées) est décrite dans le [runbook de déploiement](deploy/README.md).

## Méthodologie

Chaque fournisseur est classé selon sa juridiction :

| Niveau | Définition | Points |
|---|---|---|
| **A** | Siège et maison mère dans l'Union européenne, non soumis à une loi extraterritoriale | 100 |
| **B** | Hors UE mais non soumis au Cloud Act (Suisse, Royaume-Uni…) | 70 |
| **C** | CDN extra-européen masquant l'hébergeur réel | 40 |
| **D** | Soumis au Cloud Act ou à une loi extraterritoriale équivalente | 0 |
| inconnu | Fournisseur non identifié : exclu du calcul et signalé | — |

Le score est la moyenne pondérée des catégories évaluables : hébergement du site (25), messagerie (25), DNS (10), suites collaboratives et SaaS (15), services tiers chargés par le site (15), mesure d'audience (10). Note : A ≥ 85, B ≥ 70, C ≥ 50, D ≥ 30, E < 30. Une note est affichée comme **provisoire** si plus de 30 % du poids applicable n'a pas pu être évalué.

La méthodologie complète, ses limites et l'historique des versions sont publiés dans [`docs/methodologie.md`](docs/methodologie.md) et sur [bleublanccloud.fr/methodologie](https://bleublanccloud.fr/methodologie/). Toute modification des règles de calcul donne lieu à une nouvelle version, enregistrée avec chaque score.

## Qualité

| Vérification | Commande |
|---|---|
| Lint et format (Python) | `uv run ruff check . && uv run ruff format --check .` |
| Typage (strict sur l'analyse et le score) | `uv run mypy` |
| Tests du scanner (≈ 870, sans réseau) | `uv run pytest --cov` |
| Types et tests du site | `npm run verifier && npm test` |
| Aucune requête externe, aucun cookie | `npm run build && npm run verifier:externe` |

Le workflow [`qualite.yml`](.github/workflows/qualite.yml) exécute l'ensemble à chaque push et à chaque demande de fusion.

## Éthique

- Analyse passive uniquement : aucun formulaire soumis, aucune authentification, aucun test de vulnérabilité.
- Liste de retraits vérifiée avant toute requête ; droit de réponse et de retrait traités sous 30 jours ([bleublanccloud.fr/retrait](https://bleublanccloud.fr/retrait/)).
- Aucune donnée personnelle collectée ni publiée ; l'IA ne reçoit que des constats techniques.
- Ton factuel : le score décrit une dépendance, pas une faute.

## Contribuer

Les contributions sont les bienvenues, en particulier sur les référentiels (fournisseurs, règles de détection, alternatives), qui doivent toujours être sourcés. Voir [CONTRIBUTING.md](CONTRIBUTING.md). Pour signaler une vulnérabilité, suivre la [politique de sécurité](SECURITY.md).

Le code est publié sur GitHub, avec un miroir sur [Codeberg](https://codeberg.org/berachem/bleu-blanc-cloud).

## Licence

- **Code** : [EUPL-1.2](LICENSE) — © Berachem Markria ([berachem.dev](https://berachem.dev)).
- **Données publiées** (scores, constats, fiches) : [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/), en citant « Bleu Blanc Cloud ».
- **Crédits** : police [Luciole](https://www.luciole-vision.com/) (CC-BY 4.0) ; contours administratifs IGN Admin Express COG via [france-geojson](https://github.com/gregoiredavid/france-geojson) et API Découpage administratif (Licence Ouverte) ; données des organisations issues de l'API Annuaire de l'administration (DILA).

## Développement

Ce projet a été développé avec l'assistance de [Claude Code](https://claude.com/claude-code), l'agent de programmation d'Anthropic, sous la direction de l'auteur.
