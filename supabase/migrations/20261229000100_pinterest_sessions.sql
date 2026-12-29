CREATE TABLE ppadeon.pinterest_sessions (
    session_token text PRIMARY KEY REFERENCES ppadeon.sessions(token) ON DELETE CASCADE,
    state text NOT NULL,
    expires double precision NOT NULL,
    access_token text
);

REVOKE ALL ON ppadeon.pinterest_sessions FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON ppadeon.pinterest_sessions TO ppadeon_api;
