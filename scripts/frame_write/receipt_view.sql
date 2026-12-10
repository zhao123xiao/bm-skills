BEGIN;
SET LOCAL lock_timeout = '3s';
CREATE SCHEMA bm_frame_probe;
REVOKE ALL ON SCHEMA bm_frame_probe FROM PUBLIC;
CREATE VIEW bm_frame_probe.results WITH (security_barrier=true) AS
 SELECT k.id AS knowledge_id,
 json_build_object('knowledge_id',k.id,'knowledge_base_id',k.knowledge_base_id,'tenant_id',k.tenant_id,
   'chunk_id',c.id,'chunk_type',c.chunk_type,'content',c.content,'frame_sha',k.metadata->>'sha256',
   'source_sha',k.metadata->>'source_sha256','model_id',k.embedding_model_id,'dimension',e.dimension,
   'embedding',e.embedding::text::json) AS entry
 FROM public.knowledges k JOIN public.chunks c ON c.knowledge_id=k.id AND c.knowledge_base_id=k.knowledge_base_id AND c.tenant_id=k.tenant_id
 JOIN public.embeddings e ON e.chunk_id=c.id AND e.knowledge_id=k.id AND e.knowledge_base_id=k.knowledge_base_id
 WHERE k.tenant_id=:'tenant'::integer AND k.knowledge_base_id=:'kb' AND k.embedding_model_id=:'model'
 AND k.channel='bm-frame-probe-v1' AND k.metadata->>'pipeline'='bm-frame-probe-v1'
 AND k.metadata->>'frame'=:'frame' AND k.metadata->>'total_frames'=:'total'
 AND k.deleted_at IS NULL AND c.deleted_at IS NULL AND k.parse_status='completed' AND c.chunk_type='image_vector'
 AND c.is_enabled AND e.is_enabled;
REVOKE ALL ON bm_frame_probe.results FROM PUBLIC;
CREATE ROLE bm_frame_probe_ro LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 3 PASSWORD :'pw';
ALTER ROLE bm_frame_probe_ro SET default_transaction_read_only = on;
ALTER ROLE bm_frame_probe_ro SET statement_timeout = '3s';
ALTER ROLE bm_frame_probe_ro SET search_path = 'pg_catalog';
GRANT USAGE ON SCHEMA bm_frame_probe TO bm_frame_probe_ro;
GRANT SELECT ON bm_frame_probe.results TO bm_frame_probe_ro;
COMMIT;
