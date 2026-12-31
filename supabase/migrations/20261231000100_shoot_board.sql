-- A brief is not a project. Only selection creates a job, in the same transaction.
CREATE TABLE ppadeon.shoot_posts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand bigint NOT NULL REFERENCES ppadeon.users(id),
    request_key text NOT NULL,
    deadline text NOT NULL,
    brief jsonb NOT NULL,
    job_id bigint UNIQUE REFERENCES ppadeon.jobs(id),
    cancelled smallint NOT NULL DEFAULT 0 CHECK (cancelled IN (0,1)),
    CHECK (job_id IS NULL OR cancelled=0),
    UNIQUE(brand, request_key)
);
CREATE INDEX open_shoot_posts ON ppadeon.shoot_posts(deadline, id)
    WHERE job_id IS NULL AND cancelled=0;
CREATE TABLE ppadeon.shoot_bids (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES ppadeon.shoot_posts(id),
    studio bigint NOT NULL REFERENCES ppadeon.users(id),
    proposal jsonb NOT NULL,
    UNIQUE(post_id,studio)
);
CREATE INDEX bids_by_studio ON ppadeon.shoot_bids(studio,post_id);
ALTER TABLE ppadeon.shoot_posts ENABLE ROW LEVEL SECURITY;
ALTER TABLE ppadeon.shoot_bids ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ppadeon.shoot_posts, ppadeon.shoot_bids FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE(job_id,cancelled) ON ppadeon.shoot_posts TO ppadeon_api;
GRANT SELECT, INSERT, DELETE ON ppadeon.shoot_bids TO ppadeon_api;
GRANT USAGE ON SEQUENCE ppadeon.shoot_posts_id_seq, ppadeon.shoot_bids_id_seq TO ppadeon_api;
CREATE POLICY board_api ON ppadeon.shoot_posts TO ppadeon_api USING (true) WITH CHECK (true);
CREATE POLICY bids_api ON ppadeon.shoot_bids TO ppadeon_api USING (true) WITH CHECK (true);
