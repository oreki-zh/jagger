"""Motion studies for the supplied 938 × 188 物流研究 banner.

The red channel isolates the white and yellow lettering from the blue engraving.
Keep the signed difference, including the original shadows and antialiasing, so
adding a settled glyph to the plate restores its actual pixels.
"""
from pathlib import Path
import math
import os
import sys

import logistics_transport
import logistics_mechanics
import logistics_routes

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.environ.get("GIF_SKILL_PATH", str(Path.home()/".agents/skills/slack-gif-creator")))
from core.easing import ease_out_cubic, ease_back_out

SOURCE = Path(__file__).resolve().parents[1] / "site/logistics/original.png"
STILL = np.array(Image.open(SOURCE).convert("RGB"))
H, W = STILL.shape[:2]
assert (W, H) == (938, 188), "The glyph coordinates are specific to original.png"
# Suppress the isolated fleck just before 研 in the animation source, before
# generating glyph masks, contours, particles or the hold. Interpolate across
# only its three pixels per row to keep the diagonal engraving below intact.
STILL[82:85, 153:156] = np.rint(np.linspace(
    STILL[82:85, 152], STILL[82:85, 156], 5, axis=1
)[:, 1:-1])
Y, X = np.indices((H, W), dtype=np.float32)
EDGES = [36, 97, 154, 209, 285, 360, 415, 470, 525, 580, 635, 690, 745, 800, 855, 922]
CELLS = list(zip(EDGES, EDGES[1:]))
CENTERS = [66, 129, 180, 239, 330, 385, 440, 496, 551, 606, 662, 717, 772, 827, 882]
CYAN, GOLD, ICE = (85, 229, 255), (255, 224, 66), (218, 251, 255)


def make_plate():
    glyphs = ((STILL[:, :, 0] > 15) & (Y > 62) & (Y < 123)).astype("uint8")
    mask = cv2.dilate(glyphs, np.ones((5, 5), np.uint8))
    # The gold type casts a shadow a few pixels down and to the right.
    shadow = cv2.dilate(glyphs, np.ones((13, 12), np.uint8), anchor=(10, 11))
    mask[:, 295:] |= shadow[:, 295:]
    return cv2.inpaint(STILL, mask, 4, cv2.INPAINT_NS)


BASE = make_plate().astype(np.float32)
# In the empty frame the engraved lines naturally taper toward the type band.
# Restore the full texture as the characters settle; no erased strokes remain
# visible on a bare background, including at the loop seam.
BLUE = np.percentile(np.vstack([STILL[:56], STILL[133:]]), 27, axis=0).astype(np.float32)
BLUE = cv2.GaussianBlur(BLUE[None, :], (37, 1), 8)
BLEND = np.clip((73 - abs(Y-94))/43, 0, 1)
BLEND *= np.clip(np.minimum(X, W-X)/45, 0, 1)
BLEND = (BLEND*BLEND*(3-2*BLEND))[:, :, None]
PLATE = np.rint(BASE + (BLUE-BASE)*BLEND).astype("uint8")
ART = STILL - BASE
INK = np.clip(ART[:, :, 0] / 242, 0, 1)
RNG = np.random.default_rng(731)
STYLES = []


def effect(name, en, mood, description, poster):
    def register(fn):
        STYLES.append(dict(id=fn.__name__, name=name, en=en, mood=mood,
                           description=description, posterTime=poster,
                           number=f"{len(STYLES)+1:02d}"))
        return fn
    return register


def unit(x):
    return min(1., max(0., x))


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def bell(x):
    return np.exp(-np.square(x))


def light(image, intensity, color):
    for i, channel in enumerate(color):
        image[:, :, i] += channel * intensity


def flare(image, x, y, size, color, power=1.):
    """Elliptical bloom with a narrow horizontal streak and a white core."""
    r = math.ceil(size * 5)
    x0, x1 = max(0, int(x)-r), min(W, int(x)+r+1)
    y0, y1 = max(0, int(y)-r), min(H, int(y)+r+1)
    if x0 >= x1 or y0 >= y1 or power <= 0:
        return
    rect = np.s_[y0:y1, x0:x1]
    dx, dy = X[rect] - x, Y[rect] - y
    d = (dx*dx + dy*dy) / (size*size)
    core = np.exp(-d*16) + .46*bell(dx / (size*1.8))*bell(dy / .85)
    light(image[rect], (.45*np.exp(-d) + .14*np.exp(-d*.21))*power, color)
    light(image[rect], core*power, ICE)


