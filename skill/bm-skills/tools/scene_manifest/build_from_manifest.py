"""Generic Blender adapter. No shot-specific constants/scene scripts. Only the declared rig assets are imported, after validation. Run via blender -b --factory-startup --disable-autoexec ... -- --manifest ... --root ... --out ... --receipt ..."""
from pathlib import Path
import argparse,sys,json,math
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent));import contract as c
ap=argparse.ArgumentParser();ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--root',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--receipt',type=Path,required=True);args=ap.parse_args(sys.argv[sys.argv.index('--')+1:]);d=c.read(args.manifest);gate=c.validate(d,args.root);mh=c.digest(args.manifest);assert args.out.suffix=='.blend' and args.out.resolve() not in [c.resolve(args.root,z['path']) for z in d['sources'].values()];bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene;s.name=d['scene_name'];tl=d['timeline'];rr=d['render'];s.frame_start=1;s.frame_end=tl['count'];fps=c.Fraction(tl['fps']);s.render.fps=round(float(fps));s.render.fps_base=s.render.fps/float(fps);s.render.resolution_x,s.render.resolution_y=tl['resolution'];s.render.resolution_percentage=100;s.render.engine=rr['engine'];s.render.image_settings.file_format='JPEG';s.render.image_settings.quality=rr['jpeg_quality'];s.render.filepath='//../work/render/f';aa=rr['aa'];s.display.render_aa='OFF' if aa==0 else str(aa);s.view_settings.view_transform='Standard';sh=s.display.shading;sh.light='STUDIO' if rr['studio'] else 'FLAT';sh.color_type='OBJECT';sh.show_shadows=rr['shadow'];sh.show_cavity=rr['cavity'];sh.cavity_type='WORLD';sh.cavity_valley_factor=1.;sh.cavity_ridge_factor=.65;sh.show_specular_highlight=False;sh.background_type='WORLD';s.world=bpy.data.worlds.new('Neutral world');s.world.color=rr['background'];bpy.context.preferences.filepaths.save_version=0
for k,v in {'manifest_protocol':d['protocol'],'manifest_sha256':mh,'source_sha256':d['sources'][d['source_ref']]['sha256'],'visual_pass':False,'formal_scene_status':d['qa']['scene_status'],'scope':d['scope'],'units':'relative; original world scale unknown'}.items():s[k]=v
cols={};roots={};skins=[]
for cl in d['classes']:
 co=bpy.data.collections.new(cl);s.collection.children.link(co);cols[cl]=co

def link(o,co):
 for p in list(o.users_collection):p.objects.unlink(o)
 co.objects.link(o);return o
def child(o,a,parent,ix,tone=None):
 link(o,cols[a['class_id']]);o.parent=parent;o.name=a['id']+f' / {ix}';o['owner_instance']=a['id'];o.color=(*( [tone]*3 if tone is not None else a['color_linear']),1);return o
cut_ends={sh['source_index0_end']+1 for sh in tl['shots'][:-1]}
def interp(action):
 # The legacy action.fcurves view exposes only the first slot; Camera datablock lens may share a multilayer action with its Object.
 curves=[fc for layer in action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves] if action.layers else list(action.fcurves)
 for fc in curves:
  for pt in fc.keyframe_points:pt.interpolation='CONSTANT' if round(pt.co.x) in cut_ends else 'LINEAR'
def keys(o,ks):
 for k in ks:
  for field,prop in [('loc','location'),('rot','rotation_euler')]:
   if field in k:setattr(o,prop,k[field]);o.keyframe_insert(data_path=prop,frame=k['f']+1)
 if o.animation_data and o.animation_data.action:
  interp(o.animation_data.action)
