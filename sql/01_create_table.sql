-- Table for the Hillstrom MineThatData e-mail experiment (64,000 customers).
-- Rerunning the loader drops and rebuilds it, so the result is always the same.
-- CASCADE also drops any views built on this table; the Phase 3 script
-- recreates them.

DROP TABLE IF EXISTS hillstrom CASCADE;

CREATE TABLE hillstrom (
    customer_id      INTEGER PRIMARY KEY,   -- CSV row order, 1 to 64,000
    recency          SMALLINT      NOT NULL, -- months since last purchase
    history_segment  TEXT          NOT NULL, -- spend band last year, e.g. '1) $0 - $100'
    history          NUMERIC(10,2) NOT NULL, -- actual dollars spent last year
    mens             SMALLINT      NOT NULL CHECK (mens IN (0, 1)),   -- bought men's items last year
    womens           SMALLINT      NOT NULL CHECK (womens IN (0, 1)), -- bought women's items last year
    zip_code         TEXT          NOT NULL, -- Urban / Surburban / Rural (typo is in the original data, kept as-is)
    newbie           SMALLINT      NOT NULL CHECK (newbie IN (0, 1)), -- new customer in last 12 months
    channel          TEXT          NOT NULL, -- Phone / Web / Multichannel
    segment          TEXT          NOT NULL  -- the randomly assigned group
        CHECK (segment IN ('Mens E-Mail', 'Womens E-Mail', 'No E-Mail')),
    visit            SMALLINT      NOT NULL CHECK (visit IN (0, 1)),      -- visited site in 2 weeks
    conversion       SMALLINT      NOT NULL CHECK (conversion IN (0, 1)), -- purchased in 2 weeks
    spend            NUMERIC(10,2) NOT NULL CHECK (spend >= 0)            -- dollars spent in 2 weeks
);
