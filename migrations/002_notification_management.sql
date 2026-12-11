-- Apply once to an existing PostgreSQL database before starting the updated app.
-- request_id links notifications to requests and is deleted with the request.
ALTER TABLE notifications
    ADD COLUMN IF NOT EXISTS request_id INTEGER,
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;

DO $$
DECLARE
    notification_fk RECORD;
BEGIN
    FOR notification_fk IN
        SELECT conname, confdeltype
        FROM pg_constraint
        WHERE conrelid = 'notifications'::regclass
          AND confrelid = 'maintenance_requests'::regclass
          AND contype = 'f'
    LOOP
        IF notification_fk.confdeltype <> 'c' THEN
            EXECUTE format(
                'ALTER TABLE notifications DROP CONSTRAINT %I',
                notification_fk.conname
            );
        END IF;
    END LOOP;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'notifications'::regclass
          AND confrelid = 'maintenance_requests'::regclass
          AND contype = 'f'
          AND confdeltype = 'c'
    ) THEN
        ALTER TABLE notifications
            ADD CONSTRAINT fk_notifications_request_id
            FOREIGN KEY (request_id) REFERENCES maintenance_requests(id)
            ON DELETE CASCADE;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_notifications_request_id
    ON notifications(request_id);
