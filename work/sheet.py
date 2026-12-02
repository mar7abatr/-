import glob, sys
from PIL import Image

fs = sorted(glob.glob(sys.argv[1]))
per = 6
for k in range(0, len(fs), per):
    sub = fs[k:k + per]
    im = Image.new("RGB", (per * 450, 800))
    for j, f in enumerate(sub):
        im.paste(Image.open(f).resize((450, 800)), (j * 450, 0))
    im.save(f"{sys.argv[2]}_{k // per}.jpg", quality=85)
print(len(fs))
