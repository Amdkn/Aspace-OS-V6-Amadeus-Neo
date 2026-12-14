# Journal V6

Journal en ajout seul des décisions, GO, ADR et reçus de V6 (ADR 0028). Une ligne par événement, chaînée par empreinte.

```
python3 journal/ledger.py append --actor claude --kind decision --subject "…" --payload '{"source":"docs/adr/0028-journal-en-ajout-seul.md"}'
python3 journal/ledger.py verify
python3 journal/ledger.py report
```

Ne jamais éditer un fichier de `events/` à la main : la CI refuse toute ligne modifiée ou retirée. Pour corriger, ajouter un événement `correction` avec `payload.corrects` égal à l'empreinte visée. Dépôt public : aucun secret, aucune adresse, aucun lien d'historique YouTube.
