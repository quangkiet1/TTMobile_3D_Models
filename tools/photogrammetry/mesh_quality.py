"""Measure reconstructed surface boundaries; a valid GLB alone is not a complete scan."""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

from validate_glb import validate


def audit(path):
    if path.stat().st_size>100*1024**2:
        raise ValueError('GLB exceeds the Android library limit')
    metadata=validate(path,require_embedded=True,require_texture=False)
    raw=path.read_bytes();size=struct.unpack_from('<I',raw,12)[0]
    document=json.loads(raw[20:20+size]);binary=memoryview(raw)[28+size:]
    def accessor(index):
        item=document['accessors'][index];view=document['bufferViews'][item['bufferView']]
        dtype=np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[item['componentType']])
        columns={'SCALAR':1,'VEC3':3}[item['type']]
        return np.ndarray((item['count'],columns),dtype=dtype,buffer=binary,
            offset=view.get('byteOffset',0)+item.get('byteOffset',0),
            strides=(view.get('byteStride',columns*dtype.itemsize),dtype.itemsize)).copy()
    active=document.get('scene',0);pending=list(document['scenes'][active]['nodes']);meshes=set();visited=set()
    while pending:
        index=pending.pop()
        if index in visited:continue
        visited.add(index);node=document['nodes'][index];pending.extend(node.get('children',[]))
        if 'mesh' in node:meshes.add(node['mesh'])
    vertices=[];faces=[];offset=0
    for index in sorted(meshes):
        for primitive in document['meshes'][index]['primitives']:
            if primitive.get('mode',4)!=4:continue
            points=accessor(primitive['attributes']['POSITION']).astype(np.float64)
            indices=accessor(primitive['indices']).ravel() if 'indices' in primitive else np.arange(len(points))
            vertices.append(points);faces.append(indices.reshape(-1,3).astype(np.int64)+offset);offset+=len(points)
    points=np.vstack(vertices);triangles=np.vstack(faces)
    diagonal=float(np.linalg.norm(np.ptp(points,axis=0)))
    if diagonal<=0:raise ValueError('Degenerate mesh bounds')
    tolerance=diagonal*1e-7
    _,first,inverse=np.unique(np.rint(points/tolerance).astype(np.int64),axis=0,return_index=True,return_inverse=True)
    welded=points[first];triangles=inverse[triangles]
    valid=(triangles[:,0]!=triangles[:,1])&(triangles[:,1]!=triangles[:,2])&(triangles[:,0]!=triangles[:,2])
    degenerate=int((~valid).sum());triangles=triangles[valid]
    all_edges=np.sort(np.vstack([triangles[:,[0,1]],triangles[:,[1,2]],triangles[:,[2,0]]]),axis=1)
    edges,counts=np.unique(all_edges,axis=0,return_counts=True);boundary=edges[counts==1]
    adjacency={}
    for a,b in boundary:
        adjacency.setdefault(int(a),set()).add(int(b));adjacency.setdefault(int(b),set()).add(int(a))
    remaining=set(adjacency);components=[]
    while remaining:
        stack=[min(remaining)];found=set()
        while stack:
            index=stack.pop()
            if index in found:continue
            found.add(index);stack.extend(adjacency[index]-found)
        remaining-=found
        components.append({'vertices':len(found),'span_fraction':float(np.linalg.norm(np.ptp(welded[list(found)],axis=0))/diagonal),
                           'simple_closed_loop':all(len(adjacency[index])==2 for index in found)})
    return {'sha256':metadata['sha256'],'triangles':metadata['triangles'],'welded_vertices':len(welded),
            'weld_tolerance_relative_to_diagonal':1e-7,'degenerate_faces_after_weld':degenerate,
            'unique_edges':len(edges),'boundary_edges':len(boundary),'nonmanifold_edges':int((counts>2).sum()),
            'boundary_edge_fraction':float(len(boundary)/len(edges)) if len(edges) else None,
            'boundary_components':sorted(components,key=lambda c:-c['span_fraction']),
            'largest_boundary_span_fraction':max((c['span_fraction'] for c in components),default=0),
            'topologically_closed':len(boundary)==0 and not (counts>2).any() and degenerate==0,
            'note':'Read-only mesh-local topology audit, welds UV seams. Closure is not proof of shape accuracy or observed surface coverage.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError('Refusing to overwrite a previous audit')
    report=audit(args.model);args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='boundary_components'},indent=2))


if __name__=='__main__':main()
