# ADR-0008 : sites de l'État dans l'observatoire

- **Statut** : acceptée (import mis en œuvre, première campagne à lancer après accord)
- **Date** : 2026-12-12

## Contexte

Après les collectivités, les universités, les hôpitaux (ADR-0006) et les SDIS (ADR-0007),
l'observatoire s'ouvre aux **sites de l'État** : ministères, grands services en ligne du
quotidien (impôts, prestations sociales, titres, emploi) et quelques opérateurs nationaux.
La doctrine « cloud au centre » et la qualification SecNumCloud concernent d'abord l'État :
mesurer l'empreinte visible de ses propres sites relève de l'intérêt général.

## Décision

1. **Liste tenue à la main et sourcée** : `referentiels/etat.yaml`, une trentaine d'entrées
   (catégorie `ministere`, `service_en_ligne` ou `operateur`), chacune avec au moins une source
   et `a_verifier: true` tant que l'auteur ne l'a pas relue. Aucun annuaire ne donne une liste
   propre de « sites de l'État » ; une liste courte et choisie évite d'analyser des
   sous-sites ou des campagnes temporaires.
2. **Périmètre** : administrations de l'État et établissements publics nationaux (y compris
   les organismes de sécurité sociale et France Travail, qui portent des services publics du
   quotidien). Sont **exclus** : les institutions constitutionnelles (Parlement, Conseil
   constitutionnel…), les autorités administratives indépendantes et les entreprises publiques.
3. **Organisations nationales** : ni département ni région ; pas de carte de situation, et
   elles n'entrent pas dans les moyennes par territoire.
4. **Import en deux temps**, comme pour les autres catégories : `bbcloud cibles etat` affiche un
   aperçu, `--enregistrer` ajoute à la base. Première campagne limitée :
   `bbcloud campagne lancer --type etat --limite 10`, après accord de l'auteur.
5. **Même cadre** : analyse strictement passive, règles de politesse, retraits respectés,
   droit de réponse via `/retrait`. Aucun test de vulnérabilité, aucune authentification,
   aucun formulaire (en particulier sur les services en ligne à compte).
6. **Précautions propres à l'État** : la fiche rappelle que seule la vitrine publique est
   visible, que les systèmes d'information internes ne sont pas analysés, qu'un site peut
   reposer sur une infrastructure partagée entre plusieurs services, et que souveraineté ≠
   sécurité. Le site rappelle son **indépendance** : aucune ressemblance avec un site officiel
   (pas de DSFR, ni Marianne, ni « gouv » dans les noms du projet).
7. **Direction artistique** : type « Site de l'État » (pluriel « Sites de l'État »),
   pictogramme de bâtiment à coupole (distinct des colonnes à fronton des villes), couleur vert
   olive (#5c6f1a en clair, #b5c96a en sombre), loin des couleurs des notes.

## Conséquences

- Migration `009_etat.sql` : le type `etat` s'ajoute à la contrainte de la table
  `organisations`.
- Le serveur MCP accepte le filtre `type="etat"`.
- La liste reste volontairement courte ; l'élargir (rectorats, préfectures, autres
  opérateurs) passera par de nouvelles entrées sourcées.
