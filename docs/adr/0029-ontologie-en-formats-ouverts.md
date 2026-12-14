# ADR 0029 — Une ontologie V6 en formats ouverts : objets, liens, actions

Date : 2026-12-14 · Statut : Proposée

## Contexte
L'extraction YouTube du 14 décembre 2026 compte sept vidéos sur les ontologies d'entreprise dans les playlists d'Amadeus. Leur leçon : un système d'agents tient quand ses objets, les liens entre eux et les actions permises sont décrits une fois, hors de tout fournisseur, et que chaque agent lit cette même carte. V6 a déjà ces données, dispersées : les sept actifs (ADR 0018), les ADR, les 22 primitives et les 101 dépôts de V5 (ADR 0026, 0027), la taxonomie YouTube publique (ADR 0025), le journal (ADR 0028).

## Décision
1. `ontology/schema.json` décrit trois couches en JSON ouvert :
   - les types d'objets (actif, ADR, primitive, module, chaîne, thème, agent, événement du journal, mission) ;
   - les types de liens (une primitive sert un actif et a un porteur, un module porte des primitives et nourrit une chaîne, une ADR en amende ou en remplace une autre, un événement a un auteur et cite une ADR) ;
   - les types d'actions, avec qui peut les faire, si elles demandent un GO d'Amadeus et ce qu'elles écrivent au journal.
2. Les instances ne se saisissent jamais : `ontology/build.py` les projette depuis le dépôt. La projection n'est pas versionnée ; la CI « Ontology projection » la reconstruit à chaque PR et la garde comme artefact.
3. Règles bloquantes : tout objet a ses champs requis, tout identifiant est unique, tout lien pointe vers un objet du bon type, toute action demandant un GO appartient à Amadeus seul. Une ADR qui cite une ADR absente est signalée sans bloquer.
4. Les missions sont un type déclaré mais non projeté : leur vérité vit dans Supabase (ADR 0016) et y sera rejouée plus tard.

## Conséquences
- Un agent, quel que soit son modèle, lit la même carte de V6 ; changer de fournisseur ne touche pas l'ontologie (invariant 1 proposé).
- Une ADR mal formée, un module qui cite une primitive inconnue ou une action GO confiée à un agent fait échouer la CI.
- La table des actions GO sert de source à la porte GO (ADR 0030).
