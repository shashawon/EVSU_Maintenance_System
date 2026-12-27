ALTER TABLE users
    ADD COLUMN IF NOT EXISTS privacy_policy_version VARCHAR(20),
    ADD COLUMN IF NOT EXISTS terms_version VARCHAR(20),
    ADD COLUMN IF NOT EXISTS policies_accepted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS policy_acceptance_required BOOLEAN NOT NULL DEFAULT FALSE;
