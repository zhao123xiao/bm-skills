"""Read-only L3 Motion Adapter calibration/inventory report (run with Blender -b)."""
import hashlib
import json
from pathlib import Path
import bpy
from mathutils import Vector

l3=bpy.data.objects.get('L3');rig=bpy.data.objects.get('rig')
if not l3 or l3.type!='MESH' or not rig or rig.type!='ARMATURE':
    raise RuntimeError("Required approved objects 'L3' mesh and 'rig' armature were not found")
source=Path(bpy.data.filepath).resolve()
h=hashlib.sha256()
with source.open('rb') as f:
    for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
rig.animation_data_create()
old_action=rig.animation_data.action
old_slot=getattr(rig.animation_data,'action_slot',None)
rig.animation_data.action=None
scene=bpy.context.scene
old_frame=scene.frame_current
rows=[]
try:
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()
    deps=bpy.context.evaluated_depsgraph_get();ev=l3.evaluated_get(deps);me=ev.to_mesh()
    pts=[ev.matrix_world@v.co for v in me.vertices]
    minv=[min((p[i] for p in pts),default=0.0) for i in range(3)]
    maxv=[max((p[i] for p in pts),default=0.0) for i in range(3)]
    ev.to_mesh_clear()
finally:
    rig.animation_data.action=old_action
    if old_slot is not None:
        try:rig.animation_data.action_slot=old_slot
        except Exception:pass
    scene.frame_set(old_frame);bpy.context.view_layer.update()
for pb in rig.pose.bones:
    constraints=[]
    for c in pb.constraints:
        row={'type':c.type,'name':c.name,'mute':bool(c.mute)}
        for attr in ('target','subtarget','pole_target','pole_subtarget','chain_count','use_stretch'):
            if hasattr(c,attr):
                val=getattr(c,attr)
                if isinstance(val,bpy.types.Object):val=val.name
                row[attr]=val
        constraints.append(row)
    rows.append({'name':pb.name,'bone_collection':getattr(pb.bone.collections[0],'name',None) if getattr(pb.bone,'collections',None) else None,
                 'rotation_mode':pb.rotation_mode,'lock_location':list(pb.lock_location),'lock_rotation':list(pb.lock_rotation),
                 'constraints':constraints,'custom_shape':pb.custom_shape.name if pb.custom_shape else None})
report={'protocol':'bm-l3-rig-inspection/1.0','source_file':str(source),'l3_asset_sha256':h.hexdigest(),
        'blender_version':bpy.app.version_string,'rig_id':rig.name,'mesh_id':l3.name,'rig_scale':list(rig.scale),
        'object_scale':list(l3.scale),'evaluated_mesh_bounds_world':{'min':minv,'max':maxv,'size':[maxv[i]-minv[i] for i in range(3)]},
        'evaluated_mesh_height_m':maxv[2]-minv[2],'sole_z_m':minv[2],
        'pose_bones':rows,'deform_bones':[b.name for b in rig.data.bones if b.use_deform],
        'widget_objects':sorted(o.name for o in bpy.data.objects if o.name.startswith('WGT-')),
        'actions':[{'name':a.name,'slots':[getattr(s,'name','') for s in getattr(a,'slots',[])]} for a in bpy.data.actions],
        'warning':'This report inventories/calibrates the file; it does not certify an approved source-video measurement or an action retarget.'}
print('L3_MOTION_RIG_JSON='+json.dumps(report,ensure_ascii=False))
