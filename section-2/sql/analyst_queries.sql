-- Q1: Which are the top 10 members by spending?
SELECT
    m.membership_id,
    m.first_name,
    m.last_name,
    COUNT(DISTINCT st.transaction_id) AS total_transactions,
    SUM(ti.quantity) AS total_items_bought,
    SUM(ti.quantity * ti.unit_price) AS total_spent
FROM members m
JOIN sales_transactions st ON st.membership_id = m.membership_id
JOIN transaction_items ti ON ti.transaction_id = st.transaction_id
GROUP BY m.membership_id, m.first_name, m.last_name
ORDER BY total_spent DESC
LIMIT 10;

-- Q2: Which are the top 3 items that are frequently bought by members?
SELECT
    i.item_id,
    i.item_name,
    i.manufacturer_name,
    SUM(ti.quantity) AS total_quantity_bought,
    COUNT(DISTINCT ti.transaction_id) AS transaction_count
FROM items i
JOIN transaction_items ti ON ti.item_id = i.item_id
GROUP BY i.item_id, i.item_name, i.manufacturer_name
ORDER BY total_quantity_bought DESC
LIMIT 3;

