-- Adds chatbot_conversations.seq, a monotonically increasing insertion order.
-- The latest conversation is found by seq: created_at is stored to the second, so
-- conversations started in the same second would tie, and the UUID id is not ordered.
-- IF NOT EXISTS keeps it safe to run repeatedly.

ALTER TABLE chatbot_conversations
  ADD COLUMN IF NOT EXISTS seq BIGINT NOT NULL AUTO_INCREMENT UNIQUE;