def boxes(a,parent,group,val):
 vs=[];fs=[]
 for p in group:
  x,y,z=p['xyz'];w,h,t=p['size'];i=len(vs);vs.extend([(x+dx*w/2,y+dy*h/2,z+dz*t/2) for dx,dy,dz in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]);fs.extend([tuple(i+k for k in face) for face in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]])
 m=bpy.data.meshes.new(a['id']+' box geometry');m.from_pydata(vs,[],fs);m.update();return child(bpy.data.objects.new('boxes',m),a,parent,'boxes '+str(val),val)
for a in d['instances']:
 co=cols[a['class_id']];kind=a['kind'];data=None
 if kind=='camera':data=bpy.data.cameras.new(a['id']);data.sensor_fit='HORIZONTAL';data.sensor_width=a['camera']['sensor_width_mm'];data.lens=a['camera']['lens_mm'];data.clip_start=.04;data.clip_end=250
 if kind=='light':
  l=a['light'];data=bpy.data.lights.new(a['id'],l['type']);data.energy=l['energy']
  if l['type']=='AREA':data.shape='DISK';data.size=l['size']
  elif l['type']=='POINT':data.shadow_soft_size=l['size']
  elif l['type']=='SPOT':data.shadow_soft_size=l['size']
  elif l['type']=='SUN':data.angle=l['size']
 o=bpy.data.objects.new(a['id'],data);co.objects.link(o);roots[a['id']]=o;o.location=a['location'];o.color=(*a['color_linear'],1);o['instance_id']=a['id'];o['class_id']=a['class_id'];o['placement_status']=a['placement_status'];o['observation_refs']=','.join(a['observation_refs']);o['observed_frames']=json.dumps(a['observed_at_source_frames']);o['manifest_sha256']=mh
 if a.get('measurement_link'):o['measurement_link']=json.dumps(a['measurement_link'],ensure_ascii=False)
 if kind=='light':o.rotation_euler=(Vector(a['light']['aim'])-o.location).to_track_quat('-Z','Y').to_euler()
 if kind=='camera':keys(o,a['camera']['keys']);o['intrinsics_status']=a['camera']['lens_status']
 if kind=='camera' and a['camera'].get('lens_keys'):
  for k in a['camera']['lens_keys']:data.lens=k['mm'];data.keyframe_insert(data_path='lens',frame=k['f']+1)
  interp(data.animation_data.action)
 if 'uniform_scale' in a:o.scale=[a['uniform_scale']]*3
 if a.get('keys'):keys(o,a['keys'])
 grouped={}
 for ix,p in enumerate(a['parts']):
  shape=p['shape'];val=p.get('tone');
  if shape=='box':grouped.setdefault(val,[]).append(p);continue
  if shape=='ellipsoid':
   bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12);z=child(bpy.context.object,a,o,ix,val);z.location=p['xyz'];z.scale=p['radii'];
   for face in z.data.polygons:face.use_smooth=True
  elif shape=='taper':
   aa,bb=Vector(p['a']),Vector(p['b']);bpy.ops.mesh.primitive_cone_add(vertices=p['segments'],radius1=p['radii'][0],radius2=p['radii'][1],depth=(bb-aa).length);z=child(bpy.context.object,a,o,ix,val);z.location=(aa+bb)/2;z.rotation_euler=(bb-aa).to_track_quat('Z','Y').to_euler()
  elif shape=='torus':
   bpy.ops.mesh.primitive_torus_add(major_segments=32,minor_segments=8,major_radius=p['major'],minor_radius=p['minor']);z=child(bpy.context.object,a,o,ix,val);z.location=p['xyz'];z.rotation_euler=p['rot']
  elif shape=='curve':
   cu=bpy.data.curves.new('Tapered contour','CURVE');cu.dimensions='3D';cu.resolution_u=8;cu.bevel_depth=p['radius'];cu.bevel_resolution=2;sp=cu.splines.new('BEZIER');sp.bezier_points.add(len(p['points'])-1)
   for v,pt in zip(sp.bezier_points,p['points']):v.co=pt[:3];v.radius=pt[3];v.handle_left_type='AUTO';v.handle_right_type='AUTO'
   child(bpy.data.objects.new('curve',cu),a,o,ix,val)
 for val,group in grouped.items():boxes(a,o,group,val)
 if kind=='rig':
  g=a['rig'];path=c.resolve(args.root,d['sources'][g['source_ref']]['path']);
  with bpy.data.libraries.load(str(path),link=False) as (src,dst):
   assert g['armature'] in src.objects and g['mesh'] in src.objects;dst.objects=[g['armature'],g['mesh']]
  rig,skin=dst.objects;co.objects.link(rig);co.objects.link(skin);assert skin.find_armature()==rig;rig.parent=o;rig.hide_render=True;skin.color=(*a['color_linear'],1);rig['motion_status']=g['motion_status'];skin['owner_instance']=a['id'];skins.append((g,rig,skin));
  for b in rig.pose.bones:
   if b.custom_shape:b.custom_shape=None
  rig.animation_data_create();rig.animation_data.action=bpy.data.actions.new(g['action']);
  for item in g['properties']:
   bone=rig.pose.bones[item['bone']];assert item['key'] in bone;bone[item['key']]=item['value']
  for bn,ks in g['bone_rotations'].items():
   bone=rig.pose.bones[bn];bone.rotation_mode='XYZ';
   for k in ks:bone.rotation_euler=k['rot'];bone.keyframe_insert('rotation_euler',frame=k['f']+1,group=bn)
  interp(rig.animation_data.action)
