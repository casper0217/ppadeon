-- Human correspondence stays separate from the AI assistant and the job version.
CREATE TABLE ppadeon.project_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint NOT NULL REFERENCES ppadeon.jobs(id) ON DELETE CASCADE,
    sender bigint NOT NULL REFERENCES ppadeon.users(id),
    request_id text NOT NULL,
    body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
    sent_at double precision NOT NULL,
    seen smallint NOT NULL DEFAULT 0 CHECK (seen IN (0, 1)),
    UNIQUE(job_id, sender, request_id)
);
CREATE INDEX messages_by_job ON ppadeon.project_messages(job_id, id);
CREATE INDEX unseen_by_job ON ppadeon.project_messages(job_id, sender) WHERE seen=0;
CREATE INDEX messages_by_sender ON ppadeon.project_messages(sender, sent_at);
ALTER TABLE ppadeon.project_messages ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ppadeon.project_messages FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE(seen) ON ppadeon.project_messages TO ppadeon_api;
GRANT USAGE ON SEQUENCE ppadeon.project_messages_id_seq TO ppadeon_api;
CREATE POLICY messages_api ON ppadeon.project_messages TO ppadeon_api
    USING (true) WITH CHECK (true);
