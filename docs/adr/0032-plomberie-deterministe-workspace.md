# ADR 0032 — Plomberie déterministe entre Google Workspace, Supabase, GitHub et Vercel

Date : 2026-12-15 · Statut : Proposée

## Contexte
Le 14 décembre 2026, Amadeus demande d'« activer le déterminisme » pour synchroniser Google Workspace avec Supabase, GitHub et Vercel, afin d'éviter les divergences et de renforcer la cohérence du système. Les webhooks de Supabase n'ont pas de connecteur Google Workspace. Il propose Make (1 000 opérations par mois en offre gratuite) et cite Google Workspace Studio (100 exécutions par jour).

Trois constats, vérifiés le 15 décembre 2026 :
- Workspace Studio n'est pas ouvert aux comptes Google personnels : il demande un abonnement Workspace. Il ne peut donc pas porter cette plomberie aujourd'hui.
- Sur Make, chaque vérification planifiée consomme un crédit même sans donnée nouvelle, et les modules Google Drive et Sheets avec un compte personnel demandent souvent un client OAuth propre. Faire passer les miroirs Google par Make userait le budget mensuel sur du travail sans valeur.
- ADR 0016 tranche déjà la source de vérité : Git pour la technique, Supabase pour l'état vivant, le registre privé pour le patrimoine, et le Drive jamais.

## Décision
1. **Une source de vérité par donnée, et des miroirs qui ne remontent jamais.** Le Drive, Sheets et Agenda reçoivent des copies régénérées. Une modification faite à la main sur une copie n'écrase rien : elle est mise de côté dans « Écarts à verser » pour qu'un humain ou un agent la verse dans Git par PR.
2. **Apps Script, dans le compte Google d'Amadeus, porte les miroirs Google** (code dans `workspace/apps-script/`, versionné ici). Il ne lit que des sources publiques sans jeton : la projection WorkGraph (ADR 0004), l'API publique de GitHub et raw.githubusercontent.com. Il ne coûte aucun crédit Make. Trois flux :
   - F1 WorkGraph vers l'onglet « WorkGraph » du tableau de cohérence, toutes les 15 minutes, sans écriture si rien n'a changé ;
   - F2 les fichiers `docs/**.md` de main vers des Google Docs en lecture seule, toutes les heures, au plus 15 par passage ;
   - F3 dernier commit de main, statut Vercel, PR ouvertes et jalons vers les onglets « État » et « Jalons », toutes les heures, et un agenda dédié « V6 — Jalons (miroir) » sans invité, rempli seulement quand un jalon a une échéance.
3. **Make est réservé aux flux qui sortent de Google et doivent écrire ailleurs.** Premier candidat, F4 : une ligne de capture dans un Google Sheet devient une issue GitHub `INT`, que la tâche existante de Supabase tire déjà (ADR 0003). Budget prévu : environ 240 crédits par mois sur 1 000. La spécification est dans `workspace/make/f4-capture-vers-github.md`.
4. **Vercel reste branché sur Git.** Son état est lu, jamais piloté : le statut de commit « Vercel » sur main suffit au tableau de cohérence.
5. **Ce qui reste à Amadeus**, comme le dit docs/GOUVERNANCE.md §6 : autoriser le script dans son compte Google, se connecter à Make, et accorder à Make l'accès à GitHub et à Google. Aucun agent ne crée, ne copie ni ne tape de clé.

## Conséquences
- Zéro secret dans le dépôt et dans le script : la porte G4 (ADR 0030) reste muette, et le test `workspace/tests/test_apps_script.js` le vérifie aussi.
- L'API publique de GitHub limite à 60 requêtes par heure par adresse, et Apps Script sort par des adresses partagées. Un refus 403 ou 429 est noté « reporté » dans le journal du tableau, et le passage suivant reprend. Le script fait environ 4 requêtes GitHub par heure.
- Les miroirs se reconstruisent à volonté : supprimer le tableau ou le dossier de miroirs puis relancer `installer()` les recrée.
- Le budget Make reste entier pour les flux à valeur. Si Amadeus passe un jour à Workspace, les flux F1 à F3 pourront migrer vers Workspace Studio sans changer les sources.
- Carte des flux : [plomberie-workspace.md](../operations/plomberie-workspace.md).

## Amendement proposé — fidélité au mandat
Les flux distinguent miroirs et objets Workspace natifs canoniques selon ADR 0016 amendée. Une capture autorisée peut déclencher un workflow idempotent avec provenance, validation et reçu ; elle n'exige pas systématiquement une PR manuelle. Choisir le transport natif autorisé selon le résultat, sans imposer Make. Une synchronisation n'est pas une automatisation métier livrée : démontrer au moins un effet utilisateur de bout en bout avant de déclarer le flux opérationnel.
