"""Netz der beiden selbst trainierten Modelle (Entrauschen, Sterne entfernen)."""
import torch, torch.nn as nn, torch.nn.functional as F
class Block(nn.Module):
    def __init__(s,c):
        super().__init__(); s.a=nn.Conv2d(c,c,3,1,1); s.b=nn.Conv2d(c,c,3,1,1); nn.init.zeros_(s.b.weight); nn.init.zeros_(s.b.bias)
    def forward(s,x): return x+s.b(F.relu(s.a(x)))
class UNet(nn.Module):
    """Pixel-Unshuffle + residuales U-Net; Eingang wird als Rest korrigiert. Kantenlaenge durch 16 teilbar."""
    def __init__(s,cin=4,w=(32,64,128,160),n=(1,1,1,2)):
        super().__init__(); s.cin=cin
        s.head=nn.Conv2d(cin*4,w[0],3,1,1)
        s.enc=nn.ModuleList(nn.Sequential(*[Block(w[i]) for _ in range(n[i])]) for i in range(3))
        s.down=nn.ModuleList(nn.Conv2d(w[i],w[i+1],2,2) for i in range(3))
        s.mid=nn.Sequential(*[Block(w[3]) for _ in range(n[3])])
        s.up=nn.ModuleList(nn.Sequential(nn.Conv2d(w[i+1],w[i]*4,1),nn.PixelShuffle(2)) for i in range(3))
        s.dec=nn.ModuleList(nn.Sequential(*[Block(w[i]) for _ in range(n[i])]) for i in range(3))
        s.tail=nn.Conv2d(w[0],12,3,1,1); nn.init.zeros_(s.tail.weight); nn.init.zeros_(s.tail.bias)
    def forward(s,x):
        h=s.head(F.pixel_unshuffle(x,2)); k=[]
        for i in range(3): h=s.enc[i](h); k.append(h); h=s.down[i](h)
        h=s.mid(h)
        for i in (2,1,0): h=s.dec[i](s.up[i](h)+k[i])
        return x[:,:3]+F.pixel_shuffle(s.tail(h),2)
