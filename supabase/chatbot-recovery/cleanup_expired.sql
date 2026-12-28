-- Run every minute on the checkpoint database using its scheduler.
DELETE FROM ppa_chat_checkpoint.answers WHERE expires_at <= clock_timestamp();
