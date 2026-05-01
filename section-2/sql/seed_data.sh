set -e

SUCCESSFUL_OUTPUT_DIR="/docker-entrypoint-initdb.d/section-1-successful"
LATEST_CSV="$(
    find "$SUCCESSFUL_OUTPUT_DIR" -path "*/datestr=*/applications.csv" -type f \
        | sort \
        | tail -n 1
)"

if [ -z "$LATEST_CSV" ]; then
    echo "No Section 1 successful applications.csv file found in $SUCCESSFUL_OUTPUT_DIR" >&2
    exit 1
fi

CSV_HEADER="$(head -n 1 "$LATEST_CSV")"
if echo "$CSV_HEADER" | grep -q "above_18"; then
    COPY_COLUMNS="membership_id, first_name, last_name, email, date_of_birth, mobile_no, above_18, source_file"
else
    COPY_COLUMNS="membership_id, first_name, last_name, email, date_of_birth, mobile_no, source_file"
fi

echo "Loading members from latest Section 1 output: $LATEST_CSV"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE TEMP TABLE staged_members (
    membership_id TEXT,
    first_name TEXT,
    last_name TEXT,
    email TEXT,
    date_of_birth TEXT,
    mobile_no TEXT,
    above_18 TEXT,
    source_file TEXT
);

COPY staged_members ($COPY_COLUMNS)
FROM '$LATEST_CSV'
WITH (FORMAT csv, HEADER true);

INSERT INTO members (
    membership_id,
    first_name,
    last_name,
    email,
    date_of_birth,
    mobile_no
)
SELECT
    membership_id,
    first_name,
    last_name,
    email,
    TO_DATE(date_of_birth, 'YYYYMMDD'),
    mobile_no
FROM staged_members
ORDER BY membership_id
LIMIT 50;

INSERT INTO items (
    item_name,
    manufacturer_name,
    category,
    cost,
    weight_kg
) VALUES
    ('Wireless Mouse', 'LogiTech Works', 'Accessories', 29.90, 0.120),
    ('Mechanical Keyboard', 'KeyForge', 'Accessories', 119.00, 0.880),
    ('USB-C Cable', 'VoltLine', 'Cables', 12.50, 0.050),
    ('Laptop Stand', 'ErgoDesk', 'Office Equipment', 45.00, 1.100),
    ('Noise Cancelling Headphones', 'SoundPeak', 'Audio', 199.90, 0.260),
    ('Webcam', 'VisionCraft', 'Video', 79.00, 0.180),
    ('Portable Charger', 'PowerPod', 'Power', 39.90, 0.350),
    ('Smart Watch', 'PulseTech', 'Wearables', 159.00, 0.060),
    ('Desk Lamp', 'BrightNest', 'Office Equipment', 34.50, 0.740),
    ('Bluetooth Speaker', 'SoundPeak', 'Audio', 89.90, 0.620),
    ('Monitor Arm', 'ErgoDesk', 'Office Equipment', 75.00, 2.400),
    ('Tablet Sleeve', 'CarryWell', 'Accessories', 24.00, 0.210);

INSERT INTO sales_transactions (
    membership_id,
    transaction_ts
)
WITH numbered_members AS (
    SELECT
        membership_id,
        ROW_NUMBER() OVER (ORDER BY membership_id) AS member_no
    FROM members
),
member_count AS (
    SELECT COUNT(*) AS total_members
    FROM numbered_members
)
SELECT
    nm.membership_id,
    TIMESTAMPTZ '2026-05-01 00:00:00+00'
        + (transaction_no * INTERVAL '17 minutes') AS transaction_ts
FROM generate_series(1, 120) AS transaction_no
CROSS JOIN member_count mc
JOIN numbered_members nm
    ON nm.member_no = (((transaction_no - 1) % mc.total_members) + 1);

INSERT INTO transaction_items (
    transaction_id,
    item_id,
    quantity,
    unit_price,
    unit_weight_kg
)
SELECT
    st.transaction_id,
    i.item_id,
    ((st.transaction_id + line_no) % 3 + 1)::INTEGER AS quantity,
    i.cost AS unit_price,
    i.weight_kg AS unit_weight_kg
FROM sales_transactions st
CROSS JOIN generate_series(1, 3) AS line_no
JOIN items i
    ON i.item_id = ((st.transaction_id + line_no - 2) % 12) + 1
WHERE line_no <= ((st.transaction_id % 3) + 1);
SQL
