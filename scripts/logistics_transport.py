"""Two transit vignettes. Aircraft and rolling stock are drawn at 4× resolution."""
import math

import cv2
import numpy as np

S = 4


def _panel(layer, points, color, width=0):
    pts = np.rint(np.asarray(points)*S).astype(np.int32)
    if width:
        cv2.polylines(layer, [pts], False, (*color, 255), round(width*S), cv2.LINE_AA)
    else:
        cv2.fillPoly(layer, [pts], (*color, 255), cv2.LINE_AA)


def _overlay(image, sprite, x, y, opacity=1., delta=0.):
    # Composite premultiplied colour so even the fine edges keep their contrast.
    h, w = sprite.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(image.shape[1], x+w), min(image.shape[0], y+h)
    if x2 > x1 and y2 > y1:
        fg = sprite[y1-y:y2-y, x1-x:x2-x]
        alpha = fg[:, :, 3:]*float(opacity/255)
        # The engine adds a plate transition after this render. Keep that
        # transition behind the opaque foreground instead of engraving it.
        image[y1:y2, x1:x2] *= 1 - alpha
        if isinstance(delta, np.ndarray):
            image[y1:y2, x1:x2] -= delta[y1:y2, x1:x2]*alpha
        image[y1:y2, x1:x2] += fg[:, :, :3]*opacity


def _plane(out, x, y, heading, roll, size, delta):
    """Project both wings and the folded keel about the flight axis."""
    c, s = math.cos(heading), math.sin(heading)
    canvas = np.zeros((160*S, 160*S, 4), np.uint8)
    origin = np.array([80 + x % 1, 80 + y % 1])

    def project(forward, side, height):
        v = side*math.cos(roll)-height*math.sin(roll)
        z = side*math.sin(roll)+height*math.cos(roll)
        return origin + np.array([forward*c-v*s, forward*s+v*c])*size*(340/(340-z))

    nose = project(62, 0, 0)
    far = project(-55, -45, 4)
    fold = project(-21, -3, 0)
    keel = project(-19, 0, -42)
    near = project(-17, 5, 0)
    wing = project(-48, 39, 5)
    _panel(canvas, [nose, fold, far], (246, 254, 255))
    _panel(canvas, [nose, fold, far*.18+fold*.82], (219, 239, 255))
    _panel(canvas, [nose, fold, keel], (86, 156, 220))
    _panel(canvas, [nose, near, keel], (44, 104, 179))
    _panel(canvas, [nose, near, wing], (177, 220, 255))
    _panel(canvas, [nose, wing*.76+near*.24, wing], (220, 246, 255))
    _panel(canvas, [far, nose, wing], (255, 255, 255), .65)
    _panel(canvas, [nose, near], (247, 255, 255), .8)
    sprite = cv2.resize(canvas, (160, 160), interpolation=cv2.INTER_AREA)
    xx, yy = math.floor(x)-80, math.floor(y)-80
    shadow = np.zeros_like(sprite)
    shadow[:, :, 3] = cv2.GaussianBlur(sprite[:, :, 3], (25, 25), 5)
    _overlay(out, shadow, xx+2, yy+8, .22)
    _overlay(out, sprite, xx, yy, delta=delta)


def _train():
    """Side elevation of a tapered electric train, with a continuous window band."""
    sheet = np.zeros((54*S, 334*S, 4), np.uint8)
    navy, blue, white = (10, 46, 93), (25, 111, 187), (250, 254, 255)
    silver, gold = (175, 213, 239), (255, 205, 46)

    def box(x, y, w, h, color):
        _panel(sheet, [(x, y), (x+w, y), (x+w, y+h), (x, y+h)], color)

    def curve(*points):
        t = np.linspace(0, 1, 21)[:, None]
        a, b, c, d = np.array(points)
        return list((1-t)**3*a + 3*t*(1-t)**2*b + 3*t*t*(1-t)*c + t**3*d)

    for x in [32, 131]:
        _panel(sheet, [(x, 14), (x+2, 10), (x+41, 10), (x+46, 14)], silver)
    _panel(sheet, [(173, 12), (157, 6), (169, 2)], navy, 1.15)
    _panel(sheet, [(164, 2), (176, 2)], white, .75)
    box(5, 17, 258, 23, navy)
    for x in [12, 80, 114, 182, 216, 277]:
        box(x-4, 40, 19, 6, navy)
        for dx in [0, 10]:
            for r, color in [(3, navy), (1.6, silver)]:
                cv2.circle(sheet, ((x+dx)*S, 46*S), int(r*S), (*color, 255), -1, cv2.LINE_AA)
    roof = curve((259, 13), (286, 13), (294, 26), (318, 30))
    tip = curve((318, 30), (333, 33), (334, 41), (318, 43))
    _panel(sheet, [(204, 13), *roof, *tip, (204, 43)], white)
    _panel(sheet, [(204, 35), (329, 35), *tip[8:], (204, 43)], silver)
    _panel(sheet, [(204, 39), (328, 39), (320, 43), (204, 43)], blue)
    _panel(sheet, [(265, 14), *roof[5:18], (293, 27), (283, 25)], navy)
    _panel(sheet, [(277, 16), (287, 19), (300, 25), (291, 23)], (101, 193, 233))
    _panel(sheet, [(230, 18), (258, 18), (274, 26), (230, 26)], navy)
    _panel(sheet, [(247, 19), (254, 19), (263, 25), (256, 25)], blue)
    _panel(sheet, curve((205, 31), (272, 31), (283, 41), (326, 34)), gold, 2)
    _panel(sheet, [(302, 29), (316, 31), (312, 33), (306, 32)], navy)
    _panel(sheet, [(307, 31), (315, 31.5)], white, 1)
    for x in [1, 103, 205]:
        if x < 205:
            box(x, 13, 99, 30, white)
            box(x, 35, 99, 5, silver)
            box(x, 39, 99, 4, blue)
            box(x, 30, 99, 2, gold)
        box(x, 18, 40 if x == 205 else 99, 8, navy)
        for j in range(3 if x == 205 else 8):
            u = x+13+10*j
            box(u, 19.5, 7.5, 5, blue)
            _panel(sheet, [(u, 19.5), (u+5, 19.5), (u, 23)], (105, 203, 247))
        box(x+2, 16, 8, 22, silver)
        box(x+3, 17, 6, 20, white)
        box(x+4, 19, 4, 7, navy)
    box(2, 33, 4, 2, (249, 78, 53))
    return cv2.resize(sheet, (334, 54), interpolation=cv2.INTER_AREA)


