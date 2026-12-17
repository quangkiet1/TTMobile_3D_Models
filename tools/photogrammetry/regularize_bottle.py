"""Input-specific bottle-body symmetry estimate. Not a general scan algorithm.

Warps only an existing labelled estimated hull; never replaces the measured mesh.
Assumes a nearly cylindrical lower body, fits its radius from that hull and keeps
the upper cap/handle. Requires explicit acknowledgement of the shape prior.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from isolate_object import accessor, decode
from orient_glb import camera_up
from silhouette_hull import estimated_glb, save_mesh


def regularize(points,up):
    centered=points-points.mean(0);values,vectors=np.linalg.eigh(np.cov(centered.T))
    if values[-1]<3*values[-2]:raise ValueError('Hull has no dominant bottle axis')
    axis=vectors[:,-1]
    if np.dot(axis,up)<0:axis=-axis
    reference=[0,0,1] if abs(axis[2])<.9 else [1,0,0]
    x=np.cross(axis,reference);x/=np.linalg.norm(x);z=np.cross(x,axis)
    basis=np.column_stack([x,axis,z]);q=points@basis;low,high=np.min(q[:,1]),np.max(q[:,1])
    height=high-low;t=(q[:,1]-low)/height;sections=[]
    for position in np.linspace(.12,.6,32):
        section=q[np.abs(t-position)<.018]
        if len(section)<16:continue
        horizontal=section[:,[0,2]]
        coefficients=np.linalg.lstsq(np.column_stack([2*horizontal,np.ones(len(section))]),
                                    np.sum(horizontal**2,axis=1),rcond=None)[0]
        center=coefficients[:2];radii=np.linalg.norm(horizontal-center,axis=1)
        sections.append([low+position*height,*center,float(np.median(radii))])
    if len(sections)<12:raise ValueError('Insufficient lower-body cross sections')
    sections=np.array(sections);centerline=np.column_stack([np.polyval(np.polyfit(sections[:,0],sections[:,i],1),q[:,1]) for i in [1,2]])
    radius=float(np.median(sections[:,3]))
    if not .025*height<radius<.35*height:raise ValueError('Implausible fitted bottle-body radius')
    delta=q[:,[0,2]]-centerline;distances=np.linalg.norm(delta,axis=1)
    # Preserve base and cap; blend into the data-derived upper silhouette hull.
    weight=np.minimum(np.clip(t/.10,0,1),np.clip((.76-t)/.16,0,1))
    weight=weight*weight*(3-2*weight)
    replacement=centerline+delta/np.maximum(distances,1e-12)[:,None]*radius
    new=q.copy();new[:,[0,2]]=q[:,[0,2]]*(1-weight[:,None])+replacement*weight[:,None]
    result=new@basis.T;movement=np.linalg.norm(result-points,axis=1)
    return result,{'assumption':'Nearly circular constant-radius lower bottle body; not measured hidden shape',
        'body_axis_world':axis.tolist(),'fitted_radius_sfm_units':radius,'height_sfm_units':float(height),
        'cross_sections':len(sections),'body_cross_section_radius_min_median_max':
            [float(sections[:,3].min()),radius,float(sections[:,3].max())],
        'fully_regularized_height_fraction':[.10,.60],'unchanged_upper_height_fraction':[.76,1],
        'max_vertex_displacement':float(movement.max()),'mean_vertex_displacement':float(movement.mean()),
        'scale':'Unknown; not millimeters','new_vertices_created':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hull',type=Path,required=True);parser.add_argument('--poses',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--assume-circular-bottle-body',action='store_true',required=True)
    args=parser.parse_args();source=args.hull/'estimated_unoriented.glb';doc,binary=decode(source)
    if doc['asset'].get('extras',{}).get('estimated_surface') is not True:
        raise ValueError('Only labelled estimated hulls can use this experimental shape prior')
    primitives=[p for m in doc['meshes'] for p in m['primitives']]
    if len(primitives)!=1:raise ValueError('Expected one untextured hull primitive')
    points=accessor(doc,binary,primitives[0]['attributes']['POSITION']).astype(float)
    faces=accessor(doc,binary,primitives[0]['indices']).reshape(-1,3)
    up,*_=camera_up(args.poses/'images.txt');result,fit=regularize(points,up)
    report=json.loads((args.hull/'report.json').read_text());report.update(kind='EXPERIMENTAL_ESTIMATED_BOTTLE_BODY',
        body_symmetry_prior=fit,source_hull=str(args.hull),status='awaiting_visual_review')
    args.output.mkdir(parents=True,exist_ok=False)
    save_mesh(result,faces,args.output/'estimated_mesh.ply')
    estimated_glb(result,faces,args.output/'estimated_unoriented.glb',report)
    (args.output/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(fit,indent=2))


if __name__=='__main__':main()
