# F4 — Une ligne de capture devient une issue GitHub (Make, ADR 0032)

## Pourquoi Make ici
C'est le seul flux qui part de Google pour écrire ailleurs, avec une identité : il demande des connexions OAuth que seul Amadeus accorde. Les miroirs, eux, passent par Apps Script et ne coûtent rien (voir [ADR 0032](../../docs/adr/0032-plomberie-deterministe-workspace.md)).

## Scénario
1. Déclencheur : Google Sheets « Surveiller les lignes » sur le classeur « V6 — Capture », onglet « Capture ».
   Colonnes : Titre, Détail, Statut (vide à la saisie), Issue (rempli par Make).
2. Filtre : Titre non vide et Statut vide.
3. GitHub « Créer une issue » sur `Amdkn/Aspace-OS-V6-Amadeus-Neo` : titre `INT · {Titre}`, corps `{Détail}` suivi de « Capturé depuis Google Sheets par Make (ADR 0032) », libellé `capture`.
4. Google Sheets « Mettre à jour une ligne » : Statut = `versé`, Issue = numéro de l'issue.
5. La tâche existante de Supabase tire l'issue (ADR 0003) : rien à ajouter côté Supabase.

## Budget
- Vérification toutes les 3 heures de 7 h à 22 h (heure de New York) : 6 par jour, environ 180 par mois.
- Chaque ligne versée coûte environ 3 crédits de plus. Avec 20 captures par mois : environ 60.
- Total prévu : environ 240 crédits sur 1 000, il reste environ 76 % de marge.

## Gestes d'Amadeus
- Se connecter à Make.
- Accorder à Make l'accès à son compte GitHub et à Google Sheets, quand Make le demande.
Aucun agent ne crée, ne copie ni ne tape de clé.
