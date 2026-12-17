import base64
import copy
import json
from pathlib import Path
import struct
import sys

from PIL import Image
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pack_glb import pack
from validate_glb import validate


def decode(path):
    raw=path.read_bytes();size=struct.unpack_from('<I',raw,12)[0]
    return json.loads(raw[20:20+size]),raw[28+size:]


def fixture(folder,uri=None):
    doc,binary=decode(Path(__file__).resolve().parents[3]/'assets/models/Box.glb')
    binary=binary[:doc['buffers'][0]['byteLength']];views=copy.deepcopy(doc['bufferViews']);accessors=copy.deepcopy(doc['accessors'])
    doc['buffers'].append({'byteLength':len(binary),'uri':uri or 'data:application/octet-stream;base64,'+base64.b64encode(binary).decode()})
    for view in views:view['buffer']=1
    count=len(doc['bufferViews']);doc['bufferViews'].extend(views)
    for accessor in accessors:accessor['bufferView']+=count
    count=len(doc['accessors']);doc['accessors'].extend(accessors)
    primitive=copy.deepcopy(doc['meshes'][0]['primitives'][0])
    primitive['attributes']={k:v+count for k,v in primitive['attributes'].items()};primitive['indices']+=count
    # Reproduce OpenMVS: the second material has stale whole-mesh bounds.
    position=doc['accessors'][primitive['attributes']['POSITION']]
    position.update(min=[-999,-999,-999],max=[999,999,999])
    doc['meshes'][0]['primitives'].append(primitive)
    doc['images']=[{'uri':'texture0.png'},{'uri':'texture1.png'}]
    for i in range(2):Image.new('RGB',(8,8),(i*100,60,20)).save(folder/f'texture{i}.png')
    text=json.dumps(doc,separators=(',',':')).encode();text+=b' '*((-len(text))%4)
    padded=binary+b'\0'*((-len(binary))%4)
    source=folder/'source.glb';source.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(text)+len(padded))+
        struct.pack('<II',len(text),0x4e4f534a)+text+struct.pack('<II',len(padded),0x004e4942)+padded)
    return source,doc,binary


def test_all_geometry_views_and_two_textures_survive_packing(tmp_path):
    source,before,binary=fixture(tmp_path);target=tmp_path/'packed.glb';original=source.read_bytes()
    result=pack(source,target);after,payload=decode(target)
    assert result['merged_geometry_buffers']==2 and result['embedded_sidecars']==2
    assert len(after['buffers'])==1 and 'uri' not in after['buffers'][0]
    for old,new in zip(before['bufferViews'],after['bufferViews']):
        start=old.get('byteOffset',0);size=old['byteLength']
        assert new['buffer']==0 and payload[new['byteOffset']:new['byteOffset']+size]==binary[start:start+size]
    for i,image in enumerate(after['images']):
        view=after['bufferViews'][image['bufferView']]
        assert payload[view['byteOffset']:view['byteOffset']+view['byteLength']]==(tmp_path/f'texture{i}.png').read_bytes()
        assert 'uri' not in image
    assert validate(target,require_embedded=True,require_texture=False)['triangles']==24
    assert source.read_bytes()==original
    position=after['accessors'][after['meshes'][0]['primitives'][1]['attributes']['POSITION']]
    first=after['accessors'][after['meshes'][0]['primitives'][0]['attributes']['POSITION']]
    assert position['min']==first['min'] and position['max']==first['max']


@pytest.mark.parametrize('uri',['https://invalid.example/mesh.bin','../outside.bin','data:application/octet-stream;base64,%%%'])
def test_unsafe_or_invalid_extra_buffer_is_rejected(tmp_path,uri):
    source,_,_=fixture(tmp_path,uri);target=tmp_path/'must_not_exist.glb'
    with pytest.raises(ValueError):pack(source,target)
    assert not target.exists()
