"""ARCHIVED 2026-11-23: experimental L3 adapter; not part of the default production workflow.
See references/l3-local-first.md and archive/l3-motion-adapter/README.md.

Windows-side OpenVINO backend for WSL L3 Motion Adapter."""
from __future__ import annotations
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from openvino import Core


def inspect(args):
    core=Core(); result={'devices':[]}
    for device in core.available_devices:
        row={'device':device}
        try:row['full_name']=core.get_property(device,'FULL_DEVICE_NAME')
        except Exception:pass
        result['devices'].append(row)
    for name,path,shape in [('detector',args.detector,None),('pose2d',args.vitpose,[1,3,256,192])]+([('pose3d',args.pose3d,[1,3,256,448])] if args.pose3d else []):
        model=core.read_model(path)
        if shape:
            try:model.reshape({model.input(0):shape})
            except Exception:pass
        record={'inputs':[str(x.partial_shape) for x in model.inputs],'outputs':[str(x.partial_shape) for x in model.outputs],'compile':{}}
        for dev in (core.available_devices if args.device=='AUTO' else [args.device]):
            try:core.compile_model(model,dev);record['compile'][dev]='ok'
            except Exception as e:record['compile'][dev]=f'error: {e}'
        result[name]=record
    print(json.dumps(result,ensure_ascii=False))


BODY_PARTS_KPT_IDS=[[1,2],[1,5],[2,3],[3,4],[5,6],[6,7],[1,8],[8,9],[9,10],[1,11],[11,12],[12,13],[1,0],[0,14],[14,16],[0,15],[15,17],[2,16],[5,17]]
BODY_PARTS_PAF_IDS=[[12,13],[20,21],[14,15],[16,17],[22,23],[24,25],[0,1],[2,3],[4,5],[6,7],[8,9],[10,11],[28,29],[30,31],[34,35],[32,33],[36,37],[18,19],[26,27]]
MAP_ID_TO_PANOPTIC=[1,0,9,10,11,3,4,5,12,13,14,6,7,8,15,16,17,18]
LIMBS=[[18,17,1],[16,15,1],[5,4,3],[8,7,6],[11,10,9],[14,13,12]]

def resize_chw(array, scale):
    # Bilinear resize matching the OpenVINO notebook postprocess, without cv2 dependency.
    from PIL import Image,ImageDraw
    planes=[]
    h,w=array.shape[1:]
    for plane in array:
        im=Image.fromarray(plane.astype(np.float32),mode='F')
        planes.append(np.asarray(im.resize((w*scale,h*scale),Image.Resampling.BILINEAR),dtype=np.float32))
    return np.stack(planes)

