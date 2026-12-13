# ADR 0008 — Un GO par processus

Date : 2026-12-13 · Statut : adoptée

## Contexte
Le propriétaire a dû répéter son accord à chaque étape intermédiaire, en V5 comme en V6. Une étape intermédiaire non lancée bloque tout le processus.

## Décision
- Un GO sur un processus couvre toutes ses étapes intermédiaires, jusqu'au résultat.
- Ne reviennent vers le propriétaire que les gestes que lui seul peut faire (création d'une clé ou d'un jeton, connexion à un compte, dépense, signature) et les vrais choix d'orientation. Ils sont groupés en une seule liste en fin de lot.
- Ce qu'on lui rend compte : les décisions d'architecture prises (ce dossier), pas les blocages.

## Conséquences
- Les blocages sont traités par une autre voie (ADR 0003 à 0006) avant d'être remontés.
- L'écriture dans l'agenda et le partage de fichiers restent proposés, pas faits, car ils touchent d'autres personnes.

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
- **Enveloppe.** « Processus » est délimité : un GO porte sur une enveloppe déclarée d'avance, qui contient :
  - les étapes ;
  - les ressources touchées ;
  - les étapes irréversibles, nommées une à une (fusion sur `main`, écriture en production, suppression, dépense) ;
  - un plafond de dépense ;
  - une échéance.
- **Dans l'enveloppe.** Le Release Engine fusionne et écrit avec reçu, sans nouveau GO, une fois la chaîne de verdict en place (ADR 0012).
- **Hors de l'enveloppe.** Toute étape non prévue va dans la liste groupée de fin de lot, de même que toute étape qui dépasse le plafond ou l'échéance.
- **Mesure.** L'ADR se mesure par `aspace_v6.human_attention_tax_weekly` (`supabase/workgraph/human_attention_tax.sql`). Un objectif chiffré est fixé après les quatre premières semaines de mesure.
