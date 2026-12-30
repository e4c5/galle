Web based Scrabble tournament pairing system
=

Galle runs Scrabble tournaments: registration, pairing (Swiss, round robin,
king of the hill, random), score entry with spread caps, standings and import
from [TSH](http://www.poslarchive.com/tsh/).

## Backend

A Django 6.1 / Django REST framework 3.18 project. It needs Python 3.12 or
later.

     python3 -m venv .venv
     . .venv/bin/activate
     pip install -r requirements.txt

     export GALLE_DEBUG=1            # development only; production sets GALLE_SECRET_KEY instead
     python manage.py migrate
     python manage.py seed_demo      # optional: a dozen players, and with GALLE_DEBUG=1 the user admin/admin
     python manage.py simulate       # optional: a finished 50 player, 24 round tournament to look at
     python manage.py runserver

`python manage.py createsuperuser` creates a real account. Anybody can look,
only people who have signed in (at `/accounts/login/`) can change things.

Settings come from the environment:

| Variable | Meaning | Default |
| --- | --- | --- |
| `GALLE_DEBUG` | `1` or `0`; set it to `1` for development | `0` |
| `GALLE_SECRET_KEY` | the Django secret key, required when debug is off | a development key when debug is on |
| `GALLE_ALLOWED_HOSTS` | comma separated host names | local addresses |
| `DATABASE_URL` | the PostgreSQL database, `postgresql://user:password@host/name?sslmode=require` | none: sqlite is used |
| `GALLE_DB_PATH` | the sqlite database file, when there is no `DATABASE_URL` | `db.sqlite3` |
| `GALLE_DB_POOLED` | `1` when `DATABASE_URL` points at a connection pooler | `1` for a Neon `-pooler` host, otherwise `0` |
| `GALLE_DB_CONN_MAX_AGE` | seconds a PostgreSQL connection is kept open | `60` |
| `GALLE_CSRF_TRUSTED_ORIGINS` | comma separated origins, when behind a proxy | none |

### Database

A site that people use runs on PostgreSQL, version 18 being the one it is
developed and tested on: set `DATABASE_URL` and run `python manage.py migrate`. Without it a sqlite file is used, which needs no
setup and is fine for development.

For [Neon](https://neon.tech), copy the connection string of the project.
Either of its two forms works: the pooled one (the host name has `-pooler` in
it) is the one to use for a site that starts many short lived processes, such
as Cloud Run. The password is part of the string, so keep it in the secret
store of the host and out of the repository.

To move the data of a sqlite database to PostgreSQL:

     python manage.py dumpdata --natural-foreign -e contenttypes -e auth.permission \
         -e sessions -e admin.logentry -o data.json
     export DATABASE_URL=postgresql://...
     python manage.py migrate
     python manage.py loaddata data.json

Run the first command before `DATABASE_URL` is set, so that it reads the
sqlite file.

### Swiss with repeats

FIDE Swiss never pairs two players twice. Scrabble tournaments usually allow
it, so that the leaders keep meeting in the late rounds. Every Swiss round has
a `repeats` setting (the "Repeats" column of the settings form, the fifth
field of a TSH `autopair` line): how many times two players may already have
met and still be paired. `0`, the default, means no rematches. Within the
limit a rematch is as good as a fresh opponent; beyond it a rematch only
happens when the round cannot be paired otherwise.

### Tests

     python manage.py test

The tests use the database the settings point at, so with `DATABASE_URL` set
they run on PostgreSQL (in a `test_` database that is created and dropped; the
role needs the right to create databases).

`pair/tests/test_simulation.py` plays a whole tournament through the API: 50
players, 12 rounds of Swiss, 8 of Swiss with one repeat and 4 of king of the
hill, with a spread cap, a withdrawal (and so a bye) and scores that are
entered wrongly and corrected. `python manage.py simulate` runs the same thing
against the real database (`--players`, `--swiss`, `--repeat-swiss`, `--koth`,
`--seed`).

### Other commands

     python manage.py tsh config.tsh a.t     # import a TSH tournament
     python manage.py ratings list.RT2       # import a national rating list

### API

Everything is JSON under `/api/`. Reading is open, writing needs a session
and the `X-CSRFToken` header (`GET /api/me/` sets the cookie).

| | |
| --- | --- |
| `GET /api/me/` | who is signed in |
| `GET, POST /api/` | tournaments |
| `GET, PUT, PATCH, DELETE /api/<slug>/` | a tournament and its rounds |
| `GET, POST /api/<id>/participant/` | standings, register a player |
| `PATCH, DELETE /api/<id>/participant/<id>/` | withdraw (`offed`) or remove |
| `GET /api/<id>/results/?round=N` or `?participant=<id>` | pairings and scores |
| `PATCH /api/<id>/results/<id>/` | enter a score |
| `POST /api/<id>/pair/` | pair the next round |
| `DELETE /api/<id>/pair/?round_no=N` | take the pairings of the latest round back |
| `GET, POST /api/player/`, `GET /api/player/search/?q=` | players |
| `POST /api/upload/` | import from TSH (`config` and `data` files) |

## Frontend

The UI is a React 19 single page app (react-router 7, Bootstrap 5) in
`frontend/`, bundled by Vite into `pair/static/dist/` (`app.js`, `app.css`),
which `pair/templates/index.html` loads. The bundle is not committed, so build
it before running Django:

     npm install
     npm run build     # writes pair/static/dist/
     npm test          # Vitest unit and component tests

`npm run dev` starts the Vite dev server and proxies `/api`, `/accounts` and
`/admin` to Django on http://127.0.0.1:8000.

### End-to-end tests

     npx playwright install chromium   # once; or set PLAYWRIGHT_CHROMIUM_PATH to an installed Chromium
     npm run e2e

This builds the bundle, starts Django on a throwaway database (port 8765, via
`e2e/serve.sh`) and drives the app in Chromium with Playwright: logging in,
creating and running a tournament, TSH import and anonymous access.

The throwaway database is a sqlite file. To run the suite on PostgreSQL, point
`GALLE_E2E_DATABASE_URL` at a database set aside for it: everything in that
database is deleted at the start of each run.
