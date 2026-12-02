-- Rollback for 007_harden_match_embeddings.sql
-- Restores the prior search signature or drops the hardened RPC function
DROP FUNCTION IF EXISTS match_embeddings(vector, float, int, text, text);
DROP FUNCTION IF EXISTS match_embeddings(vector, float, int, text);
