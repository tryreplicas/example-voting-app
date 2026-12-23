# Result service

`result/` is a Node.js web app (Express and Socket.IO) that shows the live vote tally. It counts the votes stored in Postgres about once a second and pushes the totals to every connected browser. It only reads from the database.

- Server: `result/server.js`
- Page: `result/views/` (AngularJS, served as static files)

## How it talks to the other services

```
vote -> Redis list "votes" -> worker -> Postgres table "votes" -> result -> browser
```

### Postgres

This is the only service `result` connects to. It never contacts `vote`, `worker` or Redis.

| Setting | Value |
|---------|-------|
| Connection string | `postgres://postgres:postgres@db/postgres` (hardcoded) |
| Host | `db`, on the default Postgres port 5432 |
| Table | `votes` (`id` and `vote`, both `VARCHAR(255) NOT NULL`; `id` is unique) |

The query is:

```sql
SELECT vote, COUNT(id) AS count FROM votes GROUP BY vote
```

- **The worker owns the table.** `worker/Program.cs` creates it on connecting to Postgres and writes one row per voter: `id` is the voter ID, `vote` is their latest choice. The vote page submits `a` or `b`.
- **Errors are retried.** If a query fails, `result` logs `Error performing query: ...`, sends nothing to browsers, and tries again a second later. `relation "votes" does not exist` in the logs means the worker hasn't created the table yet.

### Browser

The server exposes the page and its assets over HTTP, and Socket.IO on the same port. Socket.IO events:

| Event | Direction | Payload |
|-------|-----------|---------|
| `message` | server to browser, on connect | `{ text: 'Welcome!' }` |
| `scores` | server to all browsers, after each successful query | JSON **string**, e.g. `"{\"a\":2,\"b\":1}"` |
| `subscribe` | browser to server | `{ channel }`; joins that room. The page doesn't send it, and `scores` goes to everyone regardless. |

`a` and `b` are `0` when they have no votes. The page starts listening for `scores` once `message` arrives, then shows whole-number percentages (50/50 with no votes) and the total.

The labels "Cats" (`a`) and "Dogs" (`b`) are hardcoded in `views/index.html`. The vote service's `OPTION_A` and `OPTION_B` variables don't change them.

## Configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `PORT` | `4000` in `server.js`, `80` in the Docker image | HTTP and Socket.IO port |

The database host and credentials can't be set through the environment.

## Running it

### Docker Compose

From the repository root, start the whole app:

```shell
docker compose up --build
```

Results are at <http://localhost:8081>; vote at <http://localhost:8080>.

`docker compose up result` starts only `result` and `db`. On a fresh database it logs query errors, because the worker isn't there to create the table.

In `docker-compose.yml`, `result`:

- waits for `db` to be healthy before starting
- runs under `nodemon` with `./result` mounted at `/usr/local/app`, so changes to `server.js` restart it
- publishes the Node.js inspector on `127.0.0.1:9229`

`docker-compose.images.yml` uses the prebuilt `dockersamples/examplevotingapp_result` image instead, without the mount or inspector:

```shell
docker compose -f docker-compose.images.yml up
```

### On its own

`result` needs a Postgres server reachable as `db`, with user, password and database all `postgres`. From the repository root:

```shell
docker network create result-net
docker run -d --name result-db --network result-net --network-alias db \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres postgres:15-alpine

docker build -t result ./result
docker run -d --name result --network result-net -p 8081:80 result
```

Once Postgres is ready, create the table the worker would normally create, with some sample votes:

```shell
docker exec result-db psql -U postgres \
  -c "CREATE TABLE IF NOT EXISTS votes (id VARCHAR(255) NOT NULL UNIQUE, vote VARCHAR(255) NOT NULL)" \
  -c "INSERT INTO votes VALUES ('voter-1','a'), ('voter-2','b'), ('voter-3','a')"
```

<http://localhost:8081> then shows 67% to 33% and 3 votes. Clean up with:

```shell
docker rm -f -v result result-db && docker network rm result-net
```

### Swarm and Kubernetes

Both use the prebuilt image.

- **Swarm** (`docker-stack.yml`): published on port 8081, on the `backend` network with `db` and `worker`.
- **Kubernetes** (`k8s-specifications/result-*.yaml`): one replica behind a NodePort service, on port 8081 inside the cluster and 31001 on each node. The `db` service provides the hostname.

## Tests

The unit tests in `result/tests/server.test.js` stub the database and network, so they need neither `npm install` nor Postgres:

```shell
cd result && npm test
```

`result/docker-compose.test.yml` defines an end-to-end check: its `sut` container posts a vote to `vote`, then looks for `1 vote` on the results page.
