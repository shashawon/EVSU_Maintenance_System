# V2 verification record

Reviewed on 28 December 2026, Asia/Manila. The V2 worktree was on
`v2-simplification`. The frontend and browser suite were present locally at
the start and recorded in commit `871888d` during the review.

## Executed checks

| Check | Result and evidence |
| --- | --- |
| Backend regression suite | 30 passed. Nine auth, thirteen request and administration, six schema and bootstrap, two reporting. A patched psycopg2.connect recorded zero calls. |
| Browser workflow | One end-to-end test passed with a loopback Uvicorn server, headless Chromium-compatible browser, SQLite, generated photos and mocked mail. The final run blocked PostgreSQL connections. |
| PostgreSQL 18 | A separate, disposable local cluster passed a one-off API smoke test. Setup ran twice with one admin and 12 locations. The server was stopped and its temporary directory cleaned up. |
| Dependency and Git checks | pip check passed. Reviewed the frontend diff, asset copies and Git ignore rules. |

The browser exercise covered anonymous submission, copying and tracking the
full code, invalid lookup, registration, verification, blocked login before
approval, activation, department and personnel creation, resource shortage,
hold and resume, two assigned workers, removal and reassignment, a progress
photo, completion, history, the summary and a PDF download. After sign-out,
tracking showed completion without workers, notes or free text. A secretary
submitted their own request and was denied another request, its evidence,
admin lists and PDF access. An admin rejected the second request with a reason.

The browser test checked a PDF file signature. Separate report tests checked
Manila month boundaries, historical personnel, anonymous field omission,
pagination and template content. The API tests also checked access from a
different secretary, exhausted and expired codes, duplicate assignments,
deactivation, terminal states, upload rejection and cleanup after failed commits.

### Repeating the automated checks

From the project root with the environment activated and Playwright installed:

```powershell
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p browser_flows.py
python -m pip check
git diff --check
```

The PostgreSQL smoke check was separate from these commands. It used a new
data directory, random loopback port, generated credentials and a fresh
`evsu_maintenance_v2` database. The server data directory was checked before
creating the database. The test exercised admin login, department and personnel
creation, a public photo submission, approval, assignment, hold, work start,
completion, tracking and the monthly summary. It did not use the configured
live database. Windows initdb initially rejected stdin as a password file.
The retry used a temporary password file. An initial fixture address ending
in .invalid failed login validation (422). A valid synthetic address passed.
Bootstrap itself does not enforce the login email validator.

## Isolation and privacy review

- The original V1 worktree remained on `is_simple_-)` at `10e029b`. Before
  and after checks matched across 61 tracked and nonignored untracked paths,
  including the four existing modifications and the untracked seed script.
  The V1 archive in this worktree was unchanged during review.
- No verification command targeted the V1 database. No pre-project database
  snapshot or audit history was available to establish historical changes.
- The tracked upload directories contained only placeholders. The local
  environment file was ignored. A pattern scan of tracked and pending text,
  including ZIP text members, found no apparent live credentials, full WRF
  codes or public reporter records. Local secret values were checked for
  literal matches without logging them. Test identities and keys are synthetic.
- The legacy ZIP contains two example uploads, a handout and a campus sign.
  Neither showed an identifiable reporter or EXIF tags. Pattern checks cannot
  rule out every secret in binary content, encoded data or prior Git history.

## Remaining limits

No live SMTP delivery, production deployment, concurrent load or row-lock
contention tests were performed. No visual print approval or cross-browser
certification was performed. The full browser workflow used SQLite, while
the PostgreSQL check covered a smaller API flow. The approved SQL was not
executed separately. Starlette emitted a nonblocking TestClient/httpx
deprecation warning. See [setup and limitations](../README.md#known-limitations).
