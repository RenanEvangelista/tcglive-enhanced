import json,os,tarfile,subprocess,sys
BLK=sys.argv[1]
rows=[json.loads(l) for l in open(f'/home/claude/bigrun/m_{BLK}.jsonl') if l.strip()]
out='/mnt/user-data/outputs'
for f in os.listdir(out):
    if f.startswith('out.part.') or f in('out.tar','rows.tsv'): os.remove(os.path.join(out,f))
tarp=f'{out}/out.tar'; rowsf=[]
with tarfile.open(tarp,'w') as t:
    for d in rows:
        t.add(d['dst'], arcname=d['rel'])
        c,h,_=d['rel'].split('/'); rowsf.append(f"{c}\t{h}\t{d['dst_bytes']}\t{d['dst_sha256']}")
open(f'{out}/rows.tsv','w').write("\n".join(rowsf)+"\n")
subprocess.run(['split','-b','20m','-d','--suffix-length=2',tarp,f'{out}/out.part.'],check=True)
os.remove(tarp)
parts=sorted(p for p in os.listdir(out) if p.startswith('out.part.'))
base='C:\\Users\\renab\\Documents\\TCGLive_Upscale\\_staging\\'
arr=[{"stagedPath":f'{out}/{p}',"devicePath":base+p} for p in parts]
arr.append({"stagedPath":f'{out}/rows.tsv',"devicePath":base+'rows.tsv'})
json.dump(arr,open(f'/home/claude/bigrun/commit_{BLK}.json','w'))
print("parts:",len(parts),"| entradas:",len(rows))
print(json.dumps(arr))
