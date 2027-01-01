# Manual macOS remote session

This document describes a manually started GitHub Actions workflow that opens a
single, time-limited graphical session on a GitHub-hosted macOS runner. The
default runner is `macos-15` (Xcode 16 or newer). The session is meant for a
one-off developer setup task.

A grafikus munkamenet csak kézzel indítható, egyszeri, időkorlátos GitHub-hosted
macOS runneren fut. Az alapértelmezett runner a `macos-15`. Titkosított
kapcsolaton kívül nem érhető el.

## Start

From a checkout of this repository, with permission to run workflows:

```bash
gh workflow run macos-session.yml -f minutes=75
```

The workflow accepts only `workflow_dispatch`. The optional `minutes` input
defaults to 75. The job caps the value at 85 and the job itself stops after 90
minutes. Only one session runs at a time.

The optional `runner_label` input selects the GitHub-hosted runner. Allowed
values are `macos-15`, `macos-14`, and `macos-13`. The default is `macos-15`.

A workflow csak kézi indítással fut. A `minutes` bemenet alapértéke 75, a kód
legfeljebb 85 percet enged, a job 90 perc után leáll. A `runner_label` bemenet
a GitHub-hosted runnert választja: `macos-15`, `macos-14` vagy `macos-13`.
Alapértéke `macos-15`.

## Access

Graphical access is available only through an encrypted SSH reverse tunnel.
The runner does not publish a public desktop port. Connection details stay in
repository secrets and are not written to the workflow log.

The job first tries to enable legacy screen sharing. If the runner account
password cannot be updated, it may create a temporary local administrator
account for the session. The job log records only the selected account name.

Before screen sharing starts, the job keeps the display awake and unlocked for
the length of the session. After the screen-sharing agent restarts, the job
wakes the display.

A second encrypted path on the same reverse tunnel can reach a shell on the
runner for debugging. That path uses a repository public key and is available
only while the session is running. If Remote Login cannot be enabled, the
graphical path still starts.

A grafikus elérés csak titkosított SSH reverse tunnelen megy. A runner nem nyit
nyilvános asztali portot. A kapcsolati adatok repository secretben maradnak, a
naplóba nem kerülnek.

A job először a legacy képernyőmegosztást próbálja bekapcsolni. Ha a runner
fiók jelszava nem állítható be, ideiglenes helyi adminisztrátori fiókot hozhat
létre a munkamenethez. A napló csak a kiválasztott fióknevet írja ki.

A képernyőmegosztás indítása előtt a job a munkamenet idejére ébren és
feloldva tartja a kijelzőt. A képernyőmegosztó ügynök újraindítása után
felébreszti a kijelzőt.

Ugyanazon a titkosított reverse tunnelen egy második út is elérhető a runner
shelljéhez hibakereséshez. Ez az út repository nyilvános kulcsot használ, és
csak a munkamenet idején él. Ha a Remote Login nem kapcsolható be, a grafikus
út akkor is elindul.

During the session the job log prints one `session alive N/M` line per minute
and nothing else from the wait loop. Creating `~/session-done` on the runner
ends the wait immediately.

## Cleanup

An `always()` step runs when the job finishes or fails. It attempts a
best-effort Apple ID / Xcode account sign-out, deletes temporary SSH key files
and the `~/work` clones, stops the reverse tunnel, removes a temporary session
account if this run created one, and turns Screen Sharing off. It also restores
the runner `authorized_keys` file, turns Remote Login off, stops the background
display-awake process, and deletes the temporary files created for those steps.
The GitHub-hosted runner virtual machine is destroyed when the job ends, so
leftover local state does not persist.

A záró `always()` lépés megkísérli az Apple ID / Xcode fiók kijelentkeztetést,
törli az ideiglenes SSH kulcsokat és a `~/work` klónokat, leállítja a tunnelt,
törli a futás által létrehozott ideiglenes munkamenet-fiókot, és kikapcsolja a
Screen Sharinget. Emellett visszaállítja a runner `authorized_keys` fájlját,
kikapcsolja a Remote Logint, leállítja a kijelzőt ébren tartó háttérfolyamatot,
és törli az ezekhez létrehozott ideiglenes fájlokat. A runner virtuális gép a
job végén megsemmisül.
