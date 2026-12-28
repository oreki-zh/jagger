"""A split-flap departure board and a rolled print for the logistics banner."""
import math

import cv2
import numpy as np


def register(engine):
    e = engine

    def panel(a, b):
        # The flaps share a horizontal axle at y=93.5. Precompute the two
        # printed faces of each slot, including their bevels and blank dashes.
        rect = np.s_[57:131, a:b]
        x = e.X[rect] - (a+b-1)*.5
        y = e.Y[rect] - 93.5
        dx = (b-a)*.5 - np.abs(x)
        rim = np.hypot(np.maximum(0, 6-dx), np.maximum(0, np.abs(y)-30))
        alpha = np.clip(4.5-rim, 0, 1)
        color = np.empty_like(e.BASE[rect])
        color[:] = (6, 64, 134) if a < 285 else (5, 55, 120)
        color += (.54-y/80)[:, :, None] * np.float32([10, 38, 55])
        color += (y > 0)[:, :, None] * np.float32([1, 8, 14])
        color += (58*e.bell((y+33)/.8) + 19*e.bell((dx-2.3)/.7)
                  - 22*e.bell((y-33)/1.1))[:, :, None]
        dash = np.clip(10-np.abs(x), 0, 1)*np.clip(2-np.abs(y), 0, 1)
        empty = color + dash[:, :, None] * np.float32([48, 58, 63])
        # Print the isolated strokes on metal without copying the engraved
        # lines or paper shadows underneath the original mark.
        ink = np.clip((e.INK[rect]-.028)/.972, 0, 1)
        pigment = np.float32([255, 255, 255] if a < 285 else [246, 242, 6])
        shaded = color * (1-.48*cv2.GaussianBlur(np.roll(ink, 2, axis=0), (5, 5), 1.1))[:, :, None]
        printed = shaded + (pigment-shaded)*ink[:, :, None]
        # A fixed hairline gap and a pair of brushed metal clips cover the axle.
        seam = np.clip(1.35-np.abs(y), 0, 1)
        pin = np.clip(5-np.abs(y), 0, 1) * np.clip(1.9-np.abs(dx-3.6), 0, 1)
        steel = (e.bell((y+1)/1.5)*.65 + .22 + .15*e.bell((y+3)/.6))
        steel = steel[:, :, None] * np.float32([150, 203, 235])
        return rect, x, y, alpha, empty, printed, seam, pin, steel

    edges = [38, 96, 154, 210, 268] + list(range(302, 908, 55))
    cards = [panel(a, b) for a, b in zip(edges, edges[1:]) if a != 268]

    @e.effect("站牌翻字", "Split flaps", "机械 · 翻转 · 节拍",
              "从左到右，蓝色站牌沿横轴逐格翻落。最后一格扣合后，底板隐去，留下整幅题字与标语。", 1.12)
    def timetable(p, leaving):
        out = e.BASE + e.ART*float(e.smooth((p-.78)/.20))
        delta = e.plate_delta(p)
        for i, (rect, x, y, alpha, empty, printed, seam, pin, steel) in enumerate(cards):
            start = .09 + i*.032
            t = e.unit((p-start)/.29)
            show = float(e.smooth((p-i*.004)/.095) * e.smooth((.93+.004*i-p)/.14))
            region = out[rect]
            if not show:
                if t == 1:
                    region[:] = e.STILL[rect]
                continue
            if t == 0 or t == 1:
                face = (printed if t else empty).copy()
            else:
                # The top half falls toward the camera. After passing the
                # horizon its verso becomes the lower half of the new letter.
                angle = math.pi*float(e.smooth(t))
                c, s = math.cos(angle), math.sin(angle)
                face = np.where((y < 0)[:, :, None], printed, empty)
                face *= (1-.4*s*e.bell((y-10*s)/20))[:, :, None]
                if abs(c) > .008:
                    # Inverse pinhole projection of the rotating leaf.
                    scale = 1 + np.abs(y)*s/(abs(c)*395)
                    u = x/scale + (face.shape[1]-1)*.5
                    v = y/(scale*abs(c)) + 36.5
                    leaf = cv2.remap(empty if c > 0 else printed, u, v, cv2.INTER_LINEAR)
                    cover = cv2.remap(alpha, u, v, cv2.INTER_LINEAR) * (y*c < 0)
                    leaf *= 1-.38*s*s
                    leaf += 45*math.exp(-((angle-.84)/.30)**2)
                    face += (leaf-face)*cover[:, :, None]
                edge = -34*c/(1-34*s/395)
                face += (72*s*e.bell((y-edge)/.85))[:, :, None]
            face *= (1-.67*seam)[:, :, None]
            face += (steel-face)*pin[:, :, None]
            under = (e.STILL[rect] if t == 1 else e.BASE[rect])
            tile = e.BASE[rect] + (face-e.BASE[rect]-delta[rect])*alpha[:, :, None]
            region[:] = under + (tile-under)*show
        return out

    @e.effect("卷轴铺展", "Rolling print", "纸面 · 弧度 · 展开",
              "蓝色纸卷向右滚动，题字和标语平展在纸面上。卷边的金线随纸张舒展逐渐淡去。", 1.18)
    def scroll(p, leaving):
        progress = .62*p+.38*float(e.smooth(p))
        center = -100 + (e.W+165)*progress
        # Radius squared follows the remaining length of the wound paper.
        radius = math.sqrt(20**2 + 1240*(1-progress))
        show = float(e.smooth(p/.12)*e.smooth((1-p)/.17))
        delta = e.plate_delta(p)
        top, bottom = 31, 149
        tilt = -.085 + .05*progress
        dist = e.X - center - tilt*(e.Y-94)
        sheet = np.clip(.5-dist, 0, 1)
        border = np.minimum(e.Y-top, bottom-e.Y)
        paper = sheet*np.clip(border, 0, 1)
        out = e.BASE + (e.ART-delta)*paper[:, :, None]
        foil = .72*e.bell((border-2)/.68) + .2*e.bell((border-5)/.62)
        out += (np.float32(e.GOLD)-out)*(foil*show*sheet)[:, :, None]
        out += (sheet*show*(13*np.clip(border, 0, 1)-26*e.bell((border+2)/2.6)))[:, :, None]

        # Draw only a narrow strip around the cylinder. The camera sees the
        # upper spiral and a strip of the reverse side bearing a wave motif.
        left = max(0, int(center-radius*3))
        right = min(e.W, int(center+radius*2))
        if left >= right:
            return out
        rect = np.s_[:, left:right]
        u = dist[rect]/radius
        y = e.Y[rect]
        target = out[rect]
        target += delta[rect]
        depth = np.sqrt(np.maximum(0, 1-u*u))
        pitch = radius*.235
        v = y - pitch*(1+depth)
        shadow = e.bell((u+.38)/1.08)*np.clip((border[rect]+6)/13, 0, 1)
        target *= (1-.74*shadow)[:, :, None]
        # A point of paper at arc length s is seen at x = R sin(s/R).
        arc = center+radius*(math.pi-np.arcsin(np.clip(u, -1, 1)))
        pattern = np.sin((v+9*np.sin(.048*arc+.019*v))*.74)
        gloss = .39*depth+.27*e.bell((u+.34)/.46)+.14*e.bell((u+.39)/.13)
        surface = (np.float32([6, 54, 115]) +
                   gloss[:, :, None]*np.float32([100, 206, 182]))
        surface += (16*e.bell(pattern/.24)*depth)[:, :, None]
        hem = np.minimum(v-top, bottom-v)
        edge = np.clip(hem+.5, 0, 1)*np.clip(radius*(1-np.abs(u))+.5, 0, 1)
        gold = np.float32([247, 205, 96])*(.53+.6*depth)[:, :, None]
        surface += (gold-surface)*np.clip(1.8-np.abs(hem-3), 0, 1)[:, :, None]
        target += (surface-target)*edge[:, :, None]
        ring = np.hypot(u, (y-top-pitch)/pitch)
        # Windings are visible in the foreshortened top of the roll.
        cap = np.float32([105, 197, 240]) + (17*np.cos(1.7*radius*ring))[:, :, None]
        cap *= (.24+.76*np.clip(radius*ring-9, 0, 1))[:, :, None]
        cap += (75*e.bell((ring-.94)/.06))[:, :, None]
        target += (cap-target)*np.clip((1-ring)*pitch+.5, 0, 1)[:, :, None]
        target -= delta[rect]
        return out

    return {"timetable": timetable, "scroll": scroll}
