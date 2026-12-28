"""Six additional motion studies drawn around transport, handling and navigation."""
import math

import cv2
import numpy as np


def register(e):
    X, Y, W, H = e.X, e.Y, e.W, e.H
    BASE, ART = e.BASE, e.ART
    smooth, unit, bell = e.smooth, e.unit, e.bell
    CYAN, GOLD, ICE = e.CYAN, e.GOLD, e.ICE

    # Alternating widths echo the bars on a shipping label. Keep the pattern
    # constant across frames, independently of the particle RNG in volume one.
    rng = np.random.default_rng(984)
    runs = rng.choice([1, 2, 3, 4], W, p=[.32, .35, .22, .11])
    code = np.repeat(np.arange(W) % 2, runs)[:W][None, :]
    barcode = code * (X > 46) * (X < W-46)
    barcode = barcode * np.where(X < 285, 1., .77).astype(np.float32)
    barcode[:, 262:309] = 0

    @e.effect("条码识别", "Barcode scan", "扫描 · 识别 · 解码",
              "一束光从上往下扫过两段条码，粗细不同的线条逐行变回题字和标语。", .99)
    def barcode_scan(p, leaving):
        out = BASE.copy()
        active = float(smooth(p*6)*smooth((1-p)*6))
        position = 26 + 133*smooth((p-.18)/.72)
        if leaving:
            position = H-position
        u = (position-Y)*(-1 if leaving else 1)
        bars = barcode * smooth((p-X*.00015)*8) * smooth((28-abs(Y-93))/2)
        bars *= 1-smooth((u+3)/6)
        tint = np.where((X < 285)[:, :, None], np.float32(ICE), np.float32(GOLD))
        out += (tint-BASE) * bars[:, :, None] * active
        out += ART * smooth((u-1)/8)[:, :, None]
        marks = np.zeros_like(e.STILL)
        for a, b in ((36, 272), (298, W-36)):
            for x, dx in ((a, 1), (b, -1)):
                for y, dy in ((55, 1), (131, -1)):
                    e.line(marks, [x+dx*12, x, x], [y, y, y+dy*9], ICE, .75)
        e.glow(out, marks, active)
        power = float(smooth((p-.10)/.20)*smooth((.96-p)/.22))
        laser = (bell(u/1.15)+.39*bell(u/7)+.13*bell(u/19))*smooth((461-abs(X-469))/30)
        e.light(out, laser*power, ICE)
        for x in (45, W-45):
            e.flare(out, x, position, 8, CYAN, power)
        return out

    # Front and side faces of corrugated containers, including corner castings,
    # label strips, and recessed ribs. The long edges stay aligned with the type.
    def container(i):
        panel = np.zeros((84, 72, 4), np.uint8)
        color = ((16, 91, 152), (9, 111, 156), (22, 79, 146))[i%3]
        cv2.fillConvexPoly(panel, np.int32([[8, 14], [16, 8], [64, 8], [56, 14]]),
                           (82, 179, 212, 255), cv2.LINE_AA)
        cv2.fillConvexPoly(panel, np.int32([[56, 14], [64, 8], [64, 63], [56, 69]]),
                           (6, 57, 104, 255), cv2.LINE_AA)
        cv2.rectangle(panel, (8, 14), (56, 69), (*color, 255), -1)
        cv2.rectangle(panel, (8, 14), (56, 69), (112, 194, 218, 255), 1)
        for x in range(12, 54, 5):
            cv2.line(panel, (x, 18), (x, 65), (4, 65, 116, 255))
            cv2.line(panel, (x+2, 18), (x+2, 65), (43, 137, 180, 255))
        for x in (8, 53):
            for y in (14, 66):
                cv2.rectangle(panel, (x, y), (x+3, y+3), (247, 187, 66, 255), -1)
        cv2.rectangle(panel, (14, 17), (24, 19), (207, 239, 243, 255), -1)
        cv2.line(panel, (60, 18), (60, 59), (11, 95, 148, 255))
        return panel.astype(np.float32)

    boxes = [container(i) for i in range(3)]

    @e.effect("集装吊运", "Container lift", "吊装 · 就位 · 落定",
              "吊索把一排载着文字的集装箱送到位。箱体隐去，字形留在原地。", .99)
    def freight(p, leaving):
        out = BASE.copy()
        delta = e.plate_delta(p)
        for i, x in enumerate(e.CENTERS):
            t = unit((p-.033*i)/.42)
            if t == 0:
                continue
            # Ease into the lift and settle with a small, damped oscillation.
            dy = -143*(1-smooth(t/.78)) + 2.2*math.sin(2*math.pi*t)*math.sin(math.pi*t)
            alpha = float(smooth(t*5)*smooth((1-p)*6))
            top = round(51+dy)
            if top + 84 <= 0:
                continue
            if alpha <= 0:
                e.place(out, i, unit(t*5), dy)
                continue
            # The glyph is printed on a darker face than the original blue.
            # Apply its coverage to the new pigment, then blend back to the
            # exact source pixels as the corrugated face disappears.
            scale = 1-.30*alpha
            e.place(out, i, (1-alpha)*unit(t*5), dy, scale)
            rig = np.zeros((84, 72, 4), np.uint8)
            if top+14 >= 0:
                local = np.s_[:84, x-32:x+40]
                for a,b in ((10, 24), (54, 40)):
                    cv2.line(rig, (a, top+14), (b, top-26), (113, 204, 242, 255), 1, cv2.LINE_AA)
                cv2.line(rig, (24, top-26), (40, top-26), (237, 184, 62, 255), 2, cv2.LINE_AA)
                if top > 26:
                    cv2.line(rig, (32, top-26), (32, 0), (144, 205, 238, 255), 1, cv2.LINE_AA)
                out[local] += (rig[:, :, :3] - (out[local]+delta[local])*(rig[:, :, 3:4]/255.))*alpha
            y0, y1 = max(0, top), min(H, top+84)
            rect = np.s_[y0:y1, x-32:x+40]
            face = boxes[i%3][y0-top:y1-top].copy()
            a, b = e.CELLS[i]
            matrix = np.float32([[scale, 0, 32-scale*(x-a)], [0, scale, top-y0+41-32*scale]])
            ink = cv2.warpAffine(e.INK[60:130,a:b], matrix, (72, y1-y0), flags=cv2.INTER_CUBIC)
            pigment = np.float32((255,255,255) if i<4 else (255,240,30))
            face[:, :, :3] += (pigment-face[:, :, :3])*np.clip(ink*1.15,0,1)[:, :, None]
            out[rect] += (face[:, :, :3]-BASE[rect]-delta[rect])*face[:, :, 3:4]*(alpha/255)
        return out

    @e.effect("罗盘定向", "True bearing", "罗盘 · 方位 · 领航",
              "罗盘指针转向东方，金色航线逐段延长，引出一整行标语。", .89)
    def compass(p, leaving):
        out = BASE.copy()
        dial = np.zeros_like(e.STILL)
        cx, cy = 152, 94
        gain = float(smooth(p*6)*smooth((.71-p)/.26))
        rad = 80 * (.72 + .28*e.ease_out_cubic(unit(p*4)))
        for j in range(120):
            angle = math.tau*(j/120+.15*(1-p)**2)
            c, s = math.cos(angle), math.sin(angle)
            end = rad - (11 if j%10 == 0 else 6 if j%5 == 0 else 3)
            e.line(dial, [cx+end*c, cx+rad*c], [cy+end*s, cy+rad*s],
                   GOLD if j%10 == 0 else CYAN, .95 if j%5 == 0 else .45)
        for r in (rad*.63, rad*.81, rad*1.04):
            cv2.circle(dial, (cx, cy), round(r), (29, 81, 112), 1, cv2.LINE_AA)
        angle = (1-e.ease_out_cubic(unit(p/.55))) * -math.tau*1.11
        c, s = math.cos(angle), math.sin(angle)
        e.glow(out, dial, gain*.75)
        pointer = np.zeros((*BASE.shape[:2], 4), np.uint8)
        for length, shade in ((rad*.84, GOLD), (-rad*.65, ICE)):
            for width, k in [(-9, 1.), (9, .52)]:
                tri = np.array([[cx, cy], [cx+length*c, cy+length*s], [cx-width*s, cy+width*c]])
                cv2.fillConvexPoly(pointer, np.rint(tri*16).astype(np.int32),
                                   (*[round(n*k) for n in shade], 255), cv2.LINE_AA, shift=4)
        cv2.circle(pointer, (cx, cy), 4, (17, 56, 100, 255), -1, cv2.LINE_AA)
        cv2.circle(pointer, (cx, cy), 2, (*ICE, 255), -1, cv2.LINE_AA)
        out += (pointer[:, :, :3]-out*(pointer[:, :, 3:4]/255.))*gain
        t = float(smooth((p-.32)/.62))
        end = cx+65+(W-cx-90)*t
        route = np.zeros_like(e.STILL)
        for x in range(cx+65, round(end), 9):
            e.line(route, [x, x+5], [94, 94], GOLD, .8*unit(1-(end-x)/140))
        e.glow(out, route, float(smooth((1-p)*6)*smooth((p-.32)*7)))
        e.flare(out, end, 94, 10, GOLD, math.sin(math.pi*t))
        for i, x in enumerate(e.CENTERS):
            if i < 4:
                t = unit((p-.42-i*.022)/.32)
            else:
                t = unit((end-x+65)/94)
            e.place(out, i, t, (1-t)*(-14 if i%2 else 14), .54+.46*e.ease_back_out(t))
        return out

    @e.effect("港湾倒影", "Harbor lights", "倒影 · 水纹 · 晨光",
              "题字和标语从水面升起，倒影被细浪拉开，在蓝色底纹中渐渐消散。", .95)
    def harbor(p, leaving):
        waterline = 128
        surface = Y-waterline
        t = smooth((p-X*.00026)/.54)
        rise = (1-t)*69
        out = BASE.copy()
        opacity = np.minimum(1, t*4)
        out += cv2.remap(ART, X, Y-rise, cv2.INTER_CUBIC) * (
            opacity*smooth(-surface/2))[:, :, None]
        water = np.s_[waterline:, :]
        x, depth = X[water], surface[water]
        wave = np.sin(.047*x+.49*depth-14*p) + np.sin(.028*x-1.64*depth+21*p)
        skew = wave*(.55+.082*depth)
        reflection = cv2.remap(ART, x+skew, waterline-depth*1.10+wave*1.3-rise[water],
                               cv2.INTER_LINEAR)
        gain = float(smooth(p*5)*smooth((1-p)*4))
        strength = (.37+.11*wave)*gain*np.exp(-depth/40)
        out[water] += reflection*strength[:, :, None]
        e.light(out[water], (.14*bell((wave-1.9)/.25)*np.exp(-depth/32))*gain, ICE)
        e.light(out, (bell(surface/1.15)*.53+bell(surface/6)*.13)*gain, CYAN)
        for j in range(3):
            x = (j-1)*327 + 504 + 118*math.sin(7*p+j)
            e.flare(out, x, waterline, 13, GOLD if j == 1 else ICE, gain*.83)
        return out

    @e.effect("对开舱门", "Open hatch", "机械 · 对称 · 开启",
              "左右舱门沿导轨滑开，门边的黄黑警示条让位于完整的蓝色横幅。", .99)
    def hatch(p, leaving):
        gap = 490*float(smooth((p-.17)/.78))
        dx, dy = np.abs(X-W/2)-gap, np.abs(Y-H/2)
        active = float(smooth(p*6)*smooth((1-p)*6))
        # Embossed steel panels in door-local coordinates, with inset grips.
        panel = np.broadcast_to(np.float32([6, 73, 145]), BASE.shape).copy()
        panel += (12*np.cos(Y*.030))[:, :, None]
        joint = np.abs((dx-23) % 58 - 29)
        panel += (bell((joint-3)/1.7)*22-bell(joint/2)*32)[:, :, None]
        panel[dx < 18] = [11, 32, 65]
        stripes = ((dx>6) & (dx<14) & ((Y+dx*1.55)%23 < 11))
        panel[stripes] = [245, 187, 54]
        panel[(dx>29) & (dx<39) & (dy<23)] = [5, 50, 92]
        panel[(dx>32) & (dx<36) & (dy<20)] = [108, 174, 204]
        for y in (13, 175):
            inset = bell((Y-y)/3)
            panel -= inset[:, :, None]*40
            panel += bell((Y-y-4)/1.3)[:, :, None]*29
        opening = smooth(-dx/3)
        out = BASE+ART*opening[:, :, None]
        out += (panel-BASE-e.plate_delta(p))*((1-opening)*active)[:, :, None]
        e.light(out, (bell(dx/1.35)+.19*bell(dx/10))*active, ICE)
        for sign in (-1, 1):
            e.flare(out, W/2+gap*sign, 55+72*(sign*p+(1-sign)/2), 13, CYAN, active*.86)
        return out

    @e.effect("丝路交织", "Silk routes", "丝带 · 穿梭 · 交织",
              "蓝金两条丝带从两端交错穿过，翻转的缎面掠过字形，再向上下舒展。", .98)
    def silk(p, leaving):
        # Sample a pair of twisting satin strips. The signed projected width
        # alternates front and back, and depth selects the nearer strand.
        out = BASE + ART*smooth((p-.24-.19*np.cos(X*.008))/.54)[:, :, None]
        z = np.full((H, W), -np.inf, np.float32)
        strength = float(smooth(p*5)*smooth((1-p)*4))
        x = X[0]
        split = 141*float(smooth((p-.44)/.55))
        for sign in (1, -1):
            angle = x*.0102 + sign*6*p
            phase = x*.0067-7*p
            center = 94 + sign*(split+36*np.sin(phase)) + 8*np.sin(angle)
            twist = np.sin(angle+sign*1.23)
            w = 18*twist
            v = (Y-center)/np.copysign(np.maximum(np.abs(w), .1), w)
            enough = smooth(np.abs(w)-abs(Y-center)+.7)
            fade = smooth((p*2.7-(x/W if sign>0 else 1-x/W))/.29)
            depth = sign*np.cos(phase)*45 + 18*v*np.cos(angle+sign*1.23)
            alpha = enough*strength*fade
            shade = .67+.21*twist+.15*np.sin(v*2+angle)+.28*bell((v-.42)*4)
            base = [10, 201, 255] if sign == 1 else [255, 200, 31]
            color = shade[:, :, None]*np.array(base, np.float32)
            color += (bell((abs(v)-.91)*13)*86 + 17*np.sin(v*41))[:, :, None]
            front = depth > z
            z[(alpha>0) & front] = depth[(alpha>0) & front]
            out += (color-out)*(.90*alpha*front)[:, :, None]
        return out

    return {fn.__name__: fn for fn in (barcode_scan, freight, compass, harbor, hatch, silk)}
