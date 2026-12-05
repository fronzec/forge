# TODO REST Service

## Concept

This migrated snapshot demonstrates a small resource-oriented HTTP service backed by PostgreSQL through Sequelize models and migrations.

## Hypothesis or problem

An Express controller can keep HTTP routing separate from relational persistence while Sequelize owns schema migration and model access.

## Architecture

- `src/index.js` creates the Express server on port `3000`.
- `src/routes/` maps the TODO collection endpoints.
- `src/controllers/` coordinates HTTP responses and Sequelize operations.
- `src/models/` and `src/db/migrations/` define the persistence boundary.
- `devEnv/docker-compose.yml` runs the application and PostgreSQL.

## Quick path

Prerequisites: Node.js, npm, and `podman-compose` for the complete runtime.

```sh
npm ci
npm test -- --runInBand
cp devEnv/example.env devEnv/.env
podman-compose -f devEnv/docker-compose.yml up --build
```

Then use `requests.http` or call:

```sh
curl http://localhost:3000/api/todos
```

## Configuration

`devEnv/.env` must define `DB_USER`, `DB_PASS`, `DB_NAME`, and `DB_HOST`. The committed `devEnv/example.env` contains local-only placeholders. Production and test configurations read the same variables.

## Expected behavior

- `POST /api/todos` creates a pending task and returns HTTP `201`.
- `GET /api/todos` returns the persisted task collection.
- Other routes return the snapshot's `Hello World!` fallback.

## Tradeoffs

The snapshot has only a Jest setup test; it does not test the HTTP or database boundaries. Startup does not wait for database readiness, so start `db` before `app` on a cold run, and migrations run during application startup. Twenty-two moderate advisories remain in `glob` and `minimatch` inside Jest, nodemon, and sequelize-cli; they affect development and migration tooling rather than the running service, and `npm audit` only offers downgrades. `package.json` overrides `uuid` to 11.1.1 because Sequelize 6 still requests the vulnerable 8.x line.

## Status

Migrated learning snapshot from `fronzec/javascript-projects/todo-v1` at source commit `1ba7330`.

Dependencies were upgraded on 2026-12-05 to clear known vulnerabilities: Express 4.22, Sequelize 6.37, sequelize-cli 6.6, Jest 30, Node.js 24 in the image, and PostgreSQL 18 in Compose. Unused packages (`body-parser`, `cors`, `uuid`, `winston`, `express-winston`, `supertest`, and `@babel/node`) were removed. The image build also now declares `ARG PORT` inside its stage and excludes `.env` files from the build context.

## Verification

Verified on 2026-12-05 with Node.js 22 locally and Podman 6.0.2 with `podman-compose` 1.6.0:

- `npm audit` reported 22 moderate and no high or critical vulnerabilities.
- `node --check` passed for all application, migration, and test JavaScript.
- `npm test -- --runInBand` passed 1 test in 1 suite.
- Runtime: PostgreSQL 18.7 accepted connections, the Node.js 24 image ran the migration and started the service, `GET /api/todos` returned HTTP `200`, `POST /api/todos` returned HTTP `201` with a `PENDING` task that the next `GET` listed, a body without `description` returned HTTP `500`, and an unknown route returned the `Hello World!` fallback.
- Building the image with the previous `.dockerignore` copied `devEnv/.env` into `/app/devEnv`; with the current one it is absent.

Commands used for the runtime and image checks, from this directory with a running Podman machine:

```sh
cp devEnv/example.env devEnv/.env
sed -i '' 's/^DB_HOST=localhost/DB_HOST=db/' devEnv/.env   # GNU sed: sed -i 's/.../.../'
podman-compose -f devEnv/docker-compose.yml up -d db
podman exec devenv_db_1 pg_isready                         # wait for "accepting connections"
podman-compose -f devEnv/docker-compose.yml up -d --build app
podman logs devenv_app_1                                   # expect the migration and "Service started in port 3000"

curl -i http://localhost:3000/api/todos                    # 200 {"tasks":[]}
curl -i -X POST http://localhost:3000/api/todos \
  -H 'Content-Type: application/json' \
  -d '{"title":"the title","description":"the description","status":"DONE"}'   # 201, status "PENDING"
curl -i -X POST http://localhost:3000/api/todos \
  -H 'Content-Type: application/json' -d '{"title":"no description"}'          # 500
curl -i http://localhost:3000/anything/else                # 200 {"message":"Hello World!"}

podman run --rm --entrypoint ls devenv_app -a /app/devEnv  # .env must not be listed

podman-compose -f devEnv/docker-compose.yml down --volumes
rm devEnv/.env
```
