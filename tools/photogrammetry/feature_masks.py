"""Prepare explicit foreground masks for COLMAP feature diagnostics.

Masks filter SIFT keypoints only; they are not dense-mesh/background cleanup.
Input masks use the EXIF-corrected image coordinates, basename + '.png',
and binary grayscale: 255 keeps a pixel, 0 excludes it.
"""
from pathlib import Path

from PIL import Image, ImageOps

from support import save_json, sha256


def prepare_feature_masks(inputs, mask_directory, output):
    mask_directory = Path(mask_directory).resolve()
    output = Path(output)
    if not mask_directory.is_dir():
        raise ValueError('Mask directory does not exist')
    if output.exists():
        raise FileExistsError(output)
    entries = []
    # Validate every original before creating any prepared mask. Never silently
    # fall back to full-image extraction when one mask is missing or malformed.
    for entry in inputs['images']:
        if 'prepared' not in entry:
            continue
        path = mask_directory / (entry['file'] + '.png')
        if not path.is_file():
            raise ValueError(f'Missing foreground mask: {path.name}')
        with Image.open(Path(inputs['source']) / entry['file']) as original:
            displayed_size = ImageOps.exif_transpose(original).size
        with Image.open(path) as mask:
            if mask.format != 'PNG' or mask.mode not in ('1', 'L') or mask.size != displayed_size:
                raise ValueError(f'Mask {path.name} must be grayscale PNG in EXIF-corrected size {displayed_size}')
            histogram = mask.convert('L').histogram()
            if sum(histogram[1:255]) or histogram[255] == 0:
                raise ValueError(f'Mask {path.name} must contain foreground and only binary values 0/255')
            foreground_fraction = histogram[255] / (mask.width * mask.height)
        entries.append({'source': str(path), 'source_sha256': sha256(path), 'original_image': entry['file'],
                        'prepared_image': entry['prepared'], 'mask_file': entry['prepared'] + '.png',
                        'prepared_size': entry['prepared_size'], 'foreground_fraction': foreground_fraction})
    if not entries:
        raise ValueError('No prepared images to mask')
    output.mkdir(parents=True, exist_ok=False)
    for entry in entries:
        with Image.open(entry['source']) as mask:
            prepared = mask.convert('L').resize(tuple(entry['prepared_size']), Image.Resampling.NEAREST)
            if prepared.getextrema()[1] == 0:
                raise ValueError(f'Foreground vanished after resizing {entry["original_image"]}')
            prepared.save(output / entry['mask_file'])
        entry['prepared_sha256'] = sha256(output / entry['mask_file'])
    result = {'scope': 'COLMAP feature extraction only; not dense masking or automatic segmentation',
              'coordinates': 'EXIF-corrected displayed original image', 'masks': entries}
    save_json(output.parent / 'feature_masks.json', result)
    return result
