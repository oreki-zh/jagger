"""Portable banner transitions. Only Pillow and NumPy are required."""
import math

import numpy as np
from PIL import Image, ImageFilter

NAMES = {
    "sweep": "光轨疾行",
    "tide": "逐浪跃升",
    "gates": "对开揭幕",
    "fold": "折页翻转",
    "ripple": "涟漪扩散",
    "lanes": "错层拼合",
    "mosaic": "像素汇聚",
    "focus": "景深聚焦",
    "silk": "丝带交织",
    "scan": "扫描显影",
}


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def _mask(weight, size):
    a = np.rint(255 * np.clip(weight, 0, 1)).astype(np.uint8)
    return Image.fromarray(np.broadcast_to(a, size[::-1]).copy())


def _tide(art, base, x, p):
    """Move adjoining columns continuously, including partial-pixel offsets."""
    w, h = art.size
    amount = _smooth((p - .53*x) / .47)
    shift = h * (1 - amount) * (.36 + .18*np.sin(10*x - 8*p)) * np.sqrt(amount)
    source = np.arange(h, dtype=np.float32)[:, None] - shift
    row = np.floor(source).astype(np.int32)
    fraction = (source - row)[:, :, None].astype(np.float32)
    col = np.arange(w)
    a = np.asarray(art)
    top = a[row.clip(0, h-1), col].astype(np.float32)
    bottom = a[(row+1).clip(0, h-1), col]
    moved = Image.fromarray(np.rint(top + (bottom-top)*fraction).astype(np.uint8))
    return Image.composite(moved, base, _mask(amount * np.clip(source+1, 0, 1), art.size))


def _panels(art, base, p, fold):
    """Stagger perspective flips by column or slide strips in opposing lanes."""
    w, h = art.size
    out = base.copy()
    count = min(10, w) if fold else min(9, h)
    for i in range(count):
        delay = .41*i/max(count-1, 1) if fold else .34*abs(2*i-count+1)/count
        t = float(_smooth((p-delay) / (.59 if fold else .66)))
        if t <= 0:
            continue
        if fold:
            l, r = round(w*i/count), round(w*(i+1)/count)
            part = art.crop((l, 0, r, h))
            width = max(1, round((r-l)*math.sin(t*math.pi/2)))
            left = l + (r-l-width)//2
            depth = math.cos(t*math.pi/2)
            near, far = -.10*h*depth, .10*h*depth
            if i%2:
                near, far = far, near
            # Clamp to the original panel to avoid introducing black borders.
            quad = (0, near, 0, h-near, r-l, h-far, r-l, far)
            part = part.transform((width, h), Image.Transform.QUAD, quad,
                                  Image.Resampling.BILINEAR, fillcolor=base.getpixel((l, 0)))
            if depth > .001:
                shade = Image.new("RGB", part.size, "#071830" if i%2 else "#ffffff")
                part = Image.blend(part, shade, .29*depth)
            pos = (left, 0)
        else:
            top, bottom = round(h*i/count), round(h*(i+1)/count)
            dx = round((1 if i%2 else -1) * w * .73 * (1-t)**2)
            l, r = max(0, -dx), min(w, w-dx)
            part = art.crop((l, top, r, bottom))
            pos = (l+dx, top)
        opacity = min(1., t*3)
        if opacity < 1:
            left, top = pos
            bg = base.crop((left, top, left+part.width, top+part.height))
            part = Image.blend(bg, part, opacity)
        out.paste(part, pos)
    return out


