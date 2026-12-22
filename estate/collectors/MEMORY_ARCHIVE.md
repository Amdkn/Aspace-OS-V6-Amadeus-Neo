# GENESIS memory archive admission

The collector is a private, local-first adapter for the existing estate disk
index; it does not introduce a registry or apply SQL. A receipt supplies a
stable source label, exact Git commit, archive basename, SHA-256, file count,
and optional Git blob metadata. Admission rejects mismatched archive hashes,
unsafe or duplicate member names, symlinks, count mismatches, and mismatched
Git blob identities. Sources lacking blob metadata are explicitly marked
archive-verified only. Neither archive contents nor generated listings,
provenance or SQL belong in the public repository.

Labels remain stable across commits. The listing uses the existing disk
collector contract. A companion private PROV JSON records source identities
and derivation; it is evidence, not a new registry. Replaying identical
receipts yields byte-identical listing and PROV JSON. Incomplete collection
is not complete patrimonial coverage. No automatic migration or deletion.

