# Modules de V5 dans V6

Généré depuis `registry/modules_v5.json` (ADR 0027). Chaînes de l'Atelier : 1 Personnages 3D par IA, 2 Agent qui pilote Blender, 3 Web 3D interactif, 4 Motion design par le code, 5 Film d'animation par IA, 6 Jeu vidéo par agents, 7 Agents visibles dans un bureau 3D.

| Dépôt | Verdict | Vague | Chaînes | Licence | Actif | Pourquoi |
|---|---|---|---|---|---|---|
| agent-office | passeport | 1 | 7 | MIT | workgraph | Bureau 3D d'agents : base de la vue Madinat du WorkGraph (chaîne 7 de l'Atelier). |
| BlenderWorld | passeport | 1 | 2 | MIT | execution_engine | Boucle rendu, critique, correction vers .glb : la chaîne 2 (agent qui pilote Blender) pour les quartiers de Madinat. |
| claude-video | passeport | 1 | 1,5 | MIT | capability_bridge | Déjà candidat STAP W06 : regarder une vidéo de l'Atelier et en extraire images et transcription. |
| cubefarm | passeport | 1 | 7 | MIT | workgraph | Bureau 3D d'agents : base de la vue Madinat du WorkGraph (chaîne 7 de l'Atelier). |
| flute | passeport | 1 | 3,4 | MIT | capability_bridge | Scènes 3D cinématiques depuis une interface React (Web Prodigies, déjà vu dans ton historique) : page d'accueil 3D de Madinat. |
| reanimate | passeport | 1 | 1,4 | MIT | memory_fabric | Rétro-ingénierie d'une animation image par image : transforme une vidéo de ton historique en recette réutilisable. |
| video-director | passeport | 1 | 4,5 | MIT | capability_bridge | Canonique du studio vidéo unique (fusion F4) : réalise et vérifie des vidéos rendues par le code. |
| city-office | contrat | 1 | 7,3 | none | workgraph | Fusion V5 propre (sans licence) : sa disposition citadelle, anneau, districts est réécrite en V6, rien n'est copié. |
| CLI-Anything | outil | 1 | 2,6 | Apache-2.0 | capability_bridge | Rend les logiciels de création pilotables par agent (Blender compris) ; utilisé depuis l'extérieur. |
| earshot | passeport | 2 | 5 | MIT | capability_bridge | Le son du pilote MAS : entendre, relire et produire l'audio sans GPU. |
| text-to-cad | passeport | 2 | 1,2 | MIT | capability_bridge | Objets et accessoires physiques des personnages MAS et du mobilier de Madinat. |
| argo | contrat | 2 | 4 | MIT | capability_bridge | Compétences vidéo absorbées par le studio unique : leur recette devient une étape de video-director, pas un module. |
| auto-ontology | contrat | 2 | - | Apache-2.0 | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| billion-context | contrat | 2 | - | NOASSERTION | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| context-language-models | contrat | 2 | - | NOASSERTION | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| dox | contrat | 2 | - | MIT | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| explainroo | contrat | 2 | 4 | MIT | capability_bridge | Compétences vidéo absorbées par le studio unique : leur recette devient une étape de video-director, pas un module. |
| gbrain | contrat | 2 | - | MIT | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| graphify | contrat | 2 | - | Apache-2.0 | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| hermes-agent | contrat | 2 | 7 | MIT | memory_fabric | Boucle d'apprentissage fermée et bureau 3D Hermes vu dans ton historique ; la boucle est un contrat V6, le code reste dehors. |
| huashu-motion | contrat | 2 | 4 | MIT | capability_bridge | Compétences vidéo absorbées par le studio unique : leur recette devient une étape de video-director, pas un module. |
| infinite-brain-harness | contrat | 2 | - | MIT | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| infinite-brain-os | contrat | 2 | - | MIT | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| knowledge-catalog | contrat | 2 | - | Apache-2.0 | memory_fabric | Mémoire partagée unique (fusion F3) : la règle entre en V6, le registre Supabase reconstructible la tient. |
| RigInfinity | contrat | 2 | 7 | Apache-2.0 | execution_engine | Fusion souveraine V5 (OpenRig) : rigs déclaratifs et présence par heartbeat, réécrits comme contrats V6. |
| rossark-motion-skill | contrat | 2 | 4 | MIT | capability_bridge | Compétences vidéo absorbées par le studio unique : leur recette devient une étape de video-director, pas un module. |
| take-one | contrat | 2 | 4 | MIT | capability_bridge | Compétences vidéo absorbées par le studio unique : leur recette devient une étape de video-director, pas un module. |
| agent-browser | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| agent-desktop | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| api-anything | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| bifrost | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| caveman | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| claude-code | outil | 2 | - | none | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| claude-mem | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| codex | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| codex-chatgpt-web | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| cross-platform-llm-client | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| DeepTutor | outil | 2 | 1 | Apache-2.0 | memory_fabric | Le parcours en 6 étapes de l'Atelier devient un tuteur personnel nourri de tes propres vidéos. |
| freebuff | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| freellmapi | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| herdr | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| herdr-app | outil | 2 | - | Apache-2.0 | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| impeccable | outil | 2 | 3 | Apache-2.0 | capability_bridge | Vocabulaire de design pour les agents qui codent les pages Madinat. |
| mattpocock-skills | outil | 2 | - | MIT | capability_bridge | Catalogue de compétences (fusion F10) appelé par son nom unique. |
| open-notebook | outil | 2 | 1 | MIT | memory_fabric | Le parcours en 6 étapes de l'Atelier devient un tuteur personnel nourri de tes propres vidéos. |
| openai-plugins | outil | 2 | - | none | capability_bridge | Catalogue de compétences (fusion F10) appelé par son nom unique. |
| openclaw | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| OpenMontage | outil | 2 | 5 | AGPL-3.0 | capability_bridge | Production vidéo agentique complète ; AGPL, donc utilisée comme outil externe, jamais fusionnée dans le code V6. |
| orca | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| rea | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| servers | outil | 2 | - | NOASSERTION | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| skills | outil | 2 | - | none | capability_bridge | Catalogue de compétences (fusion F10) appelé par son nom unique. |
| t3code | outil | 2 | - | MIT | capability_bridge | Outil d'agent utilisé depuis l'extérieur par le pont de capacités ; V6 garde le contrat, pas le code. |
| space-agent | reserve | 2 | 7 | MIT | workgraph | Pointeur amont non souverain en V5 ; réveillé si la vue Madinat a besoin d'agents qui remodèlent l'espace. |
| a0-plugins | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| adk-recipes | contrat | 3 | - | Apache-2.0 | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| deepseek-harness | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| dream-rsi | contrat | 3 | - | Apache-2.0 | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| elephant-goldfish-model | contrat | 3 | - | Apache-2.0 | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| gsd-core | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| gstack | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| rrsi | contrat | 3 | - | Apache-2.0 | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| spynel | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| superpowers | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| tuxee | contrat | 3 | - | NOASSERTION | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| wikiskill | contrat | 3 | - | MIT | execution_engine | Runtime et méthode V5 (fusions F8, F9) : leurs valeurs sont dans les primitives, aucun code n'est repris. |
| BusinessOS | outil | 3 | - | none | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| changedetection.io | outil | 3 | - | Apache-2.0 | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| dify | outil | 3 | - | NOASSERTION | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| OpenMausBot | outil | 3 | - | Apache-2.0 | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| powerbi-to-ai-visuals | outil | 3 | - | MIT | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| presenton | outil | 3 | - | Apache-2.0 | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| Scrapling | outil | 3 | - | BSD-3-Clause | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| uptime-kuma | outil | 3 | - | MIT | capability_bridge | Moteur Money Maker (fusion F7) : outils de service appelés au besoin d'une offre réelle. |
| ai-hedge-fund | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| autogluon | reserve | 3 | - | Apache-2.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| chronos-forecasting | reserve | 3 | - | Apache-2.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| claude-trading-skills | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| daily_stock_analysis | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| DeepInfer | reserve | 3 | - | Apache-2.0 | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| financial-services | reserve | 3 | - | Apache-2.0 | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| FreeVPS | reserve | 3 | - | ? | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| freqtrade | reserve | 3 | - | GPL-3.0 | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| GLiNER2.5-multi-Decide | reserve | 3 | - | none | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| LFM3-Omni-2B | reserve | 3 | - | NOASSERTION | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| LLM-Trading-Lab | reserve | 3 | - | none | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| LoRA | reserve | 3 | - | MIT | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| mesh-llm | reserve | 3 | - | Apache-2.0 | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| mimi | reserve | 3 | - | none | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| MiroFish | reserve | 3 | - | AGPL-3.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| mitra-2 | reserve | 3 | - | Apache-2.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| moshi | reserve | 3 | - | Apache-2.0 | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| nansen-cli | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| needle | reserve | 3 | - | Apache-2.0 | capability_bridge | Inférence et voix locales (fusions F1, F2) : réveillées par une mission qui exige du local, via passeport. |
| PathFM | reserve | 3 | - | NOASSERTION | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| tabfm | reserve | 3 | - | Apache-2.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| timesfm | reserve | 3 | - | Apache-2.0 | evidence_engine | Prévision (fusion F9) : réveillée quand une entreprise réelle (Liberty Ride) a une série à prévoir. |
| TradingAgents | reserve | 3 | - | Apache-2.0 | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| tradingview-indicator-search-mcp-server | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| TradingView-Unified-MCP | reserve | 3 | - | NOASSERTION | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
| Vibe-Trading | reserve | 3 | - | MIT | capability_bridge | Trading : copilote strict en V5 ; V6 ne passe aucun ordre, lecture seule si une mission le demande. |
