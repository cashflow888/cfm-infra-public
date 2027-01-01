# Migration plan / Átállási terv

This plan moves public-safe infrastructure material into `cfm-infra-public`
without copying confidential history. Production systems and existing private
repositories stay unchanged until an explicit later switch.

Ez a terv a nyilvánosan közzétehető infrastruktúra-anyagot másolja a
`cfm-infra-public` repóba, bizalmas történet átvitele nélkül. Az éles rendszerek
és a meglévő privát repók egy későbbi, kifejezett átkapcsolásig érintetlenek.

## 1. Skeleton and dry run / Váz és próba

Land the public CI skeleton: GitHub-hosted workflows, CircleCI OSS `small`,
gitleaks gate, public guard, and tests. Prove the empty public repository can
scan, lint, and test with zero secrets.

Először a publikus CI-váz kerül be: GitHub-hosted workflow, CircleCI OSS
`small`, gitleaks-kapu, publikus őr és tesztek. Igazolni kell, hogy az üres
publikus repó titok nélkül tud szkennelni, lintelni és tesztelni.

## 2. Component-by-component clean transfer / Komponensenkénti tiszta átvitel

Move one public-safe component at a time. Re-create files from reviewed source
instead of importing private git history. Run gitleaks on the working tree and
on the new public history after every transfer. Reject any component that still
contains secrets, private network data, or personal data.

Egyszerre egy nyilvános komponens kerül át. A fájlokat átnézett forrásból kell
újra létrehozni, privát git történet importálása nélkül. Minden átvitel után
gitleaks fut a munkafán és az új publikus történeten. El kell utasítani minden
olyan komponenst, amelyben titok, privát hálózati adat vagy személyes adat maradt.

## 3. Parallel CI / Párhuzamos CI futtatás

Keep the existing private CI in place. Run the public GitHub-hosted and CircleCI
jobs on the transferred components until both public pipelines stay green on the
same commits.

A meglévő privát CI a helyén marad. A publikus GitHub-hosted és CircleCI jobok
addig futnak a átvitt komponenseken, amíg mindkét publikus pipeline ugyanazokon
a commitokon zöld.

## 4. Switch / Átkapcsolás

After parallel CI is stable, point public consumers at `cfm-infra-public`.
Private deploy paths stay private. The public repository remains free of
credentials and environment-specific secrets.

Ha a párhuzamos CI stabil, a publikus fogyasztók a `cfm-infra-public` repóra
állnak. A privát telepítési útvonalak privátak maradnak. A publikus repó továbbra
sem tartalmaz hitelesítő adatot vagy környezetspecifikus titkot.

## 5. Rollback / Visszaállíthatóság

Each public change is a normal pull request. Rollback is revert or close of that
pull request, or archive of this repository. Private repositories and their
running CI are not rewritten by this plan.

Minden publikus változás szokásos pull request. A visszaállítás a PR revertje
vagy lezárása, illetve a repó archiválása. Ez a terv nem írja át a privát
repókat és a futó CI-t.
