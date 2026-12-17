"""One-variable CPU SfM diagnostics on a copy of an existing run. Never exports a GLB."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re
import shutil
import sqlite3
import struct
import time

from probe import find_binary, tool_environment
from run_pipeline import RECONSTRUCTION_LOCK, colmap_options, select_flag, sparse_quality
from support import ResourceLimitError, clone_database, execute, save_json, sha256
from backend.config import ReconstructionLimits
from backend.processes import WorkerLock
from PIL import Image


def trial(source, output, *, guided=False, lightglue=False, global_sfm=False, abs_pose_min_inliers=None, limits=ReconstructionLimits()):
    if sum([guided, lightglue, global_sfm, abs_pose_min_inliers is not None])!=1:
        raise ValueError('Choose exactly one diagnostic change')
    if abs_pose_min_inliers is not None and not 15 <= abs_pose_min_inliers <= 100:
        raise ValueError('Absolute pose inliers must be 15..100; final sparse quality gates are unchanged')
    source, output = source.resolve(), output.resolve()
    if not (source/'database.db').is_file() or not (source/'images').is_dir():
        raise ValueError('Source must have a completed feature database and images directory')
    old_report=json.loads((source/'report.json').read_text(encoding='utf-8'))
    if old_report.get('status')=='processing':
        raise ValueError('Cannot diagnose an active run')
    source_hash=sha256(source/'database.db')
    image_hashes={p.name:sha256(p) for p in sorted((source/'images').glob('*.jpg'))}
    if not 8<=len(image_hashes)<=80 or any(not re.fullmatch(r'[0-9]{4}\.jpg',name) for name in image_hashes):
        raise ValueError('Expected 8..80 prepared ASCII JPEG filenames')
    for name in image_hashes:
        with Image.open(source/'images'/name) as image:
            if max(image.size)>1600:raise ValueError('Source frames exceed the 1600 px limit')
    output.mkdir(parents=True,exist_ok=False)
    report={'kind':'one_variable_sparse_diagnostic','status':'processing','steps':[],
            'source_run':str(source),'source_database_sha256':source_hash,'image_hashes':image_hashes,
            'change':({'guided_matching':True} if guided else {'sfm':'GLOBAL','view_graph_calibration':True} if global_sfm else {'sequential_matcher_type':'SIFT_LIGHTGLUE'} if lightglue
                      else {'abs_pose_min_inliers':abs_pose_min_inliers}),
            'limits':asdict(limits),'glbProduced':False}
    started=time.monotonic()
    lease=WorkerLock(RECONSTRUCTION_LOCK)
    locked=False
    try:
        lease.__enter__();locked=True
        shutil.copytree(source/'images',output/'images')
        for name in ['inputs.json','dataset_source.json']:
            if (source/name).is_file():shutil.copyfile(source/name,output/name)
        clone_database(source/'database.db',output/'database.db')
        database=output/'database.db'
        colmap=find_binary('colmap','colmap.exe');environment=tool_environment()
        for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:environment[key]='2'
        environment['CUDA_VISIBLE_DEVICES']=''
        def run(name,*args):
            execute(name,[colmap,*args],output,environment,report,timeout=limits.step_timeout_seconds,limits=limits)
        if guided or lightglue:
            # Only the owned copy is modified; force re-verification of all pairs.
            with sqlite3.connect(database) as db:
                db.execute('DELETE FROM matches');db.execute('DELETE FROM two_view_geometries')
            matcher='sequential_matcher' if lightglue else 'exhaustive_matcher'
            help_text=colmap_options(colmap,matcher,environment,output)
            gpu=select_flag(help_text,'--FeatureMatching.use_gpu','--SiftMatching.use_gpu')
            threads=select_flag(help_text,'--FeatureMatching.num_threads','--SiftMatching.num_threads')
            if guided:
                flag=select_flag(help_text,'--FeatureMatching.guided_matching','--SiftMatching.guided_matching')
                options=[flag,'1']
            else:
                from diagnose_learned import verified_model
                model=verified_model('sift-lightglue.onnx')
                options=[select_flag(help_text,'--FeatureMatching.type'),'SIFT_LIGHTGLUE',
                         select_flag(help_text,'--SiftMatching.lightglue_model_path'),model]
                report['modelSha256']=sha256(model)
            run('01_guided_matching' if guided else '01_lightglue_matching',matcher,'--database_path',database,
                gpu,'0',threads,'2',*options)
        mapper_options=[]
        if global_sfm:
            run('01_view_graph_calibration','view_graph_calibrator','--database_path',database)
            help_text=colmap_options(colmap,'global_mapper',environment,output)
            mapper_options=[select_flag(help_text,'--GlobalMapper.gp_use_gpu'),'0',
                            select_flag(help_text,'--GlobalMapper.ba_ceres_use_gpu'),'0']
        if abs_pose_min_inliers is not None:
            help_text=colmap_options(colmap,'mapper',environment,output)
            mapper_options=[select_flag(help_text,'--Mapper.abs_pose_min_num_inliers'),str(abs_pose_min_inliers)]
        (output/'sparse').mkdir()
        run('02_sparse','global_mapper' if global_sfm else 'mapper','--database_path',database,'--image_path',output/'images',
            '--output_path',output/'sparse','--GlobalMapper.num_threads' if global_sfm else '--Mapper.num_threads','2',*mapper_options)
        if (output/'sparse/images.bin').is_file():
            (output/'sparse/0').mkdir()
            for item in (output/'sparse').glob('*.bin'):shutil.copyfile(item,output/'sparse/0'/item.name)
        models=[]
        for p in (output/'sparse').glob('*/images.bin'):
            with p.open('rb') as stream:count=struct.unpack('<Q',stream.read(8))[0]
            models.append((count,p.parent))
        report['models']=[{'name':p.name,'registered':n} for n,p in models]
        if not models:raise ResourceLimitError('SFM_NO_MODEL','No camera model from diagnostic')
        count,model=max(models,key=lambda item:item[0]);text=output/'sparse_text';text.mkdir()
        run('03_export','model_converter','--input_path',model,'--output_path',text,'--output_type','TXT')
        quality=sparse_quality(text,count,len(image_hashes),limits)
        report.update(status='sparse_ready' if quality['passed'] else 'insufficient_registration',sparse_quality=quality)
        save_json(output/'sparse_quality.json',quality)
    except Exception as error:
        report.update(status='failed',error=str(error),error_code=getattr(error,'code','SPARSE_DIAGNOSTIC_FAILED'))
    finally:
        if locked:lease.__exit__(None,None,None)
        report['sourceUnchanged']=(sha256(source/'database.db')==source_hash and image_hashes=={
            p.name:sha256(p) for p in sorted((source/'images').glob('*.jpg'))})
        report['seconds']=round(time.monotonic()-started,3)
        save_json(output/'report.json',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-run',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--guided-matching',action='store_true')
    group.add_argument('--sift-lightglue',action='store_true',help='Compare to the sequential SIFT baseline, using already pinned local ONNX weights')
    group.add_argument('--global-sfm',action='store_true',help='Try view graph calibration and global poses on a private database copy')
    group.add_argument('--abs-pose-min-inliers',type=int)
    args=parser.parse_args()
    report=trial(args.source_run,args.output_dir,guided=args.guided_matching,lightglue=args.sift_lightglue,
                 global_sfm=args.global_sfm,abs_pose_min_inliers=args.abs_pose_min_inliers)
    print(json.dumps({k:report.get(k) for k in ['status','sparse_quality','error','sourceUnchanged','seconds']},indent=2))
    return 0 if report.get('status')=='sparse_ready' else 1


if __name__=='__main__':raise SystemExit(main())
