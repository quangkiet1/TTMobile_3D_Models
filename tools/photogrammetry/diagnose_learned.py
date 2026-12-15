"""Bounded CPU learned-feature SfM diagnostic; never publishes or substitutes a GLB."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import time

from feature_masks import prepare_feature_masks
from probe import find_binary, tool_environment
from report_sfm import audit
from support import ROOT, execute, prepare_images, save_json, sha256

MODELS = {
    'sift-lightglue.onnx': 'e0500228472b43f92b3d36881a09b3310d3b058b56187b246cc7b9ab6429096e',
    'aliked-n16rot.onnx': '39c423d0a6f03d39ec89d3d1d61853765c2fb6a8b8381376c703e5758778a547',
    'aliked-lightglue.onnx': 'b9a5de7204648b18a8cf5dcac819f9d30de1a5961ef03756803c8b86c2dceb8d',
}


def verified_model(name):
    path = ROOT / '.tools/feature-models' / name
    if not path.is_file() or sha256(path) != MODELS[name]:
        raise ValueError('Missing or unverified ONNX model: ' + name)
    return path


def clone_features_database(source, destination):
    """Use a read-only source and clear pair results in the NEW database only."""
    if destination.exists(): raise FileExistsError(destination)
    before = sha256(source)
    with sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True) as src:
        with sqlite3.connect(destination) as dst:
            src.backup(dst)
            dst.execute('DELETE FROM two_view_geometries')
            dst.execute('DELETE FROM matches')
    if sha256(source) != before: raise RuntimeError('Source database changed')
    return before


def reuse_features(run, images, folder):
    inputs = json.loads((run/'inputs.json').read_text(encoding='utf-8'))
    entries = [e for e in inputs['images'] if 'prepared' in e]
    if not 8 <= len(entries) <= 9: raise ValueError('Expected 8..9 source photographs')
    (folder/'images').mkdir()
    for entry in entries:
        name, prepared = entry['file'], entry['prepared']
        if Path(name).name != name or not re.fullmatch(r'\d{4}\.jpg', prepared):
            raise ValueError('Unsafe image entry')
        if sha256(images/name) != entry['sha256'] or sha256(run/'images'/prepared) != entry['prepared_sha256']:
            raise ValueError('Source image changed since feature extraction')
        shutil.copy2(run/'images'/prepared, folder/'images'/prepared)
    source_hash = clone_features_database(run/'database.db', folder/'database.db')
    save_json(folder/'inputs.json', inputs)
    return inputs, source_hash


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--extractor',choices=('sift','aliked'),required=True)
    parser.add_argument('--reuse-run',type=Path,help='Existing SIFT run; clone its features read-only, re-match every pair')
    parser.add_argument('--mask-dir',type=Path)
    parser.add_argument('--max-side',type=int,default=1280)
    args=parser.parse_args()
    if not 640 <= args.max_side <= 1600: parser.error('Use 640..1600 on this CPU diagnostic')
    if args.reuse_run and (args.extractor!='sift' or args.mask_dir): parser.error('Reuse requires SIFT and retains the original feature mask')
    if args.extractor=='sift' and not args.reuse_run: parser.error('SIFT diagnostics require --reuse-run')
    folder=args.output_dir.resolve();folder.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    report={'kind':'learned_correspondence_sfm_diagnostic','status':'processing','steps':[],
            'extractor':args.extractor,'matcher':'LIGHTGLUE','cpuThreads':1,'geometrySynthesised':False,
            'glbPublished':False,'note':'Feature/match models do not generate images, viewpoints or a replacement 3D object.'}
    env=tool_environment()
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):env[key]='1'
    colmap=find_binary('colmap','colmap.exe');database=folder/'database.db'
    def run(name,*command): execute(name,[colmap,*command],folder,env,report,timeout=900)
    try:
        if args.reuse_run:
            inputs, original_database_hash=reuse_features(args.reuse_run.resolve(),args.images.resolve(),folder)
            report.update(reusedSourceRun=str(args.reuse_run.resolve()),sourceDatabaseSha256=original_database_hash)
        else:
            inputs=prepare_images(args.images.resolve(),folder/'images',args.max_side)
            if not 8 <= inputs['image_count'] <= 9:raise ValueError('Expected 8..9 source photographs')
            mask_options=[]
            if args.mask_dir:
                report['featureMasks']=prepare_feature_masks(inputs,args.mask_dir.resolve(),folder/'feature_masks')
                mask_options=['--ImageReader.mask_path',folder/'feature_masks']
            model=verified_model('aliked-n16rot.onnx')
            run('01_aliked_cpu','feature_extractor','--database_path',database,'--image_path',folder/'images',
                '--ImageReader.camera_model','SIMPLE_RADIAL','--ImageReader.single_camera',
                '1' if inputs['all_same_dimensions'] and inputs.get('all_same_camera_metadata',True) else '0',
                '--FeatureExtraction.type','ALIKED_N16ROT','--FeatureExtraction.use_gpu','0',
                '--FeatureExtraction.num_threads','1','--FeatureExtraction.max_image_size',str(args.max_side),
                '--AlikedExtraction.max_num_features','2048','--AlikedExtraction.n16rot_model_path',model,*mask_options)
        report['imageCount']=inputs['image_count']
        model=verified_model(args.extractor+'-lightglue.onnx')
        flag='--SiftMatching.lightglue_model_path' if args.extractor=='sift' else '--AlikedMatching.lightglue_model_path'
        run('02_lightglue_cpu','exhaustive_matcher','--database_path',database,
            '--FeatureMatching.type',args.extractor.upper()+'_LIGHTGLUE',
            '--FeatureMatching.use_gpu','0','--FeatureMatching.num_threads','1',flag,model)
        (folder/'sparse').mkdir()
        try:
            run('03_sparse','mapper','--database_path',database,'--image_path',folder/'images',
                '--output_path',folder/'sparse','--Mapper.num_threads','1')
        except RuntimeError as error: report['mapperError']=str(error)
        result=audit(folder,folder/'audit')
        report.update(registeredImages=result['largest_registered_model'],
                      requiredImages=result['required_registered_for_current_pipeline'],
                      registrationGatePassed=result['registration_gate_passed'])
        report['status']='registration_gate_passed_object_review_required' if result['registration_gate_passed'] else 'insufficient_registration'
    except Exception as error:
        report.update(status='failed',error=str(error),registrationGatePassed=False)
    finally:
        report['seconds']=round(time.monotonic()-start,3)
        if args.reuse_run and report.get('sourceDatabaseSha256'):
            report['sourceDatabaseUnchanged']=sha256(args.reuse_run/'database.db')==report['sourceDatabaseSha256']
        save_json(folder/'report.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('steps','featureMasks')},ensure_ascii=False,indent=2))
    return 0 if report.get('registrationGatePassed') else 1


if __name__=='__main__':raise SystemExit(main())
