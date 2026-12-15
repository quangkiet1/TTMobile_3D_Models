import hashlib
import sys
from pathlib import Path

from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from feature_masks import prepare_feature_masks


def inputs(tmp_path, *, orientation=None):
    source = tmp_path / 'originals'
    source.mkdir()
    image = Image.new('RGB', (640, 480), 'gray')
    exif = Image.Exif()
    if orientation:
        exif[274] = orientation
    image.save(source / 'user photo.jpg', exif=exif)
    masks = tmp_path / 'original_masks'
    masks.mkdir()
    displayed = (480, 640) if orientation == 6 else (640, 480)
    mask = Image.new('L', displayed, 0)
    mask.paste(255, (0, 0, displayed[0]//2, displayed[1]))
    mask.save(masks / 'user photo.jpg.png')
    manifest = {'source': str(source), 'images': [
        {'file': 'skipped.jpg', 'skipped': 'exact duplicate'},
        {'file': 'user photo.jpg', 'prepared': '0003.jpg', 'prepared_size': [240, 320] if orientation else [320, 240]}]}
    return manifest, masks


@pytest.mark.parametrize('orientation', [None, 6])
def test_mask_maps_original_name_to_prepared_name_and_preserves_orientation_and_originals(tmp_path, orientation):
    manifest, masks = inputs(tmp_path, orientation=orientation)
    original = masks / 'user photo.jpg.png'
    before = hashlib.sha256(original.read_bytes()).hexdigest()
    output = tmp_path / 'run' / 'masks'
    result = prepare_feature_masks(manifest, masks, output)
    assert result['masks'][0]['prepared_image'] == '0003.jpg'
    assert result['masks'][0]['source_sha256'] == before
    with Image.open(output / '0003.jpg.png') as mask:
        assert list(mask.size) == manifest['images'][1]['prepared_size']
        assert mask.getpixel((0,0)) == 255 and mask.getpixel((mask.width-1,0)) == 0
    assert hashlib.sha256(original.read_bytes()).hexdigest() == before
    assert not (output / 'skipped.jpg.png').exists()
    with pytest.raises(FileExistsError):
        prepare_feature_masks(manifest, masks, output)


@pytest.mark.parametrize('invalid', ['missing', 'wrong_size', 'gray_values', 'empty', 'rgb'])
def test_invalid_mask_never_silently_falls_back_to_background(tmp_path, invalid):
    manifest, masks = inputs(tmp_path)
    path = masks / 'user photo.jpg.png'
    if invalid == 'missing':
        path.unlink()
    else:
        Image.new('RGB' if invalid=='rgb' else 'L', (320,240) if invalid=='wrong_size' else (640,480),
                  127 if invalid=='gray_values' else 0 if invalid=='empty' else 255).save(path)
    output = tmp_path / 'run' / 'masks'
    with pytest.raises(ValueError):
        prepare_feature_masks(manifest, masks, output)
    assert not output.exists()
