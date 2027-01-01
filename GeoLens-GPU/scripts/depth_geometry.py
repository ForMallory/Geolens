"""Build a colored, relative-depth mesh for visible surfaces only.
No assumed real dimensions, no guessed rear geometry, no actual camera pose."""
from __future__ import annotations
import numpy as np, struct, json
from pathlib import Path
from PIL import Image
def geometry(rgb, depth, exclude=None, max_side=192):
    rgb=np.asarray(rgb,dtype=np.uint8)
    depth=np.asarray(depth,dtype=np.float32)
    if rgb.shape[:2]!=depth.shape or not np.isfinite(depth).any():raise ValueError("invalid image/depth")
    h,w=depth.shape;scale=min(1,max_side/max(h,w));W=max(2,round(w*scale));H=max(2,round(h*scale))
    img=np.asarray(Image.fromarray(rgb).resize((W,H),Image.Resampling.BILINEAR))
    d=np.asarray(Image.fromarray(depth).resize((W,H),Image.Resampling.BILINEAR),dtype=np.float32)
    valid=np.isfinite(d)
    if exclude is not None:
        exc=np.asarray(Image.fromarray(np.asarray(exclude,np.uint8)).resize((W,H),Image.Resampling.NEAREST))
        valid &= exc==0
    if not valid.any():raise ValueError('no valid visible pixels')
    lo,hi=np.percentile(d[valid],[2,98]);span=max(1e-6,float(hi-lo))
    # Depth Anything relative prediction: larger = closer. Normalize robustly.
    inv=np.clip((d-lo)/span,0,1)
    z=1.0+0.7*(1.0-inv)
    y,x=np.meshgrid(np.arange(H),np.arange(W),indexing='ij')
    # The focal angle is a visualization assumption, not recovered calibration.
    focal=max(H,W)/1.05
    vertices=np.stack([(x-(W-1)/2)*z/focal,((H-1)/2-y)*z/focal,-z],axis=-1).astype('<f4')
    good=valid.ravel();index=np.full(H*W,-1,np.int64);index[good]=np.arange(good.sum())
    ids=np.arange(H*W).reshape(H,W)
    faces=np.concatenate([np.stack([ids[:-1,:-1],ids[1:,:-1],ids[:-1,1:]],axis=-1).reshape(-1,3),np.stack([ids[:-1,1:],ids[1:,:-1],ids[1:,1:]],axis=-1).reshape(-1,3)])
    # No triangle across strong depth discontinuities or excluded sky.
    zv=z.ravel();keep=good[faces].all(axis=1)&((np.ptp(zv[faces],axis=1))<=.12)
    faces=index[faces[keep]].astype('<u4')
    return vertices.reshape(-1,3)[good],img.reshape(-1,3)[good],faces,{'grid':[H,W],'relative_depth_p02':float(lo),'relative_depth_p98':float(hi),'excluded_fraction':float(1-good.mean()),'vertices':int(good.sum()),'triangles':int(len(faces)),'units':'normalized visualization units, not meters','focal_length':'assumed, uncalibrated','edge_threshold_normalized_z':.12}
def glb(path,verts,colors,faces):
    """Minimal GLB 2.0 with vertex colors; points fallback for no triangles."""
    verts=np.ascontiguousarray(verts,dtype='<f4');colors=np.ascontiguousarray(colors,dtype=np.uint8)
    faces=np.ascontiguousarray(faces.reshape(-1),dtype='<u4')
    blobs=[];views=[];accessors=[]
    def buf(arr,ctype,typ,target,normalized=False):
        start=sum(len(b) for b in blobs);raw=arr.tobytes()
        views.append({'buffer':0,'byteOffset':start,'byteLength':len(raw),'target':target});blobs.append(raw+b'\x00'*((-len(raw))%4))
        acc={'bufferView':len(views)-1,'componentType':ctype,'count':len(arr),'type':typ}
        if normalized:acc['normalized']=True
        if typ=='VEC3' and ctype==5126:acc.update(min=arr.min(0).tolist(),max=arr.max(0).tolist())
        accessors.append(acc);return len(accessors)-1
    p=buf(verts,5126,'VEC3',34962);c=buf(colors,5121,'VEC3',34962,True)
    prim={'attributes':{'POSITION':p,'COLOR_0':c},'mode':4 if len(faces) else 0,'material':0}
    if len(faces):prim['indices']=buf(faces,5125,'SCALAR',34963)
    content=b''.join(blobs)
    doc={'asset':{'version':'2.0','generator':'GeoLens relative depth visualization'},'buffers':[{'byteLength':len(content)}],'bufferViews':views,'accessors':accessors,'meshes':[{'primitives':[prim]}],'nodes':[{'mesh':0}],'scenes':[{'nodes':[0]}],'scene':0,'materials':[{'doubleSided':True,'pbrMetallicRoughness':{'metallicFactor':0,'roughnessFactor':1},'extensions':{'KHR_materials_unlit':{}}}],'extensionsUsed':['KHR_materials_unlit']}
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    out=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(content))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(content),b'BIN\0')+content
    path=Path(path);tmp=path.with_suffix('.tmp');tmp.write_bytes(out);tmp.replace(path)
