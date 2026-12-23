# Vote service

A small Flask app ([`vote/app.py`](../vote/app.py)) that shows two options and queues each vote in Redis. It never talks to Postgres: the worker moves votes there, and the result service displays them.

## What it does

| Route | Behaviour |
|-------|-----------|
| `GET /` | Renders the voting page. Does not use Redis. |
| `POST /` | Reads the form field `vote`, pushes the vote to Redis, and renders the page with the chosen option marked. |
| `GET /healthz` | Returns `{"status": "ok", "host": "<hostname>"}`. Does not check Redis. |

- **Voter identity:** `/` sets a `voter_id` cookie with a random hex ID, or reuses the one the browser sent. Voting again with the same cookie changes the earlier vote.
- **Vote values:** the page's buttons submit `a` or `b`, whatever the option labels are. The server does not validate the value, so any string is queued.

## How it talks to other services

```
browser --HTTP--> vote --RPUSH votes--> redis --LPOP votes--> worker --SQL--> db (Postgres) <--SQL-- result
```

### Redis (direct dependency)

| Setting | Value |
|---------|-------|
| Host | `redis` (hardcoded) |
| Port | `6379` (client default) |
| Database | `0` |
| Authentication | none |
| Socket timeout | 5 seconds |
| Key | `votes`, a list used as a queue |

Each vote is one JSON string added with `RPUSH`:

```json
{"voter_id": "715e14a3588e1d2", "vote": "a"}
```

The app connects only when a vote is submitted. If Redis is unreachable, `POST /` returns a 500, while `GET /` and `/healthz` still return 200.

### Worker, Postgres and result (indirect)

- [`worker/Program.cs`](../worker/Program.cs) takes votes off the list with `LPOP`, pausing 100 ms before each one, so a burst of votes takes time to drain. It reads the `voter_id` and `vote` JSON fields; renaming either one means changing both services.
- The worker stores them in the Postgres table `votes` as `id` (the `voter_id`) and `vote`. It inserts a row, or updates it if the insert fails because the ID already exists.
- [`result/server.js`](../result/server.js) counts the rows per `vote` value.

### Seed job

The optional `seed` service in `docker-compose.yml` posts 3,000 votes to `http://vote/` (2,000 for `a`, 1,000 for `b`). It sends no cookie, so each one counts as a new voter.

## Configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPTION_A` | `Cats` | Label for option `a` |
| `OPTION_B` | `Dogs` | Label for option `b` |

None of the compose files or Kubernetes manifests set these. The Redis host and the listening port have no environment variable.

The app listens on port 80 in the container:

| Deployment | Published at |
|------------|--------------|
| Compose and Swarm | host port `8080` |
| Kubernetes | NodePort `31000` (Service port `8080`) |

## Running it

Run these commands from the repository root.

### Docker Compose

```shell
docker compose up --build                 # whole app
docker compose up --build vote            # vote and Redis only; votes stay queued
docker compose --profile seed up --build  # whole app plus the seed job
```

Open <http://localhost:8080>. Compose waits for Redis to be healthy before starting `vote`.

`docker-compose.yml` builds the Dockerfile's `dev` stage, which runs `python app.py` in Flask debug mode with auto-reload. That stage does not contain the source code; Compose mounts `./vote` into it. Its healthcheck requests `http://localhost` inside the container.

To use the prebuilt images instead:

```shell
docker compose -f docker-compose.images.yml up
```

### Single container

The default (`final`) stage includes the code and runs gunicorn with 4 workers. It needs a Redis container that resolves as `redis` on the same network:

```shell
docker build -t vote ./vote
docker network create vote-net
docker run -d --name redis --network vote-net redis:alpine
docker run -d --name vote --network vote-net -p 8080:80 \
  -e OPTION_A=Tea -e OPTION_B=Coffee vote
```

Check that votes are queued:

```shell
curl -X POST -d vote=a http://localhost:8080/
docker exec redis redis-cli LRANGE votes 0 -1
```

### Without Docker

The Dockerfile uses Python 3.11. The packages are Flask, Redis and gunicorn, all unpinned.

```shell
cd vote
python3 -m venv /tmp/vote-venv
/tmp/vote-venv/bin/pip install -r requirements.txt
/tmp/vote-venv/bin/gunicorn app:app -b 127.0.0.1:8080
```

Submitting votes also needs Redis on port 6379 at the hostname `redis`, for example through a `127.0.0.1 redis` line in `/etc/hosts`. Running `python app.py` instead always binds port 80.

### Tests

The tests cover `/healthz` only and do not need Redis. From `vote/`, using the environment above:

```shell
/tmp/vote-venv/bin/pip install pytest
/tmp/vote-venv/bin/python -m pytest
```

### Swarm and Kubernetes

```shell
docker stack deploy --compose-file docker-stack.yml vote  # 2 vote replicas
kubectl create -f k8s-specifications/                     # 1 vote replica
```

Both use the prebuilt `dockersamples/examplevotingapp_vote` image, not your local code. Neither configures a healthcheck or probe for `vote`.
