-- Apply once to an existing PostgreSQL database before starting the updated app.
-- Existing text-based location and department values are intentionally preserved;
-- ambiguous legacy values are not automatically mapped.

CREATE TABLE IF NOT EXISTS departments (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS campus_locations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(180) NOT NULL,
    building_name VARCHAR(180),
    description TEXT,
    department_id INTEGER REFERENCES departments(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE student_profiles
    ADD COLUMN IF NOT EXISTS academic_department_id INTEGER,
    ADD COLUMN IF NOT EXISTS department_confirmed_at TIMESTAMPTZ;

ALTER TABLE department_secretary_profiles
    ADD COLUMN IF NOT EXISTS department_id INTEGER,
    ADD COLUMN IF NOT EXISTS assignment_status VARCHAR(20) NOT NULL DEFAULT 'unassigned',
    ADD COLUMN IF NOT EXISTS assigned_at TIMESTAMPTZ;

ALTER TABLE maintenance_requests
    ADD COLUMN IF NOT EXISTS location_id INTEGER,
    ADD COLUMN IF NOT EXISTS responsible_department_id INTEGER,
    ADD COLUMN IF NOT EXISTS assigned_department_secretary_id INTEGER,
    ADD COLUMN IF NOT EXISTS custom_location_description TEXT;

ALTER TABLE request_status_history
    ADD COLUMN IF NOT EXISTS action VARCHAR(80),
    ADD COLUMN IF NOT EXISTS previous_department_id INTEGER,
    ADD COLUMN IF NOT EXISTS new_department_id INTEGER,
    ADD COLUMN IF NOT EXISTS previous_secretary_id INTEGER,
    ADD COLUMN IF NOT EXISTS new_secretary_id INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_student_profiles_academic_department') THEN
        ALTER TABLE student_profiles ADD CONSTRAINT fk_student_profiles_academic_department
            FOREIGN KEY (academic_department_id) REFERENCES departments(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_department_secretary_profiles_department') THEN
        ALTER TABLE department_secretary_profiles ADD CONSTRAINT fk_department_secretary_profiles_department
            FOREIGN KEY (department_id) REFERENCES departments(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_maintenance_requests_location') THEN
        ALTER TABLE maintenance_requests ADD CONSTRAINT fk_maintenance_requests_location
            FOREIGN KEY (location_id) REFERENCES campus_locations(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_maintenance_requests_responsible_department') THEN
        ALTER TABLE maintenance_requests ADD CONSTRAINT fk_maintenance_requests_responsible_department
            FOREIGN KEY (responsible_department_id) REFERENCES departments(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_maintenance_requests_department_secretary') THEN
        ALTER TABLE maintenance_requests ADD CONSTRAINT fk_maintenance_requests_department_secretary
            FOREIGN KEY (assigned_department_secretary_id) REFERENCES department_secretary_profiles(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_request_history_previous_department') THEN
        ALTER TABLE request_status_history ADD CONSTRAINT fk_request_history_previous_department
            FOREIGN KEY (previous_department_id) REFERENCES departments(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_request_history_new_department') THEN
        ALTER TABLE request_status_history ADD CONSTRAINT fk_request_history_new_department
            FOREIGN KEY (new_department_id) REFERENCES departments(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_request_history_previous_secretary') THEN
        ALTER TABLE request_status_history ADD CONSTRAINT fk_request_history_previous_secretary
            FOREIGN KEY (previous_secretary_id) REFERENCES department_secretary_profiles(id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_request_history_new_secretary') THEN
        ALTER TABLE request_status_history ADD CONSTRAINT fk_request_history_new_secretary
            FOREIGN KEY (new_secretary_id) REFERENCES department_secretary_profiles(id);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_campus_locations_department_id ON campus_locations(department_id);
CREATE INDEX IF NOT EXISTS ix_student_profiles_academic_department_id
    ON student_profiles(academic_department_id);
CREATE INDEX IF NOT EXISTS ix_department_secretary_profiles_department_id
    ON department_secretary_profiles(department_id);
CREATE INDEX IF NOT EXISTS ix_maintenance_requests_location_id ON maintenance_requests(location_id);
CREATE INDEX IF NOT EXISTS ix_maintenance_requests_responsible_department_id
    ON maintenance_requests(responsible_department_id);
CREATE INDEX IF NOT EXISTS ix_maintenance_requests_assigned_department_secretary_id
    ON maintenance_requests(assigned_department_secretary_id);
