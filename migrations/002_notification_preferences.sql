-- Apply once to an existing PostgreSQL database before starting the updated app.
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS notification_preferences JSON NOT NULL DEFAULT '{}'::json;
