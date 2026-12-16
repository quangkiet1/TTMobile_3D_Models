"""Align reconstructed world to camera image-up; preserve geometry/texture bytes."""
import argparse
import json
from pathlib import Path
import struct

import numpy as np


def camera_up(poses):
    lines = poses.read_text(encoding='utf-8').splitlines()
    vectors, index = [], 0
    while index < len(lines):
        line = lines[index].strip()
        if not line or line.startswith('#'):
            index += 1
            continue
        fields = line.split(maxsplit=9)
        if len(fields) != 10 or index + 1 >= len(lines):
            raise ValueError('Invalid COLMAP pose/observation pair')
        q = np.array([float(value) for value in fields[1:5]])
        if not np.isfinite(q).all() or not np.isclose(np.linalg.norm(q), 1, atol=1e-4):
            raise ValueError('Invalid camera quaternion')
        w,x,y,z=q
        # Camera Y points down in COLMAP; image up in world is -R.T @ Y.
        vectors.append(-np.array([2*x*y+2*w*z, 1-2*x*x-2*z*z, 2*y*z-2*w*x]))
        index += 2
    if not vectors:
        raise ValueError('No registered camera poses')
    average=np.mean(vectors,axis=0)
    consistency=float(np.linalg.norm(average))
    if consistency < .7:
        raise ValueError('Camera image-up vectors disagree; cannot infer an upright orientation')
    return average / consistency, consistency, len(vectors)


def align_quaternion(up):
    target=np.array([0.,1.,0.])
    dot=float(np.clip(np.dot(up,target),-1,1))
    if dot < -1+1e-8:
        return [1.,0.,0.,0.]
    q=np.r_[np.cross(up,target),1+dot]
    return (q/np.linalg.norm(q)).tolist()  # glTF order x,y,z,w


def orient(source, poses, destination):
    if destination.exists():
        raise FileExistsError('Refusing to overwrite an existing GLB')
    raw=source.read_bytes()
    if len(raw)<28 or struct.unpack_from('<4sII',raw)!=(b'glTF',2,len(raw)):
        raise ValueError('Invalid GLB header')
    size,kind=struct.unpack_from('<II',raw,12)
    if kind!=0x4e4f534a or 20+size>len(raw):
        raise ValueError('Invalid GLB JSON chunk')
    document=json.loads(raw[20:20+size])
    up,consistency,count=camera_up(poses)
    rotation=align_quaternion(up)
    scene=document['scenes'][document.get('scene',0)]
    old_roots=list(scene['nodes'])
    document['nodes'].append({'name':'camera_image_up','rotation':rotation,'children':old_roots})
    scene['nodes']=[len(document['nodes'])-1]
    encoded=json.dumps(document,separators=(',',':'),allow_nan=False).encode('utf-8')
    encoded+=b' '*((-len(encoded))%4)
    rest=raw[20+size:]
    output=struct.pack('<4sII',b'glTF',2,20+len(encoded)+len(rest))+struct.pack('<II',len(encoded),kind)+encoded+rest
    destination.write_bytes(output)
    report={'cameraCount':count,'meanImageUpConsistency':consistency,'rotation_xyzw':rotation,
            'geometryAndTexturesUnchanged':True,'method':'align mean COLMAP camera image-up to glTF +Y',
            'limitation':'Image-up heuristic, not IMU gravity, full coverage or metric calibration'}
    destination.with_suffix('.orientation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('poses',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    print(json.dumps(orient(args.source,args.poses,args.destination)))


if __name__=='__main__':
    main()
