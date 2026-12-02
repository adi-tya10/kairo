-- Rollback for 005_backfill_and_slack_decisions.sql
DROP TABLE IF EXISTS backfill_jobs CASCADE;
DROP TABLE IF EXISTS llm_usage_log CASCADE;
DROP TABLE IF EXISTS decision_review_queue CASCADE;
DROP TABLE IF EXISTS slack_threads CASCADE;
