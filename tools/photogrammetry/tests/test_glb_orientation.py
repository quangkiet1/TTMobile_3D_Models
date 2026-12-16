import json
from pathlib import Path
import struct
import sys

import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from orient_glb import align_quaternion, camera_up, orient


def test_camera_up_and_antiparallel_rotation(tmp_path):
    poses=tmp_path/'images.txt'
    poses.write_text('1 1 0 0 0 0 0 0 1 a.jpg\n\n')
    up,consistency,count=camera_up(poses)
    assert np.allclose(up,[0,-1,0]) and consistency==1 and count==1
    assert align_quaternion(up)==[1,0,0,0]
    assert align_quaternion(np.array([0,1,0]))==[0,0,0,1]


def test_orientation_preserves_all_binary_geometry_and_texture_bytes(tmp_path):
    source=Path(__file__).resolve().parents[3]/'assets/models/Box.glb'
    poses=tmp_path/'images.txt';poses.write_text('1 1 0 0 0 0 0 0 1 a.jpg\n\n')
    target=tmp_path/'result.glb'
    result=orient(source,poses,target)
    before,after=source.read_bytes(),target.read_bytes()
    size_before=struct.unpack_from('<I',before,12)[0];size_after=struct.unpack_from('<I',after,12)[0]
    assert before[20+size_before:]==after[20+size_after:]
    a=json.loads(before[20:20+size_before]);b=json.loads(after[20:20+size_after])
    assert a['meshes']==b['meshes'] and a['accessors']==b['accessors']
    assert b['nodes'][-1]['rotation']==[1,0,0,0] and result['geometryAndTexturesUnchanged']
    with pytest.raises(FileExistsError):orient(source,poses,target)


def test_conflicting_camera_rolls_are_not_invented_as_gravity(tmp_path):
    poses=tmp_path/'images.txt'
    poses.write_text('1 1 0 0 0 0 0 0 1 a.jpg\n\n2 0 0 0 1 0 0 0 1 b.jpg\n\n')
    with pytest.raises(ValueError,match='disagree'):camera_up(poses)
