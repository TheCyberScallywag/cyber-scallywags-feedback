# Cyber Scallywags feedback platform

**Your Community. Your Voice. Our Future. · Play • Learn • Share • Grow**

A complete FastAPI / Python 3.12 survey application with Docker Compose, Neo4j, generated accessible web forms, JSON validation and protected choice analytics. The 55 original questions and options are in `app/survey.json`; `SURVEY.md` preserves the source questionnaire.

## Quick start: disposable local database

Requires Docker with Compose. From this directory:

```sh
python3 scripts/setup_env.py --local
docker compose --profile local up --build -d --wait
docker compose exec web python -m app.init_db
```

Open http://localhost:8000. Neo4j Browser is at http://localhost:7474. Use the locally generated credentials in `.env` for Browser. The web service may initially be unhealthy while Neo4j starts; it recovers automatically. Constraints are installed separately and must be installed before accepting feedback. Initialisation is idempotent and creates constraints only, without sample submissions.

Stop with `docker compose --profile local down`. Local data persists in the named volume. `down -v` permanently deletes that local volume; only do that for a disposable test database.

## Aura configuration: private, local setup

No Aura password, original credentials export or working `.env` is included in this download. On the original build machine a private `.env` was prepared outside the downloadable archive. No connection to Aura was made during verification.

Use the original export supplied by Aura, **outside this project**, and run:

```sh
python3 scripts/setup_env.py --credentials /absolute/path/to/Neo4j-export.txt
```

The importer extracts `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` and `NEO4J_DATABASE`, enforces verified Aura TLS (`neo4j+s`), generates a strong administrator token and creates `.env` with mode 0600. It refuses to overwrite an existing file and never prints secrets or opens a database connection. If no export is available, run it without arguments for interactive setup (password entry is hidden). Values containing unsupported quotes, backslashes or line breaks are rejected rather than rewritten unsafely.

When you have explicitly decided to deploy against Aura, these commands will connect to it; the second command writes the graph constraints:

```sh
docker compose up --build -d
docker compose exec web python -m app.init_db
```

Do not use the `local` profile with Aura settings. Do not commit `.env`, paste it into chat, share the export, or run `docker compose config` without `--quiet` in a shared terminal: resolved configuration may reveal credentials. Runtime environment variables are accessible to Docker administrators; use your deployment platform's secret manager for a hosted service. The image build uses an explicit allowlist and excludes all local credentials.

## Forms and JSON API

- `/`: survey introduction and form menu.
- `/forms/member-feedback`: all 55 questions.
- `/forms/section-1` through `/forms/section-11`: individual sections.
- `GET /api/forms/{form}`: schema and server-owned graph label.
- `POST /api/forms/{form}/submissions`: validated JSON submission.
- `GET /api/analytics/{form}`: choice counts; requires `Authorization: Bearer <ADMIN_TOKEN>`.
- `/docs`: interactive OpenAPI reference.
- `/health/live` and `/health/ready`: process and database health.

Example submission:

```json
{"answers":{"q1":"Beginner","q2":["Learning new skills","Having fun"],"q6":{"Communication":"4","Sense of belonging":"Not applicable"},"q49":{"score":9,"explanation":"Helpful people"},"q50":"More workshops, please."}}
```

All questions are optional but at least one nonempty answer is required. No names or contact details are requested. Text is limited to 10,000 characters per answer; JSON requests are limited to 128 KiB, including streamed bodies. Unknown questions, fields, options, duplicate choices, wrong section answers, invalid matrix aspects and invalid scores are rejected with 422. Matrix values are strings `1`–`5` or `Not applicable`; recommendation scores are integers 0–10 (booleans rejected). Text questions retain their original open-ended wording. Questions with lists but no explicit selection instruction use multiple choice except questions 1, 5, 22, 23 and 27, which use a single selection. Question 19 remains free text, allowing priorities outside the topic list. “Other” is an explicit option; use the relevant open text questions for detail.

A successful submission returns 201, a UUID and a thank-you message. Storage failures return 503 without database details. Browser errors preserve entered answers; navigating away warns about unsaved changes. There is no autosave. Each submit creates a new record; retries after a lost response can create duplicates. Full and section forms are independent: analytics are separated by form and should not be combined as unique member counts. No tracking cookie is created. To keep one person's forms together, the form page generates a random 32-hex-character ID, stores it in that browser's `localStorage` (`cs-respondent`) and sends it as `respondent` with each submission. It is not derived from name, IP address or device, follows the browser rather than the person (another device or a private window counts as a new respondent), and is omitted when storage is unavailable. API clients may leave it out.

Each form ends with an optional email field for people who want a follow-up. When given, it is stored as the `email` property of that `Submission` (not in `original_json`), which makes that submission, and through the `Respondent` link the other forms from the same browser, identifiable to anyone with database access. It is personal data: keep it to organisers, use it only for follow-up and delete it on request (`MATCH (s:Submission {email:$email}) REMOVE s.email`). The analytics API never returns it; use the follow-up query in `analytics.cypher`.

