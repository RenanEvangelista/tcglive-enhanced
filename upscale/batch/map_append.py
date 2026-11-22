# map_append.py <docs_dir> <cache_dir> : marks cards from _staging/rows.tsv as
# processada_2k in card_map (UPSERT: updates existing and adds new).
# Avoids the label drift that made finished cards reappear as "new".
import csv,json,os,sys
from collections import Counter
D,C=sys.argv[1],sys.argv[2]
new={}
for l in open(os.path.join(D,'_staging','rows.tsv')):
    l=l.rstrip('\n')
    if not l: continue
    cid,h,by,sha=l.split('\t'); p=cid.split('_')
    rel=f"{cid}/{h}/__data"; dp=os.path.join(C,cid,h,'__data')
    mt=str(int(os.path.getmtime(dp)*1000)) if os.path.exists(dp) else ''
    new[cid]={"card_id":cid,"type":"card","set":p[0],"lang":p[1],"number":p[2],
      "state":"processada_2k","has_data":"True","hash":h,"bytes":by,"mtime_ms":mt,
      "sha256":sha,"has_backup":"False","cache_rel":rel,"backup_rel":""}
with open(os.path.join(D,'card_map.csv')) as f:
    rd=csv.DictReader(f); fields=rd.fieldnames; rows=list(rd)
idx={r['card_id']:r for r in rows}
added=updated=0
for cid,rec in new.items():
    if cid in idx:
        r=idx[cid]
        if r.get('state')!='processada_2k': updated+=1
        for k in fields:
            if k in rec: r[k]=rec[k]
    else:
        rows.append({k:rec.get(k,'') for k in fields}); added+=1
with open(os.path.join(D,'card_map.csv'),'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
    [w.writerow({k:r.get(k,'') for k in fields}) for r in rows]
json.dump(rows,open(os.path.join(D,'card_map.json'),'w'),ensure_ascii=False,indent=0)
print("add",added,"upd",updated,"total",len(rows),dict(Counter(r['state'] for r in rows)))
