-- Set explicitly on managed test accounts. Do not infer it from names or emails.
ALTER TABLE ppadeon.users ADD COLUMN IF NOT EXISTS is_qa smallint
    NOT NULL DEFAULT 0 CHECK (is_qa IN (0,1));
