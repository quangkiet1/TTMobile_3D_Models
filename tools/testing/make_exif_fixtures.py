"""Small synthetic codec fixtures, not user photos or reconstruction evidence."""
from pathlib import Path
from PIL import Image,TiffImagePlugin
ROOT=Path(__file__).resolve().parents[2]
output=ROOT/'test/fixtures'
output.mkdir(exist_ok=True)
image=Image.new('RGB',(16,16),(50,120,180))
exif=Image.Exif()
exif[271]='TECNO\x00\x00'
exif[272]='TECNO CM5\x00'
exif[306]='2026:12:16 09:00:00'
exif[34665]={37386:TiffImagePlugin.IFDRational(139,25),41989:23}
exif[34853]={1:'N',2:(TiffImagePlugin.IFDRational(10),TiffImagePlugin.IFDRational(0),TiffImagePlugin.IFDRational(0)),3:'E',4:(TiffImagePlugin.IFDRational(106),TiffImagePlugin.IFDRational(0),TiffImagePlugin.IFDRational(0))}
image.save(output/'camera_hint.jpg',exif=exif)
image.save(output/'no_camera_hint.jpg')
print('Two synthetic JPEG metadata fixtures written')
