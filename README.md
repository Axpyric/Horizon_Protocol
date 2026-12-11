[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

# Hakumadi — an open protocol for cryptographic creative provenance

A cryptographic provenance protocol for structured creative artifacts and their verifiable production history.

This repository contains a reference implementation (demo) and the protocol documentation. The documentation lives in /docs — start with docs/SPECIFICATION.md.
Requires Python 3.10 or newer.

## Quick start (provenance demo)

1. `python -m venv .venv`
2. Activate it (`source .venv/bin/activate` on macOS/Linux).
3. `pip install -r requirements.txt`
4. `python signing/generate_key.py`
5. `python run_local_demo.py`

## Local payout simulation

The worker example is experimental and uses a mock adapter only. It writes a local
receipt and does not transfer funds or expose a payout HTTP endpoint.

```sh
python -m scripts.execute_internal_payout --demo
```

This creates a sample proposal, runs it through the worker, and writes the settlement
database, receipt, and worker event ledger under the current directory. These runtime
artifacts are ignored by Git.

Run tests with `python -m pytest -q`.

## Docs
- docs/SPECIFICATION.md — canonical protocol specification (required reading for implementers)
- docs/MANIFEST_V1.md — manifest schema and examples
- docs/ARCHITECTURE.md — architecture overview and execution model
- docs/WHITEPAPER.md — concise whitepaper describing problem, approach, and roadmap

License: Apache-2.0 — see LICENSE file for full terms.
