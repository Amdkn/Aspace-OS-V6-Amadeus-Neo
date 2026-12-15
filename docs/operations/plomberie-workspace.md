# Plomberie déterministe Workspace (ADR 0032)

Ce qui fait foi est à gauche. Les flèches ne remontent jamais vers une source.

```mermaid
flowchart LR
  subgraph Sources["Font foi (ADR 0016)"]
    GIT["GitHub · Aspace-OS-V6-Amadeus-Neo (main)"]
    SB["Supabase · projection WorkGraph publique"]
  end
  subgraph Google["Compte Google d'Amadeus · miroirs"]
    AS["Apps Script · V6 — Plomberie Workspace"]
    SHEET["Sheet · V6 — Tableau de cohérence (miroir)"]
    DOCS["Drive · Tech OS › Miroir Git (lecture seule)"]
    GAP["Drive · Tech OS › Écarts à verser"]
    CAL["Agenda · V6 — Jalons (miroir)"]
    CAP["Sheet · capture"]
  end
  VERCEL["Vercel · déploiement branché sur Git"]
  MAKE["Make · F4"]

  SB -- "F1 · 15 min" --> AS
  GIT -- "F2 · docs/**.md · 1 h" --> AS
  GIT -- "F3 · commit, PR, jalons · 1 h" --> AS
  VERCEL -- "statut du commit" --> GIT
  GIT -- "push" --> VERCEL
  AS --> SHEET
  AS --> DOCS
  AS -- "copie modifiée à la main" --> GAP
  AS --> CAL
  CAP -- "F4 · 3 h, 7 h à 22 h" --> MAKE
  MAKE -- "issue INT" --> GIT
  GIT -- "tâche existante (ADR 0003)" --> SB
```

| Flux | Outil | Source | Cible | Rythme | Coût |
|---|---|---|---|---|---|
| F1 | Apps Script | projection WorkGraph | onglet WorkGraph | 15 min | 0 crédit Make |
| F2 | Apps Script | `docs/**.md` sur main | Google Docs en lecture seule | 1 h | 0 crédit Make |
| F3 | Apps Script | commit, statut Vercel, PR, jalons | onglets État et Jalons, agenda dédié | 1 h | 0 crédit Make |
| F4 | Make | Sheet de capture | issue GitHub `INT` | 3 h, de 7 h à 22 h | environ 240 crédits par mois |

## Installer ou réinstaller
1. Coller `workspace/apps-script/Code.gs` et `workspace/apps-script/appsscript.json` dans un projet Apps Script du compte Google d'Amadeus (le service avancé Drive v3 est déclaré dans le manifeste).
2. Lancer `installer()` une fois et autoriser le script. Les déclencheurs se posent seuls et le premier passage remplit tout.
3. L'onglet « Journal » du tableau dit chaque passage : écrit, inchangé, ou reporté.

## Vérifier
- `node workspace/tests/test_apps_script.js` teste les règles du script hors de Google.
- Une ligne « reporté » dans le Journal veut dire que GitHub a limité les appels publics. Le passage suivant reprend seul.
