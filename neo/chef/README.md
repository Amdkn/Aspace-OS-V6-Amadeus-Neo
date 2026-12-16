# Le chef d'orchestre souverain d'Amadeus Neo (AMADEUS Nano)

NEO-R04 (`neo/r04/`) est la salle de concert : le pool d'exécutants, la politique, le journal.
Ce dossier contient le chef d'orchestre : un petit modèle qui a **ses propres poids**, tourne sur le
processeur de la machine d'Amadeus, et apprend de ses verdicts. Décision : [ADR 0034](../../docs/adr/0034-chef-orchestre-souverain-amadeus-nano.md).

## Les règles fondatrices : « La réponse d'Aspace » (artefact « Fuck Anthropic »)

1. Le harnais est l'actif, le modèle est remplaçable.
2. Local d'abord, modèle de pointe seulement en escalade, autre fournisseur sur refus.
3. Amadeus juge, aucun fournisseur ne se note.
4. Formats ouverts dans Git, données privées en local.
5. Poids ouverts.

Et : l'incertitude déclenche un essai réversible, jamais un arrêt. Chaque règle a son contrôle dans
`principes.py`, exécuté par la CI.

```mermaid
flowchart LR
  D[Demande + état de mission] --> J[Jetons hachés] --> S1[Blocs SSM type Mamba-3]
  D --> L[Voie large : mots, paires, trigrammes, état]
  S1 -->|sortie 2| T2[Têtes typées]
  S1 --> S2[Blocs suivants] -->|sortie 4| T4[Têtes typées]
  L --> T2
  L --> T4
  T2 -->|sûr| C[Décision : exécutant, forme du flux, valeur]
  T4 --> C
  C -->|doute| N[Meilleur-de-N local, Amadeus juge]
  C --> R04[NEO-R04 : pool, politique, journal]
  R04 -->|verdicts d'Amadeus| A[apprendre : poids locaux]
```

## Utiliser

```bash
pip install numpy                           # seule dépendance
python3 -m neo.chef decider "écris un test pour ce script"
python3 -m neo.r04 juger DECISION --juste   # ton verdict, dans le journal local
python3 -m neo.chef apprendre               # le chef apprend tes verdicts, poids dans ~/.aspace/neo-chef
python3 -m neo.chef banc                    # mesure contre NEO-R04, le meilleur seul et l'oracle
python3 -m neo.chef verifier                # empreintes des poids et principes
python3 -m neo.chef entrainer --config nano-8x256 --role challenger && python3 -m neo.chef duel
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `principes.py` | les cinq principes et leurs contrôles |
| `modele.py` | AMADEUS Nano : voie profonde SSM (Mamba-3, SISO), voie large, sorties à plusieurs profondeurs, têtes typées |
| `jepa.py` | pré-entraînement LeJEPA (prédiction latente + SIGReg) |
| `entrainement.py` | JEPA, imitation KL, GRPO sans KL, sep-CMA-ES sur les valeurs singulières, étalonnage |
| `autograd.py` | rétropropagation en numpy, vérifiée par différences finies |
| `poids.py` | safetensors F32 et manifeste SHA-256 |
| `chef.py` | la décision : choix permis seulement, sortie anticipée, essai réversible sur doute |
| `banc.py` | le banc d'épreuve (formulations jamais vues) |
| `poids/` | le champion entraîné sur l'amorce publique, avec son manifeste |
