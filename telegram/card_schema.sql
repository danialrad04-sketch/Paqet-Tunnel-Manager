CREATE TABLE IF NOT EXISTS card_payments (
    id text PRIMARY KEY, source text UNIQUE NOT NULL, token_hash text UNIQUE NOT NULL,
    buyer bigint NOT NULL REFERENCES accounts, node text NOT NULL, code text NOT NULL REFERENCES plans,
    version integer NOT NULL, days integer NOT NULL, gib integer NOT NULL, amount bigint NOT NULL,
    destination text NOT NULL, state text NOT NULL DEFAULT 'waiting'
        CHECK (state IN ('waiting','scanning','review','approved','rejected')),
    image bytea, digest text UNIQUE, details jsonb, bank_ref text UNIQUE,
    created timestamptz NOT NULL DEFAULT now(), expires timestamptz NOT NULL DEFAULT now()+interval '24 hours',
    decided timestamptz, decided_by bigint
);