## Graph model

Each record has `:Submission` plus exactly one server-selected endpoint label:

| Form | Additional label |
| --- | --- |
| member-feedback | MemberFeedback |
| section-1 … section-11 | Section1Feedback … Section11Feedback |

`Submission` properties: UUID `id`, `form`, versioned `survey`, UTC database `created_at`, `original_json` (serialized JSON string) and, only when the person supplied one, `email`. Serialization preserves the submitted JSON object semantically, including text; whitespace and key formatting of the HTTP body are not retained. JSON objects are never assigned as Neo4j properties.

```text
(:Submission:MemberFeedback)-[:SELECTED]->(:Option)
(:Question)-[:HAS_OPTION]->(:Option)
(:Respondent)-[:SUBMITTED]->(:Submission)
```

Question keys include survey version. Option identity is `(survey, question, value)`, so identical captions such as “Other” are not merged across questions. Matrix aspects have individual keys such as `q6:Communication`. Recommendation scores are choices under `q49`; the explanation stays in original JSON. Free text stays in JSON and is not turned into options. The original record and all graph projections are written in a single managed transaction. Labels come only from the fixed registry, never from client input. Values use Cypher parameters. UUIDs are generated outside retryable transaction callbacks.

`Respondent` has `survey`, `id` (the browser's random ID) and `first_seen`; the ID is not copied into `original_json`. Submissions sent without an ID have no `Respondent`. Unique constraints cover submission ID, `(survey,key)` for Question, `(survey,question,value)` for Option and `(survey,id)` for Respondent. Source: `app/store.py`; install with `app.init_db`. Changing the survey requires a new survey version in `app/store.py` and an explicit migration plan; do not silently change option meanings after collecting responses.

`analytics.cypher` contains selection frequencies, submission totals, topic co-occurrences, score distribution and a Neo4j Browser graph query. Execute its statements individually with the displayed parameters. The API returns observed choices only (unselected options are absent) and counts selections per question, not percentages or unique members. Matrix dimensions are separate questions. It never returns original text. Counts for small groups may still be identifying: keep the API token with organisers and review aggregation thresholds before publishing results. Administrators with database access can read original submissions.

## Local development and checks

Install [uv](https://docs.astral.sh/uv/) and run:

```sh
uv sync --locked
uv run pytest -q
```

Tests replace database access completely, so these do not connect to Aura. They cover the 55-question inventory, all forms, valid and invalid answers, question scope, JSON retention, graph projection, token protection, body limits and safe error responses.

To run a full integration check, use **only a disposable local database** configured with `setup_env.py --local`, start the local profile and run:

```sh
docker compose exec -T web python - < tests/integration_local.py
```

This checks real HTTP requests, persisted labels/JSON/options, constraints, transaction rollback and analytics. It refuses to run unless the configured URI is exactly `bolt://neo4j:7687`, creates test records, then removes its submissions. It may leave option/question nodes; use a fresh disposable volume for clean runs.

For a host-run server, change the local URI to `bolt://localhost:7687` in a separate private environment. Load environment variables securely using your shell or deployment tool, then `uv run uvicorn app.main:app --reload`. The application does not implicitly read `.env` outside Docker Compose.

## Deployment and operations

Compose binds to loopback only. Before exposing it publicly, put it behind an HTTPS reverse proxy with request limits/rate limiting, define your retention and privacy notice, and decide whether membership authentication is needed. Public submissions are intentionally unauthenticated; no claim of one response per member is made. There is no public raw-submission listing. API analytics require a long random token; do not embed it into frontend code. Same-origin JSON submissions use no browser authentication cookies, and CORS is not enabled.

The container runs as an unprivileged user with a read-only filesystem, dropped capabilities and no access logs. Database failures do not disclose connection strings. Reverse proxies may log client addresses; configure their logging to match your privacy policy. Database backups, access controls and retention are organiser responsibilities. To delete a submission by its reference, an authorised database operator can run a parameterised `MATCH (s:Submission {id:$id}) DETACH DELETE s`; option and question nodes may remain without revealing original free text.

The dependency lockfile fixes Python packages; the image uses Python 3.12 and a versioned uv binary. Container base tags may move; pin tested image digests for a controlled production release and periodically update dependencies. The approach follows [uv's Docker guidance](https://docs.astral.sh/uv/guides/integration/docker/) and [Neo4j managed transactions](https://neo4j.com/docs/python-manual/current/transactions/).

If default ports are occupied, set `WEB_PORT`, `NEO4J_BROWSER_PORT` and `NEO4J_BOLT_PORT` before running Compose (for example, `WEB_PORT=18081 docker compose ...`). `APP_ENV_FILE` can select a separate private runtime env file; also pass the same file using Compose's `--env-file` so local database credentials match. Never use this override to mix local database tests with Aura credentials.
