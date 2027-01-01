# cfm-infra-public

Public infrastructure and CI repository with a clean history and a gitleaks gate.

Nyilvános infrastruktúra- és CI-repó tiszta történettel, gitleaks-kapuval.

## Purpose / Cél

This repository holds public-safe infrastructure automation and the CI skeleton
that keeps later public work free of secrets, private network data, and personal
contact details. It does not deploy to production and it does not store
confidential material.

Ez a repó a nyilvánosan közzétehető infrastruktúra-automatizálást és azt a CI-vázat
tartalmazza, amely a későbbi publikus munkát titok, privát hálózati adat és
személyes elérhetőség nélkül tartja. Éles környezetet nem telepít, bizalmas
anyagot nem tárol.

## CI architecture / CI architektúra

Two CI systems run the same jobs in parallel:

- **GitHub Actions** on GitHub-hosted `ubuntu-latest` runners
- **CircleCI OSS** with `resource_class: small` (5 credits/minute)

Jobs:

1. `gitleaks` — pinned gitleaks `8.30.1`, SHA256-verified download, working-tree
   and git-history scan with `--redact`
2. `lint` — `compileall` plus the static public CI guard
3. `pytest` — unit tests for the public CI guard and the `felugyelo/` core
4. `internal-id-guard` — working tree, filenames, and commit messages; findings
   print only file, line, and category

## Layout / Könyvtárszerkezet

- `felugyelo/` — public-safe core modules and `config.example.json`
- `infra/ci-meres/` — placeholder for later CI measurement helpers
- `scripts/` — public CI helpers, including pytest sharding
- `tests/` — unit tests

GitHub concurrency cancels superseded pull-request runs. CircleCI jobs use a
temporary virtualenv under `/tmp` and delete pytest `--basetemp` after the run.

Két CI rendszer futtatja ugyanazokat a jobokat párhuzamosan: GitHub-hosted
`ubuntu-latest` és CircleCI OSS `small`. A tükrözött ellenőrzések: gitleaks,
lint, pytest, belsőazonosító-szűrő.

## Secret scanning and fork-PR protection / Titokszűrés és fork-PR védelem

- `.gitleaks.toml` extends the default rules and adds checks for RFC1918 IPv4
  addresses, private keys, bearer/API tokens, and personal consumer email
  addresses.
- `scripts/ci_gitleaks.sh` never prints secret values.
- Workflows use `pull_request` and `push` only. `pull_request_target` is rejected.
- Workflow `permissions` default to `contents: read`.
- `scripts/ci_internal_id_guard.py` keeps the denylist in memory and never prints
  list entries or matched text. The GitHub Actions secret is passed only for
  `push` and for same-repository pull requests. A fork pull request receives an
  empty value, so only generic structural patterns run there. A later `main`
  push re-checks with the secret. CircleCI runs the same script without that
  secret, so it stays on the generic patterns.
- `scripts/ci_public_guard.py` fails the build if a workflow asks for a
  `self-hosted` runner, `pull_request_target`, or `write-all` permissions, or if
  CircleCI leaves the `small` resource class without an `# OOM-EVIDENCE:` comment.

## Local checks / Helyi ellenőrzés

```bash
python3 -m compileall -q felugyelo scripts tests
python3 scripts/ci_public_guard.py
python3 scripts/ci_internal_id_guard.py
bash scripts/ci_gitleaks.sh
python3 -m pytest -q tests
```

See `CONTRIBUTING.md` for pull-request rules and `docs/MIGRATION-PLAN.md` for the
staged public-migration plan.
