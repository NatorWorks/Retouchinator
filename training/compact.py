"""Grosse Modelle kleiner ablegen: Gewichte als int8 je Kanal, beim Laden wieder float32. python compact.py ein.onnx aus.onnx"""
import sys,onnx,numpy as np,os
from onnx import numpy_helper as nh,helper as oh,TensorProto as TP
m=onnx.load(sys.argv[1]);g=m.graph;halves={n.input[0]:n for n in g.node if n.op_type=='Cast' and n.input[0].endswith('_h')};ini=[];new=[];drop=set()
for t in g.initializer:
    c=halves.get(t.name)
    if c is None: ini.append(t);continue
    a=nh.to_array(t).astype(np.float32)
    if a.ndim<2 or a.size<20000: ini.append(t);continue
    ax=1 if a.ndim==2 else 0;o=tuple(i for i in range(a.ndim) if i!=ax);s=np.maximum(np.abs(a).max(o),1e-8)/127;sh=[-1 if i==ax else 1 for i in range(a.ndim)];q=np.clip(np.round(a/s.reshape(sh)),-127,127).astype(np.int8);b=c.output[0]
    ini+=[nh.from_array(q,b+'_q'),nh.from_array(s.astype(np.float32),b+'_s'),nh.from_array(np.zeros(len(s),np.int8),b+'_z')];new.append(oh.make_node('DequantizeLinear',[b+'_q',b+'_s',b+'_z'],[b],axis=ax));drop.add(c.output[0])
rest=[n for n in g.node if not(n.op_type=='Cast' and n.output[0] in drop)]
del g.initializer[:];g.initializer.extend(ini);del g.node[:];g.node.extend(new+rest);onnx.save(m,sys.argv[2]);print(sys.argv[2],os.path.getsize(sys.argv[2])//10**6,'MB')
