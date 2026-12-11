# Hakumadi — Architecture (execution model)

This document captures the event-driven execution model for Hakumadi v0.1.0. It intentionally mirrors the SPECIFICATION execution steps and restricts acceptance logic to deterministic validation and validator attestations.

Execution steps

1. CREATE — Producer emits manifest and produces asset blob
2. SIGN — Creator signs manifest (signature embedded)
3. SUBMIT — Envelope containing manifest is submitted to ingestion endpoint
4. VALIDATE — Deterministic checks (schema, signature, digest integrity)
5. ATTEST — Validator operators optionally produce attestations (signatures over manifest_hash)
6. CONSENSUS CHECK — If validator attestations >= configured threshold N, proceed
7. FINALIZE — Registry writes canonical record and returns acknowledgement
8. ARCHIVE — persist submitted envelope, attestations, and canonical record for audit

Consensus model (v0.1.0)
- Validator model: set of known validators (M)
- Threshold: N (1 <= N <= M) required attestations
- No economic incentives or slashing in v0.1.0

Local worker demonstration (experimental)

The repository also includes an isolated, local-only payout simulation. It is not part
of protocol acceptance, does not transfer money, and is not exposed as an HTTP endpoint.
Its components are:

1. `settlement.core.compute_settlement_proposal` validates a trust interpretation and
   deterministically allocates simulated funds from attribution weights.
2. `settlement.ledger` stores proposals and mock execution receipts in SQLite.
3. `app.worker.manager.WorkerManager` accepts in-process queue items, checks the worker
   ledger, and dispatches the `payout` route to `app.execution.payout_executor`.
4. `settlement.adapters.adapter_mock` validates allocations and writes a mock receipt.
   The worker records completion or failure events in its JSONL event ledger and uses
   bounded retries with backoff before dead-lettering repeated failures.

The CLI starts its own worker for this demonstration:
`python -m scripts.execute_internal_payout --demo`. Runtime databases, receipts, and
worker ledgers are local artifacts, not canonical registry records.

