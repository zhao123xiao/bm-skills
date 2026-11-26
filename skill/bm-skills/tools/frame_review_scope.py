"""Source-bound per-actor scope for the 1.2 frame-review protocol."""
import hashlib
import json
import re
from pathlib import Path
from fractions import Fraction
from scene_state import PROTOCOL as SCENE_PROTOCOL, digest as scene_digest

PROTOCOL_12 = 'bm-ai-frame-review/1.2'
CHARACTER = ('character_pose', 'action_timing', 'contact_occlusion')
SCENE = ('scene_camera', 'composition_scale', 'lighting_visibility', 'contact_occlusion', 'continuity_semantics')
VISIBILITY = {'visible', 'partial', 'occluded', 'out_of_frame', 'uncertain'}
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')


def state_digest_invalid(state, doc, source):
    t, scope, frames = state.get('timeline'), state.get('scope'), state.get('frames')
    if not isinstance(t, dict) or not isinstance(scope, dict) or not isinstance(frames, list):
        return True
    n = source['decoded_frames']
    start = t.get('frame_start')
    if type(start) is not int or type(t.get('fps_num')) is not int or type(t.get('fps_den')) is not int or t['fps_den'] <= 0:
        return True
    return (scene_digest(state) != doc.get('scene_signature') or not scope.get('environment_collections') or
            t.get('frame_count') != n or t.get('frame_step') != 1 or t.get('frame_end') != start+n-1 or
            t.get('frame_indices') != list(range(start,start+n)) or len(frames) != n or
            any(not isinstance(f,dict) or f.get('frame') != start+i or not f.get('camera') for i,f in enumerate(frames)) or
            Fraction(t['fps_num'], t['fps_den']) != Fraction(source['fps_num'], source['fps_den']))


def read_contract(args, source, shots, shots_hash):
    cid = getattr(args, 'candidate_id', None)
    state = getattr(args, 'scene_state', None)
    scope_path = getattr(args, 'actor_scope', None)
    if not any((cid, state, scope_path)):
        return None
    if not args.gate or not cid or not ID.fullmatch(cid) or not state:
        raise ValueError('bound review requires --gate, --candidate-id and --scene-state')
    state_bytes = Path(state).read_bytes()
    state_data = json.loads(state_bytes)
    if not isinstance(state_data, dict) or state_data.get('protocol') != SCENE_PROTOCOL:
        raise ValueError('scene-state must be a measured bm-scene-state/1.0 file; run tools/scene_state.py')
    state = state_data.get('state')
    if not isinstance(state, dict) or state.get('protocol') != SCENE_PROTOCOL or state_digest_invalid(state, state_data, source):
        raise ValueError('scene-state signature, declared scope or measured timeline does not match source')
    contract = {'protocol': PROTOCOL_12, 'candidate_id': cid, 'scene_signature': state_data['scene_signature'],
                'scene_state_file_sha256': hashlib.sha256(state_bytes).hexdigest(),
                'shots_sha256': shots_hash}
    if args.gate == 'Q1_character':
        if not scope_path:
            raise ValueError('Q1 requires --actor-scope from source observation')
        data = Path(scope_path).read_bytes()
        scope = json.loads(data)
        expand_scope(scope, source['sha256'], shots_hash, shots)
        contract.update(actor_scope=scope, actor_scope_sha256=hashlib.sha256(data).hexdigest())
    elif scope_path:
        raise ValueError('--actor-scope only applies to Q1_character')
    return contract


def expand_scope(scope, source_hash, shots_hash, shots):
    if not isinstance(scope, dict) or scope.get('source_video_sha256') != source_hash or scope.get('shots_sha256') != shots_hash:
        raise ValueError('actor scope belongs to a different source or shot map')
    if not isinstance(scope.get('intervals'), list):
        raise ValueError('actor scope requires observation intervals')
    shot_ranges = {s['id']: (s['source_index0_start'], s['source_index0_end']) for s in shots}
    frames = {}
    for span in scope['intervals']:
        if not isinstance(span, dict) or not isinstance(span.get('shot_id'), str) or span['shot_id'] not in shot_ranges:
            raise ValueError('invalid actor scope shot')
        lo, hi = shot_ranges[span['shot_id']]
        a, b = span.get('start'), span.get('end')
        roles = span.get('actors')
        if type(a) is not int or type(b) is not int or not lo <= a <= b <= hi or not str(span.get('basis') or '').strip() or not isinstance(span.get('basis'), str):
            raise ValueError('each actor scope interval needs in-shot inclusive indices and source observation basis')
        if not isinstance(roles, dict) or any(not ID.fullmatch(k) or not isinstance(v, str) or v not in VISIBILITY for k, v in roles.items()):
            raise ValueError('invalid actor ID or source visibility in scope')
        for idx in range(a, b + 1):
            if idx in frames:
                raise ValueError('actor scope intervals overlap')
            frames[idx] = roles
    if len(frames) != sum(b-a+1 for a,b in shot_ranges.values()):
        raise ValueError('actor scope does not cover every source frame; record empty shots explicitly')
    return frames


def actor_results(record, expected, errors):
    """Keep each actor's dispositions, including coexisting deviations and unknowns."""
    idx = record['source_index0']
    actors = record['actors']
    if set(actors) != set(expected):
        errors.append(f'frame {idx}: missing/unexpected actors; expected {sorted(expected)}')
    results = []
    for actor_id, data in actors.items():
        vis = data['visibility']
        if expected.get(actor_id) != vis:
            errors.append(f'frame {idx}: {actor_id} visibility contradicts locked source scope')
        if not data['basis'].strip():
            errors.append(f'frame {idx}: {actor_id} needs observed evidence or a limitation')
        cats = data['categories']
        for key in ('character_pose', 'action_timing'):
            if vis == 'visible' and cats[key] in {'not_visible','not_in_scope'}:
                errors.append(f'frame {idx}: visible actor {actor_id} requires {key}')
        if vis == 'partial' and not any(cats[k] not in {'not_visible','not_in_scope'} for k in ('character_pose','action_timing')):
            errors.append(f'frame {idx}: partial actor {actor_id} has no pose/timing observation')
        if vis in {'occluded','out_of_frame'} and any(cats[k] in {'aligned','within_tolerance'} for k in CHARACTER):
            errors.append(f'frame {idx}: source-invisible actor {actor_id} cannot be positively aligned')
        if vis == 'uncertain' and 'unknown' not in cats.values():
            errors.append(f'frame {idx}: unresolved source identity/visibility for {actor_id} needs unknown')
        results.extend((actor_id, k, v) for k,v in cats.items())
    if not actors and not record.get('notes','').strip():
        errors.append(f'frame {idx}: empty source cast needs an observation note')
    return results


def frame_status(outcomes):
    for outcome,status in [('deviation','needs_repair'), ('unknown','unknown'), ('predicted_continue','predicted_continue'), ('within_tolerance','within_tolerance')]:
        if outcome in outcomes:
            return status
    return 'aligned'
