# HCI-DEC Research

Hybrid Computational Intelligence for Decentralized Electoral Consensus (HCI-DEC) is a research prototype for investigating decentralized electoral evidence, manipulation-risk assessment, provenance-aware consensus, explanation fidelity and controlled adaptive learning. It includes a synthetic electoral environment, four reference consensus methods, selected hybrid intelligence components, and reproducible experimental and analytical tooling.

**Distribution version: 0.8.8.** This release prepares the historical research software for public distribution. It does not introduce a new scientific model, experimental population, or statistical result. Historical step and artifact schema versions are retained. The original diagnostic campaign used v0.7.2; its final evidence package was produced with v0.8.7.

## Getting started

Use Python 3.11 or later. The project depends on NumPy and PyYAML; pytest is available through the `test` extra. The exact historical execution environments are specified in the respective step documents.

```bash
python -m venv .venv
```

Activate the environment (`.venv\Scripts\Activate.ps1` in Windows PowerShell, `source .venv/bin/activate` in Linux), then run:

```bash
python -m pip install -e '.[test]'
python -m pytest -q
python -m hci_dec.cli --help
```

An independent engineering smoke example (choose a fresh output path):

```bash
python -m hci_dec.cli generate --config configs/step1_smoke.yaml --out outputs/step1-demo
python -m hci_dec.cli validate --run outputs/step1-demo
python -m hci_dec.cli replay --events outputs/step1-demo/public/events.jsonl --station ST-0001 --cutoff 20
```

## Documentation

- [README_STEPS.md](README_STEPS.md): seven-phase roadmap, exact step documents and version history.
- [REPRODUCIBILITY.md](REPRODUCIBILITY.md): historical source identities, archive prerequisites, reproducibility boundaries and scientific evidence.
- [CHANGELOG.md](CHANGELOG.md): historical development and distribution changes.
- [docs/](docs/): step-specific technical specifications, invocation examples and limitations.
- [CITATION.cff](CITATION.cff): software citation metadata.

## Historical versions

Each available historical package version has a Git tag in this distribution. To select one after publication, clone the repository, then use `git switch --detach v0.8.2` (replace the tag with the desired version). Create a fresh virtual environment and install from that checkout using its own documentation. The retained tags identify the sanitized historical source snapshots, not byte-identical copies of the original research commits. The source history and archive provenance are distinct; see [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

## Scientific scope

The diagnostic campaign comprises 2,309 worlds, 23,090 station-contests, 949 execution units (869 fixed worlds and 80 adaptive trajectories). The primary population is not pooled with historical pilots or replay copies. H1 is inconclusive, H2 historical only, H3 not estimable, H4 retains its veto (no test or interval), and H5 has favorable diagnostic evidence only. Scientific qualification remains `NO_GO`; G03, G04, G05 and G12 are blocked and the other eight gates require review. The held-out confirmatory populations remain unauthorized. Neither synthetic labels nor model outputs establish legal findings of electoral fraud. This prototype is not an operational TFASOFT implementation or an electoral certification system. The Canonical Documentary Origin Postulate (CDOP) remains an analytical specialization and future empirical research direction.
