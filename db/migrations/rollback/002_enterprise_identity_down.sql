-- Rollback for 002_enterprise_identity.sql
DROP TABLE IF EXISTS external_identities CASCADE;
DROP TABLE IF EXISTS devices CASCADE;
DROP TABLE IF EXISTS invitations CASCADE;
DROP TABLE IF EXISTS team_members CASCADE;
DROP TABLE IF EXISTS teams CASCADE;