def line(layer, xs, ys, color, alpha=1., width=1):
    points = np.rint(np.column_stack([xs, ys])*16).astype(np.int32)
    cv2.polylines(layer, [points], False, tuple(int(v*alpha) for v in color),
                  width, cv2.LINE_AA, shift=4)


def glow(image, lines, gain=1.):
    image += lines * gain
    image += cv2.GaussianBlur(lines, (19, 19), 3) * (1.6*gain)


def place(image, i, opacity=1., dy=0., scale=1.):
    """Resample an individual character locally, without the blue background."""
    if opacity <= 0 or scale < .01:
        return
    a, b = CELLS[i]
    if dy == 0 and scale == 1:
        image[:, a:b] += ART[:, a:b] * opacity
        return
    x = CENTERS[i]
    left, right = max(0, int(x-68*scale)), min(W, int(x+68*scale))
    top, bottom = max(0, int(92+dy-40*scale)), min(H, int(92+dy+40*scale))
    if right <= left or bottom <= top:
        return
    matrix = np.float32([[scale, 0, x-left-(x-a)*scale], [0, scale, 92+dy-top-32*scale]])
    sprite = cv2.warpAffine(ART[60:132, a:b], matrix, (right-left, bottom-top),
                            flags=cv2.INTER_CUBIC)
    image[top:bottom, left:right] += sprite * opacity


# A small set of light traces orbit the advancing tip of the express line.
SPARKS = RNG.uniform([0, -1, .5], [1, 1, 2.8], (88, 3))


@effect("光轨疾行", "Express lines", "速度 · 流光 · 启程",
        "几束光沿着蓝色底纹交汇，从左到右点亮题字和标语。", 1.06)
def express(p, leaving):
    x = -90 + (W+230)*(.72*p + .28*smooth(p))
    if leaving:
        x = W - x
    u = (x-X) * (-1 if leaving else 1)
    out = BASE + ART * smooth((u + .28*(Y-94))/68)[:, :, None]
    strength = float(smooth(p*8) * smooth((1-p)*8))
    strokes = np.zeros_like(STILL)
    peak = 95 + 33*math.sin(8*p-1)
    for j in range(11):
        z = np.linspace(0, 1, 175)
        trail = (210 + 130*math.sin(j*2.6)) * z
        xx = x + (1 if leaving else -1)*trail
        yy = peak + (j-5)*12*z + 32*np.sin(4*z+j*.4+p*6)*z
        for k in range(6):
            sl = slice(k*29, k*29+30)
            line(strokes, xx[sl], yy[sl], GOLD if j in (4, 5, 8) else CYAN,
                 (.85 if j in (4, 7) else .40) * (1-k/6)**1.6)
    for d, v, speed in SPARKS:
        f = (d+p*speed) % 1
        pos = (round(x+(1 if leaving else -1)*f*238), round(peak + v*(f*56+9)))
        shade = GOLD if speed < 1.5 else ICE
        cv2.circle(strokes, pos, 1, tuple(int(c*(1-f)*.73) for c in shade), -1, cv2.LINE_AA)
    glow(out, strokes, strength)
    flare(out, x, peak, 17, GOLD, 1.4*strength)
    light(out, bell((u-35)/44)*INK*.95*strength, ICE)
    return out


@effect("逐浪跃升", "Rising tide", "起伏 · 回弹 · 轻盈",
        "白色题字领起一道波峰，金色文字顺着波线依次跃起、回落。", 1.04)
def tide(p, leaving):
    out = BASE.copy()
    for i in range(15):
        t = unit((p-i*.038)/.46)
        dy = (1-ease_back_out(t)) * (98 if not leaving else -98)
        place(out, i, unit(t*4), dy)
    waves = np.zeros_like(STILL)
    x = np.linspace(0, W, 420)
    for i in range(13):
        y = 129+(i-6)*2.2 + 25*np.sin(x/104-11*p+i*.15) + 9*np.sin(x/51+7*p)
        line(waves, x, y, ICE if i == 6 else CYAN, .74 if i == 6 else .18)
    glow(out, waves, float(smooth(p*6)*smooth((1-p)*3.6)))
    return out


