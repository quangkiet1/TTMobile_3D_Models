from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from regularize_bottle import regularize


@pytest.mark.parametrize('vertical_axis',[1,2])
def test_explicit_body_prior_smooths_lower_body_and_preserves_cap(vertical_axis):
    height,angle=np.meshgrid(np.linspace(0,5,60),np.linspace(0,2*np.pi,48,endpoint=False),indexing='ij')
    radius=.6+.025*np.cos(angle*7+height*4)
    points=np.column_stack([(radius*np.cos(angle)).ravel(),height.ravel(),(radius*np.sin(angle)).ravel()])
    up=np.array([0.,1,0])
    if vertical_axis==2:points=points[:,[0,2,1]];up=up[[0,2,1]]
    original=points.copy();result,report=regularize(points,up)
    axis=np.array(report['body_axis_world']);t=(points-points.mean(0))@axis
    upper=t>t.min()+.8*np.ptp(t)
    assert np.allclose(result[upper],points[upper],atol=1e-12)
    assert np.array_equal(original,points) and result.shape==points.shape
    assert abs(report['fitted_radius_sfm_units']-.6)<.02
    assert report['cross_sections']==32 and report['new_vertices_created'] is False
    assert 'not measured' in report['assumption'] and np.isfinite(result).all()


def test_shape_prior_refuses_nonelongated_objects():
    points=np.array([[x,y,z] for x in [-1,1] for y in [-1,1] for z in [-1,1]],float)
    with pytest.raises(ValueError,match='no dominant bottle axis'):regularize(points,np.array([0,1,0]))
