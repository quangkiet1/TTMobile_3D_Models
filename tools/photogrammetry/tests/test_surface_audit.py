import json
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mesh_quality import audit


def glb(path,points,faces):
    points=np.array(points,dtype='<f4');faces=np.array(faces,dtype='<u4')
    positions=points.tobytes();indices=faces.tobytes();binary=positions+indices
    doc={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0}],
         'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1}]}],
         'buffers':[{'byteLength':len(binary)}],
         'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':len(positions)},
                        {'buffer':0,'byteOffset':len(positions),'byteLength':len(indices)}],
         'accessors':[{'bufferView':0,'componentType':5126,'count':len(points),'type':'VEC3'},
                      {'bufferView':1,'componentType':5125,'count':faces.size,'type':'SCALAR'}]}
    text=json.dumps(doc,separators=(',',':')).encode();text+=b' '*((-len(text))%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(text)+len(binary))+
                     struct.pack('<II',len(text),0x4e4f534a)+text+struct.pack('<II',len(binary),0x004e4942)+binary)


def test_closed_tetrahedron_has_no_surface_boundary(tmp_path):
    path=tmp_path/'closed.glb'
    glb(path,[[0,0,0],[1,0,0],[0,1,0],[0,0,1]],[[0,2,1],[0,1,3],[0,3,2],[1,2,3]])
    result=audit(path)
    assert result['topologically_closed'] and result['boundary_edges']==0
    assert result['largest_boundary_span_fraction']==0


def test_uv_vertex_splits_do_not_look_like_missing_surfaces(tmp_path):
    points=np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]])
    faces=np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]])
    path=tmp_path/'uv_seams.glb'
    glb(path,points[faces.ravel()],np.arange(12).reshape(-1,3))
    result=audit(path)
    assert result['welded_vertices']==4 and result['topologically_closed']


def test_large_open_shell_has_a_large_boundary_span(tmp_path):
    path=tmp_path/'open.glb';glb(path,[[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]])
    before=path.read_bytes();result=audit(path)
    assert not result['topologically_closed'] and result['boundary_edges']==3
    assert result['largest_boundary_span_fraction']==1
    assert path.read_bytes()==before
