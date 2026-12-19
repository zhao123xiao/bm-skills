"""FV-03/FV-08: a stored vector alone does not identify the caption provider."""
import re

if __package__:
    from .common import require
else:
    from common import require

STUB = 'whitebox-label-stub'
LABEL_URL = 'http://host.docker.internal:3317/v1'


def processing(label, url, *, model=STUB, endpoint=LABEL_URL):
    require(url and url == endpoint, 'unexpected_label_endpoint')
    require(isinstance(label, str) and re.fullmatch(r'[^<>\r\n]{1,180}', label), 'invalid_frame_label')
    return {
        'enable_multimodel': True, 'image_vector_enabled': True, 'summary_enabled': False,
        'graph_enabled': False, 'question_generation_config': {'enabled': False},
        'image_pipeline': 'default',
        'image_pipeline_params': {'default.ocr_enabled': False, 'default.caption_enabled': True},
        'vlm_config': {'enabled': True, 'model_name': model, 'base_url': url,
                       'interface_type': 'openai', 'custom_instructions': f'Return exactly this frame label: <<WB_LABEL:{label}>>'},
    }


def check_kb(kb, kb_id, name, tenant, model_id):
    require((kb.get('id'),kb.get('name'),kb.get('tenant_id'),kb.get('embedding_model_id')) ==
            (kb_id,name,tenant,model_id) and model_id, 'unexpected_knowledge_base', 409)
    require(kb.get('type') == 'document', 'not_a_document_kb', 409)
    idx = kb.get('indexing_strategy') or {}
    require(idx.get('vector_enabled') is True and (kb.get('image_processing_config') or {}).get('image_vector_enabled') is True,
            'image_index_not_enabled', 409)
    # These two independent LLM postprocessors cannot be disabled by the per-document upload overrides.
    require(idx.get('wiki_enabled') is False, 'kb_wiki_enabled_or_unknown_no_upload', 409)
    require((kb.get('auto_tag_config') or {}).get('enabled',False) is False, 'kb_auto_tag_enabled_no_upload', 409)


def check_document(d, kb_id, tenant, did, label, model_id, channel, metadata, *, model=STUB, endpoint=LABEL_URL):
    require((d.get('knowledge_base_id'),d.get('tenant_id'),d.get('id'),d.get('embedding_model_id'),d.get('channel'),d.get('parse_status')) ==
            (kb_id,tenant,did,model_id,channel,'completed'), 'wrong_caption_document', 409)
    dm = d.get('metadata') or {}
    require(all(dm.get(k)==v for k,v in metadata.items()), 'caption_document_binding_mismatch', 409)
    cfg = dm.get('process_overrides') or {}; vlm = cfg.get('vlm_config') or {}; params = cfg.get('image_pipeline_params') or {}
    # A non-empty model_id takes precedence over the inline endpoint, even if its display name looks correct.
    require(not vlm.get('model_id') and vlm.get('model_name') == model and vlm.get('base_url') == endpoint and
            vlm.get('enabled') is True and vlm.get('interface_type') == 'openai' and
            vlm.get('custom_instructions') == processing(label,endpoint,model=model,endpoint=endpoint)['vlm_config']['custom_instructions'] and
            cfg.get('enable_multimodel') is True and cfg.get('image_vector_enabled') is True and cfg.get('image_pipeline')=='default' and
            cfg.get('summary_enabled') is False and params.get('default.ocr_enabled') is False and params.get('default.caption_enabled') is True,
            'wrong_stored_caption_route', 409)


def trace_attestation(doc, label, did, *, model=STUB):
    """Check execution evidence, not only config. An unavailable trace is not a pass."""
    attempt=doc.get('attempt');root=doc.get('trace') or {}
    require(doc.get('knowledge_id')==did and doc.get('parse_status')=='completed' and type(attempt) is int and attempt>0 and
            doc.get('current_attempt')==attempt==doc.get('latest_attempt') and root.get('name')=='knowledge_processing' and
            root.get('status')=='done', 'missing_completed_caption_attempt', 409)
    # A new probe must not promote an unknown earlier cloud attempt to success after a retry.
    require(attempt==1, 'earlier_caption_attempt_requires_manual_audit', 409)
    post=('enqueued_summary','enqueued_wiki','enqueued_question','enqueued_graph','enqueued_auto_tag')
    require(all((root.get('output') or {}).get(k) is False for k in post),'unexpected_or_unknown_enrichment',409)
    todo=[root];images=[]; count=0
    while todo:
        node=todo.pop();count+=1
        require(isinstance(node,dict) and count<=512 and node.get('knowledge_id')==did and node.get('attempt')==attempt,
                'unbound_caption_trace',409)
        if re.fullmatch(r'multimodal\.image\[\d+\]',str(node.get('name',''))):images.append(node)
        children=node.get('children',[]);require(isinstance(children,list),'invalid_trace_children',409);todo.extend(children)
    require(len(images)==1 and images[0].get('status')=='done','missing_or_ambiguous_image_trace',409)
    o=images[0].get('output') or {}; cf=o.get('config') or {}
    require(o.get('vlm_model_id')=='legacy_inline' and o.get('outcome')=='done' and o.get('caption.result')=='done' and
            o.get('ocr.result')=='skipped_disabled' and o.get('image_vector')=='indexed' and o.get('indexed') is True and
            cf.get('default.ocr_enabled') is False and cf.get('default.caption_enabled') is True and o.get('caption.preview')==label and
            o.get('caption.chars')==len(label), 'caption_trace_not_exact_local_label',409)
    return {'verified':True,'model':model,'route':'pinned_local_inline','label':label,'ocr':False,'summary':False,
            'trace_attempt':attempt,'image_span':images[0]['name'],'evidence':'document_overrides+completed_image_span+exact_caption'}


def confirm_caption(api, origin, h, kb_id, tenant, did, label, model_id, channel, metadata):
    route=origin+'/api/v1/knowledge/'+did
    check_document(api(route,h).get('data') or {},kb_id,tenant,did,label,model_id,channel,metadata)
    return trace_attestation(api(route+'/spans',h).get('data') or {},label,did)
