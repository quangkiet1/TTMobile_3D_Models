from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from silhouette_hull import estimated_glb, largest_component, smooth, tetra_surface
from isolate_object import decode
from mesh_quality import audit


def test_tetra_surface_is_closed_and_outward_wound(tmp_path):
    volume=np.zeros((6,7,8),bool);volume[1:5,2:6,2:7]=True
    points,faces=tetra_surface(volume,np.zeros(3),.25)
    normals=np.cross(points[faces[:,1]]-points[faces[:,0]],points[faces[:,2]]-points[faces[:,0]])
    centers=points[faces].mean(1);center=points.mean(0)
    assert np.all(np.sum(normals*(centers-center),axis=1)>0)
    points=smooth(points,faces);target=tmp_path/'estimated.glb'
    estimated_glb(points,faces,target,{'estimated_surface':True})
    report=audit(target);assert report['topologically_closed']
    doc,_=decode(target)
    assert doc['asset']['extras']['estimated_surface'] and doc['asset']['extras']['not_metric_scan']
    assert 'neutral color' in doc['materials'][0]['name']


def test_disconnected_voxels_are_removed_without_inventing_occupancy():
    volume=np.zeros((5,6,7),bool);volume[1:3,1:4,1:5]=True;volume[4,5,6]=True
    result=largest_component(volume)
    assert result.sum()==24 and np.all(volume[result]) and not result[4,5,6]


def test_tetrahedra_handle_diagonal_voxel_contacts_without_nonmanifold_edges(tmp_path):
    volume=np.zeros((5,5,5),bool);volume[1:3,1:3,1:3]=True;volume[3,3,2]=True
    points,faces=tetra_surface(volume,np.zeros(3),1)
    target=tmp_path/'tetra.glb';estimated_glb(points,faces,target,{'estimated_surface':True})
    result=audit(target)
    assert result['boundary_edges']==0 and result['nonmanifold_edges']==0
