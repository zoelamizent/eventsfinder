"""Draws the app icon (original design: calendar + map pin) and store graphics."""
from PIL import Image, ImageDraw, ImageFont
import pathlib
R = pathlib.Path(__file__).resolve().parents[1]
NAVY, TEAL, WHITE, AMBER, LIGHT = (11, 37, 69), (14, 138, 126), (255, 255, 255), (242, 166, 40), (220, 230, 242)

def icon(size=1024):
    s = size / 1024
    im = Image.new("RGB", (size, size), NAVY); d = ImageDraw.Draw(im)
    d.rounded_rectangle([200*s, 250*s, 824*s, 830*s], radius=70*s, fill=WHITE)
    d.rounded_rectangle([200*s, 250*s, 824*s, 400*s], radius=70*s, fill=TEAL)
    d.rectangle([200*s, 340*s, 824*s, 400*s], fill=TEAL)
    for x in (340, 684):
        d.rounded_rectangle([(x-22)*s, 190*s, (x+22)*s, 310*s], radius=20*s, fill=LIGHT)
    for r in range(3):
        for c in range(4):
            x0, y0 = 262 + c*135, 455 + r*115
            d.rounded_rectangle([x0*s, y0*s, (x0+80)*s, (y0+70)*s], radius=14*s, fill=LIGHT)
    cx, cy, rad = 640, 610, 150   # map pin
    d.ellipse([(cx-rad)*s, (cy-rad)*s, (cx+rad)*s, (cy+rad)*s], fill=AMBER)
    d.polygon([((cx-118)*s, (cy+90)*s), ((cx+118)*s, (cy+90)*s), (cx*s, (cy+300)*s)], fill=AMBER)
    d.ellipse([(cx-58)*s, (cy-58)*s, (cx+58)*s, (cy+58)*s], fill=WHITE)
    return im

def font(sz, bold=True):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        try: return ImageFont.truetype(p, sz)
        except OSError: pass
    return ImageFont.load_default()

big = icon(1024)
big.save(R / "mobile-ios/resources/icon.png"); big.save(R / "mobile-android/resources/icon.png")
big.resize((512, 512), Image.LANCZOS).save(R / "web/img/icon-512.png")
big.resize((192, 192), Image.LANCZOS).save(R / "web/img/icon-192.png")
big.resize((512, 512), Image.LANCZOS).save(R / "docs/store-assets/play-icon-512.png") if (R / "docs/store-assets").exists() else None
# splash (2732x2732, icon centred) for @capacitor/assets
sp = Image.new("RGB", (2732, 2732), NAVY); sp.paste(icon(640), (1046, 1046))
sp.save(R / "mobile-ios/resources/splash.png"); sp.save(R / "mobile-android/resources/splash.png")
# Play feature graphic 1024x500
fg = Image.new("RGB", (1024, 500), NAVY); fg.paste(icon(300), (70, 100))
d = ImageDraw.Draw(fg); d.text((410, 165), "Ami Events Finder", fill=WHITE, font=font(52))
d.text((412, 245), "Conferences, DevFests and meetups", fill=LIGHT, font=font(28, False))
d.text((412, 285), "near any ZIP code or city", fill=LIGHT, font=font(28, False))
(R / "docs/store-assets").mkdir(parents=True, exist_ok=True)
fg.save(R / "docs/store-assets/play-feature-graphic-1024x500.png")
big.resize((512, 512), Image.LANCZOS).save(R / "docs/store-assets/play-icon-512.png")
big.save(R / "docs/store-assets/app-store-icon-1024.png")
# Windows .ico
big.save(R / "desktop/ami-events.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icons done")
