# Worker service

The worker is a .NET 7 console app (`worker/Program.cs`) that moves votes from Redis to Postgres. It has no HTTP endpoint and listens on no port.

## What it does

On startup it:

1. Connects to Postgres, retrying every second until it succeeds.
2. Creates the `votes` table if it doesn't exist.
3. Resolves the `redis` hostname to an IPv4 address and connects, retrying every second if the connection fails.

It then loops, sleeping 100 ms per iteration:

- It pops one message from the Redis list. Each worker therefore handles at most about 10 votes per second.
- If there is a message, it inserts the vote. If the insert fails, for example because the voter already voted, it updates that voter's row instead. Each voter has one row, holding their latest processed vote.
- If the list is empty, it runs `SELECT 1` to keep the Postgres connection alive.

## How it talks to other services

```
vote --RPUSH--> Redis list "votes" --LPOP--> worker --INSERT/UPDATE--> Postgres table "votes" <--SELECT-- result
```

The worker never contacts `vote` or `result` directly.

| Dependency | Hostname | Port | Access |
|------------|----------|------|--------|
| Redis | `redis` | 6379 (client default) | No password, default database (0) |
| Postgres | `db` | 5432 (client default) | User `postgres`, password `postgres`, default database (`postgres`) |

### Redis message

`vote/app.py` pushes each vote onto the right of the `votes` list as JSON, and the worker pops from the left:

```json
{"voter_id": "1a2b3c4d5e6f708", "vote": "a"}
```

`voter_id` comes from the voter's `voter_id` cookie. The voting page submits `a` or `b` as `vote`; the worker doesn't validate the value.

### Postgres table

```sql
CREATE TABLE IF NOT EXISTS votes (
    id VARCHAR(255) NOT NULL UNIQUE,  -- voter_id
    vote VARCHAR(255) NOT NULL
)
```

`result/server.js` counts the rows per `vote` value every second. It doesn't create the table, so its query fails until a worker has started once.

## How to run it

The worker reads no environment variables or command-line arguments. Hostnames and credentials are hardcoded in `Program.cs`, so `redis` and `db` must resolve from wherever it runs.

### With Docker Compose

From the repository root:

```sh
docker compose up -d --build worker
docker compose logs -f worker
```

This also starts `redis` and `db`, and waits for both to be healthy. Use `docker compose up` for the whole app.

To use the prebuilt `dockersamples/examplevotingapp_worker` image instead of building:

```sh
docker compose -f docker-compose.images.yml up -d worker
```

### On its own with Docker

From the repository root, create a network and the two dependencies with the names the worker expects:

```sh
docker network create voting
docker run -d --name redis --network voting redis:alpine
docker run -d --name db --network voting \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres postgres:15-alpine

docker build -t voting-worker ./worker
docker run -d --name worker --network voting voting-worker
```

Send a vote and check that it was stored:

```sh
docker exec redis redis-cli RPUSH votes '{"voter_id": "test-voter", "vote": "a"}'
docker logs worker
docker exec db psql -U postgres -c 'SELECT * FROM votes;'
```

The log should include `Processing vote for 'a' by 'test-voter'`.

### From source

With the .NET 7 SDK, run `dotnet run` in `worker/`. `redis` and `db` must resolve to instances reachable on their default ports. The Compose files don't publish those ports to the host.

### Swarm and Kubernetes

Both use the prebuilt image:

- `docker-stack.yml` runs two worker replicas, attached to the `frontend` network (Redis) and the `backend` network (Postgres).
- `k8s-specifications/worker-deployment.yaml` runs one replica. It has no Service. The `redis` and `db` Services provide the hostnames.

## Failure behavior

- **Redis connection lost:** the worker logs `Reconnecting Redis` and resumes once Redis is back, provided the `redis` hostname still resolves.
- **Postgres connection lost:** the worker normally exits with code 1, and a vote it had already popped is lost. Votes still in Redis stay queued.
- **Message that isn't valid JSON:** the worker exits with code 1. The message has already been removed from the list.

The Compose files set no restart policy for the worker, so start it again with `docker compose up -d worker`.
