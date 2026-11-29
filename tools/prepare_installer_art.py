"""Prepare deterministic installer layouts from the existing app artwork/logo."""
from pathlib import Path
from PIL import Image,ImageOps,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]


def main():
    output=ROOT/'installer/assets';output.mkdir(exist_ok=True)
    art=Image.open(ROOT/'assets/ui/header-horde.png').convert('RGB')
    # Oversized images keep their source detail on high-DPI installer windows.
    side=ImageOps.fit(art,(492,942),centering=(.65,.3)).convert('RGBA')
    shade=Image.new('RGBA',side.size);draw=ImageDraw.Draw(shade)
    for y in range(side.height):
        alpha=round(100+135*max(0,(y/side.height-.5)*2))
        draw.line((0,y,side.width,y),fill=(16,18,37,alpha))
    side=Image.alpha_composite(side,shade)
    logo=Image.open(ROOT/'altsync.ico').convert('RGBA')
    logo=ImageOps.contain(logo,(112,112),Image.Resampling.LANCZOS)
    side.alpha_composite(logo,(36,40))
    draw=ImageDraw.Draw(side)
    font_dir=Path(__import__('os').environ['WINDIR'])/'Fonts'
    title=ImageFont.truetype(str(font_dir/'segoeuib.ttf'),49)
    small=ImageFont.truetype(str(font_dir/'segoeui.ttf'),23)
    draw.line((36,772,456,772),fill='#8170ed',width=3)
    draw.text((36,793),'AltSync',font=title,fill='#f1f0ff')
    draw.text((38,861),'by SushiCode',font=small,fill='#b0b4d1')
    side.convert('RGB').save(output/'wizard-sidebar.png',optimize=True)
    background=Image.new('RGB',(1491,1080),'#101225')
    sky=art.crop((round(art.width*.75),0,art.width,art.height))
    clouds=ImageOps.fit(sky,background.size,centering=(.5,.15))
    mask=Image.new('L',background.size);d=ImageDraw.Draw(mask)
    for y in range(background.height):
        # Artwork is subtle enough that native white labels remain readable.
        d.line((0,y,background.width,y),fill=round(24+35*(1-y/background.height)))
    Image.composite(clouds,background,mask).save(output/'wizard-background.png',optimize=True)
    ImageOps.contain(Image.open(ROOT/'altsync.ico').convert('RGBA'),(192,192),Image.Resampling.LANCZOS).save(output/'wizard-logo.png')
    print('Prepared three installer artwork assets from the existing UI art.')


if __name__=='__main__':main()
