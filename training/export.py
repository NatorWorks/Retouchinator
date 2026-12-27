"""Fremdmodelle nach ONNX bringen und Gewichte platzsparend (float16) ablegen; gerechnet wird in float32."""
import sys,torch,onnx,numpy as np,os,torch.nn as nn,torch.nn.functional as F
from onnx import numpy_helper as nh,helper as oh,TensorProto as TP
def shrink(m,out):
    g=m.graph;new=[];nodes=[];ini=[]
    for t in g.initializer:
        a=nh.to_array(t)
        if a.dtype==np.float32 and a.size>1024 and np.abs(a).max()<6e4:
            ini.append(nh.from_array(a.astype(np.float16),t.name+'_h'));nodes.append(oh.make_node('Cast',[t.name+'_h'],[t.name],to=TP.FLOAT,name='c_'+t.name))
        else: ini.append(t)
    rest=list(g.node);
    # Constant-Knoten mit grossen Daten ebenso
    r2=[]
    for n in rest:
        if n.op_type=='Constant' and n.attribute and n.attribute[0].name=='value':
            a=nh.to_array(n.attribute[0].t)
            if a.dtype==np.float32 and a.size>1024: ini.append(nh.from_array(a.astype(np.float16),n.output[0]+'_h'));nodes.append(oh.make_node('Cast',[n.output[0]+'_h'],[n.output[0]],to=TP.FLOAT));continue
        r2.append(n)
    del g.initializer[:];g.initializer.extend(ini);del g.node[:];g.node.extend(nodes+r2);del g.value_info[:];onnx.save(m,out);print(out,os.path.getsize(out)//10**6,'MB')
def exp(net,x,out,names,outs,dyn=None,op=17):
    net.eval();torch.onnx.export(net,x,'/tmp/m.onnx',input_names=names,output_names=outs,dynamic_axes=dyn,opset_version=op,dynamo=False,do_constant_folding=True);shrink(onnx.load('/tmp/m.onnx'),out)
class SRVGG(nn.Module):
    def __init__(s,nf=64,nc=32,up=4):
        super().__init__();b=[nn.Conv2d(3,nf,3,1,1),nn.PReLU(nf)]
        for _ in range(nc):b+=[nn.Conv2d(nf,nf,3,1,1),nn.PReLU(nf)]
        b.append(nn.Conv2d(nf,3*up*up,3,1,1));s.body=nn.ModuleList(b);s.up=nn.PixelShuffle(up)
    def forward(s,x):
        o=x
        for l in s.body:o=l(o)
        return s.up(o)+F.interpolate(x,scale_factor=4,mode='nearest')
if __name__=='__main__':
    w=sys.argv[1:]
    if 'sr' in w:
        a=torch.load('dl/sr.pth',map_location='cpu',weights_only=True)['params'];b=torch.load('dl/srwdn.pth',map_location='cpu',weights_only=True)['params'];n=SRVGG();n.load_state_dict({k:.6*a[k]+.4*b[k] for k in a});exp(n,torch.rand(1,3,64,64),'models/upscale.onnx',['x'],['y'],{'x':{2:'h',3:'w'},'y':{2:'H',3:'W'}})
    if 'sam' in w:
        sys.path.insert(0,'dl/MobileSAM');from mobile_sam import sam_model_registry;from mobile_sam.utils.onnx import SamOnnxModel
        s=sam_model_registry['vit_t'](checkpoint='dl/mobile_sam.pt').eval();exp(s.image_encoder,torch.rand(1,3,1024,1024),'models/sam_encoder.onnx',['x'],['emb'])
        d=SamOnnxModel(s,return_single_mask=False);exp(d,(torch.rand(1,256,64,64),torch.rand(1,5,2)*1024,torch.tensor([[1.,1,1,2,3]]),torch.zeros(1,1,256,256),torch.zeros(1),torch.tensor([1024.,1024.])),'models/sam_decoder.onnx',['image_embeddings','point_coords','point_labels','mask_input','has_mask_input','orig_im_size'],['masks','iou_predictions','low_res_masks'],{'point_coords':{1:'n'},'point_labels':{1:'n'}})
    if 'color' in w:
        sys.path.insert(0,'dl/DDColor')
        from basicsr.archs.ddcolor_arch import DDColor
        n=DDColor(encoder_name='convnext-t',decoder_name='MultiScaleColorDecoder',input_size=[512,512],num_output_channels=2,last_norm='Spectral',do_normalize=False,num_queries=100,num_scales=3,dec_layers=9)
        z=torch.load('dl/ddcolor.pth',weights_only=True,map_location='cpu');print(n.load_state_dict(z.get('params',z),strict=False))
        n.eval()
        with torch.no_grad(): x0=torch.rand(1,3,512,512,generator=torch.manual_seed(0)); r0=n(x0)
        for q in n.modules():
            try: torch.nn.utils.remove_spectral_norm(q)
            except ValueError: pass
        with torch.no_grad(): print('Abweichung ohne spectral_norm-Huelle',float((n(x0)-r0).abs().max()))
        exp(n,torch.rand(1,3,512,512),'models/colorize.onnx',['x'],['ab'])
    for k,f in (('lama','dl/lama_fp32.onnx'),('depth','dl/depth.onnx'),('isnet','dl/isnet.onnx')):
        if k in w: shrink(onnx.load(f),f'models/{ {"lama":"inpaint","depth":"depth","isnet":"isnet"}[k]}.onnx')
