"""Texture an explicitly estimated hull using real registered images, CPU only.

Standalone diagnostic. Never marks a backend job completed or replaces its mesh.
"""
import argparse
import json
from pathlib import Path
import shutil

from support import execute, save_json, sha256
from backend.config import ReconstructionLimits
from backend.processes import WorkerLock
from isolate_object import decode, write_glb
from mesh_quality import audit
from orient_glb import orient
from pack_glb import pack
from probe import find_binary, tool_environment
from run_pipeline import RECONSTRUCTION_LOCK
from validate_glb import validate


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['source-run','hull','output']:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--allow-estimated-surface',action='store_true',required=True)
    args=parser.parse_args();source=args.source_run.resolve();hull=args.hull.resolve();output=args.output.resolve()
    provenance=json.loads((hull/'report.json').read_text())
    if provenance.get('estimated_surface') is not True or provenance.get('voxels_touching_artificial_bounds')!=0:
        raise ValueError('Require a labelled hull without clipped search-volume boundaries')
    if not audit(hull/'estimated_unoriented.glb')['topologically_closed']:
        raise ValueError('Hull must pass the topology audit before texturing')
    output.mkdir(parents=True,exist_ok=False)
    report={'kind':'TEXTURED_ESTIMATED_SILHOUETTE_HULL','estimated_surface':True,'status':'processing',
        'hull_provenance':provenance,'steps':[],
        'scene_sha256':sha256(source/'scene_dense.mvs'),'mesh_sha256':sha256(hull/'estimated_mesh.ply')}
    environment=tool_environment()
    for variable in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:environment[variable]='2'
    environment['CUDA_VISIBLE_DEVICES']=''
    try:
        with WorkerLock(RECONSTRUCTION_LOCK):
            shutil.copyfile(source/'scene_dense.mvs',output/'scene_dense.mvs')
            shutil.copytree(source/'dense/images',output/'dense/images')
            shutil.copyfile(hull/'estimated_mesh.ply',output/'estimated_mesh.ply')
            execute('01_texture_estimate',[find_binary('openmvs','TextureMesh.exe'),'-i','scene_dense.mvs',
                '-m','estimated_mesh.ply','-o','textured.mvs','--export-type','glb','--max-texture-size','2048',
                '--max-threads','2','--global-seam-leveling','0','--local-seam-leveling','0',
                '--empty-color','5269624'],
                output,environment,report,timeout=900,limits=ReconstructionLimits())
        report['packing']=pack(output/'textured.glb',output/'packed.glb')
        doc,binary=decode(output/'packed.glb')
        doc['asset'].setdefault('extras',{}).update(estimated_surface=True,not_metric_scan=True,
            surface_label='Co be mat uoc luong tu hinh bong; phan khuat chua duoc do',
            uncovered_texture_color='neutral blue-gray #506878; not recovered texture',
            hull_sha256=sha256(hull/'estimated_unoriented.glb'))
        write_glb(doc,binary,output/'labelled_unoriented.glb')
        report['orientation']=orient(output/'labelled_unoriented.glb',source/'sparse_text/images.txt',output/'model.glb')
        report['validation']=validate(output/'model.glb',require_embedded=True)
        report['surface_quality']=audit(output/'model.glb')
        report['status']='awaiting_visual_review'
    except BaseException as error:
        report.update(status='failed',error=str(error));raise
    finally:save_json(output/'report.json',report)
    print(json.dumps({'status':report['status'],'validation':report['validation'],
        'topologically_closed':report['surface_quality']['topologically_closed']},indent=2))


if __name__=='__main__':main()
