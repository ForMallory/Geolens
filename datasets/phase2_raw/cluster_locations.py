"""Group raw image coordinates by Haversine proximity for split planning."""
import json,math,csv,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parent
rows=[json.loads(line) for line in (ROOT/'manifest.jsonl').read_text(encoding='utf-8').splitlines()]
def distance_km(a,b):
    la,lb=math.radians(a['latitude']),math.radians(b['latitude'])
    h=math.sin((lb-la)/2)**2+math.cos(la)*math.cos(lb)*math.sin(math.radians(b['longitude']-a['longitude'])/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(h)))
dist={(i,j):distance_km(a,b) for i,a in enumerate(rows) for j,b in enumerate(rows) if i<j}
def clusters(threshold):
    parent=list(range(len(rows)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for (i,j),v in dist.items():
        if v<=threshold:parent[find(j)]=find(i)
    ids={}
    for i in range(len(rows)):
        k=find(i)
        if k not in ids:ids[k]=len(ids)+1
    return [ids[find(i)] for i in range(len(rows))]
a,b=clusters(1.0),clusters(10.0)
with (ROOT/'spatial_clusters.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['group_id','coordinate_cluster_1km','coordinate_cluster_10km','nearest_group_id','nearest_distance_km'])
    for i,r in enumerate(rows):
        km,j=min((dist[min(i,k),max(i,k)],k) for k in range(len(rows)) if k!=i)
        w.writerow([r['group_id'],f'C1_{a[i]:03}',f'C10_{b[i]:03}',rows[j]['group_id'],round(km,4)])
for th,groups in [(1,a),(10,b)]:
    n=collections.Counter(groups)
    print(f'{th} km: {len(n)} coordinate clusters; multi-image clusters={sum(x>1 for x in n.values())}; max={max(n.values())}')
