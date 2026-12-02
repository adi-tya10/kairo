// Rollback for 002_decision_lineage.cypher
DROP INDEX decision_timestamp_idx IF EXISTS;
DROP INDEX decision_confidence_idx IF EXISTS;
DROP INDEX decision_source_idx IF EXISTS;
