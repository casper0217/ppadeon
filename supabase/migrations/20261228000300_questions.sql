-- 스튜디오 페이지의 문의. 기존 테이블은 바꾸지 않는다.
CREATE TABLE ppadeon.questions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    studio bigint NOT NULL REFERENCES ppadeon.users(id),
    brand bigint NOT NULL REFERENCES ppadeon.users(id),
    private smallint NOT NULL DEFAULT 0 CHECK (private IN (0,1)),
    body text NOT NULL, answer text, created text NOT NULL
);
CREATE INDEX questions_by_studio ON ppadeon.questions(studio,id);

REVOKE ALL ON ppadeon.questions FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON ppadeon.questions TO ppadeon_api;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ppadeon TO ppadeon_api;
