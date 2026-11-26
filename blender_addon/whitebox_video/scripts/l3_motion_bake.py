"""Blender 5.2 headless L3 motion bake/mesh audit.

This is a technical bake only. It never solves motion from observations and
never marks a bake as visually approved; user review remains separate.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, sys
from fractions import Fraction
from pathlib import Path
import bpy
from mathutils import Quaternion


SUPPORTED_CHANNEL_LENGTHS = {
    'fk_rotation': (3, 4),
    'root_translation': (3,),
    'ik_target': (3,),
    'ik_pole': (3,),
}
PROBED_L3_HASH = '4d83ea9cedf7cebb7bed544457231d425be679c07bc7bfba1aeaaf43daa0d948'


def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def args_parse():
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    p=argparse.ArgumentParser();p.add_argument('--motion-run',required=True);p.add_argument('--bone-map',required=True);p.add_argument('--out',required=True);p.add_argument('--report',required=True);p.add_argument('--rig',default='rig');p.add_argument('--mesh',default='L3');p.add_argument('--diagnostic',action='store_true');return p.parse_args(argv)


def reject_bad_target(target):
    upper=target.upper()
    if upper.startswith(('DEF-', 'ORG-', 'MCH-', 'DEF_', 'ORG_', 'MCH_', 'WGT-', 'VIS_')) or 'TWEAK' in upper:
        raise RuntimeError(f'refusing deform/organizational bone target: {target}')


def validate_outputs(out_path, report_path, input_paths, current_blend):
    out_path=Path(out_path).expanduser().resolve()
    report_path=Path(report_path).expanduser().resolve()
    if out_path == report_path:
        raise RuntimeError('blend output and report paths must be different')
    protected={Path(p).expanduser().resolve() for p in input_paths if p}
    if current_blend:
        protected.add(Path(current_blend).expanduser().resolve())
    if out_path in protected or report_path in protected:
        raise RuntimeError('refusing to overwrite current .blend or an input artifact/report')
    for path in (out_path, report_path):
        if path.exists():
            raise RuntimeError(f'refusing to overwrite existing output/report: {path}')
        if not path.parent.is_dir():
            raise RuntimeError(f'output directory does not exist: {path.parent}')
    return out_path, report_path


def valid_digest(value):
    return isinstance(value,str) and bool(re.fullmatch(r'[0-9a-f]{64}',value))


def validate_run_and_mapping(run, mapping, diagnostic=False):
    if run.get('protocol')!='bm-l3-motion-run/1.0': raise RuntimeError('unsupported motion run protocol')
    if mapping.get('protocol')!='bm-l3-bone-map/1.0': raise RuntimeError('unsupported bone map protocol')
    if diagnostic:
        if run.get('status')!='diagnostic_bake_ready' or not run.get('blocking_reasons'):
            raise RuntimeError('diagnostic bake requires a separately imported diagnostic_bake_ready run with blockers retained')
    elif run.get('status')!='bake_ready' or run.get('blocking_reasons') != []:
        raise RuntimeError(f"motion run status must be bake_ready and contain no blockers, got {run.get('status')!r}")
    if run.get('l3_asset_sha256')!=mapping.get('l3_asset_sha256'): raise RuntimeError('motion run and bone map L3 asset hashes differ')
    n=run.get('source_video',{}).get('decoded_frames')
    if not isinstance(n,int) or isinstance(n,bool) or n < 1: raise RuntimeError('decoded_frames must be a positive integer')
    rows=run.get('frames')
    if not isinstance(rows,list) or [r.get('source_index0') for r in rows if isinstance(r,dict)]!=list(range(n)) or len(rows)!=n:
        raise RuntimeError('motion run must have exactly one ordered row for every source frame')
    if not all(valid_digest(x) for x in (run.get('l3_asset_sha256'),run.get('bone_map_sha256'),run.get('observations_sha256'),run['source_video'].get('sha256'))):
        raise RuntimeError('missing source/rig/map/observations SHA-256 provenance')
    time_base=run['source_video'].get('time_base')
    if not isinstance(time_base,str) or not re.fullmatch(r'[1-9][0-9]*/[1-9][0-9]*',time_base):
        raise RuntimeError('missing or invalid source time_base')
    pts=[r.get('source_pts') for r in rows]
    if any(type(p) is not int for p in pts) or not all(valid_digest(r.get('source_frame_sha256')) for r in rows):
        raise RuntimeError('missing or invalid source frame PTS/hash')
    periods={b-a for a,b in zip(pts,pts[1:])}
    if len(periods)>1 or (periods and min(periods)<=0):
        raise RuntimeError('non-uniform/non-increasing source PTS: integer Blender bake needs a verified time mapping')
    semantic_map=mapping.get('semantic_map')
    if not isinstance(semantic_map,dict) or not semantic_map:
        raise RuntimeError('bone map semantic_map must be non-empty')
    driven_properties=set();motion_semantics=set();rotation_sizes={}
    for semantic,entry in semantic_map.items():
        if not isinstance(entry,dict) or entry.get('approved') is not True:
            raise RuntimeError(f'unapproved or invalid mapping entry: {semantic}')
        if not isinstance(entry.get('target'),str) or not entry['target']:
            raise RuntimeError(f'approved mapping has no target: {semantic}')
        reject_bad_target(entry['target'])
        if entry.get('channel') in SUPPORTED_CHANNEL_LENGTHS:
            prop='rotation' if entry['channel']=='fk_rotation' else 'location'
            key=(entry['target'],prop)
            if key in driven_properties:
                raise RuntimeError(f'conflicting {prop} channels target the same bone: {entry["target"]}')
            driven_properties.add(key);motion_semantics.add(semantic)
    if not motion_semantics: raise RuntimeError('bone map contains no approved motion controls')

    # Validate every value before Blender state is changed, so one bad frame
    # cannot produce a partial Action or output file.
    for expected_index,row in enumerate(rows):
        if row.get('status')!='candidate': raise RuntimeError(f'frame {expected_index} not eligible for technical bake')
        bones=row.get('bones')
        if not isinstance(bones,dict) or not bones:
            raise RuntimeError(f'frame {expected_index} contains no L3 control values; refusing empty bake')
        contacts=row.get('contacts')
        allowed_contacts={'verified','not_applicable','unknown'} if diagnostic else {'verified','not_applicable'}
        if not isinstance(contacts,dict) or set(contacts)!={'left_foot','right_foot','left_palm','right_palm'} or any(v not in allowed_contacts for v in contacts.values()):
            raise RuntimeError(f'frame {expected_index} has unresolved foot/palm contact labels')
        if diagnostic and (not isinstance(row.get('diagnostic_notes'),list) or not row['diagnostic_notes'] or any(not isinstance(note,str) or not note.strip() for note in row['diagnostic_notes'])):
            raise RuntimeError(f'frame {expected_index} is missing diagnostic notes')
        if set(bones)!=motion_semantics:
            raise RuntimeError(f'frame {expected_index} does not cover the approved motion controls')
        for semantic,pose in bones.items():
            entry=semantic_map.get(semantic)
            if not entry or not entry.get('approved'):
                raise RuntimeError(f'unapproved semantic mapping: {semantic}')
            if not isinstance(pose,dict) or pose.get('target')!=entry.get('target') or pose.get('channel')!=entry.get('channel'):
                raise RuntimeError(f'frame target/channel disagrees with approved bone map: {semantic}')
            target=pose['target'];channel=pose['channel'];value=pose.get('value')
            reject_bad_target(target)
            if channel not in SUPPORTED_CHANNEL_LENGTHS or channel!=entry.get('channel'):
                raise RuntimeError(f'unsupported or mismatched channel for {semantic}: {channel}')
            if not isinstance(value,(list,tuple)) or len(value) not in SUPPORTED_CHANNEL_LENGTHS[channel]:
                raise RuntimeError(f'invalid value length for {semantic}/{channel}')
            if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in value):
                raise RuntimeError(f'non-finite or non-numeric value for {semantic}/{channel}')
            if channel=='fk_rotation':
                if rotation_sizes.setdefault(semantic,len(value))!=len(value):
                    raise RuntimeError(f'mixed Euler/quaternion representation for {semantic}')
                if len(value)==4 and not math.isclose(math.hypot(*value),1,abs_tol=1e-4):
                    raise RuntimeError(f'quaternion must be normalized for {semantic}')
    return Fraction(time_base)*next(iter(periods)) if periods else None


def set_action_slot(rig, action):
    rig.animation_data_create(); rig.animation_data.action=action
    slot=action.slots.new(rig.id_type, rig.name)
    rig.animation_data.action_slot=slot
    bound=rig.animation_data.action_slot
    if bound != slot or not bound.identifier:
        raise RuntimeError('new Action slot did not bind to rig')
    return bound.identifier


def apply_value(rig, target, channel, value, frame):
    reject_bad_target(target)
    bone=rig.pose.bones.get(target)
    if bone is None: raise RuntimeError(f'pose bone not found: {target}')
    if channel=='fk_rotation':
        if len(value)==4:
            bone.rotation_mode='QUATERNION';bone.rotation_quaternion=Quaternion(value)
            keyed=bone.keyframe_insert(data_path='rotation_quaternion',frame=frame,group=target)
        else:
            bone.rotation_mode='XYZ';bone.rotation_euler=value
            keyed=bone.keyframe_insert(data_path='rotation_euler',frame=frame,group=target)
    else:
        bone.location=value
        keyed=bone.keyframe_insert(data_path='location',frame=frame,group=target)
    if not keyed: raise RuntimeError(f'failed to key {target}/{channel} at frame {frame}')


def validate_probed_arm_mode(rig, target, source_hash, version):
    if source_hash!=PROBED_L3_HASH or version!='5.2.4 LTS': return
    match=re.fullmatch(r'(upper_arm_fk|hand_ik)\.([LR])',target)
    if not match: return
    parent=rig.pose.bones.get(f'upper_arm_parent.{match[2]}')
    expected=1.0 if match[1]=='upper_arm_fk' else 0.0
    if parent is None or parent.get('IK_FK') != expected:
        raise RuntimeError(f'{target} requires IK_FK={expected:g} on upper_arm_parent.{match[2]} for the probed L3')


def mesh_min_z(mesh_obj, depsgraph):
    ev=mesh_obj.evaluated_get(depsgraph); me=ev.to_mesh()
    try:
        pts=[ev.matrix_world @ v.co for v in me.vertices]
        if not pts or any(not math.isfinite(v) for p in pts for v in p): return None
        z=min(p.z for p in pts)
        return z if math.isfinite(z) else None
    finally: ev.to_mesh_clear()


def action_curves(action, slot_obj):
    curves=[]
    if hasattr(action,'fcurves'):
        curves.extend(action.fcurves)
    else:
        for layer in action.layers:
            for strip in layer.strips:
                try: bag=strip.channelbag(slot_obj)
                except (AttributeError,TypeError,RuntimeError): bag=None
                if bag: curves.extend(bag.fcurves)
    return curves


def main():
    a=args_parse()
    run_path=Path(a.motion_run).expanduser().resolve();map_path=Path(a.bone_map).expanduser().resolve()
    out_path,report_path=validate_outputs(a.out,a.report,(run_path,map_path),bpy.data.filepath)
    run=json.loads(run_path.read_text(encoding='utf-8'));mapping=json.loads(map_path.read_text(encoding='utf-8'))
    if run.get('bone_map_sha256') != sha256(map_path):
        raise RuntimeError('motion run bone_map_sha256 does not match the supplied bone map')
    period=validate_run_and_mapping(run,mapping,a.diagnostic)
    if a.diagnostic and 'diagnostic' not in out_path.stem.lower():
        raise RuntimeError('include DIAGNOSTIC in the diagnostic output filename')
    rig=bpy.data.objects.get(a.rig);mesh=bpy.data.objects.get(a.mesh)
    if not rig or rig.type!='ARMATURE': raise RuntimeError(f'armature {a.rig!r} not found')
    if not mesh or mesh.type!='MESH': raise RuntimeError(f'evaluated L3 mesh {a.mesh!r} not found')
    if rig.get('l3_asset_sha256')!=mapping.get('l3_asset_sha256'): raise RuntimeError('opened Blender project does not identify the approved L3 source asset hash')

    if mapping.get('rig_id') != rig.name or mapping.get('blender_version') != bpy.app.version_string:
        raise RuntimeError('mapped rig ID / Blender version does not match opened project')
    if period and not math.isclose(float(1/period), bpy.context.scene.render.fps/bpy.context.scene.render.fps_base, rel_tol=1e-6):
        raise RuntimeError('scene FPS does not match source PTS cadence')
    if not any(m.type=='ARMATURE' and m.object==rig and m.show_viewport and m.show_render for m in mesh.modifiers):
        raise RuntimeError('L3 mesh must have an enabled armature modifier bound to the mapped rig')
    for entry in mapping['semantic_map'].values():
        pb=rig.pose.bones.get(entry['target'])
        if not pb or pb.bone.use_deform:
            raise RuntimeError(f"mapped target missing or deforming: {entry['target']}")

    action=bpy.data.actions.new(f"L3Motion_{run_path.stem}")
    slot=set_action_slot(rig,action);slot_obj=getattr(rig.animation_data,'action_slot',None)
    report={'protocol':'bm-l3-bake-report/1.0','status':'blocked','motion_run':str(run_path),'bone_map':str(map_path),'action':action.name,'action_slot':slot,'frames':[],'blocking_reasons':[],'acceptance':'technical_bake_only','visual_review':'pending_user_review','source_video':{'sha256':run['source_video'].get('sha256'),'time_base':run['source_video'].get('time_base')},'observations_sha256':run.get('observations_sha256'),'bone_map_sha256':sha256(map_path)}
    if a.diagnostic:
        report.update(acceptance='diagnostic_only_not_for_training', blocking_reasons=run['blocking_reasons'])
        bpy.context.scene['l3_motion_acceptance']='DIAGNOSTIC_ONLY_NOT_FOR_TRAINING'
    depsgraph=bpy.context.evaluated_depsgraph_get()
    for row in run['frames']:
        frame=row['source_index0']+1;bpy.context.scene.frame_set(frame)
        for semantic,pose in row['bones'].items():
            validate_probed_arm_mode(rig,pose['target'],mapping['l3_asset_sha256'],bpy.app.version_string)
            apply_value(rig,pose['target'],pose['channel'],pose['value'],frame)
        bpy.context.scene.frame_set(frame);bpy.context.view_layer.update();z=mesh_min_z(mesh,depsgraph)
        if z is None: raise RuntimeError(f"frame {row['source_index0']}: evaluated mesh is empty or has a non-finite minimum Z")
        report['frames'].append({'source_index0':row['source_index0'],'source_pts':row.get('source_pts'),'source_frame_sha256':row.get('source_frame_sha256'),'blender_frame':frame,'mesh_min_z':z,'contacts':row['contacts'],'status':'technical_pass'})
        if a.diagnostic:
            report['frames'][-1].update(status='diagnostic_baked',diagnostic_notes=row['diagnostic_notes'])
    curves=action_curves(action,slot_obj)
    expected_curves=sum(len(p['value']) for p in run['frames'][0]['bones'].values())
    if len(curves)!=expected_curves or any(len(c.keyframe_points)!=len(run['frames']) for c in curves):
        raise RuntimeError('baked Action F-curve/key counts do not match every requested control and source frame')
    for curve in curves:
        for point in curve.keyframe_points: point.interpolation='LINEAR'
    if len(report['frames'])!=run['source_video']['decoded_frames']:
        raise RuntimeError('not every source frame passed evaluated-mesh checks')

    # Reserve both destinations exclusively, then Blender may populate only
    # the output file created by this invocation (never an existing artifact).
    fd=os.open(out_path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        fd=os.open(report_path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    except Exception:
        out_path.unlink(missing_ok=True);raise
    report['status']='diagnostic_baked' if a.diagnostic else 'technical_pass'
    try:
        bpy.context.preferences.filepaths.save_version=0
        if bpy.ops.wm.save_as_mainfile(filepath=str(out_path), check_existing=False) != {'FINISHED'} or not out_path.stat().st_size:
            raise RuntimeError('Blender did not save a nonempty output')
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    except Exception:
        out_path.unlink(missing_ok=True);report_path.unlink(missing_ok=True);raise
    print(json.dumps({'status':report['status'],'out':str(out_path),'report':str(report_path),'action_slot':slot,'visual_review':report['visual_review']},ensure_ascii=False))

if __name__=='__main__':
    try: main()
    except Exception as e: print(f'BLOCKED: {e}',file=sys.stderr); raise
