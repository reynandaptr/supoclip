-- Per-clip post text (title, description, hashtags) written after rendering.
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS post_language VARCHAR(8) NOT NULL DEFAULT 'auto';
ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_post_language_check;
ALTER TABLE tasks ADD CONSTRAINT tasks_post_language_check CHECK (post_language IN ('auto', 'id', 'en'));
ALTER TABLE generated_clips ADD COLUMN IF NOT EXISTS post_title VARCHAR(120);
ALTER TABLE generated_clips ADD COLUMN IF NOT EXISTS post_description TEXT;
ALTER TABLE generated_clips ADD COLUMN IF NOT EXISTS post_hashtags TEXT;
