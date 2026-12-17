from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from isolate_object import accessor, crop, decode, foreground_scores, project, write_glb
from test_surface_audit import glb


def view(name='test.jpg'):
    return {'name':name,'R':np.eye(3),'t':np.zeros(3),'intrinsics':(100,100,20,20,50,50,0)}


def test_projection_rejects_behind_camera_and_applies_distortion():
    points=np.array([[0,0,1],[1,0,2],[0,0,-1]])
    uv,valid=project(points,view(),(100,100))
    assert uv[:2].tolist()==[[50,50],[60,50]] and valid.tolist()==[True,True,False]
    camera=view();camera['intrinsics']=(100,100,20,20,50,50,1)
    uv,_=project(points,camera,(100,100));assert uv[1,0]==62


def test_crop_removes_background_without_creating_or_moving_vertices(tmp_path):
    source=tmp_path/'scene.glb';target=tmp_path/'bottle.glb'
    points=[[0,0,2],[.1,0,2],[0,.1,2],[3,0,2],[3.1,0,2],[3,.1,2]]
    glb(source,points,[[0,1,2],[3,4,5]])
    original=source.read_bytes();mask=np.zeros((100,100),np.uint8);mask[45:56,45:56]=255
    views=[view(str(i)) for i in range(3)];masks={c['name']:mask for c in views}
    report=crop(source,views,masks,target)
    doc,binary=decode(target);primitive=doc['meshes'][0]['primitives'][0]
    actual=accessor(doc,binary,primitive['attributes']['POSITION'])
    assert np.allclose(actual,points[:3]) and report['faces_after']==1
    assert report['faces_before']==2 and report['new_surfaces_created'] is False
    assert source.read_bytes()==original
    with pytest.raises(FileExistsError):crop(source,views,masks,target)


def test_offscreen_points_do_not_get_foreground_votes():
    points=np.array([[100,100,1],[0,0,1],[0,0,-1]])
    score,visible=foreground_scores(points,[view()],{'test.jpg':np.full((100,100),255,np.uint8)})
    assert score.tolist()==[0,1,0] and visible.tolist()==[0,1,0]
