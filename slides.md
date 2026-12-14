---
theme: default
title: Apache Gravitino for data agents
layout: default
class: bookend cover-art
colorSchema: light
fonts:
  provider: none
---

<div class="event">AI Builders SKG</div>

# <span class="project-name">Apache Gravitino</span> for data agents

A sales assistant knows the names of two columns. How does it find out what they mean?

<!--
Use the README to start and register the local catalog. Open the catalog, `schema.sql`, and a terminal. Check that the checkout comment matches the source file. To run the slides, use Node.js 22.22+, run `npm ci` and `npm run dev`, then press **P** for presenter view.

On a stack published on port 8091, prefix the register and inspect commands with `GRAVITINO_URL=http://localhost:8091`. The live demo discovers its port automatically.

The 90-minute plan opens with the join question (0–10) and the lookup, agent decision, and replay (10–30). The proposed fileset, tagging, and MCP demos still need building. Their slots cover discovering billing’s mapping export (30–47), identifying the reviewed version (47–60), and finding both assets through an MCP client (60–70). Allow 70–78 for the audit comparison, 78–84 for the authenticated access demo, 84–87 for catalog discovery and the Trino join, and 87–90 for questions. Run the access demo once before the session to download its images.
-->

---
class: schema-slide
---

# Two example tables in PostgreSQL

<div class="schema-pair">

```sql
CREATE TABLE sales.transactions (
  transaction_id bigint PRIMARY KEY,
  product_id     bigint NOT NULL,
  customer_id    bigint NOT NULL,
  quantity       integer NOT NULL,
  total_amount   numeric(12,2) NOT NULL,
  currency_code  char(3) NOT NULL,
  sold_at        timestamptz NOT NULL
);
```

```sql
CREATE TABLE sales.accounts (
  account_id     bigint PRIMARY KEY,
  account_number text NOT NULL UNIQUE,
  legal_name     text NOT NULL,
  billing_email  text,
  terms_days     smallint DEFAULT 30,
  opened_at      timestamptz NOT NULL,
  closed_at      timestamptz
);
```

</div>

<p class="question">Which columns might link a sale to its billing account?</p>

<!--
These illustrative schemas describe a product sale and a billing account. The live demo uses a smaller set of columns with the same identifiers. Give the room a moment to pick a pair of columns. Carry `transactions.customer_id` and `accounts.account_id` forward as candidates for the vote on the next slide.
-->

---
class: join-slide
---

# Would you approve this join?

The assistant needs the billing account for a sale. Suppose both IDs are 42.

<div class="id-pair">
  <div class="id-ticket checkout"><code>transactions.customer_id</code><div><strong>42</strong><span>bigint</span></div></div>
  <div class="unknown-link"><span>?</span></div>
  <div class="id-ticket billing"><code>accounts.account_id</code><div><strong>42</strong><span>bigint</span></div></div>
</div>

```sql
ON transactions.customer_id = accounts.account_id
```

<p class="question">What tells us those two records belong together?</p>

<!--
The number 42 is an illustration. The workshop tables are empty. Take a vote before revealing the comments. A database can compare the values. We still need evidence about the business relationship. Ask whether giving the model every table definition would settle it.
-->

---
class: research-slide
---

# What if the whole schema fits in the prompt?

<div class="research">
  <figure>
    <img src="/document-attention.png" alt="Two curves of average attention weight across 20 document positions. Both are higher at the ends and lower in the middle." />
    <figcaption>Middle documents received less attention, even after shuffling. <a href="https://aclanthology.org/2024.findings-acl.890/">Hsieh et al., Fig. 4</a> (cropped).</figcaption>
  </figure>
  <div class="result">
    <div class="label">Answer accuracy in a separate study</div>
    <div class="measure"><strong>75.8%</strong> <span>answer passage first</span></div>
    <div class="measure"><strong>53.8%</strong> <span>answer passage tenth</span></div>
    <div class="reference">GPT-3.5-Turbo · 20 documents<br><a href="https://arxiv.org/html/2307.03172v3#A7.SS2">Liu et al., Appendix G.2</a></div>
  </div>
</div>

