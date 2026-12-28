-- Run on the dedicated checkpoint database as its schema owner.
-- Grant the limited application login USAGE on the schema and
-- SELECT, INSERT, UPDATE, DELETE on answers after provisioning it.
BEGIN;
CREATE SCHEMA ppa_chat_checkpoint;
REVOKE ALL ON SCHEMA ppa_chat_checkpoint FROM PUBLIC;
CREATE TABLE ppa_chat_checkpoint.answers (
    brand_id bigint NOT NULL,
    request_id uuid NOT NULL,
    question_digest text NOT NULL,
    response jsonb NOT NULL,
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (brand_id, request_id)
);
CREATE INDEX answer_checkpoint_expiration ON ppa_chat_checkpoint.answers (expires_at);
REVOKE ALL ON TABLE ppa_chat_checkpoint.answers FROM PUBLIC;
COMMIT;
