-- Run as the migration owner, never as the FastAPI login.
-- Give ppadeon_api a password outside version control after applying this migration.
CREATE ROLE ppadeon_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
CREATE SCHEMA ppadeon;
REVOKE ALL ON SCHEMA ppadeon FROM PUBLIC;
GRANT USAGE ON SCHEMA ppadeon TO ppadeon_api;

CREATE TABLE ppadeon.users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text UNIQUE, name text NOT NULL,
    role text NOT NULL CHECK (role IN ('brand','studio','admin')),
    salt text, pw text, active smallint NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    profile jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE ppadeon.companies (
    uid bigint PRIMARY KEY REFERENCES ppadeon.users(id),
    name text NOT NULL, registration text, overseas smallint NOT NULL CHECK (overseas IN (0,1)),
    industry text NOT NULL, size text NOT NULL, referrer text
);
CREATE TABLE ppadeon.social_accounts (
    provider text, subject text, uid bigint NOT NULL REFERENCES ppadeon.users(id),
    PRIMARY KEY(provider,subject)
);
CREATE TABLE ppadeon.social_flows (
    token text PRIMARY KEY, provider text NOT NULL, state text, role text NOT NULL,
    subject text, expires double precision NOT NULL
);
CREATE TABLE ppadeon.sessions (
    token text PRIMARY KEY, uid bigint NOT NULL REFERENCES ppadeon.users(id),
    expires double precision NOT NULL
);
CREATE TABLE ppadeon.auth_attempts (client text NOT NULL, at double precision NOT NULL);
CREATE INDEX attempts_by_client ON ppadeon.auth_attempts(client,at);
CREATE INDEX sessions_by_user ON ppadeon.sessions(uid);
CREATE INDEX sessions_by_expiry ON ppadeon.sessions(expires);
CREATE TABLE ppadeon.jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand bigint NOT NULL REFERENCES ppadeon.users(id),
    studio bigint NOT NULL REFERENCES ppadeon.users(id), doc jsonb NOT NULL
);
CREATE INDEX jobs_by_brand ON ppadeon.jobs(brand,id);
CREATE INDEX jobs_by_studio ON ppadeon.jobs(studio,id);
-- job=0 identifies portfolio photos in the existing API.
CREATE TABLE ppadeon.photos (
    id text PRIMARY KEY, owner bigint NOT NULL REFERENCES ppadeon.users(id),
    job bigint NOT NULL CHECK (job >= 0), public smallint NOT NULL CHECK (public IN (0,1))
);
CREATE INDEX photos_by_owner ON ppadeon.photos(owner,job);
CREATE TABLE ppadeon.bookmarks (
    uid bigint REFERENCES ppadeon.users(id), studio bigint REFERENCES ppadeon.users(id),
    PRIMARY KEY(uid,studio)
);
CREATE TABLE ppadeon.logs (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, msg text NOT NULL);
CREATE TABLE ppadeon.inquiries (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company text NOT NULL, email text NOT NULL, message text NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON ALL TABLES IN SCHEMA ppadeon FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON ppadeon.users, ppadeon.jobs, ppadeon.photos TO ppadeon_api;
GRANT SELECT, INSERT ON ppadeon.companies, ppadeon.inquiries, ppadeon.logs, ppadeon.social_accounts TO ppadeon_api;
GRANT SELECT, INSERT, DELETE ON ppadeon.sessions, ppadeon.social_flows, ppadeon.auth_attempts, ppadeon.bookmarks TO ppadeon_api;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ppadeon TO ppadeon_api;
