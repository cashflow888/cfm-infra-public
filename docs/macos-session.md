# Manual macOS remote session

This document describes a manually started GitHub Actions workflow that opens a
single, time-limited graphical session on a GitHub-hosted `macos-15` runner
(Xcode 16 or newer). The session is meant for a one-off developer setup task.

A grafikus munkamenet csak kézzel indítható, egyszeri, időkorlátos GitHub-hosted
`macos-15` runneren fut. Titkosított kapcsolaton kívül nem érhető el.

## Start

From a checkout of this repository, with permission to run workflows:

```bash
gh workflow run macos-session.yml -f minutes=75
```

The workflow accepts only `workflow_dispatch`. The optional `minutes` input
defaults to 75. The job caps the value at 85 and the job itself stops after 90
minutes. Only one session runs at a time.

A workflow csak kézi indítással fut. A `minutes` bemenet alapértéke 75, a kód
legfeljebb 85 percet enged, a job 90 perc után leáll.

## Access

Graphical access is available only through an encrypted SSH reverse tunnel.
The runner does not publish a public desktop port. Connection details stay in
repository secrets and are not written to the workflow log.

The job first tries to enable legacy screen sharing. If the runner account
password cannot be updated, it may create a temporary local administrator
account for the session. The job log records only the selected account name.

A grafikus elérés csak titkosított SSH reverse tunnelen megy. A runner nem nyit
nyilvános asztali portot. A kapcsolati adatok repository secretben maradnak, a
naplóba nem kerülnek.

A job először a legacy képernyőmegosztást próbálja bekapcsolni. Ha a runner
fiók jelszava nem állítható be, ideiglenes helyi adminisztrátori fiókot hozhat
létre a munkamenethez. A napló csak a kiválasztott fióknevet írja ki.

During the session the job log prints one `session alive N/M` line per minute
and nothing else from the wait loop. Creating `~/session-done` on the runner
ends the wait immediately.

## Cleanup

An `always()` step runs when the job finishes or fails. It attempts a
best-effort Apple ID / Xcode account sign-out, deletes temporary SSH key files
and the `~/work` clones, stops the reverse tunnel, removes a temporary session
account if this run created one, and turns Screen Sharing off. The
GitHub-hosted runner virtual machine is destroyed when the job ends, so
leftover local state does not persist.

A záró `always()` lépés megkísérli az Apple ID / Xcode fiók kijelentkeztetést,
törli az ideiglenes SSH kulcsokat és a `~/work` klónokat, leállítja a tunnelt,
törli a futás által létrehozott ideiglenes munkamenet-fiókot, és kikapcsolja a
Screen Sharinget. A runner virtuális gép a job végén megsemmisül.
