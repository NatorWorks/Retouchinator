"""eigene Netze nach ONNX: python training/export_own.py stars|noise"""
import sys,os,torch;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from net import UNet;from export import exp
for k in sys.argv[1:]:
    n=UNet(3 if k=='stars' else 4);n.load_state_dict(torch.load(f'train/{k}.pt',weights_only=True)['m']);exp(n,torch.rand(1,n.cin,512,512),f"models/{dict(stars='stars',noise='denoise')[k]}.onnx",['x'],['y'])
