# Apache Gravitino for data agents

Can a sales assistant join a checkout customer ID to a billing account ID? Inspect both PostgreSQL definitions through Gravitino. [View the slides](#view-the-slides) · [Replay the demo offline](#replay-offline)

## Explore the catalog

With Docker running, open a terminal in the folder containing `workshop.py`. You’ll need Python 3.9+ and Docker Compose with `--wait` support. For standalone Compose, use `docker-compose`.

```sh
docker compose up -d --wait
python3 workshop.py register
python3 workshop.py inspect
```

Under `meetup → commerce → sales`, compare the comments on `transactions.customer_id` and `accounts.account_id`. Who issues each ID? [Open the local Gravitino catalog](http://localhost:8090)

## Watch Gravitino logs live

Open a second terminal in the workshop folder before either demo.

```sh
python3 workshop.py logs
```

Leave it open across runs. It shows audit events from the main catalog and each temporary access-demo catalog, labeled by Compose project. Use `python3 workshop.py logs --server` to include server messages. Press `Ctrl+C` to stop watching.

## Run the agent live

Save your OpenRouter API key on a single line in `.openrouter-token` beside `workshop.py`. Run the agent in your first terminal.

```sh
python3 workshop.py demo
```

Look for `LOAD_TABLE` events for `sales.transactions` and `sales.accounts` in the log terminal. The first terminal shows the agent’s answer and a trace path you can replay with `python3 workshop.py replay "TRACE_PATH"`.

<details>
<summary>Try the definition change on your own catalog</summary>

Open PostgreSQL with `docker compose exec skg-source psql -U postgres`. Paste this edit.

```sql
COMMENT ON COLUMN sales.transactions.customer_id IS
  'Checkout customer ID. Billing account IDs use a separate namespace.';
```

Exit with `\q` and rerun `python3 workshop.py inspect`. Compare the new comment with the original in your trace. You can restore the original comment from [schema.sql](schema.sql).

</details>

When you finish with the local catalog, run `docker compose stop`.

## Try an access grant

Keep `python3 workshop.py logs` running in the second terminal. In the first, run the access demo.

```sh
python3 workshop.py access-demo
```

The demo terminal shows HTTP `403` on `sales.accounts`, then `200` with the same token after the grant. In the log terminal, look for `GRANT_PRIVILEGES` from `workshop-admin`, followed by a successful `LOAD_TABLE` on `sales.accounts` from `sales-agent`.

## How the demos connect

```mermaid
flowchart TD
    accTitle: How the workshop demos read PostgreSQL metadata
    accDescr: The sales assistant calls OpenRouter and uses Gravitino for table lookups. The access demo obtains signed tokens from Keycloak. Gravitino verifies the tokens, checks table grants, and reads PostgreSQL column metadata through JDBC.
    app["Sales assistant<br/>(live demo)"]:::application <-->|Tool call and result| model["OpenRouter model"]:::application
    app -->|REST table lookups| catalog["Apache Gravitino"]:::metadata
    cli["Access demo<br/>Workshop CLI"]:::application -->|Lookups with agent token<br/>Grants with admin token| catalog
    cli <-->|Request and receive<br/>signed tokens| keycloak["Keycloak"]:::identity
    catalog -.->|Fetch public signing keys| keycloak
    catalog -->|Read column metadata<br/>via JDBC| db[("PostgreSQL")]:::source
    classDef application fill:#e7f0ee,stroke:#638889,color:#203f46
    classDef metadata fill:#275b6c,stroke:#204957,color:#fff
    classDef identity fill:#e8f0fe,stroke:#577e9a,color:#24485a
    classDef source fill:#f3ebe3,stroke:#9a6b53,color:#573b2f
```

## Replay offline

With just Python and the workshop files, you can replay a recorded run.

```sh
python3 workshop.py replay examples/audit-review.json
```

Read the two column comments in the `[tool]` message and the decision in the final `[assistant]` message. Match the table names to the [recorded catalog audit log](examples/catalog-audit.log).

## View the slides

With Node.js 22.22 or later, run these commands in the workshop folder.

```sh
npm ci
npm run dev
```

[Open the local presentation](http://localhost:3030/)
