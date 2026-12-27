import sys,os,time,glob,copy,torch,numpy as np,torch.nn.functional as F
sys.path.insert(0,os.path.dirname(__file__)); from net import UNet; from synth import Synth,R
from torch.utils.data import IterableDataset,DataLoader
kind,N=sys.argv[1],int(sys.argv[2]); bs=int(sys.argv[3]) if len(sys.argv)>3 else 12; init=sys.argv[4] if len(sys.argv)>4 else None
out=f'train/{kind}.pt'; files=sorted(glob.glob('data/photos/*.png')); val=files[:40]; tr=files[40:]
dev='cuda' if torch.cuda.is_available() else 'cpu'
class D(IterableDataset):
    def __iter__(s):
        r=R(); d=Synth(list(np.random.default_rng().choice(tr,min(400,len(tr)),False)),128)
        while 1:
            x,y,m=getattr(d,kind)(r); m=np.zeros_like(y[...,:1]) if m is None else m
            yield tuple(torch.from_numpy(np.ascontiguousarray(a.transpose(2,0,1),dtype=np.float32)) for a in (x,y,m))
net=UNet(3 if kind=='stars' else 4).to(dev).to(memory_format=torch.channels_last); prev=0
if os.path.exists(out): z=torch.load(out,weights_only=True); net.load_state_dict(z['m']); prev=z['it']
elif init:
    z=torch.load(init,weights_only=True)['m']; own=net.state_dict(); net.load_state_dict({k:(z[k] if z[k].shape==own[k].shape else own[k]) for k in own})
ema=copy.deepcopy(net); opt=torch.optim.AdamW(net.parameters(),1e-3,(.9,.99),weight_decay=1e-4)
vd=Synth(val,128); vr=R(7); V=[getattr(vd,kind)(vr) for _ in range(96)]; VX=torch.from_numpy(np.stack([v[0].transpose(2,0,1) for v in V]).astype(np.float32)); VY=torch.from_numpy(np.stack([v[1].transpose(2,0,1) for v in V]).astype(np.float32))
psnr=lambda a,b:float((-10*torch.log10(((a.clamp(0,1)-b)**2).mean((1,2,3))+1e-7)).clamp(max=60).mean())
VM=torch.from_numpy(np.stack([np.zeros_like(v[1][...,:1]).transpose(2,0,1) if v[2] is None else v[2].transpose(2,0,1) for v in V]))
def ev(n):
    with torch.no_grad(): P=torch.cat([n(VX[i:i+16].to(dev)).cpu() for i in range(0,96,16)]); q=lambda a:float(-10*torch.log10((((a.clamp(0,1)-VY)**2)*VM).sum()/(VM.sum()*3+1))) if VM.sum()>0 else 0; return f'{psnr(P,VY):.2f} (Sternpixel {q(P):.2f}, vorher {q(VX[:,:3]):.2f})'
print('params',sum(p.numel() for p in net.parameters()),'input psnr',psnr(VX[:,:3],VY),flush=True)
t0=time.time(); it=0; tot=0; bad=0; avg=1
for x,y,m in DataLoader(D(),bs,num_workers=1,prefetch_factor=4):
    f=(it+prev)/N
    if f>=1: break
    lr=8e-4*(min(1,it/200))*(.5*(1+np.cos(np.pi*f))*.99+.01)
    for g in opt.param_groups: g['lr']=lr
    x,y,m=x.to(dev),y.to(dev),m.to(dev); x=x.to(memory_format=torch.channels_last); p=net(x); d=(p-y); w=1+3*m
    loss=(w*torch.sqrt(d*d+1e-6)).mean()+.3*((d[...,1:]-d[...,:-1]).abs().mean()+(d[:,:,1:]-d[:,:,:-1]).abs().mean())
    L=float(loss.detach())
    if not np.isfinite(L): bad+=1; continue      # defektes Paar nie ins Netz lassen
    it+=1; avg=L if it==1 else min(.99*avg+.01*L,avg*1.02); tot+=L
    if it>50 and L>6*avg: bad+=1; continue
    opt.zero_grad(); loss.backward(); gn=torch.nn.utils.clip_grad_norm_(net.parameters(),.3); (opt.step() if torch.isfinite(gn) else None)
    b=min(.999,it/(it+100))
    with torch.no_grad():
        for a,c in zip(ema.parameters(),net.parameters()): a.lerp_(c,1-b)
    if it%500==0: print(it+prev,f'{(time.time()-t0)/60:.1f}min loss {tot/500:.4f} val {ev(ema)} dB skip {bad}',flush=True); tot=0; torch.save({'m':ema.state_dict(),'it':it+prev},out)
torch.save({'m':ema.state_dict(),'it':it+prev},out); print('fertig',it+prev,f'val {ev(ema)} dB',flush=True)
