# Section 2: Sales Transaction Database

This section defines a PostgreSQL database for e-commerce member purchases.
The design supports members making multiple transactions, each transaction
containing one or more items.

## Database Design

The schema is normalized into four core tables:

- `members`: membership records from the Section 1 membership pipeline.
- `items`: product catalogue records for items listed on the e-commerce website.
- `sales_transactions`: one row per checkout event made by a member.
- `transaction_items`: one row per item type bought within a transaction.

This design separates transaction headers from transaction line items. A member can
make many purchases, and each purchase can contain one or more products without
storing item lists as comma-separated text. This makes the database easier to
query for member spending, item popularity, manufacturer performance, basket
size, and time-based sales trends.

The `items.category` field supports business-level analysis such as revenue by
product category and frequently purchased categories.

The seeded `members` table uses the first 50 successful application records from
the latest Section 1 successful output partition. The CSV is loaded by
`seed_data.sh` during database initialization.

`transaction_items` stores `unit_price` and `unit_weight_kg` as transaction-time
snapshots. This preserves historical reporting if the current item cost or weight
changes later.

Transaction totals are exposed through the `transaction_totals` view instead of
being stored directly. This gives analysts transaction-level total price and
total weight while keeping the values consistent with the transaction line items.

## Entity Relationship Diagram

![Section 2 sales transaction ERD](docs/images/erd_diagram.png)

The editable Mermaid source is kept at:

```bash
section-2/docs/erd.mmd
```

## Run PostgreSQL Locally

From the repository root, the simplest way to rebuild the database, start it,
check the seed data, and run the analyst queries is:

```bash
make sales-db-test
```

Section 2 demo commands:

```bash
make sales-db-test    
make sales-db-stop      
```

The manual Docker commands below do the same setup step by step.

Build the image from the repository root:

```bash
docker build -f section-2/Dockerfile -t de-assessment-section-2-db .
```

The build context is the repository root so Docker can copy the Section 1
successful output folder into the database image:

```bash
section-1/output/successful/
```

During database initialization, `seed_data.sh` selects the latest
`datestr=YYYYMMDD/applications.csv` file from that folder.

Start the database:

```bash
docker run --name section-2-postgres \
  -p 5432:5432 \
  -d de-assessment-section-2-db
```

Connect with `psql`:

```bash
docker exec -it section-2-postgres psql -U ecommerce_user -d ecommerce_sales
```

The database initializes from the SQL files in:

```bash
section-2/sql/
```

## SQL Folder

The `sql` folder is split by purpose so the database setup is easier to read:

```text
section-2/sql/
├── ddl-tables/
│   └── ecommerce_sales_schema.sql
├── seed_data.sh
└── analyst_queries.sql
```

`ddl-tables/ecommerce_sales_schema.sql` contains the Data Definition Language statement for the database structure:

- `members`
- `items`
- `sales_transactions`
- `transaction_items`
- `transaction_totals` view

`seed_data.sh` inserts all seed data in one place. It finds the latest Section 1
successful output partition, loads its `applications.csv`, inserts the first 50
successful members, inserts the sample product catalogue, and creates sample
transactions with item-level rows.

`analyst_queries.sql` contains the analyst queries. It does not create or insert
data; it reads from the tables to answer questions such as top spending members
and most frequently bought items.

The intended setup order is:

```text
1. Create tables and views
2. Insert members from Section 1 successful output
3. Insert sample items
4. Insert transactions and transaction items
5. Run analyst queries
```

## Analyst Queries

The required analyst queries are in:

```bash
section-2/sql/analyst_queries.sql
```

They answer:

- Top 10 members by spending.
- Top 3 most frequently bought items.

Run them with:

```bash
docker exec -i section-2-postgres \
  psql -U ecommerce_user -d ecommerce_sales < section-2/sql/analyst_queries.sql
```

## Smoke Test

After starting the container, confirm that the database initialized correctly:

```bash
docker logs section-2-postgres
```

Look for a message similar to:

```text
database system is ready to accept connections
```

Check that the expected tables exist:

```bash
docker exec -it section-2-postgres \
  psql -U ecommerce_user -d ecommerce_sales -c "\dt"
```

Check that the seed data loaded:

```bash
docker exec -it section-2-postgres \
  psql -U ecommerce_user -d ecommerce_sales \
  -c "SELECT COUNT(*) AS member_count FROM members;"
```

```bash
docker exec -it section-2-postgres \
  psql -U ecommerce_user -d ecommerce_sales \
  -c "SELECT COUNT(*) AS transaction_count FROM sales_transactions;"
```

Then run the analyst queries:

```bash
docker exec -i section-2-postgres \
  psql -U ecommerce_user -d ecommerce_sales < section-2/sql/analyst_queries.sql
```

## Reset Local Database

PostgreSQL initialization scripts only run when the container data directory is
empty. To rebuild from scratch:

```bash
docker rm -f section-2-postgres
docker build -f section-2/Dockerfile -t de-assessment-section-2-db .
docker run --name section-2-postgres \
  -p 5432:5432 \
  -d de-assessment-section-2-db
```
