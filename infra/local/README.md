# Local Infrastructure

Docker Compose setup for local development.

## Services

- **PostgreSQL + pgvector** (`pgvector/pgvector:pg16`) — bound to `127.0.0.1:5432` only
  - Database: `raglab`
  - User: `postgres`
  - Password: `postgres` (local dev only)
  - Extensions: `vector`, `pg_trgm`, `uuid-ossp`

## Usage

```bash
# Start infrastructure
docker compose -f infra/local/docker-compose.yml up -d

# Stop infrastructure
docker compose -f infra/local/docker-compose.yml down

# View logs
docker compose -f infra/local/docker-compose.yml logs -f

# Reset database (removes all data)
docker compose -f infra/local/docker-compose.yml down -v
```

## Connection

From the API (running locally):
```
postgresql+psycopg://postgres:postgres@127.0.0.1:5432/raglab
```

From inside Docker containers (if needed):
```
postgresql+psycopg://postgres:postgres@postgres:5432/raglab
```

## Health Check

The postgres service includes a healthcheck using `pg_isready`. The API's `/api/v1/health/detailed` endpoint verifies database connectivity and pgvector availability.