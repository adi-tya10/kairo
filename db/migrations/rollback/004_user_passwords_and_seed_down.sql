-- Rollback for 004_user_passwords_and_seed.sql
ALTER TABLE users DROP COLUMN IF EXISTS password_hash;
