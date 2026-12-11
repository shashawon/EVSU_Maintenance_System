-- Apply once to an existing PostgreSQL database before starting the updated app.
ALTER TABLE notifications
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS request_id INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_notifications_request_id'
          AND conrelid = 'notifications'::regclass
    ) THEN
        ALTER TABLE notifications
            ADD CONSTRAINT fk_notifications_request_id
            FOREIGN KEY (request_id)
            REFERENCES maintenance_requests(id)
            ON DELETE SET NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_notifications_request_id
    ON notifications(request_id);
