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

Two CI systems run the same three jobs in parallel:

- **GitHub Actions** on GitHub-hosted `ubuntu-latest` runners
- **CircleCI OSS** with `resource_class: small` (5 credits/minute)

Jobs:

1. `gitleaks` — pinned gitleaks `8.30.1`, SHA256-verified download, working-tree
   and git-history scan with `--redact`
2. `lint` — `compileall` plus the static public CI guard
3. `pytest` — unit tests for the public CI guard and the `felugyelo/` core

## Layout / Könyvtárszerkezet

- `felugyelo/` — public-safe modules: `ido`, `kor_hatar`, `hb_ok`, `kezi`, `config`, `logutil`, `jelzes`, `main_red`, `ultra_wake`, and `config.example.json`
- `infra/ci-meres/` — placeholder for later CI measurement helpers
- `scripts/` — public CI helpers, including pytest sharding
- `tests/` — unit tests

GitHub concurrency cancels superseded pull-request runs. CircleCI jobs use a
temporary virtualenv under `/tmp` and delete pytest `--basetemp` after the run.

Két CI rendszer futtatja ugyanazt a három jobot párhuzamosan: GitHub-hosted
`ubuntu-latest` és CircleCI OSS `small`. A tükrözött jobok: gitleaks, lint, pytest.

## Secret scanning and fork-PR protection / Titokszűrés és fork-PR védelem

- `.gitleaks.toml` extends the default rules and adds checks for RFC1918 IPv4
  addresses, private keys, bearer/API tokens, and personal consumer email
  addresses.
- `scripts/ci_gitleaks.sh` never prints secret values.
- Workflows use `pull_request` and `push` only. `pull_request_target` is rejected.
- Workflow `permissions` default to `contents: read`.
- CI uses no repository secrets, so a fork pull request cannot exfiltrate tokens.
- `scripts/ci_public_guard.py` fails the build if a workflow asks for a
  `self-hosted` runner, `pull_request_target`, or `write-all` permissions, or if
  CircleCI leaves the `small` resource class without an `# OOM-EVIDENCE:` comment.

## Local checks / Helyi ellenőrzés

```bash
python3 -m compileall -q felugyelo scripts tests
python3 scripts/ci_public_guard.py
bash scripts/ci_gitleaks.sh
python3 -m pytest -q tests
```

See `CONTRIBUTING.md` for pull-request rules and `docs/MIGRATION-PLAN.md` for the
staged public-migration plan.
