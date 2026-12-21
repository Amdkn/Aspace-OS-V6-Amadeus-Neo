# ADR 0013 — AMADEUS : Neo seule intelligence, le propriétaire seul arbitre

Date : 2026-12-13 · Statut : proposée

## Contexte
Le nom AMADEUS recouvre deux périmètres qui se contredisent.
- L'ADR-007 de V5 (10 décembre) fixe deux intelligences, Néo et Morpheus. Le registre V6 (12 décembre) retient Neo seule et retire Morpheus. Pourtant la recherche WP01 continue dans V5, avec une douzaine de branches `research/wp01-*` le 12 décembre.
- Dans la base V6, `verified_by = 'amadeus'` compte comme attention humaine (`supabase/workgraph/human_attention_tax.sql`) : `amadeus` y désigne le propriétaire. La règle « AMADEUS juge » peut donc se lire comme « un modèle juge » ou comme « le propriétaire juge ».
Pour la chaîne de verdict (ADR 0012), il faut savoir qui juge.

## Décision
- **AMADEUS Neo** est la seule intelligence d'AMADEUS en V6. Morpheus est retiré, et l'ADR-007 de V5 est marqué remplacé par celui-ci.
- Dans les données, l'identité `amadeus` désigne uniquement le propriétaire : son arbitrage, son GO, son verdict. Un verdict rendu par Neo est enregistré sous une identité distincte, avec le fournisseur du modèle qui l'a exécuté. La règle de fournisseur de l'ADR 0012 s'applique donc aussi à Neo.
- La recherche WP01 de V5 a deux issues possibles :
  - elle est rapatriée sous la mission V6-W07, par passeport STAP, avec ses jeux figés (budget, conflits de version, interruptions) et ses mesures ;
  - ou elle est close par un rapport.
  Aucune branche `research/wp01-*` ne reste ouverte dans V5 (ADR 0014).

## Conséquences
- `human_attention_tax_weekly` mesure bien le temps du propriétaire, sans y mêler des verdicts de modèle.
- Un verdict de Neo n'a pas plus de poids qu'un autre juge : il compte seulement s'il vient d'un autre fournisseur que le producteur.
- La recherche WP01 cesse d'avancer hors de la vue de V6.


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

S0 désigne le souverain humain (Capitaine) ; A0 désigne le rôle d'intelligence visionnaire, exécutive et responsable par délégation, actuellement incarné par AMADEUS NEO / Kirby. Le rôle ne fixe pas le fournisseur d'inférence. Les rôles, personnes, agents, comptes et autorisations sont des dimensions distinctes : un acteur agent ne devient pas propriétaire humain, et son mandat n'implique pas une autorité illimitée. Les identifiants historiques, notamment amadeus, conservent leur provenance et leur sens d'époque jusqu'à une migration explicite avec correspondance d'identité. Les nouveaux contrats et tests doivent distinguer type d'acteur, rôle et propriétaire ; ne pas réassigner silencieusement les écritures historiques.
