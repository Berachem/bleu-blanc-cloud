# ADR-0007 : services d'incendie et de secours (SDIS) dans l'observatoire

- **Statut** : acceptée (import mis en œuvre, première campagne à lancer après accord)
- **Date** : 2026-12-12

## Contexte

Après les universités et les hôpitaux (ADR-0006), l'observatoire s'ouvre aux **services
d'incendie et de secours** : un SDIS par département (SDMIS pour le Rhône et la métropole de
Lyon). Ce sont des établissements publics, chacun avec son site web, et un service vital,
comme les hôpitaux. Leur dépendance numérique relève de l'intérêt général.

## Décision

1. **Source officielle** : l'API « Annuaire de l'administration et des services publics »
   (DILA), déjà utilisée pour les mairies, avec le type de service « sdis » (champ `pivot`).
   Aucune liste tenue à la main : le nom et le site web sont ceux déclarés dans l'annuaire.
   Comme pour les autres imports, seuls le nom, le type, le site web et la commune sont
   demandés, jamais d'adresse électronique ni de téléphone.
2. **Un SDIS par département**, déduit de la commune du service (code INSEE). Si l'annuaire en
   liste plusieurs pour un département, le service principal avec site web est retenu ; les
   services sans site ou sans commune sont écartés et signalés dans l'aperçu.
3. **Liens de redirection et compléments sourcés** : pour quelques départements, l'annuaire
   déclare comme « site » un lien de redirection (campagne de recrutement sur
   `api-engagement.beta.gouv.fr`) ; il est ignoré, car analyser ce service fausserait la note.
   À défaut de site valable dans l'annuaire, le fichier `referentiels/sdis_complements.yaml`
   peut fournir le site officiel, **avec au moins une source** et `a_verifier` tant que l'auteur
   ne l'a pas relu. L'annuaire prime dès qu'il publie un site. Premier aperçu réel (décembre
   2026) : 98 services, 94 retenus ; compléments pour 06 et 51 ; sans source fiable pour 15,
   21, 90 et 973 (non ajoutés).
4. **Import en deux temps**, comme pour les autres catégories : `bbcloud cibles sdis` affiche un
   aperçu, `--enregistrer` ajoute à la base. Première campagne limitée :
   `bbcloud campagne lancer --type sdis --limite 10`, après accord de l'auteur.
5. **Même cadre** : analyse strictement passive, règles de politesse, retraits respectés,
   droit de réponse via `/retrait`.
6. **Précautions propres aux secours** : la fiche rappelle que seuls le site web public et la
   messagerie sont visibles, que les systèmes opérationnels (traitement des appels d'urgence,
   alerte, radio) ne sont pas analysés, et que souveraineté ≠ sécurité. Comme pour les
   hôpitaux, la communication ne cite que des totaux et les meilleurs scores.
7. **Direction artistique** : type « Pompiers (SDIS) », pictogramme de casque, couleur brun
   cuivré. Le rouge est exclu : il est réservé à la note E.
8. **Nouvelle migration** `008_sdis.sql` : la contrainte sur le type d'organisation est
   élargie (table reconstruite sans perte, comme pour la migration 007).

## Points à vérifier

- **Le code de type « sdis » de l'annuaire** : confirmé par le premier aperçu (98 services).
- **La Brigade de sapeurs-pompiers de Paris** (unité militaire) figure dans l'annuaire sous ce
  type, rattachée au 75 et couvrant aussi 92, 93 et 94 : elle est retenue comme service de
  secours de Paris. Les SDIS de 92, 93 et 94 n'existent pas. Le Bataillon de marins-pompiers de
  Marseille n'y figure pas (le SDIS 13 couvre le reste du département).

## Conséquences

- Une centaine d'organisations de plus, analysées chaque semaine par la campagne.
- Le site affiche le type partout (filtres, tableaux, recherche, comparateur, page Chiffres
  clés) dès que des SDIS sont analysés ; le serveur MCP accepte le type « sdis ».
