# W10 private Realtime integration

The protected Madinat preview reads the V6 WorkGraph from Supabase. Its snapshot is an aggregate for ten fronts; neither mission text, receipts, access tokens, nor service credentials are sent to the browser.

The private Realtime signal carries an opaque event sequence. An authenticated, preview-only server relay translates it into a browser refresh signal. Native Realtime does not grant read access to generic clients. When unavailable the panel uses its explicitly labelled periodic fallback.

Deployment provenance, application connectivity, and event delivery are independent acceptance checks. An HTTP health response is not proof of a working WorkGraph; a connected socket is not proof of a received update. The Madinat production deployment is outside this verification.

This document changes no application code. Its release uses the bounded documentation-only lane of the repository's release engine: matching branch and commit SHA, owner approval, active GitHub Actions protection, and receipts before and after merge.
