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
