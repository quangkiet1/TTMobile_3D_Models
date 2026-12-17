import json
from pathlib import Path
import sqlite3
import sys

from PIL import Image
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from support import clone_database,sha256
from run_pipeline import reuse_sparse_inputs


def checkpoint(path):
    path.mkdir();(path/'images').mkdir();(path/'sparse/0').mkdir(parents=True)
    entries=[]
    for i in range(8):
        file=path/'images'/f'{i:04d}.jpg';Image.new('RGB',(320,640),(i*20,10,20)).save(file)
        entries.append({'prepared':file.name,'prepared_sha256':sha256(file)})
    (path/'inputs.json').write_text(json.dumps({'images':entries,'image_count':8}))
    (path/'sparse_quality.json').write_text('{"passed":true}')
    (path/'report.json').write_text('{"status":"sparse_ready"}')
    (path/'sparse/0/images.bin').write_bytes(b'CONTROL FIXTURE ONLY')
    (path/'model.glb').write_bytes(b'MUST NEVER BE COPIED')
    with sqlite3.connect(path/'database.db') as db:db.execute('create table provenance(value text)');db.execute("insert into provenance values ('fixture')")
    return path


def test_read_only_sqlite_copy_and_refusal_to_overwrite(tmp_path):
    source=tmp_path/'source.db';target=tmp_path/'copy.db'
    with sqlite3.connect(source) as db:db.execute('create table test(value int)');db.execute('insert into test values(5)')
    before=sha256(source);clone_database(source,target)
    with sqlite3.connect(target) as db:assert db.execute('select value from test').fetchone()[0]==5
    assert sha256(source)==before
    with pytest.raises(FileExistsError):clone_database(source,target)


def test_sparse_reuse_copies_only_verified_inputs_not_a_model(tmp_path):
    source=checkpoint(tmp_path/'source');out=tmp_path/'output';out.mkdir()
    originals={str(p.relative_to(source)):sha256(p) for p in source.rglob('*') if p.is_file()}
    result=reuse_sparse_inputs(source,source/'images',out,1280)
    assert result['image_count']==8 and (out/'sparse/0/images.bin').exists()
    assert not (out/'model.glb').exists()
    assert originals=={str(p.relative_to(source)):sha256(p) for p in source.rglob('*') if p.is_file()}


@pytest.mark.parametrize('kind',['changed_image','quality_failed','active','other_images','low_resolution'])
def test_unsafe_or_incompatible_sparse_reuse_is_rejected(tmp_path,kind):
    source=checkpoint(tmp_path/'source');out=tmp_path/'output';out.mkdir();images=source/'images';side=1280
    if kind=='changed_image':(images/'0000.jpg').write_bytes(b'changed')
    if kind=='quality_failed':(source/'sparse_quality.json').write_text('{"passed":false}')
    if kind=='active':(source/'report.json').write_text('{"status":"processing"}')
    if kind=='other_images':images=tmp_path/'other'
    if kind=='low_resolution':side=320
    with pytest.raises(ValueError):reuse_sparse_inputs(source,images,out,side)
    assert not (out/'images').exists()
