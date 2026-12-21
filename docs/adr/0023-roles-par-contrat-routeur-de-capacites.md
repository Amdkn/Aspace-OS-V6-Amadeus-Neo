# ADR 0023 — Des rôles par contrat ; l'affectation des modèles dans une table révisable

Date : 2026-12-13 · Statut : adoptée (principe d'Amadeus), table proposée

## Contexte
Trois affectations des modèles coexistent dans les sessions d'Amadeus : ChatGPT visionnaire, Claude manager, Gemini technicien (« Modèle contre harness », 19 novembre 2026) ; Claude vérificateur, ChatGPT bâtisseur, Gemini planificateur (11 décembre 2026) ; Antigravity techniciens et Neo seule intelligence (13 décembre 2026, ADR 0013). Amadeus le dit lui-même : « chaque IA a ses capacités. […] C'est les outils qui ne sont pas définis » (13 décembre 2026). Les modèles changent tous les deux ou trois mois.

## Décision
- Un rôle se définit par contrat : entrées, sorties, droits de décision, tests. Jamais par un nom de fournisseur.
- Un holon porte mission, contrat, contexte, permissions et tests, indépendamment du modèle qui l'exécute. La spécialisation fractale (Rick, Doctors, Companions, équipes E-Myth) reste en holons fonctionnels.
- Un routeur de capacités choisit qui exécute selon qualité, coût, latence, confidentialité et disponibilité : modèle local d'abord, frontière sur incident mesuré (ADR 0011), code natif quand il suffit.
- L'affectation modèle-rôle vit dans une table révisable, `docs/capacites/affectations.md`, modifiée par PR. Elle reprend aujourd'hui les mots d'Amadeus du 13 décembre 2026.
- La mémoire durable appartient à A'Space ; un modèle n'est qu'un calcul à la demande.

## Conséquences
- Une nouvelle version de modèle se traite par une ligne de la table, pas par une refonte de la gouvernance.
- Un changement d'affectation se juge sur une tâche identique avec un critère mesurable (ADR 0022).

## Amendement proposé — Routage par résultat
Le contrat de capacité porte le niveau de qualité attendu, les permissions, les données admissibles et le budget. Le routeur choisit dès le départ le meilleur moteur autorisé selon l'amendement ADR 0011 ; le local n'est pas un passage obligé. Les abonnements déjà autorisés sont des ressources utilisables dans leurs limites. Le rôle, le périmètre et le bénéficiaire ne changent pas lors d'un reroutage. Code déterministe quand il satisfait le contrat. Cette disposition remplace la mention « frontière sur incident mesuré » si adoptée.
