# Local memory recall contract

Read the previously admitted estate listing and its source receipts, never a
second registry. Return evidence-based, deterministic ranked line references
from verified text members. Each result includes source identity, exact Git
commit, member path, content SHA-256, line and capped excerpt. All query terms
must occur in the same line. Prefer exact phrase, then path terms; collapse
identical content/line hits with source count. No inferred decisions, no
automatic execution, no model or network. Binary, oversized and non-UTF-8
members are excluded and counted. Reject tampered archives or missing listing
members; never return partial success after integrity failure. Outputs are
private; no stdout excerpts and no writes in the repository checkout.

`nUse --source LABEL to restrict results to a known admitted source rather than mixing historical generations. Unknown labels are rejected.
