-- Apply after the existing ppadeon migration. Review against the deployment
-- schema before applying. The API role is private to the application server.
BEGIN;

CREATE TABLE ppadeon.chat_turns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand_id bigint NOT NULL REFERENCES ppadeon.users(id) ON DELETE CASCADE,
    request_id uuid,
    question text,
    response jsonb,
    created timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    UNIQUE (brand_id, request_id),
    CHECK ((deleted_at IS NULL AND question IS NOT NULL AND response IS NOT NULL)
        OR (deleted_at IS NOT NULL AND question IS NULL AND response IS NULL))
);

CREATE INDEX chat_turns_brand_id_id ON ppadeon.chat_turns (brand_id, id DESC);
ALTER TABLE ppadeon.chat_turns ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ppadeon.chat_turns FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON ppadeon.chat_turns TO ppadeon_api;
GRANT USAGE ON SEQUENCE ppadeon.chat_turns_id_seq TO ppadeon_api;
CREATE POLICY chat_turns_backend ON ppadeon.chat_turns
    FOR ALL TO ppadeon_api USING (true) WITH CHECK (true);

COMMIT;
