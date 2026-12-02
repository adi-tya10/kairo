-- Rollback for 006_vector_similarity_search.sql
DROP FUNCTION IF EXISTS match_embeddings(vector, float, int, text, text);
DROP FUNCTION IF EXISTS match_embeddings(vector, float, int, text);