def extract_omz_poses(heatmaps,pafs):
    heatmaps=resize_chw(heatmaps,4);pafs=resize_chw(pafs,4)
    all_by_type=[];total=0
    for heat in heatmaps:
        heat=heat.copy();heat[heat<0.1]=0
        pad=np.pad(heat,((2,2),(2,2)))
        center=pad[1:-1,1:-1];left=pad[1:-1,2:];right=pad[1:-1,:-2];up=pad[2:,1:-1];down=pad[:-2,1:-1]
        peaks=(center>left)&(center>right)&(center>up)&(center>down)
        peaks=peaks[1:-1,1:-1]
        coords=list(zip(np.nonzero(peaks)[1],np.nonzero(peaks)[0]));coords.sort(key=lambda v:v[0])
        selected=[]
        for x,y in coords:
            if any((x-sx)**2+(y-sy)**2<36 for sx,sy in selected):continue
            selected.append((x,y))
        vals=[(x,y,float(heat[y,x]),total+j) for j,(x,y) in enumerate(selected)]
        total+=len(vals);all_by_type.append(vals)
    keypoints=np.array([v for row in all_by_type for v in row],dtype=np.float32)
    if not len(keypoints):return np.empty((0,58),np.float32),keypoints
    entries=[]
    def line_samples(a,b,n=10):return np.linspace(a,b,n)
    for part_id,(ka,kb) in enumerate(BODY_PARTS_KPT_IDS):
        aa,bb=all_by_type[ka],all_by_type[kb]
        if not aa and not bb:continue
        if not aa or not bb:
            source=bb if not aa else aa; joint=kb if not aa else ka
            for kp in source:
                if not any(e[joint]==kp[3] for e in entries):
                    e=np.full(20,-1.,np.float32);e[joint]=kp[3];e[-1]=1;e[-2]=kp[2];entries.append(e)
            continue
        paf=pafs[BODY_PARTS_PAF_IDS[part_id]];connections=[]
        for ia,a in enumerate(aa):
            for ib,b in enumerate(bb):
                vec=np.array([b[0]-a[0],b[1]-a[1]],np.float32);norm=np.linalg.norm(vec)
                if norm==0:continue
                vec/=norm;points=line_samples(np.array(a[:2]),np.array(b[:2]))
                passed=[];scores=[]
                for px,py in points.astype(int):
                    px=max(0,min(paf.shape[2]-1,px));py=max(0,min(paf.shape[1]-1,py))
                    score=float(np.dot(vec,paf[:,py,px]))
                    if score>0.05:passed.append(score);scores.append(score)
                ratio=len(passed)/10
                if passed and ratio>0.8:
                    avg=float(np.mean(passed))+min((pafs.shape[1]//2)/norm-1,0)
                    if avg>0:connections.append((avg,ia,ib))
        useda=set();usedb=set();chosen=[]
        for score,ia,ib in sorted(connections,reverse=True):
            if ia not in useda and ib not in usedb:chosen.append((ia,ib,score));useda.add(ia);usedb.add(ib)
        if part_id==0:
            entries=[]
            for ia,ib,score in chosen:
                e=np.full(20,-1.,np.float32);e[ka]=aa[ia][3];e[kb]=bb[ib][3];e[-1]=2;e[-2]=aa[ia][2]+bb[ib][2]+score;entries.append(e)
        elif part_id in (17,18):
            for ia,ib,score in chosen:
                for e in entries:
                    if e[ka]==aa[ia][3] and e[kb]==-1:e[kb]=bb[ib][3]
                    elif e[kb]==bb[ib][3] and e[ka]==-1:e[ka]=aa[ia][3]
        else:
            for ia,ib,score in chosen:
                attached=False
                for e in entries:
                    if e[ka]==aa[ia][3]:e[kb]=bb[ib][3];e[-1]+=1;e[-2]+=bb[ib][2]+score;attached=True
                if not attached:
                    e=np.full(20,-1.,np.float32);e[ka]=aa[ia][3];e[kb]=bb[ib][3];e[-1]=2;e[-2]=aa[ia][2]+bb[ib][2]+score;entries.append(e)
    entries=[e for e in entries if e[-1]>=3 and e[-2]/max(1,e[-1])>=0.2]
    poses=[]
    for e in entries:
        row=np.full(55,-1.,np.float32)
        for k in range(18):
            if e[k]>=0:
                q=keypoints[int(e[k])];row[k*3:k*3+3]=q[:3]
        row[-1]=e[-2];poses.append(row)
    return np.asarray(poses,dtype=np.float32).reshape(-1,55),keypoints

def decode_omz3d(outputs):
    features=np.asarray(outputs[0])[0];heat=np.asarray(outputs[1])[0];paf=np.asarray(outputs[2])[0]
    poses,_=extract_omz_poses(heat[:-1],paf)
    decoded=[]
    for pose in poses:
        pose2d=np.full((19,3),-1.,np.float32)
        for k in range(18):
            if pose[k*3+2]>=0:
                point=pose[k*3:k*3+3].copy();point[:2]/=4.0;pose2d[MAP_ID_TO_PANOPTIC[k]]=point
        pose3d=np.full((19,4),-1.,np.float32)
        for j in range(19):
            if pose2d[j,2]>=0:
                x,y=np.clip(pose2d[j,:2].astype(int),[0,0],[features.shape[2]-1,features.shape[1]-1])
                pose3d[j,:3]=features[j*3:j*3+3,y,x]*1.8
                pose3d[j,3]=pose2d[j,2]
        for limb in LIMBS:
            for src in limb:
                if pose2d[src,2]>0.1:
                    x,y=pose2d[src,:2].astype(int)
                    for dst in limb:
                        if pose2d[dst,2]>=0:pose3d[dst,:3]=features[dst*3:dst*3+3,y,x]*1.8
                    break
        decoded.append({'pose2d':pose2d,'pose3d':pose3d})
    return decoded

def infer(args):
    core=Core();det_model=core.read_model(args.detector);vit_model=core.read_model(args.vitpose)
    try:vit_model.reshape({vit_model.input(0):[1,3,256,192]})
    except Exception:pass
    det=core.compile_model(det_model,args.device);vit=core.compile_model(vit_model,args.device)
    pose3d=None
    if getattr(args,'pose3d',None):
        pmodel=core.read_model(args.pose3d)
        pose3d=core.compile_model(pmodel,args.device)
    files=sorted(Path(args.frames_dir).glob('frame_*.jpg'))
    evidence_dir=Path(args.output).resolve().parent/'keypoint-evidence';evidence_dir.mkdir(parents=True,exist_ok=True)
    rows=[]
    for i,path in enumerate(files):
        im=Image.open(path).convert('RGB');w,h=im.size
        # YOLOv10m fixed 640 square letterbox.
        ratio=min(640/w,640/h);nw,nh=max(1,round(w*ratio)),max(1,round(h*ratio))
        resized=im.resize((nw,nh),Image.Resampling.BILINEAR)
        canvas=Image.new('RGB',(640,640),(114,114,114));canvas.paste(resized,((640-nw)//2,(640-nh)//2))
        din=np.asarray(canvas,dtype=np.float32).transpose(2,0,1)[None]/255.0
        drows=np.asarray(det([din])[det.output(0)]).reshape(-1,6)
        candidates=[]
        for x1,y1,x2,y2,score,cls in drows:
            if int(cls)!=0 or float(score)<0.25:continue
            if max(abs(x1),abs(y1),abs(x2),abs(y2))<=2:x1,y1,x2,y2=x1*640,y1*640,x2*640,y2*640
            x1=(x1-(640-nw)/2)/ratio;x2=(x2-(640-nw)/2)/ratio;y1=(y1-(640-nh)/2)/ratio;y2=(y2-(640-nh)/2)/ratio
            candidates.append((score,[max(0,float(x1)),max(0,float(y1)),min(w,float(x2)),min(h,float(y2))]))
        candidates.sort(reverse=True,key=lambda x:x[0])
        # Class-wise NMS prevents one person from being counted several times.
        kept=[]
        for candidate in candidates:
            x1c,y1c,x2c,y2c=candidate[1];area=max(0,x2c-x1c)*max(0,y2c-y1c);duplicate=False
            for prior in kept:
                x1p,y1p,x2p,y2p=prior[1];ix=max(0,min(x2c,x2p)-max(x1c,x1p));iy=max(0,min(y2c,y2p)-max(y1c,y1p));inter=ix*iy
                union=area+max(0,x2p-x1p)*max(0,y2p-y1p)-inter
                if union>0 and inter/union>0.5:duplicate=True;break
            if not duplicate:kept.append(candidate)
        candidates=kept;box=candidates[0][1] if candidates else [0,0,w,h]
        x1,y1,x2,y2=box;bw=max(2,x2-x1);bh=max(2,y2-y1);cx=(x1+x2)/2;cy=(y1+y2)/2
        cw=max(bh*192/256,bw*1.12);ch=max(bh,bw*256/192*1.12)
        l0=int(np.floor(cx-cw/2));t0=int(np.floor(cy-ch/2));r0=int(np.ceil(cx+cw/2));b0=int(np.ceil(cy+ch/2))
        # Keep the intended aspect ratio at frame borders; PIL pads out-of-bounds crop regions.
        crop=im.crop((l0,t0,r0,b0)).resize((192,256),Image.Resampling.BILINEAR)
        arr=np.asarray(crop,dtype=np.float32)/255.0
        arr=(arr-np.array([0.485,0.456,0.406],np.float32))/np.array([0.229,0.224,0.225],np.float32)
        heat=np.asarray(vit([arr.transpose(2,0,1)[None]])[vit.output(0)])[0]
        keypoints=[]
        for channel in heat:
            yy,xx=np.unravel_index(np.argmax(channel),channel.shape);score=float(channel[yy,xx])
            px=l0+(xx+.5)/channel.shape[1]*(r0-l0);py=t0+(yy+.5)/channel.shape[0]*(b0-t0)
            # Preserve raw activation; it is not a calibrated probability.
            keypoints.append({'x':float(px),'y':float(py),'score':score})
        conf=sum(k['score'] for k in keypoints)/len(keypoints)
        skeleton=None;root=None;pose_space='unknown';scale_basis='unknown';estimated_height=None
        if pose3d is not None and candidates:
            # The OMZ model expects a full-frame 448x256 view and estimates a coarse camera-relative skeleton.
            full3d=im.resize((448,256),Image.Resampling.BILINEAR)
            pimg=np.asarray(full3d,dtype=np.float32)[:,:,::-1];pimg=(pimg-128.0)/255.0
            pout=pose3d([pimg.transpose(2,0,1)[None]])
            decoded=decode_omz3d([pout[pose3d.output(k)] for k in range(3)])
            if decoded:
                target=np.array([cx*448/w,cy*256/h])
                def pose_distance(item):
                    kp=item['pose2d'];valid=kp[:,2]>0.1
                    center=np.mean(kp[valid,:2]*np.array([8.0,8.0]),axis=0) if np.any(valid) else np.array([1e6,1e6])
                    return float(np.linalg.norm(center-target))
                selected=min(decoded,key=pose_distance);decoded3d=selected['pose3d']
                skeleton=decoded3d[:,:3].astype(float).reshape(-1).tolist()
                hips=[decoded3d[j,:3] for j in (6,12) if decoded3d[j,3]>0]
                if hips:root=np.mean(hips,axis=0).astype(float).tolist()
                pose_space='camera_relative';scale_basis='assumed_height_prior';estimated_height=1.8
        sx=args.width/w;sy=args.height/h
        for kp in keypoints:kp['x']*=sx;kp['y']*=sy
        box_source=[box[0]*sx,box[1]*sy,box[2]*sx,box[3]*sy]
        evidence=evidence_dir/f'frame_{i:08d}.png'
        overlay=im.copy();draw=ImageDraw.Draw(overlay)
        if candidates:
            bx=[box[0],box[1],box[2],box[3]];draw.rectangle(bx,outline=(0,255,0),width=2)
            for kp in keypoints:
                if kp['score']>0.05:
                    x=kp['x']/sx;y=kp['y']/sy;draw.ellipse((x-2,y-2,x+2,y+2),fill=(255,40,40))
        overlay.save(evidence,format='PNG')
        digest=hashlib.sha256(evidence.read_bytes()).hexdigest()
        rel=str(Path('keypoint-evidence')/evidence.name).replace('\\','/')
        identity='no_detection' if not candidates else ('ambiguous_multi_person' if len(candidates)>1 else 'single_person_unverified')
        frame_status='unknown' if not candidates else ('blocked' if len(candidates)>1 else ('observed_3d' if skeleton is not None else 'observed_2d'))
        rows.append({'source_index0':i,'person_id':'person_001','person_count':len(candidates),'identity_status':identity,'bbox_xyxy':box_source,'keypoints2d_133':keypoints,
                     'skeleton3d_coarse':skeleton,'root_candidate':root,'skeleton3d_space':pose_space,'scale_basis':scale_basis,'estimated_height_m':estimated_height,
                     'contacts':{'left_foot':'unknown','right_foot':'unknown','left_palm':'unknown','right_palm':'unknown'},
                     'visibility':'visible' if candidates else 'unknown','confidence':float(candidates[0][0] if candidates else 0.0),
                     'evidence_frame':rel,'evidence_sha256':digest,'status':frame_status,'source_pts':0,'source_frame_sha256':'0'*64})
    Path(args.output).write_text(json.dumps({'frames':rows},ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'frames':len(rows),'device':args.device}))


def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
    i=sp.add_parser('inspect');i.add_argument('--detector',required=True);i.add_argument('--vitpose',required=True);i.add_argument('--pose3d');i.add_argument('--device',required=True);i.set_defaults(func=inspect)
    r=sp.add_parser('infer');r.add_argument('--frames-dir',required=True);r.add_argument('--output',required=True);r.add_argument('--width',type=int,required=True);r.add_argument('--height',type=int,required=True);r.add_argument('--detector',required=True);r.add_argument('--vitpose',required=True);r.add_argument('--device',required=True);r.add_argument('--pose3d');r.set_defaults(func=infer)
    a=p.parse_args();a.func(a)
if __name__=='__main__':main()
