CREATE TABLE members (
    membership_id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    date_of_birth DATE,
    mobile_no TEXT
);

CREATE TABLE items (
    item_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_name TEXT NOT NULL,
    manufacturer_name TEXT NOT NULL,
    category TEXT NOT NULL,
    cost NUMERIC(12, 2) NOT NULL CHECK (cost >= 0),
    weight_kg NUMERIC(10, 3) NOT NULL CHECK (weight_kg >= 0),
    UNIQUE (item_name, manufacturer_name)
);

CREATE TABLE sales_transactions (
    transaction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    membership_id TEXT NOT NULL REFERENCES members (membership_id),
    transaction_ts TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transaction_items (
    transaction_id BIGINT NOT NULL REFERENCES sales_transactions (transaction_id) ON DELETE CASCADE,
    item_id BIGINT NOT NULL REFERENCES items (item_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0),
    unit_weight_kg NUMERIC(10, 3) NOT NULL CHECK (unit_weight_kg >= 0),
    PRIMARY KEY (transaction_id, item_id)
);

CREATE INDEX idx_sales_transactions_membership_id
    ON sales_transactions (membership_id);

CREATE INDEX idx_sales_transactions_transaction_ts
    ON sales_transactions (transaction_ts);

CREATE INDEX idx_transaction_items_item_id
    ON transaction_items (item_id);

CREATE VIEW transaction_totals AS
SELECT
    st.transaction_id,
    st.membership_id,
    st.transaction_ts,
    SUM(ti.quantity) AS total_item_count,
    SUM(ti.quantity * ti.unit_price) AS total_items_price,
    SUM(ti.quantity * ti.unit_weight_kg) AS total_items_weight
FROM sales_transactions st
JOIN transaction_items ti
    ON ti.transaction_id = st.transaction_id
GROUP BY
    st.transaction_id,
    st.membership_id,
    st.transaction_ts;
