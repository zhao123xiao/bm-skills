"""Convert official Open Model Zoo human-pose-estimation-3d checkpoint to OpenVINO IR."""
import argparse,sys
from pathlib import Path
import torch
import openvino as ov

def main():
 p=argparse.ArgumentParser();p.add_argument('--model-dir',required=True);p.add_argument('--out',required=True);p.add_argument('--device',default='GPU');a=p.parse_args()
 model_dir=Path(a.model_dir);out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(model_dir))
 from model.with_mobilenet import PoseEstimationWithMobileNet
 ckpt=model_dir/'human-pose-estimation-3d-0001.pth'
 model=PoseEstimationWithMobileNet(is_convertible_by_mo=True)
 state=torch.load(str(ckpt),map_location='cpu',weights_only=False)
 if isinstance(state,dict) and 'state_dict' in state:state=state['state_dict']
 model.load_state_dict(state);model.eval()
 ov_model=ov.convert_model(model,example_input=torch.zeros([1,3,256,448]),input=[1,3,256,448])
 ov.save_model(ov_model,out)
 core=ov.Core();compiled=core.compile_model(str(out),a.device)
 print({'xml':str(out),'inputs':[str(x.partial_shape) for x in compiled.inputs],'outputs':[str(x.partial_shape) for x in compiled.outputs],'device':a.device})
if __name__=='__main__':main()
