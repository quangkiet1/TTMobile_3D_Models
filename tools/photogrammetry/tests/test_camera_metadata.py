import hashlib
from pathlib import Path
import sys
import math

from PIL import Image, ImageOps, TiffImagePlugin

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from support import camera_metadata, prepare_images


def originals(root, *, orientation=1, mixed=False, metadata=True):
    root.mkdir()
    hashes={}
    for i in range(8):
        image=Image.new('RGB',(800,640),(i*30,20,190))
        exif=Image.Exif()
        if metadata:
            exif[271]='TECNO\0\0';exif[272]='CM5\0';exif[274]=orientation
            exif[306]='2026:01:01 01:02:03'
            exif[34853]={1:'N',2:(10,20,30)}
            exif[34665]={37386:TiffImagePlugin.IFDRational(5.56),41989:35 if mixed and i==7 else 23,37500:b'private maker note'}
        path=root/f'{i:02}.jpg';image.save(path,quality=95,exif=exif)
        hashes[path]=hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def test_resize_keeps_focal_hint_and_drops_private_exif_without_changing_originals(tmp_path):
    hashes=originals(tmp_path/'in')
    report=prepare_images(tmp_path/'in',tmp_path/'out',640)
    assert report['all_same_camera_metadata']
    with Image.open(tmp_path/'out/0000.jpg') as image:
        ex=image.getexif();lens=ex.get_ifd(34665)
        assert ex[271]=='TECNO' and ex[272]=='CM5' and ex[274]==1
        assert lens[41989]==23 and math.isclose(float(lens[37386]),5.56,abs_tol=1e-4)
        assert 34853 not in ex and 306 not in ex and 37500 not in lens
        assert image.size==(640,512)
    assert report['images'][0]['camera_metadata']['focal_length_35mm']==23
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in hashes.items())


def test_orientation_is_normalized_once_and_does_not_rotate_again_when_loaded(tmp_path):
    originals(tmp_path/'in',orientation=6)
    prepare_images(tmp_path/'in',tmp_path/'out',640)
    with Image.open(tmp_path/'out/0000.jpg') as image:
        assert image.size==(512,640) and image.getexif()[274]==1
        assert ImageOps.exif_transpose(image).size==image.size


def test_mixed_focal_lengths_do_not_claim_a_shared_camera(tmp_path):
    originals(tmp_path/'in',mixed=True)
    report=prepare_images(tmp_path/'in',tmp_path/'out',640)
    assert report['all_same_dimensions'] and not report['all_same_camera_metadata']


def test_images_without_exif_continue_to_use_unknown_intrinsics(tmp_path):
    originals(tmp_path/'in',metadata=False)
    report=prepare_images(tmp_path/'in',tmp_path/'out',640)
    assert report['all_same_camera_metadata']
    with Image.open(tmp_path/'out/0000.jpg') as image:assert len(image.getexif())==0


def test_invalid_focal_values_are_not_published_as_a_calibration_hint():
    image=Image.new('RGB',(800,640));ex=image.getexif()
    ex[34665]={37386:float('nan'),41989:-23}
    data,metadata=camera_metadata(image)
    assert data==b'' and metadata=={}


def test_missing_nested_ifd_does_not_break_an_otherwise_readable_image():
    class MissingIfd(dict):
        def get_ifd(self, _): return None
    class ImageWithMissingIfd:
        def getexif(self): return MissingIfd({34665:123})
    assert camera_metadata(ImageWithMissingIfd())==(b'',{})
