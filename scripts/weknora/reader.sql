-- Install once as database owner. Only the dedicated view is granted to the service.
BEGIN;
SET LOCAL lock_timeout = '3s';
CREATE SCHEMA bm_skills_v1;
REVOKE ALL ON SCHEMA bm_skills_v1 FROM PUBLIC;
-- Optional lifecycle column used on governed installations. The predicate is constant SQL.
SELECT CASE WHEN EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public'
  AND table_name='chunks' AND column_name='validity') THEN 'c.validity=''active''' ELSE 'true' END AS active_chunk \gset
CREATE VIEW bm_skills_v1.image_models WITH (security_barrier=true) AS
 SELECT b.id AS kb, b.tenant_id, m.id AS model_id
 FROM public.knowledge_bases b JOIN public.models m ON m.id=b.embedding_model_id AND m.tenant_id=b.tenant_id
 WHERE b.deleted_at IS NULL AND m.deleted_at IS NULL AND m.status='active'
 AND m.name='qwen3-vl-embedding-2b-int8' AND m.type='Embedding'
 AND m.parameters#>>'{spec,compat,image_prompt}'='Represent this image.'
 AND m.parameters#>>'{spec,compat,image_format}'='messages'
 AND m.parameters#>>'{embedding_parameters,dimension}'='2048'
 AND m.parameters->>'supports_vision'='true';
REVOKE ALL ON bm_skills_v1.image_models FROM PUBLIC;
CREATE VIEW bm_skills_v1.frames WITH (security_barrier=true) AS
 SELECT k.tenant_id, k.knowledge_base_id AS kb, k.id AS knowledge_id, k.embedding_model_id AS model_id,
   c.id AS chunk_id, e.dimension, e.embedding::text AS embedding,
   (k.metadata->>'frame')::integer AS frame, k.metadata->>'sha256' AS sha256,
   k.metadata->>'source_sha256' AS source_sha256, k.metadata->>'shot' AS shot,
   k.metadata->>'pts' AS pts, k.metadata->>'time_base' AS time_base,
   k.metadata->>'label_model' AS label_model, k.metadata->>'ref_label' AS ref_label,
   coalesce(k.custom_metadata->>'role'='keyframe',false) AS is_keyframe,
   concat_ws('/',k.xmin,c.xmin,e.xmin,b.xmin,m.xmin) AS revision
 FROM public.knowledges k
 JOIN public.knowledge_bases b ON b.id=k.knowledge_base_id AND b.tenant_id=k.tenant_id
 JOIN public.models m ON m.id=b.embedding_model_id AND m.tenant_id=b.tenant_id
 JOIN public.chunks c ON c.knowledge_id=k.id AND c.knowledge_base_id=b.id AND c.tenant_id=b.tenant_id
 JOIN public.embeddings e ON e.chunk_id=c.id AND e.knowledge_id=k.id AND e.knowledge_base_id=b.id
 WHERE k.deleted_at IS NULL AND c.deleted_at IS NULL AND b.deleted_at IS NULL AND m.deleted_at IS NULL
 AND m.name='qwen3-vl-embedding-2b-int8' AND m.status='active' AND k.embedding_model_id=b.embedding_model_id
 AND k.enable_status='enabled' AND k.parse_status='completed' AND c.chunk_type='image_vector'
 AND c.index_status='ready' AND :active_chunk AND c.is_enabled AND e.is_enabled AND e.embedding IS NOT NULL
 AND k.metadata->>'pipeline'='bm-skills-api-v1' AND k.metadata->>'role'='all-frame'
 AND k.metadata->>'frame' ~ '^[0-9]{1,9}$' AND k.metadata->>'video'=b.name AND k.metadata->>'ref_label'=c.content;
REVOKE ALL ON bm_skills_v1.frames FROM PUBLIC;
CREATE ROLE bm_skills_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 3;
ALTER ROLE bm_skills_reader SET default_transaction_read_only = on;
ALTER ROLE bm_skills_reader SET statement_timeout = '10s';
ALTER ROLE bm_skills_reader SET search_path = 'pg_catalog';
GRANT USAGE ON SCHEMA bm_skills_v1 TO bm_skills_reader;
GRANT SELECT ON bm_skills_v1.frames,bm_skills_v1.image_models TO bm_skills_reader;
COMMIT;
