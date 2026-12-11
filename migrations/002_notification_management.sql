-- Apply once to an existing PostgreSQL database before starting the updated app.
-- request_id links notifications to their originating request for direct navigation
-- and protects notifications for active work from being cleared.
ALTER TABLE notifications
    ADD COLUMN IF NOT EXISTS request_id INTEGER,
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_notifications_request_id'
    ) THEN
        ALTER TABLE notifications
            ADD CONSTRAINT fk_notifications_request_id
            FOREIGN KEY (request_id) REFERENCES maintenance_requests(id)
            ON DELETE SET NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_notifications_request_id
    ON notifications(request_id);
