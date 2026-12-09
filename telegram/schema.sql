CREATE TABLE IF NOT EXISTS bot_state (
    name text PRIMARY KEY, value bigint NOT NULL, changed timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS accounts (
    uid bigint PRIMARY KEY CHECK (uid > 0), reseller boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS plans (
    code text PRIMARY KEY, days integer NOT NULL CHECK (days BETWEEN 1 AND 366),
    gib integer NOT NULL CHECK (gib BETWEEN 1 AND 1024),
    retail integer NOT NULL CHECK (retail BETWEEN 1 AND 10000),
    wholesale integer NOT NULL CHECK (wholesale BETWEEN 1 AND retail),
    available boolean NOT NULL DEFAULT true, version integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS nodes (
    name text PRIMARY KEY, seen timestamptz NOT NULL, slots integer NOT NULL, summary text NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id text PRIMARY KEY, source text UNIQUE NOT NULL, buyer bigint NOT NULL REFERENCES accounts,
    holder bigint REFERENCES accounts, node text NOT NULL, code text NOT NULL REFERENCES plans,
    version integer NOT NULL, days integer NOT NULL, gib integer NOT NULL, price integer NOT NULL,
    channel text NOT NULL CHECK (channel IN ('XTR','unit')), reseller boolean NOT NULL, prepaid boolean NOT NULL DEFAULT false,
    state text NOT NULL CHECK (state IN ('invoice','checkout','credit','paid','active','refunding','revoke','refunded')),
    checkout_id text, charge text UNIQUE, claim text UNIQUE, created timestamptz NOT NULL DEFAULT now(),
    reserved_until timestamptz, retry timestamptz NOT NULL DEFAULT now(), attempts int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS order_buyer ON orders(buyer,created DESC);
CREATE INDEX IF NOT EXISTS order_holder ON orders(holder,created DESC);
CREATE TABLE IF NOT EXISTS receipts (
    charge text PRIMARY KEY, review_id bigserial UNIQUE, retry timestamptz NOT NULL DEFAULT now(), uid bigint NOT NULL, payload text NOT NULL, currency text NOT NULL,
    amount integer NOT NULL, status text NOT NULL, created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS units (
    ref text PRIMARY KEY, uid bigint NOT NULL REFERENCES accounts, code text NOT NULL REFERENCES plans,
    delta integer NOT NULL CHECK (delta <> 0), actor bigint NOT NULL, reason text NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS notices (
    id bigserial PRIMARY KEY, uid bigint NOT NULL, body text NOT NULL, retry timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS redemptions (
    source text PRIMARY KEY, order_id text UNIQUE NOT NULL REFERENCES orders
);
CREATE TABLE IF NOT EXISTS tickets (
    id bigserial PRIMARY KEY, uid bigint NOT NULL REFERENCES accounts, closed boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS ticket_messages (
    source text PRIMARY KEY, ticket bigint NOT NULL REFERENCES tickets, sender bigint NOT NULL,
    body text NOT NULL, created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS compose (
    uid bigint PRIMARY KEY REFERENCES accounts, ticket bigint
);
CREATE TABLE IF NOT EXISTS refund_events (
    charge text PRIMARY KEY, received timestamptz NOT NULL DEFAULT now()
);
