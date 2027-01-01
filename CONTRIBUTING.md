# Contributing / Közreműködés

Thank you for helping keep this public repository safe to publish.

Köszönjük, hogy segítesz ezt a publikus repót közzétehető állapotban tartani.

## Pull request rules / PR szabályok

- Open pull requests against `main`.
- Keep history clean: public-safe text and code only.
- Do not add `CHANGELOG.md` or `__version__` files in this skeleton.
- CI must stay on GitHub-hosted runners (`ubuntu-latest`) and CircleCI `small`.
- Do not introduce `self-hosted` runners, `pull_request_target`, or repository
  secrets into the public workflows.

- A pull requestek célága a `main`.
- A történet maradjon tiszta: csak nyilvánosan közzétehető szöveg és kód.
- Ebben a vázban ne hozz létre `CHANGELOG.md` vagy `__version__` fájlt.
- A CI maradjon GitHub-hosted runneren (`ubuntu-latest`) és CircleCI `small` osztályon.
- Ne kerüljön a publikus workflow-ba `self-hosted` runner, `pull_request_target`
  vagy repository secret.

## No secrets / Titokmentesség

Do not commit tokens, private keys, personal or customer data, private network
addresses, private hostnames, private webhook URLs, or private filesystem paths.

Synthetic fixtures belong only under `tests/` and must use dummy values such as
`example.invalid`.

Tilos tokent, privát kulcsot, személyes vagy ügyféladatot, privát hálózati címet,
privát hosztnevet, privát webhook URL-t vagy privát fájlrendszer-útvonalat
commitolni. Szintetikus minták csak a `tests/` alatt lehetnek, dummy értékekkel.

## Local verification / Helyi ellenőrzés

Install the same Python packages CI uses (`pyyaml`, `pytest`, `pytest-xdist`),
then run:

```bash
python3 -m compileall -q scripts tests
python3 scripts/ci_public_guard.py
bash scripts/ci_gitleaks.sh
python3 -m pytest -q tests
```

Every command must exit 0 before you push. If gitleaks reports a finding, remove
the material from the working tree and from history; do not paste the finding
into issues or pull requests.

Push előtt minden parancsnak 0 kilépési kóddal kell végeznie. Ha a gitleaks
találatot jelez, az anyagot a munkafáról és a történetből is el kell távolítani;
a találatot tilos issue-ba vagy pull requestbe bemásolni.