def paths():
    for i, (a, b) in enumerate(CELLS):
        contours, _ = cv2.findContours((INK[:, a:b] > .44).astype("uint8"),
                                       cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        for c in contours:
            points = c[:, 0, :] + [a, 0]
            if len(points) < 4:
                continue
            start = np.argmin(points[:, 0] + points[:, 1])
            points = np.roll(points, -start, axis=0)
            points = np.vstack((points, points[0])).astype(np.int32)
            lengths = np.r_[0, np.linalg.norm(np.diff(points, axis=0), axis=1).cumsum()]
            yield i, points, lengths


OUTLINES = list(paths())


@effect("描金勾线", "Gilded ink", "笔锋 · 轮廓 · 细腻",
        "细线沿原字的笔画边缘游走，先勾出轮廓，再填入白色和金色。", 1.13)
def gild(p, leaving):
    out = BASE.copy()
    strokes = np.zeros_like(STILL)
    for i, points, lengths in OUTLINES:
        t = unit((p - i*.019) / .49)
        end = lengths.searchsorted(t*lengths[-1], side='right')
        if end < 2:
            continue
        color = ICE if i < 4 else GOLD
        cv2.polylines(strokes, [points[:end]], False, color, 1, cv2.LINE_AA)
        if len(points) > 75 and t < 1:
            flare(out, *points[end-1], 4, color, math.sin(math.pi*t))
    glow(out, strokes, float(smooth(p*11))*.85)
    fill = smooth((p-.36-X*.000285)/.35)
    return out + (BASE+ART-out)*fill[:, :, None]


@effect("枢纽连线", "Connecting hubs", "航线 · 交汇 · 连接",
        "从「物流研究」发出的弧线依次抵达各个站点，每一次落点都带出一个字。", 1.14)
def hubs(p, leaving):
    out = BASE.copy()
    arcs = np.zeros_like(STILL)
    root = 248
    for i in range(4):
        t = unit((p-i*.03)/.23)
        place(out, i, t, (1-ease_out_cubic(t))*24)
    strength = float(smooth((p-.08)*9) * smooth((1-p)*6))
    for j, x in enumerate(CENTERS[4:]):
        t = (p - .11 - j*.034)/(.21 + .014*j)
        s = np.linspace(0, 1, 170)
        arc = 43 + j*6.15
        def route(s):
            return root+(x-root)*s, 135-arc*4*s*(1-s)
        line(arcs, *route(s), CYAN, .17)
        if 0 < t < 1.32:
            seg = np.linspace(max(0, t-.32), min(t, 1), 45)
            line(arcs, *route(seg), GOLD if j%3==0 else ICE, .8)
            if t < 1:
                flare(out, *route(t), 6, GOLD, strength)
        arrival = unit((t-1)*2.1)
        place(out, j+4, unit(arrival*3), scale=.35+.65*ease_back_out(arrival))
        if t > 1:
            cv2.circle(arcs, (x, 135), 2, GOLD, -1, cv2.LINE_AA)
            cv2.circle(arcs, (x, 135), 4+round(14*arrival),
                       tuple(int(v*(1-arrival)) for v in ICE), 1, cv2.LINE_AA)
    flare(out, root, 135, 9, GOLD, strength)
    glow(out, arcs, strength)
    return out


@effect("折光翻页", "Prism flip", "透视 · 次序 · 折光",
        "文字沿竖轴从侧面翻到正面，转动时，字边掠过一道窄窄的反光。", .77)
def prism(p, leaving):
    out = BASE.copy()
    for i, (a, b) in enumerate(CELLS):
        t = unit((p - i*.033)/.53)
        if t == 0:
            continue
        if t == 1:
            place(out, i)
            continue
        center = CENTERS[i]
        angle = (1-ease_back_out(t)) * math.pi*.5 * (-1 if i%2 else 1)
        rot, depth = math.cos(angle), math.sin(angle)
        src = np.float32([[0, 0], [b-a, 0], [b-a, 70], [0, 70]])
        u = src[:, 0]+a-center
        factor = 160/(160+depth*u)
        dst = np.column_stack((50+u*rot*factor, 48+(src[:, 1]-32)*factor)).astype(np.float32)
        M = cv2.getPerspectiveTransform(src, dst)
        tile = cv2.warpPerspective(ART[60:130, a:b], M, (100, 100), flags=cv2.INTER_CUBIC)
        edge = np.clip(tile[:, :, 0]/245, 0, 1)
        region = out[44:144, center-50:center+50]
        opacity = unit(t*6)
        region += tile * (opacity*(1-.35*abs(depth)))
        light(region, edge*abs(depth)*opacity, ICE)
        flare(out, center, 92, 7, CYAN if i < 4 else GOLD, .8*math.sin(math.pi*t)**3)
    return out


# A deterministic cloud lands on the actual strokes, never on a substitute font.
py, px = np.where(INK > .4)
pick = RNG.choice(len(px), 4300, replace=False)
PX, PY = px[pick].astype(np.float32), py[pick].astype(np.float32)
THETA, RADIUS, LAG = RNG.uniform([0, 32, 0], [math.tau, 192, .30], (len(PX), 3)).T.astype(np.float32)


@effect("星粒汇聚", "Particle drift", "星点 · 聚合 · 闪烁",
        "白色和金色的光粒从四周盘旋而来，在原来的笔画上汇聚成字。", 1.14)
def particles(p, leaving):
    t = smooth((p-LAG-PX*.00019)/.49)
    radius = (1-t)*RADIUS
    theta = THETA+(1-t)*2.5
    xx = PX+np.cos(theta)*radius
    yy = PY+np.sin(theta)*radius*.5
    opacity = smooth((p-LAG*.75)*4)*(1-smooth((t-.8)*5))
    cloud = np.zeros_like(BASE)
    color = np.where((PX < 285)[:, None], ICE, GOLD) * opacity[:, None]
    # Distribute subpixel light across neighboring pixels to avoid shimmer.
    x0, y0 = np.floor(xx).astype(int), np.floor(yy).astype(int)
    for x in (x0, x0+1):
        for y in (y0, y0+1):
            visible = (x>=0) & (x<W) & (y>=0) & (y<H)
            weight = (1-abs(xx-x)) * (1-abs(yy-y))
            np.add.at(cloud, (y[visible], x[visible]), (color*weight[:, None])[visible])
    fill = smooth((p-X*.00019-.34)/.44)
    out = BASE + ART*fill[:, :, None]
    out += cloud*1.36 + cv2.GaussianBlur(cloud, (7, 7), 1.1)*1.58
    return out


DISTANCE = np.hypot(X-284, (Y-94)*1.32)


@effect("涟漪扩散", "Ripple lens", "折射 · 水波 · 舒展",
        "水波从题字与标语之间扩散，波峰推开文字，波面平复后字形回到原位。", .96)
def ripple(p, leaving):
    r = p * (505 + 286*p)
    u = DISTANCE-r
    strength = float(smooth(p*12)*smooth((1-p)*5))
    depth = bell((u+21)/46)*strength
    ratio = 1 - 19*depth/(DISTANCE+44)
    dx = 284+(X-284)*ratio
    dy = 94+(Y-94)*ratio
    letters = cv2.remap(ART, dx, dy, cv2.INTER_CUBIC)
    out = BASE + letters*smooth(-u/56)[:, :, None]
    light(out, (.25*depth + .68*bell(u/1.6) + .28*bell((u+11)/.95))*strength, CYAN)
    light(out, (.59*bell((u+43)/1.4) + .1*bell((u+43)/15))*strength, GOLD)
    return out


@effect("错层拼合", "Split lanes", "交错 · 平移 · 利落",
        "文字分成七条水平切片，从左右两端交错滑入，沿着同一条中线拼合。", 1.07)
def lanes(p, leaving):
    out = BASE.copy()
    for i, (top, bottom) in enumerate(zip(range(61, 131, 10), range(71, 132, 10))):
        t = unit((p - abs(i-3)*.088) / .73)
        sign = 1 if i%2 else -1
        shift = sign * 449 * (1-t)**2.45
        part = ART[top:bottom]
        for j, gain in [(3, .11), (2, .18), (1, .25), (0, 1.)]:
            dx = shift + sign * j * 45*(1-t)
            moved = cv2.warpAffine(part, np.float32([[1, 0, dx], [0, 1, 0]]),
                                   (W, bottom-top), flags=cv2.INTER_CUBIC)
            if j:
                moved = np.maximum(moved, 0) * math.sin(math.pi*t)
            out[top:bottom] += moved * (gain * unit(t*4))
        x = 469 + shift*1.3
        flare(out, x, top, 7, GOLD if i%2 else CYAN, math.sin(t*math.pi))
    return out


# The dispatch grid loads in staggered batches, organised around each character.
CELL = 8
row, col = (Y//CELL).astype(int), (X//CELL).astype(int)
arrival = RNG.uniform(0, .39, (H//CELL+1, W//CELL+1))
SCHEDULE = (arrival[row, col]+np.abs(X//CELL-58)*.0057).astype(np.float32)
CELL_CORE = ((X % CELL < 7) & (Y % CELL < 7)).astype(np.float32)
FREIGHT = cv2.dilate(INK, np.ones((13, 13), np.uint8))
DENSITY = cv2.resize(cv2.resize(FREIGHT, (W//CELL+1, H//CELL+1),
                               interpolation=cv2.INTER_AREA), (W, H), interpolation=cv2.INTER_NEAREST)


@effect("像素装载", "Pixel loading", "方格 · 批次 · 拼装",
        "方格从中间向两端亮起，每一格闪过一道光，露出藏在里面的笔画。", 1.02)
def pixels(p, leaving):
    t = np.clip((p-SCHEDULE)/.27, 0, 1)
    fill = smooth((t-.38)/.62)
    out = BASE+ART*fill[:, :, None]
    pulse = np.sin(t*math.pi)**2 * DENSITY * CELL_CORE
    light(out, pulse * (.45+.48*(X<285)), CYAN)
    light(out, pulse * (X>285)*.71, GOLD)
    return out


BOKEH = RNG.uniform([0, 0, 5, 0], [W, H, 34, 1], (33, 4))


@effect("景深聚焦", "Focus pull", "镜头 · 光斑 · 柔和",
        "前景的光斑渐渐散去，镜头从放大的虚影拉回，先对准题字，再对准标语。", .97)
def focus(p, leaving):
    out = BASE.copy()
    for a, b, delay in ((0, 285, 0), (285, W, .20)):
        t = unit((p-delay)/.78)
        if not t:
            continue
        s = 1+.32*(1-ease_out_cubic(t))
        M = np.float32([[s, 0, (1-s)*W/2+a*s], [0, s, (1-s)*94]])
        image = cv2.warpAffine(ART[:, a:b], M, (W, H), flags=cv2.INTER_CUBIC)
        sigma = 11*(1-t)**2
        if sigma > .08:
            image = cv2.GaussianBlur(image, (0, 0), sigma)
        out += image * unit(t*2.6)
    dots = np.zeros_like(STILL)
    for x, y, size, offset in BOKEH:
        alpha = .22*math.sin(math.pi*unit((p-offset*.15)/.78))**2
        color = GOLD if offset < .27 else ICE
        pos = (round(x+68*(p-.5)), round(y-90*p+40))
        cv2.circle(dots, pos, round(size*(1-p*.75)),
                   tuple(int(v*alpha) for v in color), -1, cv2.LINE_AA)
    out += cv2.GaussianBlur(dots, (15, 15), 2.5)
    return out


RENDERERS = {style["id"]: globals()[style["id"]] for style in STYLES}


def plate_delta(p):
    # Opaque moving objects can subtract this transition before compositing,
    # keeping the background engraving behind their surfaces.
    return (PLATE-BASE) * (1-float(smooth((p-.58)/.42)))


for module in (logistics_transport, logistics_mechanics, logistics_routes):
    RENDERERS.update(module.register(sys.modules[__name__]))


def frame_at(key, time):
    leaving = time > 3.52
    p = unit((4.42-time)/.9 if leaving else (time-.08)/1.82)
    if p == 0:
        return PLATE
    if p == 1:
        return STILL
    image = RENDERERS[key](p, leaving)
    image += plate_delta(p)
    return np.rint(image.clip(0, 255)).astype(np.uint8)
