import json,urllib.request,os,io,random,sys
import pyarrow.parquet as pq, cv2, numpy as np
B="https://huggingface.co/api/datasets/common-canvas/commoncatalog-cc-by/tree/main/%d?recursive=1"
R="https://huggingface.co/datasets/common-canvas/commoncatalog-cc-by/resolve/main/"
random.seed(3); files=[]
for d in range(1,12):
    try: L=json.load(urllib.request.urlopen(B%d))
    except Exception as e: print(d,e); continue
    files+=[(x['path'],x['size']) for x in L if x['type']=='file' and ('2048-4096' in x['path'] or '4096+' in x['path']) and 4e7<x['size']<3.2e8]
random.shuffle(files); print(len(files),flush=True)
cred=open('data/credits.tsv','w'); n=0; N=int(sys.argv[1])
for p,s in files:
    if n>=N: break
    try:
        urllib.request.urlretrieve(R+p,'data/t.parquet'); t=pq.ParquetFile('data/t.parquet')
        if n==0: print(t.schema_arrow.names,flush=True)
        k=0
        for b in t.iter_batches(batch_size=8):
            for r in b.to_pylist():
                key='jpg' if 'jpg' in r else 'image'
                raw=r[key]; raw=raw['bytes'] if isinstance(raw,dict) else raw
                im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
                if im is None: continue
                f=900/min(im.shape[:2])
                if f>.5: continue
                im=cv2.resize(im,None,fx=f,fy=f,interpolation=cv2.INTER_AREA)
                if cv2.Laplacian(cv2.cvtColor(im,6),cv2.CV_32F).std()<6: continue
                c=im.shape; im=im[(c[0]-900)//2:(c[0]-900)//2+900,(c[1]-900)//2:(c[1]-900)//2+900]
                if im.shape[:2]!=(900,900): continue
                cv2.imwrite(f'data/photos/{n:05d}.png',im,[cv2.IMWRITE_PNG_COMPRESSION,1]); n+=1;k+=1
                cred.write('\t'.join(str(r.get(q,'')).replace('\t',' ') for q in('photoid','unickname','licensename','pageurl'))+'\n')
                if k>=60 or n>=N: break
            if k>=60 or n>=N: break
        cred.flush(); print(n,p[:60],flush=True)
    except Exception as e: print('err',e,flush=True)
os.path.exists('data/t.parquet') and os.remove('data/t.parquet')