<!--
Start with the graph. Read the axes. Hsieh et al. examined cases the model got wrong with the relevant document tenth. The curves show mean attention across heads and layers before and after shuffling. Then point to the separate question-answering experiment. The passage containing the answer was present in both positions, yet accuracy changed. These experiments motivate trying a targeted lookup. They do not measure Gravitino or predict the accuracy of today's model.

Ask, “What if the agent could look up the two definitions just when it needs them?”
-->

---
class: architecture-slide
---

# Where does Gravitino sit in the application?

<div class="layer-map">
  <section>
    <span class="layer-icon i-ph-terminal-window" aria-hidden="true"></span>
    <div><div class="small-label">Application</div><h2>Sales assistant</h2></div>
    <p>The model asks its Python tool for two table definitions.</p>
  </section>
  <div class="layer-link"><span aria-hidden="true">↓</span> REST table lookup</div>
  <section class="catalog-layer">
    <img class="layer-mark" src="/gravitino/logo.svg" alt="" />
    <div>
      <div class="small-label">Metadata &amp; governance</div>
      <h2>Apache Gravitino</h2>
      <p>Returns definitions and logs lookups.</p>
    </div>
  </section>
  <div class="layer-link"><span aria-hidden="true">↓</span> PostgreSQL JDBC connector</div>
  <section class="source-layer">
    <span class="layer-icon i-ph-database" aria-hidden="true"></span>
    <div><div class="small-label">Data source</div><h2>PostgreSQL</h2></div>
    <p>Stores column comments and executes direct SQL queries.</p>
  </section>
  <aside>
    <div class="identity-heading">
      <span class="layer-icon i-ph-key" aria-hidden="true"></span>
      <div><div class="small-label">Access demo</div><h2>Keycloak</h2></div>
    </div>
    <p>Issues signed tokens. Gravitino verifies them and checks table grants.</p>
  </aside>
</div>

<!--
Trace a single question down the stack. The model requests a lookup, the Python tool calls the catalog, and the JDBC connector reads the definitions from PostgreSQL. Follow the comments back up to the model. The assistant uses them to assess the proposed join without querying any sales rows.

Point to Keycloak when introducing the separate access demo. Its Python client makes the catalog calls as sales-agent or workshop-admin. Gravitino verifies tokens with Keycloak’s public signing keys and enforces the catalog grants. A client that connects directly to PostgreSQL for SQL uses PostgreSQL’s own permissions.

Open the prepared catalog and follow the transactions lookup on the next slide.
-->

---
class: catalog-slide
---

# How Gravitino exposes a column definition

Apache Gravitino is a federated metadata catalog. Its connectors expose source metadata through a common API.

<div class="flow">
  <section><div class="flow-icon database" aria-hidden="true"><i></i><i></i><i></i></div><h2>PostgreSQL</h2><p>Checkout writes the definition on the source column.</p></section>
  <section><img class="catalog-mark" src="/gravitino/logo.svg" alt="" /><h2>Gravitino</h2><p>The table endpoint returns the column name, type, and comment.</p></section>
  <section><div class="flow-icon terminal" aria-hidden="true"><i>›_</i></div><h2>Sales assistant</h2><p>Its tool requests the two tables involved in this join.</p></section>
</div>

<div class="route">Catalog path <code>meetup → commerce → sales → transactions</code></div>