def register(engine):
    e = engine
    train = _train()

    @e.effect("航迹飞越", "Paper wings", "轻快 · 折纸 · 远行",
              "纸飞机沿弧线翻转机翼，白色题字和金色标语从航迹中舒展开来。", 1.14)
    def airlift(p, leaving):
        q = 1-p if leaving else p
        x = -95 + (e.W+305)*q
        y = 94+39*math.cos(.0104*x+.18)
        slope = -.4056*math.sin(.0104*x+.18)
        out = e.BASE.copy()
        for i, center in enumerate(e.CENTERS):
            t = float(e.smooth((x-center-38)/154))
            amount = 1-t if leaving else t
            offset = 39*math.cos(.0104*center+.18)*(1-amount)
            e.place(out, i, amount, offset, .73+.27*amount)
        strength = float(e.smooth(q*10)*e.smooth((1-q)*6))
        lines = np.zeros_like(e.STILL)
        start = x-18
        for n in range(30):
            v = np.linspace(n, n+1, 10)/30
            xx = start-v*435
            yy = 94+39*np.cos(.0104*xx+.18)
            fall = (1-n/30)**1.7
            for side in (-1, 1):
                e.line(lines, xx, yy+side*(3+v*18), e.CYAN, .59*fall)
            e.line(lines, xx[:7], yy[:7], e.ICE, .99*fall, 2)
        # Let the dotted track pass behind the newly settled lettering.
        trail = np.zeros_like(out)
        e.glow(trail, lines, strength)
        out += trail*(1-np.clip((out[:, :, 0]-e.BASE[:, :, 0])/212, 0, 1))[:, :, None]
        e.flare(out, x-21, y-21*slope, 10, e.CYAN, .86*strength)
        _plane(out, x, y, math.atan(slope), .76+.24*math.sin(.011*x), 1+.12*math.sin(.008*x), e.plate_delta(p))
        return out

    @e.effect("列车进站", "Express rail", "轨道 · 速度 · 抵达",
              "列车沿画面下沿驶来，车窗上方的文字依次升起，最后一节车厢驶出画面。", 1.06)
    def rail(p, leaving):
        x = (e.W+train.shape[1]+60)*p-30
        out = e.BASE.copy()
        for i, center in enumerate(e.CENTERS):
            t = float(e.smooth((x-center-32)/198))
            e.place(out, i, t, (1-t)**2*54)
        alpha = float(e.smooth(p*9)*e.smooth((1-p)*8))
        lines = np.zeros_like(e.STILL)
        for y, power in [(168, .72), (172, .26)]:
            e.line(lines, [0, e.W], [y, y], e.ICE, power)
        for i in range(0, e.W+8, 16):
            e.line(lines, [i, i-6], [169, 174], e.CYAN, .3)
        for j in range(6):
            d = x-train.shape[1]+4
            y = 135+5*j
            if leaving:
                d = x-1
            e.line(lines, [d, d+(1 if leaving else -1)*(50+17*j)], [y, y],
                   e.GOLD if j == 3 else e.CYAN, .48 if j%2 else .23)
        e.glow(out, lines, alpha)
        left = x-train.shape[1]
        stamp = cv2.flip(train, 1) if leaving else train
        stamp = cv2.warpAffine(stamp, np.float32([[1, 0, left%1], [0, 1, 0]]),
                               (train.shape[1], train.shape[0]))
        _overlay(out, stamp, math.floor(left), 119, delta=e.plate_delta(p))
        lamp = left+23 if leaving else x-23
        e.flare(out, lamp, 150, 9, e.ICE, alpha*.92)
        return out

    return {"airlift": airlift, "rail": rail}
