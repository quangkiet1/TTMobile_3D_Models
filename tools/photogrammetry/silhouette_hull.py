"""Explicitly estimated surface from reviewed silhouettes, never a measured scan.

Experimental CLI only. Requires explicit consent and input-specific reviewed masks.
No hidden fallback in the reconstruction worker. Does not claim metric accuracy.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import struct
import time

import cv2
import numpy as np

from isolate_object import accessor, cameras, decode, project, write_glb
from orient_glb import camera_up


def largest_component(volume):
    shape=volume.shape;flat=volume.ravel();visited=np.zeros(flat.size,bool);best=[]
    steps=[shape[1]*shape[2],shape[2],1]
    for seed in np.flatnonzero(flat):
        if visited[seed]:continue
        queue=deque([int(seed)]);visited[seed]=True;found=[]
        while queue:
            current=queue.popleft();found.append(current)
            coordinates=[current//steps[0],current//steps[1]%shape[1],current%shape[2]]
            for axis,step in enumerate(steps):
                for direction in (-1,1):
                    if not 0<=coordinates[axis]+direction<shape[axis]:continue
                    neighbor=current+step*direction
                    if flat[neighbor] and not visited[neighbor]:visited[neighbor]=True;queue.append(neighbor)
        if len(found)>len(best):best=found
    result=np.zeros(flat.size,bool);result[best]=True
    return result.reshape(shape)


def smooth(points,faces,iterations=10):
    edges=np.unique(np.sort(np.vstack([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1),axis=0)
    source=np.r_[edges[:,0],edges[:,1]];target=np.r_[edges[:,1],edges[:,0]]
    counts=np.bincount(source,minlength=len(points));points=points.copy()
    for _ in range(iterations):
        for weight in (.45,-.47):
            average=np.column_stack([np.bincount(source,weights=points[target,axis],minlength=len(points)) for axis in range(3)])
            average/=np.maximum(counts,1)[:,None];points+=weight*(average-points)
    return points


def tetra_surface(volume,lower,spacing):
    """Consistent six-tetrahedron cubes avoid nonmanifold voxel edge contacts."""
    field=np.pad(volume,1);offsets=np.array([[0,0,0],[1,0,0],[0,1,0],[1,1,0],
                                           [0,0,1],[1,0,1],[0,1,1],[1,1,1]])
    cube_shape=np.array(field.shape)-1
    values=np.stack([field[o[0]:o[0]+cube_shape[0],o[1]:o[1]+cube_shape[1],o[2]:o[2]+cube_shape[2]]
                     for o in offsets],axis=-1)
    mixed=np.any(values,axis=-1)&~np.all(values,axis=-1)
    origins=np.argwhere(mixed);values=values[mixed];triangles=[]
    for tet in [[0,1,3,7],[0,3,2,7],[0,2,6,7],[0,6,4,7],[0,4,5,7],[0,5,1,7]]:
        codes=np.sum(values[:,tet]*(1<<np.arange(4)),axis=1)
        for code in range(1,15):
            base=origins[codes==code]
            if not len(base):continue
            inside=[i for i in range(4) if code&(1<<i)];outside=[i for i in range(4) if not code&(1<<i)]
            if len(inside)==1:
                edges=[(inside[0],j) for j in outside];parts=[[0,1,2]]
            elif len(outside)==1:
                edges=[(i,outside[0]) for i in inside];parts=[[0,1,2]]
            else:
                a,b=inside;c,d=outside;edges=[(a,c),(a,d),(b,d),(b,c)];parts=[[0,1,2],[0,2,3]]
            local=np.array([offsets[tet[i]]+offsets[tet[j]] for i,j in edges])
            outward=offsets[np.array(tet)[outside]].mean(0)-offsets[np.array(tet)[inside]].mean(0)
            for part in parts:
                triplet=local[part].copy()
                if np.dot(np.cross(triplet[1]-triplet[0],triplet[2]-triplet[0]),outward)<0:
                    triplet=triplet[[0,2,1]]
                triangles.append(base[:,None,:]*2+triplet[None,:,:])
    corners=np.vstack(triangles);unique,inverse=np.unique(corners.reshape(-1,3),axis=0,return_inverse=True)
    # field padding shifted grid centers by one voxel.
    points=lower+(unique*.5-.5)*spacing
    return points,inverse.reshape(-1,3)


def save_mesh(points,faces,path):
    header=('ply\nformat binary_little_endian 1.0\ncomment Estimated silhouette visual hull; not measured hidden geometry\n'
        f'element vertex {len(points)}\nproperty float x\nproperty float y\nproperty float z\n'
        f'element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n').encode()
    packed=np.empty(len(faces),dtype=[('count','u1'),('indices','<i4',(3,))]);packed['count']=3;packed['indices']=faces
    with path.open('xb') as output:output.write(header);output.write(points.astype('<f4').tobytes());output.write(packed.tobytes())


def estimated_glb(points,faces,path,report):
    p=points.astype('<f4');f=faces.astype('<u4').ravel();binary=p.tobytes()+f.tobytes()
    doc={'asset':{'version':'2.0','generator':'CMP177 experimental silhouette hull',
                  'extras':{'estimated_surface':True,'not_metric_scan':True,'provenance':report}},
        'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':'ESTIMATED_SILHOUETTE_SURFACE'}],
        'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1,'material':0}]}],
        'materials':[{'name':'Estimated surface - neutral color, not recovered texture','doubleSided':True,
                      'pbrMetallicRoughness':{'baseColorFactor':[.13,.17,.19,1],'metallicFactor':0,'roughnessFactor':.8}}],
        'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':p.nbytes,'target':34962},
                       {'buffer':0,'byteOffset':p.nbytes,'byteLength':f.nbytes,'target':34963}],
        'accessors':[{'bufferView':0,'componentType':5126,'type':'VEC3','count':len(p),
                      'min':p.min(0).tolist(),'max':p.max(0).tolist()},
                     {'bufferView':1,'componentType':5125,'type':'SCALAR','count':len(f)}]}
    write_glb(doc,binary,path)


def build(source,poses,mask_folder,output,resolution=128,ratio=.97,smooth_iterations=10):
    if not 32<=resolution<=160:raise ValueError('Resolution must be 32..160')
    if not .9<=ratio<=1:raise ValueError('Silhouette agreement must be .9..1')
    if not 0<=smooth_iterations<=60:raise ValueError('Smoothing iterations must be 0..60')
    output.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    doc,binary=decode(source)
    vertices=np.vstack([accessor(doc,binary,p['attributes']['POSITION']) for m in doc['meshes'] for p in m['primitives']])
    up,*_=camera_up(poses/'images.txt');x=np.cross(up,[0,0,1]);x/=np.linalg.norm(x);z=np.cross(x,up);basis=np.column_stack([x,up,z])
    upright=vertices@basis;lower=upright.min(0);upper=upright.max(0);size=upper-lower
    # Bounded volume; touching an artificial bound is reported and must be reviewed.
    lower-=size*np.array([.5,.2,.5]);upper+=size*np.array([.5,.2,.5])
    spacing=float(max(upper-lower)/resolution);shape=np.ceil((upper-lower)/spacing).astype(int)
    grid=np.indices(shape,dtype=np.float32).reshape(3,-1).T
    points=(lower+(grid+.5)*spacing)@basis.T
    views=cameras(poses);hits=np.zeros(len(points),np.uint16);masks=[]
    for camera in views:
        path=mask_folder/(Path(camera['name']).stem+'.png');mask=cv2.imread(str(path),0)
        if mask is None:raise ValueError('Missing silhouette: '+str(path))
        masks.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        mask=cv2.dilate(mask,np.ones((3,3),np.uint8))
        for offset in range(0,len(points),65536):
            uv,valid=project(points[offset:offset+65536],camera,mask.shape)
            hits[offset:offset+len(uv)]+=valid&(mask[uv[:,1],uv[:,0]]>0)
    volume=(hits>=int(np.ceil(len(views)*ratio))).reshape(shape)
    volume=largest_component(volume)
    if not volume.any():raise ValueError('Silhouettes do not intersect in the search volume')
    touching=sum(int(np.count_nonzero(np.take(volume,index,axis))) for axis in range(3) for index in (0,-1))
    positions,faces=tetra_surface(volume,lower,spacing);positions=smooth(positions,faces,smooth_iterations)@basis.T
    report={'kind':'EXPERIMENTAL_ESTIMATED_SILHOUETTE_HULL','estimated_surface':True,
        'user_authorized_estimation':True,'observed_mesh_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'source_camera_count':len(views),'silhouette_agreement':ratio,'masks':masks,
        'taubin_smoothing_iterations':smooth_iterations,
        'grid_shape':shape.tolist(),'grid_spacing_unscaled':spacing,'occupied_voxels':int(volume.sum()),
        'voxels_touching_artificial_bounds':touching,'vertices':len(positions),'triangles':len(faces),
        'seconds':round(time.monotonic()-start,3),'scale':'Unknown; SfM units, not millimeters',
        'limitations':['Entire mesh is estimated from silhouettes; concavities and unseen detail are unknown.',
            'Input-specific assisted masks; not an automatic production reconstruction profile.',
            'Neutral preview color is not recovered texture. No claim of print readiness or geometric accuracy.']}
    save_mesh(positions,faces,output/'estimated_mesh.ply')
    estimated_glb(positions,faces,output/'estimated_unoriented.glb',report)
    (output/'report.json').write_text(json.dumps(report,indent=2))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['source','poses','masks','output']:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--resolution',type=int,default=128);parser.add_argument('--ratio',type=float,default=.97)
    parser.add_argument('--smooth-iterations',type=int,default=10)
    parser.add_argument('--allow-estimated-surface',action='store_true',required=True)
    args=parser.parse_args();report=build(args.source,args.poses,args.masks,args.output,args.resolution,args.ratio,args.smooth_iterations)
    print(json.dumps({k:v for k,v in report.items() if k!='masks'},indent=2))


if __name__=='__main__':main()