<!--
In the UI, open transactions and read customer_id. Show the identical sentence in schema.sql. Then open accounts and find account_id. Once the room has seen the comment, explain that meetup is the metalake, commerce is the registered PostgreSQL catalog, and sales is the schema. Another application can reuse the table URL. The source-specific metadata queries live in the connector.
[Apache Gravitino overview](https://gravitino.apache.org/docs/1.2.0/)
-->

---
class: definitions-slide
---

# What do the two definitions actually say?

<div class="evidence">
  <section><code>transactions.customer_id</code><blockquote>“Customer identifier issued by the checkout service.”</blockquote></section>
  <section><code>accounts.account_id</code><blockquote>“Billing account identifier issued by the ledger.”</blockquote></section>
</div>

```sh
workshop inspect
```

<!--
Run inspect. Locate both comments in the returned column metadata. Point to the request URL and retrieval time. The inspect command and the agent tool call the same function, inspect_tables(). Gravitino returns the columns. Our application chooses which tables to request and timestamps the lookup.
-->

---
class: decision-slide
---

# The agent’s decision on the join

```sh
workshop demo
```

<div class="quote-label">From the recorded rehearsal</div>
<blockquote class="decision">“Based on this evidence, joining <code>transactions.customer_id</code> to <code>accounts.account_id</code> is not supported …”</blockquote>

Which part of the tool result would you cite in a review?

<!--
Run the demo on the registered Compose stack. Point out the two server audit entries, then the live answer. Keep the printed trace path for the next slide. To show the recording quoted here, run `workshop replay examples/audit-review.json`. The audit excerpt later in the deck comes from this same run.

The comments identify two issuers. We would want a documented relationship or a mapping between the identifiers. If someone points to the different column names, ask whether differently named keys could still be related.
-->

---
class: history-slide
---

# What did the agent know when it answered?

<div class="route">Column <code>sales.transactions.customer_id</code></div>

<div class="evidence timeline">
  <section><div class="label">Saved tool result · before the edit</div><blockquote>“Customer identifier issued by the checkout service.”</blockquote></section>
  <section v-click><div class="label">Fresh catalog lookup · after the edit</div><blockquote>“Checkout customer ID. Billing account IDs use a separate namespace.”</blockquote></section>
</div>

<!--
Start with the saved result. Ask the room to predict what will appear in a fresh lookup after checkout clarifies its definition. On the local stack, open psql with `docker compose exec skg-source psql -U postgres`.

```sql
COMMENT ON COLUMN sales.transactions.customer_id IS
  'Checkout customer ID. Billing account IDs use a separate namespace.';
```

Leave psql with `\q` and run `workshop inspect`. Run `workshop replay` with the trace path printed by the demo, or use `examples/audit-review.json` for the recording. Advance once to reveal the fresh lookup. After the session, restore the original wording with the `COMMENT ON COLUMN` statement from `schema.sql`.

Ask, “Could we cite ‘separate namespace’ as evidence for the earlier decision?” That wording only became available after the edit. The live catalog answers a question about the source today. The saved tool message shows what the model received then.
-->

---
class: audit-slide
---

# Which table lookups reached Gravitino?

<div class="route">Catalog audit log <code>meetup.commerce.sales</code></div>

<table class="audit-events">
  <thead><tr><th>Table</th><th>Operation</th><th>Outcome</th></tr></thead>
  <tbody>
    <tr><td><code>transactions</code></td><td>LOAD_TABLE</td><td>SUCCESS</td></tr>
    <tr><td><code>accounts</code></td><td>LOAD_TABLE</td><td>SUCCESS</td></tr>
    <tr><td><code>missing_audit_demo</code></td><td>LOAD_TABLE</td><td>FAILURE</td></tr>
  </tbody>
</table>

The agent requested two definitions. A separate request for a missing table returned HTTP 404.

<!--
Allow about four minutes. The two successful reads appeared in the terminal during the agent demo. Ask the room what a missing table will leave in the log. Start following new audit events before sending the request.

```sh
workshop logs
```

In the browser, append `/api/metalakes/meetup/catalogs/commerce/schemas/sales/tables/missing_audit_demo` to the catalog’s base URL. Show the failed lookup in the terminal and leave the logs open for the access demo. The offline excerpt in `examples/catalog-audit.log` contains the three events shown on the slide.

Point out the timestamp, reported user, operation, full object name, and outcome. This local server records anonymous. Identifying a particular person or service requires an authenticated setup. The 404 was a deliberate presenter request made after the agent run.
-->

---
class: audit-review-slide
---

# Could we explain the answer from the audit log?

<div class="evidence">
  <section><div class="label">Gravitino’s audit log</div><blockquote>Which table did the catalog try to load, and did the lookup succeed?</blockquote></section>
  <section><div class="label">The agent’s saved exchange</div><blockquote>Which column comments reached the model, and what answer did it give?</blockquote></section>
</div>

Who could show us which user edited the comment directly in PostgreSQL?

<!--
Allow about four minutes. Project examples/catalog-audit.log beside the output of `workshop replay examples/audit-review.json`. Match the table names with the tool URLs and compare the times. The saved tool message contains the comments. The final assistant message contains the decision. These records share no unique request ID, so agreement on object and time alone cannot prove which caller made a read when several clients are active.

Return to the direct SQL edit. It went straight to PostgreSQL. To attribute that change, we would need database-side logging that was active at the time and identified the caller. Gravitino can show the subsequent metadata lookup. Ask the audience which records they would keep to investigate a disputed answer.
-->

---
class: access-slide
---

# Can the sales agent inspect the billing table?

Keycloak verifies `sales-agent`. Gravitino checks its role on each table lookup.

```sh
workshop access-demo
```

<table class="audit-events access-results">
  <thead><tr><th>Caller</th><th>Table definition</th><th>HTTP result</th></tr></thead>
  <tbody>
    <tr class="denied"><td>Without a token</td><td><code>sales.transactions</code></td><td>401 · credentials required</td></tr>
    <tr><td><code>sales-agent</code></td><td><code>sales.transactions</code></td><td>200 · allowed</td></tr>
    <tr class="denied"><td>Same token</td><td><code>sales.accounts</code></td><td>403 · forbidden</td></tr>
    <tr v-click class="allowed"><td>Same token after grant</td><td><code>sales.accounts</code></td><td>200 · allowed</td></tr>
  </tbody>
</table>

<!--
Run the command in the terminal. While the services start, ask which request needs an identity and which needs a permission. Keycloak issues short-lived tokens for two service accounts. Gravitino checks the signature, issuer, and audience and uses the signed client ID as the caller’s name.

The admin gives the sales-reader role USE_CATALOG on commerce, USE_SCHEMA on sales, and SELECT_TABLE on transactions. Ask what will happen if the admin grants SELECT_TABLE on accounts while the agent still holds the same token. Advance once to reveal the last row. Both successful responses contain the actual PostgreSQL column comments.

Show the HTTP 403 as evidence of the denial, then read the sales-agent identity on the successful LOAD_TABLE audit entries. The earlier 404 came from a missing table. The new grant allows the agent to inspect both definitions. Ask what evidence would justify joining their IDs. PostgreSQL checks the database role for direct SQL reads.

[Gravitino authentication](https://gravitino.apache.org/docs/1.2.0/security/how-to-authenticate/) · [Gravitino access control](https://gravitino.apache.org/docs/1.2.0/security/access-control/)
-->

---
class: federation-slide
---

# Find checkout metadata across four systems

<figure class="federation-map">
  <div class="federation-entry">
    <div class="federation-client">
      <div class="small-label">Sales assistant · example deployment</div>
      <p>“Completed checkouts fell yesterday. Where should I look?”</p>
    </div>
    <div class="federation-call">REST API<span aria-hidden="true">→</span></div>
    <div class="federation-hub">
      <img class="layer-mark" src="/gravitino/logo.svg" alt="" />
      <div><div class="small-label">One metalake</div><h2>Apache Gravitino</h2></div>
    </div>
  </div>
  <div class="federation-sources">
    <section class="postgres-source">
      <h3><span class="i-ph-database" aria-hidden="true"></span>PostgreSQL</h3>
      <code>sales.transactions</code><p>Customer ID definition</p>
    </section>
    <section class="iceberg-source">
      <h3><span class="i-ph-stack" aria-hidden="true"></span>Apache Iceberg</h3>
      <code>daily_checkouts</code><p>Daily table partitions</p>
    </section>
    <section>
      <h3><span class="i-ph-broadcast" aria-hidden="true"></span>Apache Kafka</h3>
      <code>checkout-failures</code><p>Topic partition count</p>
    </section>
    <section class="custom-source">
      <h3><span class="i-ph-pulse" aria-hidden="true"></span>InfluxDB</h3>
      <code>checkout_latency</code><p>Measurement fields</p>
      <div class="adapter-note">Custom adapter required</div>
    </section>
  </div>
  <figcaption><span class="i-ph-tag" aria-hidden="true"></span><span>The team tags assets <code>checkout</code>. One lookup lists matching tables and topics.</span></figcaption>
</figure>

<!--
Extend the PostgreSQL demo into a retail operations scenario. The historical Iceberg table gives the analyst a baseline. The Kafka topic identifies the failure stream. The InfluxDB measurement describes service latency. Ask which asset the audience would inspect first. The next slide adds a query engine to the PostgreSQL and Iceberg branches.

The PostgreSQL, Iceberg and Kafka branches use catalogs shipped with Gravitino 1.2.0. The dashed InfluxDB branch is a proposed integration. The platform team would write a catalog adapter to expose each measurement as a table and its fields as columns. The checkout_latency entry could then be tagged like the other table entries. [Gravitino 1.2.0 catalogs](https://gravitino.apache.org/docs/1.2.0/) · [InfluxDB measurements and fields](https://docs.influxdata.com/influxdb/v2/reference/key-concepts/data-elements/)

In this design, the checkout team attaches the same tag to the table entries and the Kafka topic. The assistant calls `GET /api/metalakes/meetup/tags/checkout/objects` to discover qualified names and object types, then loads the definition it needs. When the team adds a new asset, tagging it makes it discoverable by that same tool call. [Managing tags](https://gravitino.apache.org/docs/1.2.0/manage-tags-in-gravitino/) · [List objects for a tag](https://gravitino.apache.org/docs/1.2.0/api/rest/list-tag-objects/)
-->

---
class: trino-join-slide
---

# Join two catalogs with Gravitino and Trino

Trino reads both sources and runs the join.

<div class="query-inputs">
  <section>
    <h2><span class="i-ph-database" aria-hidden="true"></span>PostgreSQL catalog <code>commerce</code></h2>
    <p>Sale <strong>7001</strong> belongs to checkout customer <strong>42</strong>.</p>
  </section>
  <section>
    <h2><span class="i-ph-stack" aria-hidden="true"></span>Iceberg catalog <code>lake</code></h2>
    <p>Billing maps customer <strong>42</strong> to account <strong>9007</strong>.</p>
  </section>
</div>

```sql
SELECT s.transaction_id, m.billing_account_id
FROM commerce.sales.transactions AS s
JOIN lake.billing.customer_account_map AS m
  ON s.customer_id = m.checkout_customer_id;
```

<div v-click class="query-result"><span class="i-ph-table" aria-hidden="true"></span><strong>Example result</strong><span>Transaction <code>7001</code> → billing account <code>9007</code></span></div>

<!--
Return to the opening join question. In this example deployment, Billing publishes a reviewed Iceberg table with one current account mapping per checkout customer. Both customer columns carry the ID issued by Checkout. Billing supplies the corresponding ledger ID. Ask which billing account the sample sale reaches, then advance to reveal the result. An inner join returns only sales with a matching mapping.

The local workshop runs the PostgreSQL lookup. The Iceberg mapping table, Trino engine, and sample rows are part of the example deployment. Register `commerce` and `lake` in `meetup`, install the Gravitino connector for the deployed Trino version, and set `catalog.management=dynamic` on the coordinator. A Trino service on the workshop’s Compose network would use these settings in `etc/catalog/gravitino.properties`. [Connector installation](https://gravitino.apache.org/docs/1.2.0/trino-connector/installation/) · [Supported catalogs](https://gravitino.apache.org/docs/1.2.0/trino-connector/supported-catalog/)

```properties
connector.name=gravitino
gravitino.uri=http://skg-catalog:8090
gravitino.metalake=meetup
```

Connect a SQL client to the Trino coordinator. With the default single-metalake naming, use `SHOW CATALOGS` to find commerce and lake, then `DESCRIBE lake.billing.customer_account_map` to inspect the key. Submit the displayed SELECT to Trino. Gravitino supplies the catalog definitions. Trino reads the rows through the source connectors, executes the join, and returns the result to the client. [Gravitino Trino connector](https://gravitino.apache.org/docs/1.2.0/trino-connector/trino-connector/) · [Playground cross-catalog SQL example](https://gravitino.apache.org/docs/1.2.0/how-to-use-the-playground/#cross-catalog-queries)
-->

---
class: bookend last-art
---

# Which definition would you want in the trace?

Think of a field your own agent uses across two systems. If someone challenged its answer tomorrow, whose definition would you want to show them?

<!--
Open the floor for questions. For one example from the room, identify the owner who can document the field, the point at which the application should retrieve it, and the evidence a reviewer could inspect later.
-->
