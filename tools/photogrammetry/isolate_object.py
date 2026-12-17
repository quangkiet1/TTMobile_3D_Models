"""Diagnostic object isolation from reviewed image ROIs and registered cameras.

This removes background faces only. It never fills an unseen surface. ROIs are
specific to the input clip, not an automatic segmentation or scan-quality claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import cv2
import numpy as np

cv2.setNumThreads(2)


def decode(path):
    raw=path.read_bytes()
    if len(raw)<28 or struct.unpack_from('<4sII',raw)!=(b'glTF',2,len(raw)):
        raise ValueError('Invalid GLB')
    size,kind=struct.unpack_from('<II',raw,12)
    if kind!=0x4e4f534a:raise ValueError('Missing JSON chunk')
    doc=json.loads(raw[20:20+size])
    return doc,raw[28+size:]


def accessor(doc,binary,index):
    item=doc['accessors'][index];view=doc['bufferViews'][item['bufferView']]
    if view.get('buffer',0)!=0 or 'sparse' in item:raise ValueError('Dense embedded accessors required')
    dtype=np.dtype({5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}[item['componentType']])
    columns={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[item['type']]
    offset=item.get('byteOffset',0);stride=view.get('byteStride',columns*dtype.itemsize)
    if offset+(item['count']-1)*stride+columns*dtype.itemsize>view['byteLength']:
        raise ValueError('Accessor outside view')
    return np.ndarray((item['count'],columns),dtype=dtype,buffer=binary,
        offset=view.get('byteOffset',0)+offset,strides=(stride,dtype.itemsize)).copy()


def write_glb(doc,binary,path):
    if path.exists():raise FileExistsError('Refusing to overwrite GLB')
    doc['buffers']=[{'byteLength':len(binary)}]
    encoded=json.dumps(doc,separators=(',',':'),allow_nan=False).encode();encoded+=b' '*(-len(encoded)%4)
    binary=bytes(binary)+b'\0'*(-len(binary)%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(encoded)+len(binary))+
        struct.pack('<II',len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(binary),0x004e4942)+binary)


def cameras(folder):
    intrinsics={}
    for line in (folder/'cameras.txt').read_text().splitlines():
        if not line or line.startswith('#'):continue
        fields=line.split();ident,model,width,height=fields[:4];p=list(map(float,fields[4:]))
        if model=='SIMPLE_RADIAL':fx=fy=p[0];cx,cy,k=p[1:4]
        elif model=='PINHOLE':fx,fy,cx,cy=p;k=0
        elif model=='SIMPLE_PINHOLE':fx=fy=p[0];cx,cy=p[1:];k=0
        else:raise ValueError('Unsupported camera model for isolation: '+model)
        intrinsics[int(ident)]=(int(width),int(height),fx,fy,cx,cy,k)
    lines=(folder/'images.txt').read_text().splitlines();index=0;result=[]
    while index<len(lines):
        line=lines[index].strip()
        if not line or line.startswith('#'):index+=1;continue
        f=line.split(maxsplit=9);w,x,y,z=map(float,f[1:5]);t=np.array(list(map(float,f[5:8])))
        rotation=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
            [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
            [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
        result.append({'name':f[9],'R':rotation,'t':t,'intrinsics':intrinsics[int(f[8])]});index+=2
    return result


def project(points,camera,shape):
    q=points@camera['R'].T+camera['t'];width,height,fx,fy,cx,cy,k=camera['intrinsics']
    xy=q[:,:2]/np.maximum(q[:,2:3],1e-12);radial=1+k*np.sum(xy*xy,axis=1)
    uv=xy*radial[:,None]*[fx,fy]+[cx,cy];uv*=np.array([shape[1]/width,shape[0]/height])
    valid=(q[:,2]>0)&np.isfinite(uv).all(axis=1)&(uv[:,0]>=0)&(uv[:,0]<shape[1])&(uv[:,1]>=0)&(uv[:,1]<shape[0])
    return np.clip(uv,0,[shape[1]-1,shape[0]-1]).astype(np.int32),valid


def make_masks(images,config,output):
    output.mkdir();entries=config['keyframes'];keys=sorted(map(int,entries))
    files=sorted(images.glob('*.jpg'));records=[];thumbs=[]
    for index,path in enumerate(files):
        image=cv2.imread(str(path));image=cv2.resize(image,(360,640))
        a=max((k for k in keys if k<=index),default=keys[0]);b=min((k for k in keys if k>=index),default=keys[-1])
        weight=(index-a)/(b-a) if b!=a else 0
        box=(np.array(entries[str(a)])*(1-weight)+np.array(entries[str(b)])*weight).astype(int)
        left,top,right,bottom=box;xpad=max(3,int((right-left)*.02))
        mask=np.zeros(image.shape[:2],np.uint8)
        mask[max(0,top-3):min(640,bottom+3),max(0,left-xpad):min(360,right+xpad)]=cv2.GC_PR_BGD
        mask[top:bottom,left:right]=cv2.GC_PR_FGD
        # The central body is definite foreground; leave cap/handle to GrabCut.
        cx=(left+right)//2;half=max(3,int((right-left)*.12))
        mask[int(top+(bottom-top)*.40):int(top+(bottom-top)*.88),cx-half:cx+half]=cv2.GC_FGD
        cv2.setRNGSeed(0)
        cv2.grabCut(image,mask,None,np.zeros((1,65)),np.zeros((1,65)),5,cv2.GC_INIT_WITH_MASK)
        foreground=np.isin(mask,[cv2.GC_FGD,cv2.GC_PR_FGD]).astype(np.uint8)*255
        # Keep the center body component, filling tiny enclosed lettering holes.
        _,labels,stats,_=cv2.connectedComponentsWithStats(foreground)
        component=int(labels[int(top+(bottom-top)*.6),cx])
        if not component:raise ValueError('Foreground seed was lost: '+path.name)
        foreground=(labels==component).astype(np.uint8)*255
        contours,_=cv2.findContours(foreground,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(foreground,contours,-1,255,cv2.FILLED)
        cv2.imwrite(str(output/(path.stem+'.png')),foreground)
        overlay=image.copy();overlay[foreground==0]=(overlay[foreground==0]*.25).astype(np.uint8)
        cv2.imwrite(str(output/(path.stem+'_review.jpg')),overlay)
        if index%5==0:thumbs.append(cv2.resize(overlay,(180,320)))
        records.append({'file':path.name,'input_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                        'roi':box.tolist(),'foreground_pixels':int(np.count_nonzero(foreground))})
    contact=np.vstack([np.hstack(thumbs[i:i+6]) for i in range(0,len(thumbs),6)])
    cv2.imwrite(str(output/'contact.jpg'),contact)
    (output/'report.json').write_text(json.dumps({'manual_roi_configuration':config,'requires_visual_review':True,
        'note':'Input-specific assisted segmentation, not automatic object recognition or surface completion.',
        'images':records},indent=2))


def foreground_scores(points,views,masks):
    hits=np.zeros(len(points),np.int32);visible=np.zeros(len(points),np.int32)
    for camera in views:
        mask=masks[camera['name']];uv,valid=project(points,camera,mask.shape)
        visible+=valid;hits+=valid&(mask[uv[:,1],uv[:,0]]>0)
    return hits/np.maximum(visible,1),visible


def crop(source,views,masks,destination,ratio=.9):
    doc,old=decode(source);binary=bytearray();new_views=[];new_accessors=[];before=after=0
    def add(data,template,target=None):
        binary.extend(b'\0'*(-len(binary)%4));view={'buffer':0,'byteOffset':len(binary),'byteLength':data.nbytes}
        if target:view['target']=target
        new_views.append(view);binary.extend(data.tobytes())
        item={k:v for k,v in template.items() if k not in {'bufferView','byteOffset','min','max'}}
        item.update(bufferView=len(new_views)-1,count=len(data))
        if item['type']=='VEC3' and item['componentType']==5126:
            item.update(min=data.min(axis=0).tolist(),max=data.max(axis=0).tolist())
        new_accessors.append(item);return len(new_accessors)-1
    for mesh in doc['meshes']:
        retained=[]
        for primitive in mesh['primitives']:
            if primitive.get('mode',4)!=4 or 'targets' in primitive:raise ValueError('Static triangle mesh required')
            points=accessor(doc,old,primitive['attributes']['POSITION'])
            faces=accessor(doc,old,primitive['indices']).ravel().reshape(-1,3)
            score,visible=foreground_scores(points,views,masks)
            keep=np.all((score>=ratio)[faces]&(visible>=max(3,len(views)//2))[faces],axis=1)
            before+=len(faces);faces=faces[keep];after+=len(faces)
            if not len(faces):continue
            used,inverse=np.unique(faces,return_inverse=True)
            primitive['attributes']={name:add(accessor(doc,old,index)[used],doc['accessors'][index],34962)
                for name,index in primitive['attributes'].items()}
            primitive['indices']=add(inverse.astype('<u4').reshape(-1,1),
                {'componentType':5125,'type':'SCALAR'},34963)
            retained.append(primitive)
        mesh['primitives']=retained
    if not after:raise ValueError('No foreground faces survived')
    for image in doc.get('images',[]):
        view=doc['bufferViews'][image['bufferView']];start=view.get('byteOffset',0)
        data=np.frombuffer(old[start:start+view['byteLength']],dtype=np.uint8)
        binary.extend(b'\0'*(-len(binary)%4));image['bufferView']=len(new_views)
        new_views.append({'buffer':0,'byteOffset':len(binary),'byteLength':len(data)});binary.extend(data)
    doc['bufferViews']=new_views;doc['accessors']=new_accessors
    doc['asset'].setdefault('extras',{})['object_isolation']={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'method':'reviewed silhouettes / multi-view vertex voting','foreground_ratio':ratio,
        'faces_before':before,'faces_after':after,'new_surfaces_created':False}
    write_glb(doc,binary,destination)
    return doc['asset']['extras']['object_isolation']


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    masks=sub.add_parser('masks');masks.add_argument('--images',type=Path,required=True)
    masks.add_argument('--config',type=Path,required=True);masks.add_argument('--output',type=Path,required=True)
    mesh=sub.add_parser('crop');mesh.add_argument('--source',type=Path,required=True)
    mesh.add_argument('--poses',type=Path,required=True);mesh.add_argument('--masks',type=Path,required=True)
    mesh.add_argument('--output',type=Path,required=True);mesh.add_argument('--ratio',type=float,default=.9)
    args=parser.parse_args()
    if args.action=='masks':make_masks(args.images,json.loads(args.config.read_text()),args.output)
    else:
        views=cameras(args.poses);masks={c['name']:cv2.imread(str(args.masks/(Path(c['name']).stem+'.png')),0) for c in views}
        if any(m is None for m in masks.values()):raise ValueError('Missing reviewed mask')
        print(json.dumps(crop(args.source,views,masks,args.output,args.ratio),indent=2))


if __name__=='__main__':main()
