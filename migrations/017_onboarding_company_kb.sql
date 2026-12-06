-- Company knowledge-base onboarding: brand kit KB fields + user onboarding state

ALTER TABLE brand_kits ADD COLUMN company_website TEXT;
ALTER TABLE brand_kits ADD COLUMN company_name TEXT;
ALTER TABLE brand_kits ADD COLUMN industry TEXT;
ALTER TABLE brand_kits ADD COLUMN kb_json TEXT DEFAULT '{}';
ALTER TABLE brand_kits ADD COLUMN onboarding_source TEXT;

ALTER TABLE users ADD COLUMN onboarding_completed_at INTEGER;
ALTER TABLE users ADD COLUMN onboarding_step TEXT;
