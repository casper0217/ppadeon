-- The API validates the brief owner and locks the post before checking for bids.
-- The author, request key and existing applications stay immutable through this grant.
GRANT UPDATE (deadline, brief) ON ppadeon.shoot_posts TO ppadeon_api;