for a in d['instances']:
 if a['parent']:roots[a['id']].parent=roots[a['parent']]
s.camera=roots[d['active_camera']];
for k in tl['keyframes']:s.timeline_markers.new('source f'+str(k['frame']),frame=k['frame']+1)
text=bpy.data.texts.new('SCENE_MANIFEST.json');text.write(args.manifest.read_text(encoding='utf-8-sig'));s['unit_and_provenance']=json.dumps(d['coordinate_system'],ensure_ascii=False);s['relations']=json.dumps(d['relations'],ensure_ascii=False);check=[]
for g,rig,skin in skins:
 snapshots=[]
 for i in d['qa']['motion_test_frames']:
  s.frame_set(i+1);ev=skin.evaluated_get(bpy.context.evaluated_depsgraph_get());mm=ev.to_mesh();snapshots.append([v.co.copy() for v in mm.vertices]);ev.to_mesh_clear()
 dif=[(v-w).length for v,w in zip(*snapshots)];ct=sum(x>.003 for x in dif);assert ct>0;check.append({'rig':rig.name,'mesh':skin.name,'changed_vertices':ct,'max_local_displacement':max(dif),'action':g['action'],'rig_sha256':d['sources'][g['source_ref']]['sha256']})
s.frame_set(1);bpy.context.view_layer.update();
for area in bpy.context.screen.areas if bpy.context.screen else []:
 if area.type=='VIEW_3D':area.spaces.active.region_3d.view_perspective='CAMERA';area.spaces.active.overlay.show_overlays=False;area.spaces.active.shading.color_type='OBJECT'
for ob in bpy.context.selected_objects:ob.select_set(False)
args.out.parent.mkdir(exist_ok=True,parents=True);bpy.ops.wm.save_as_mainfile(filepath=str(args.out.resolve()),compress=True);receipt={'manifest_sha256':mh,'builder_sha256':c.digest(Path(__file__)),'validator_sha256':c.digest(Path(__file__).with_name('contract.py')),'blend_sha256':c.digest(args.out),'gate':gate,'scene_instances':len(roots),'root_objects':sorted(roots),'blender':bpy.app.version_string,'rig_tests':check,'frame_range':[s.frame_start,s.frame_end],'camera':s.camera.name,'source_rig_sha256':check[0]['rig_sha256'] if check else None,'mode':'manifest only; source files are checked for provenance, not consulted for additional scene placements','modeling_inputs':['manifest','declared native object libraries']};args.receipt.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print('MANIFEST BUILD OK',len(roots),'instances',mh,flush=True)