def render(key, art, base, p, accent):
    """Return an RGB frame between a blank base (0) and the complete art (1).

    Use equal-sized RGB images and an RGB accent tuple. The caller owns timing.
    None of the presets retypes a logo, samples random noise per frame or
    depends on coordinates from a particular design.
    """
    if key not in NAMES:
        raise ValueError(f"Unknown effect: {key}")
    if art.mode != "RGB" or base.mode != "RGB" or art.size != base.size:
        raise ValueError("art and base must be RGB images with identical dimensions")
    p = float(p)
    if not math.isfinite(p):
        raise ValueError("Progress must be finite")
    if p <= 0 or p >= 1:
        return (art if p >= 1 else base).copy()

    w, h = art.size
    x = ((np.arange(w, dtype=np.float32) + .5) / w)[None, :]
    y = ((np.arange(h, dtype=np.float32) + .5) / h)[:, None]
    power = float(_smooth(7*p) * _smooth(7*(1-p)))
    pale = tuple(round(.35*c + 165) for c in accent)

    def reveal(weight):
        return Image.composite(art, base, _mask(weight, art.size))

    def paint(weight, color=accent):
        out.paste(color, (0, 0, w, h), _mask(power*weight, art.size))

    if key == "sweep":
        u = 1.38*p - .14 - x - .14*(y-.5)
        out = reveal(_smooth((u+.03)/.11))
        paint(.38*np.exp(-np.square(u/.052)))
        paint(.92*np.exp(-np.square(u/max(.003, 1/w))), pale)
        for index in (-1, 0, 1):
            curve = .50 + .23*np.sin(8*p - u*15 + index*.42)
            trail = np.exp(-np.square((y-curve)/max(.008, 1/h)))
            paint(trail * np.clip(1-u*3.9, 0, 1) * (u > 0), pale if index == 0 else accent)
    elif key == "tide":
        out = _tide(art, base, x, p)
        wave = y - .72 - .09*np.sin(x*11 - p*10)
        paint(.72*np.exp(-np.square(wave/max(.008, 1/h))))
        paint(.42*np.exp(-np.square((wave-.043)/max(.005, 1/h))), pale)
    elif key == "gates":
        u = .70*p - .05 - abs(x-.5 + .14*(y-.5))
        out = reveal(_smooth(u/.052))
        paint(.85*np.exp(-np.square(u/max(.004, 1/w))))
        paint(.48*np.exp(-np.square((u+.015)/max(.002, 1/w))), pale)
    elif key in ("fold", "lanes"):
        out = _panels(art, base, p, key == "fold")
    elif key == "ripple":
        radius = np.hypot(x-.23, .61*(y-.5))
        u = 1.04*p - .04 - radius
        out = reveal(_smooth((u-.01)/.067))
        for n in range(3):
            band = np.exp(-np.square((u+n*.037)/max(.003, 1/w)))
            paint((.85-n*.21)*band, pale if n == 1 else accent)
    elif key == "mosaic":
        tile = max(1, round(min(w/20, h/8)))
        col = np.arange(w)[None, :] // tile
        row = np.arange(h)[:, None] // tile
        # Integer pattern is deterministic and independent of traversal order.
        scatter = ((col*47 + row*89 + col*row*17) % 101).astype(np.float32) / 101
        start = .36*scatter + .22*col*tile/w + .17*row*tile/h
        t = np.clip((p-start)/.25, 0, 1).astype(np.float32)
        out = reveal(_smooth(t))
        paint(.72*np.sin(math.pi*t)**2)
    elif key == "focus":
        scale = .71 + .29*float(_smooth(p))
        box = ((1-scale)*w/2, (1-scale)*h/2, (1+scale)*w/2, (1+scale)*h/2)
        zoomed = art.resize(art.size, Image.Resampling.BICUBIC, box=box)
        blurred = zoomed.filter(ImageFilter.GaussianBlur(min(w, h)*.082*(1-p)**2))
        out = Image.blend(base, blurred, float(_smooth(p/.83)))
    elif key == "silk":
        center = .5 + .13*np.sin(x*9 - 7*p)
        opening = .97*p - .18
        out = reveal(_smooth((opening - abs(y-center))/.08))
        for direction in (-1, 1):
            phase = x*11 + direction*5*p
            width = .035 + .061*abs(np.sin(phase))
            strip = (y - center - direction*opening) / width
            alpha = _smooth((1-abs(strip))/.12)
            paint(.84*alpha, accent if direction == 1 else pale)
            paint(.76*alpha*np.exp(-np.square((strip-.65*np.sin(phase))/.33)),
                  pale if direction == 1 else accent)
    elif key == "scan":
        distance = 1.24*p - .12 - y
        out = reveal(_smooth(distance/.093))
        laser = np.exp(-np.square(distance/max(.009, 1/h)))
        glow = np.exp(-np.square(distance/.069))
        paint(.40*glow+.60*laser)
        paint(.88*np.exp(-np.square(distance/max(.003, .55/h))), pale)
        ticks = np.arange(w)[None, :] % max(4, w//65) == 0
        paint(.55*ticks * (distance > -.069) * (distance < -.02))
    return out
