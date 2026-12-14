CREATE SCHEMA sales;
CREATE TABLE sales.transactions (
    transaction_id bigint PRIMARY KEY,
    product_id bigint,
    customer_id bigint
);
CREATE TABLE sales.accounts (account_id bigint PRIMARY KEY);
COMMENT ON COLUMN sales.transactions.customer_id IS
    'Customer identifier issued by the checkout service.';
COMMENT ON COLUMN sales.accounts.account_id IS
    'Billing account identifier issued by the ledger.';
