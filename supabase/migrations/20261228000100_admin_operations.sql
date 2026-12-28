-- Additive. Apply as migration owner in one transaction before upgrading the API.
SET LOCAL lock_timeout = '5s';
ALTER TABLE ppadeon.users
  ADD COLUMN IF NOT EXISTS joined_at double precision,
  ADD COLUMN IF NOT EXISTS login_at double precision,
  ADD COLUMN IF NOT EXISTS review_status text NOT NULL DEFAULT 'approved'
    CHECK (review_status IN ('approved','pending','returned')),
  ADD COLUMN IF NOT EXISTS review_reason text NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS review_version integer NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS ppadeon.preview_visibility (
  code text PRIMARY KEY, visible integer NOT NULL CHECK (visible IN (0,1))
);
REVOKE ALL ON ppadeon.preview_visibility FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON ppadeon.preview_visibility TO ppadeon_api;
