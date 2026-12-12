# ADR-0007 : services d'incendie et de secours (SDIS) dans l'observatoire

- **Statut** : proposée (import mis en œuvre, première campagne à lancer après accord)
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
3. **Import en deux temps**, comme pour les autres catégories : `bbcloud cibles sdis` affiche un
   aperçu, `--enregistrer` ajoute à la base. Première campagne limitée :
   `bbcloud campagne lancer --type sdis --limite 10`, après accord de l'auteur.
4. **Même cadre** : analyse strictement passive, règles de politesse, retraits respectés,
   droit de réponse via `/retrait`.
5. **Précautions propres aux secours** : la fiche rappelle que seuls le site web public et la
   messagerie sont visibles, que les systèmes opérationnels (traitement des appels d'urgence,
   alerte, radio) ne sont pas analysés, et que souveraineté ≠ sécurité. Comme pour les
   hôpitaux, la communication ne cite que des totaux et les meilleurs scores.
6. **Direction artistique** : type « Pompiers (SDIS) », pictogramme de casque, couleur brun
   cuivré. Le rouge est exclu : il est réservé à la note E.
7. **Nouvelle migration** `008_sdis.sql` : la contrainte sur le type d'organisation est
   élargie (table reconstruite sans perte, comme pour la migration 007).

## Points à vérifier

- **Le code de type « sdis » de l'annuaire** : s'il ne renvoie rien, la commande s'arrête et le
  signale, sans rien enregistrer. Vérifier dans la documentation de l'API le cas échéant.
- **La Brigade de sapeurs-pompiers de Paris et le Bataillon de marins-pompiers de Marseille**
  sont des unités militaires, pas des SDIS : selon ce que l'annuaire renvoie, Paris et la petite
  couronne peuvent ne pas avoir de SDIS. Ne rien ajouter à la main sans source.

## Conséquences

- Une centaine d'organisations de plus, analysées chaque semaine par la campagne.
- Le site affiche le type partout (filtres, tableaux, recherche, comparateur, page Chiffres
  clés) dès que des SDIS sont analysés ; le serveur MCP accepte le type « sdis ».
