BEGIN;

CREATE TABLE IF NOT EXISTS ppadeon.support_request_receipts (
    brand_id bigint NOT NULL,
    request_id uuid NOT NULL,
    payload_digest text NOT NULL,
    PRIMARY KEY (brand_id, request_id)
);

REVOKE ALL ON ppadeon.support_request_receipts FROM PUBLIC;
GRANT SELECT, INSERT ON ppadeon.support_request_receipts TO ppadeon_api;

COMMIT;
