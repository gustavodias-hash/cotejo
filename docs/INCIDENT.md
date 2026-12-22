# Incident response

Cotejo runs only on the computer of the person who uses it: there is no server, no account and no data on the author's side. An incident is therefore a flaw in the program, in one of its dependencies or in a published package.

## 1. Receive

- Reports arrive through [private vulnerability reporting](https://github.com/gustavodias-hash/cotejo/security/advisories), and alerts through Dependabot, code scanning and `pip-audit` in CI.
- Reply within a week. Reproduce the problem with the simulated portals and never ask for passwords, real spreadsheets or a full log.
- Note the affected versions and the severity. The goal is to fix critical and high ones within 7 days, medium ones within 30 and low ones in the next version. If a deadline passes, write the reason in the advisory.

## 2. Contain

- If there is a safe way to avoid the problem, such as not opening a kind of file, describe it at the top of the notes of the affected release. The files of a published release cannot change, but its notes can.
- If a package may have been tampered with, check it with `gh attestation verify` and its SHA-256, delete the release and say why in the next one.
- If a token of the repository may have leaked, revoke it before anything else, then review the recent workflow runs, tags and releases.

## 3. Fix

- Work in a private fork of the advisory while the problem is not public.
- Write a test that fails with the problem, then the fix.
- For a dependency, update the exact pin, write `requirements-lock.txt` again and run the whole suite.

## 4. Publish

- Release a new version with the steps in [DEVELOPMENT.md](DEVELOPMENT.md#release). A tag or package is never reused.
- Describe the flaw in the "Security" section of `CHANGELOG.md` and of the release notes: what could happen, the affected versions and what to do. If saved passwords may have been exposed, ask people to change them on the portals.
- Publish the advisory, with credit to the person who reported it, if they agree. The program does not call home, so the release and the advisory are the only ways to warn people.

## 5. Learn

Add to the advisory what happened, when, and what changed so that it does not happen again.
