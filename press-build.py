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


from pathlib import Path
from PIL import ImageChops, ImageDraw
import json, re, sys

def first_extra(art,base):
    w,h=art.size
    x=(np.arange(w,dtype=np.float32)[None,:]+.5)/w
    y=(np.arange(h,dtype=np.float32)[:,None]+.5)/h
    A=np.asarray(art).astype(np.float32)
    red=(255,62,46);gold=(255,178,82)
    def smooth(t):
        t=np.clip(t,0,1)
        return t*t*(3-2*t)
    def mask(v):
        return Image.fromarray(np.broadcast_to(np.uint8(np.clip(v,0,1)*255),(h,w)).copy())
    def blendmask(a,b,v):
        return Image.composite(a,b,mask(v))
    def extra(k,p):
        def reveal(v): return blendmask(art,base,smooth(v))
        def paint(im,v,c):
            im.paste(c,(0,0,w,h),mask(v))
        power=float(smooth(p*8)*smooth((1-p)*8))
        if k==0: # expanding elliptical halos
            r=np.sqrt(((x-.14)*2.4)**2+((y-.5)*.8)**2)
            u=p*2.7-r
            im=reveal(u/.18)
            for j in range(3): paint(im,power*.75*np.exp(-((u-j*.09)/.015)**2),red if j else gold)
        elif k==1: # spotlight from upper edge
            u=x-(1.35*p-.16)
            im=reveal(-u/.14)
            paint(im,power*.7*np.exp(-(u/.065)**2)*(1-y*.6),gold)
        elif k==2: # rising embers
            u=p*1.4-y*.72-((np.floor(x*70)*37)%29)/29*.38
            im=reveal(u/.16)
            dots=(np.sin(x*420+np.floor(y*24)*8)> .88)
            paint(im,power*dots*np.exp(-((u+.12)/.13)**2),gold)
        elif k==3: # RGB separated travelling refraction
            u=p*1.3-.12-x
            v=smooth(u/.14)
            arr=255+(A-255)*v[:,:,None]
            arr[:,:,0]=np.roll(arr[:,:,0],round(12*power),axis=1)
            arr[:,:,2]=np.roll(arr[:,:,2],-round(8*power),axis=1)
            im=Image.fromarray(np.uint8(np.clip(arr,0,255)))
        elif k==4: # radial shutter
            theta=(np.arctan2((y-.5)*.7,x-.5)+math.pi)/(2*math.pi)
            r=np.sqrt((x-.5)**2+((y-.5)*.7)**2)
            u=p*1.25-theta*.72-r*.4
            im=reveal(u/.07)
            paint(im,power*.7*np.exp(-(u/.016)**2),red)
        elif k==5: # alternating vertical blinds
            col=x*18
            phase=(col%1)
            u=p*1.35-((np.floor(col)%2)*.22+ x*.13)
            v=smooth(u/.93)
            im=reveal((v-np.abs(phase-.5)*1.5)/.12)
            paint(im,power*.5*np.exp(-((v-np.abs(phase-.5)*1.5)/.045)**2),gold)
        elif k==6: # diagonal comb
            u=p*1.6-.1-x*.95-y*.36
            v=(np.sin((x+y*.12)*160)>0)*.08
            im=reveal((u-v)/.08)
            paint(im,power*.7*np.exp(-((u-v)/.025)**2),red)
        elif k==7: # center split / sliding halves
            t=float(smooth(p))
            shift=round((1-t)*w*.48)
            im=base.copy()
            mid=w//2
            left=art.crop((0,0,mid,h))
            right=art.crop((mid,0,w,h))
            im.paste(left,(-shift,0))
            im.paste(right,(mid+shift,0))
            paint(im,power*.45*np.exp(-((x-.5)/.005)**2),gold)
        elif k==8: # scattered square assembly
            col=np.floor(x*40); row=np.floor(y*14)
            delay=((col*73+row*31+col*row*7)%97)/97*.65
            u=(p-delay)/.35
            im=reveal(u)
            paint(im,power*.5*np.exp(-((u-.5)/.19)**2),red)
        else: # glint constellation over logo
            t=float(smooth(p/.84))
            im=Image.blend(base,art,t)
            for i in range(13):
                cx=(.05+i*.073)%1
                cy=.32+((i*17)%11)/26
                strength=math.exp(-((p-(.15+i*.051))/.075)**2)
                dx=(x-cx)*w; dy=(y-cy)*h
                star=np.exp(-abs(dx)/9-abs(dy)/1.4)+np.exp(-abs(dx)/1.4-abs(dy)/9)
                paint(im,power*strength*star,gold)
        return im


    return extra

def last_effects(art,base):
    W,H=art.size
    A=np.asarray(art).astype(np.float32)
    x=(np.arange(W,dtype=np.float32)[None,:]+.5)/W
    y=(np.arange(H,dtype=np.float32)[:,None]+.5)/H
    red=(190,19,37);gold=(205,145,58)
    def smooth(t):
     t=np.clip(t,0,1);return t*t*(3-2*t)
    def mask(v):return Image.fromarray(np.broadcast_to(np.uint8(np.clip(v,0,1)*255),(H,W)).copy())
    def reveal(v):return Image.composite(art,base,mask(smooth(v)))
    def paint(im,v,c=red):
     im.paste(c,(0,0,W,H),mask(v))
    def moved(scale=1,dx=0,dy=0,angle=0):
     im=art.resize((max(1,round(W*scale)),max(1,round(H*scale))),Image.Resampling.BICUBIC)
     if angle: im=im.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor='white')
     out=base.copy();out.paste(im,((W-im.width)//2+round(dx),(H-im.height)//2+round(dy)));return out
    def frame(k,p):
     power=float(smooth(p*8)*smooth((1-p)*8))
     if k==0:
      r=np.minimum.reduce([np.hypot((x-cx)*2.7,(y-cy)*.8) for cx,cy in [(0.08,.48),(.35,.7),(.61,.35),(.88,.58)]])
      noise=.025*np.sin(x*140+np.sin(y*48))*np.cos(y*70)
      u=p*1.15-r+noise; im=reveal(u/.14);paint(im,power*.26*np.exp(-(u/.045)**2))
     elif k==1:
      col=np.floor(x*15);u=p*1.35-col/15*.85
      im=reveal(u/.13);paint(im,power*.6*np.exp(-(u/.025)**2),gold)
     elif k==2:
      t=float(smooth(p));im=art.copy();edge=round(W*(1-t))
      if edge>0:
       page=art.crop((W-edge,0,W,H)).resize((max(1,round(edge*(.12+.65*t))),H),Image.Resampling.BICUBIC)
       im=base.copy();im.paste(art.crop((0,0,W-edge,H)),(0,0));im.paste(page,(W-edge,0))
       paint(im,power*.55*np.exp(-((x-(1-t))/.018)**2),gold)
     elif k==3:
      t=float(smooth(p)); s=.78+.22*t+.07*math.sin(math.pi*t*2)*(1-t)
      im=Image.blend(base,moved(s),min(1,p*3))
     elif k==4:
      t=float(smooth(p));im=Image.blend(base,moved(.94+.06*t,dy=-H*.35*(1-t)**2),min(1,p*4))
      r=np.hypot((x-.14)*2.8,(y-.5)*.8);paint(im,power*.65*np.exp(-((r-t*.65)/.012)**2))
     elif k==5:
      u=p*1.35-(1-y)-.12*np.sin(x*36)*(1-p);im=reveal(u/.13)
      paint(im,power*.45*np.exp(-(u/.035)**2))
     elif k==6:
      a=(x*22+y*5);b=(x*22-y*5)
      d=np.maximum(abs(a%1-.5),abs(b%1-.5));delay=(np.floor(a)*17+np.floor(b)*31)%13/13*.28
      u=(p-delay)/.72;im=reveal((u-d)/.16);paint(im,power*.5*np.exp(-((u-d)/.06)**2),gold)
     elif k==7:
      t=float(smooth(p));im=Image.blend(base,moved(.88+.12*t,dx=-W*.18*(1-t),dy=H*.25*math.sin(math.pi*t),angle=5*(1-t)),min(1,p*4))
     elif k==8:
      im=base.copy();t=float(smooth(p))
      for j in range(8):
       l=round(W*j/8);r=round(W*(j+1)/8);u=float(smooth((t-j*.055)/.615))
       if u<=0:continue
       part=art.crop((l,0,r,H)).resize((r-l,max(1,round(H*u))),Image.Resampling.BICUBIC)
       im.paste(part,(l,(H-part.height)//2))
     elif k==9:
      t=float(smooth(p));im=Image.blend(base,moved(1,dy=H*.32*(1-t)),min(1,p*3))
      paint(im,power*.8*np.exp(-((y-(.82+.08*(1-t)))/.008)**2))
     elif k==10:
      u=p*1.25-abs(y-.5)*1.6;im=reveal(u/.16);paint(im,power*.55*np.exp(-(u/.025)**2),gold)
     elif k==11:
      u=p*1.45-x-abs(y-.5)*.32;im=reveal(u/.11);paint(im,power*.65*np.exp(-(u/.03)**2))
     elif k==12:
      im=base.copy();t=float(smooth(p))
      for row in range(4):
       for col in range(16):
        l=col*60;r=l+60;top=row*80;u=float(smooth((t-((col*7+row*11)%9)*.025)/.8))
        if u<=0:continue
        part=art.crop((l,top,r,top+80));ww=max(1,round(60*math.sin(u*math.pi/2)))
        im.paste(part.resize((ww,80),Image.Resampling.BICUBIC),(l+(60-ww)//2,top))
     elif k==13:
      u=p*1.4-abs(x-.5)*1.6;im=reveal(u/.19)
      for sign in [-1,1]:paint(im,power*.5*np.exp(-((x-(.5+sign*(1-p)*.55))/.07)**2),gold)
     elif k==14:
      theta=(np.arctan2(y-.5,(x-.5)*3)+math.pi)/(2*math.pi)
      r=np.hypot((x-.5)*3,y-.5)
      u=p*1.5-(theta*.35+r*.55);im=reveal(u/.12);paint(im,power*.6*np.exp(-(u/.02)**2))
     elif k==15:
      im=base.copy();t=float(smooth(p))
      for j in range(12):
       l=80*j;r=l+80;u=float(smooth((t-j*.027)/.7))
       if not u:continue
       part=art.crop((l,0,r,H));im.paste(part,(l,round(H*.38*(1-u)-H*.07*math.sin(math.pi*u))))
     elif k==16:
      u=p*1.5-(x*.7+y*.3);grid=(np.sin(x*220)*np.sin(y*100)>0)
      im=reveal(u/.16);paint(im,power*.42*grid*np.exp(-(u/.06)**2))
     elif k==17:
      t=float(smooth(p));im=Image.blend(base,art,min(1,p*4))
      cx=(-.2+1.4*t)*W;cy=H*.5;rad=H*.31
      lens=art.resize((W*2,H*2),Image.Resampling.BICUBIC).crop((max(0,min(W,round(cx-W/2))),H//2,max(0,min(W,round(cx-W/2)))+W,H//2+H))
      m=mask(np.hypot((x*W-cx),(y*H-cy))<rad)
      im=Image.composite(lens,im,m);paint(im,power*.55*np.exp(-((np.hypot(x*W-cx,y*H-cy)-rad)/2)**2),gold)
     elif k==18:
      u=p*1.35-x*.85-y*.3;stripe=((x*18+y*3)%1)*.1
      im=reveal((u-stripe)/.14);paint(im,power*.6*np.exp(-((u-stripe)/.023)**2),gold)
     else:
      im=Image.blend(base,art,float(smooth(p/.78)))
      edge=ImageChops.difference(art.filter(ImageFilter.MaxFilter(5)),art.filter(ImageFilter.MinFilter(5))).convert('L')
      v=np.asarray(edge).astype(np.float32)/255
      paint(im,power*v*np.exp(-((x-p*1.2)/.22)**2),gold)
     return im


    return frame

def smooth_time(t):
    t=float(np.clip(t,0,1))
    return t*t*(3-2*t)

def position(t):
    return 1-smooth_time((t-.05)/.20) if t<.25 else smooth_time((t-.25)/.40)

def main():
    root=Path(__file__).resolve().parent
    site=root/'site'
    art=Image.open(site/'press-still.png').convert('RGB')
    base=Image.new('RGB',art.size,'white')
    W,H=art.size
    assert (W,H)==(960,320)
    extra=first_extra(art,base)
    last=last_effects(art,base)
    keys=list(NAMES)+['halo','spotlight','embers','refraction','shutter','blinds','comb','split','scatter','glints','ink','type','page','spring','stamp','curtain','diamond','orbit','ribbon','inkline','hourglass','chevron','tiles','spot','spiral','bounce','weave','lens','shards','seal']
    def picture(i,p):
        if p>=.999:return art
        if p<=.001:return base
        if i<10:return render(keys[i],art,base,p,(255,62,46))
        if i<20:return extra(i-10,p)
        return last(i-20,p)
    selected=range(40) if len(sys.argv)<3 else [i-1 for i in range(int(sys.argv[1]),int(sys.argv[2])+1)]
    for i in selected:
        stem=f'press-{i+1:02d}-{keys[i]}'
        # GIF uses a 20 ms sample interval, with identical holds coalesced.
        samples=Image.new('RGB',(W,H*4))
        for j,p in enumerate([1,0,.42,.78]):samples.paste(picture(i,p),(0,j*H))
        palette=samples.quantize(256,method=Image.Quantize.MEDIANCUT)
        full=art.quantize(palette=palette,dither=Image.Dither.NONE)
        blank=base.quantize(palette=palette,dither=Image.Dither.NONE)
        frames=[];delays=[]
        for f in range(216):
            p=position(f/216)
            q=full if p>=.999 else blank if p<=.001 else picture(i,p).quantize(palette=palette,dither=Image.Dither.NONE)
            if frames and q is frames[-1]:delays[-1]+=20
            else:frames.append(q);delays.append(20)
        frames[0].save(site/(stem+'.gif'),save_all=True,append_images=frames[1:],duration=delays,loop=0,optimize=True,disposal=1)
        del frames,delays
        # The smooth preview is sampled from the original effects at 60 fps.
        frames=[];delays=[]
        for f in range(259):
            p=position(min(1,f/60/4.32))
            im=picture(i,p)
            ms=round(min(4320,(f+1)*1000/60))-round(f*1000/60)
            if frames and im is frames[-1]:delays[-1]+=ms
            else:frames.append(im);delays.append(ms)
        frames[0].save(site/(stem+'.webp'),'WEBP',save_all=True,append_images=frames[1:],duration=delays,loop=0,quality=92,method=1)
        thumbs=[im.resize((240,80),Image.Resampling.LANCZOS) for im in frames]
        thumbs[0].save(site/(stem+'-thumb.webp'),'WEBP',save_all=True,append_images=thumbs[1:],duration=delays,loop=0,quality=85,method=1)
        del frames,thumbs,im
        print(stem,flush=True)
    if len(sys.argv)<3:
        page=PAGE
        match=re.search(r'const items=(.*?);\n',page)
        items=json.loads(match.group(1))
        for item in items:item['bytes']=(site/('press-'+item['file'])).stat().st_size
        page=page[:match.start(1)]+json.dumps(items,ensure_ascii=False)+page[match.end(1):]
        (site/'press-motion.html').write_text(page,encoding='utf8')
        (site/'press-size.js').write_text(SCRIPT,encoding='utf8')

PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>微信顶图 · 动效选集 — Animation Display</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f4f0;color:#20221f;font-family:Arial,"Microsoft YaHei",sans-serif}a{color:inherit}header{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:18px 4%;border-bottom:1px solid #ccc;flex-wrap:wrap}.brand{font-size:15px;font-weight:800;text-decoration:none;letter-spacing:.12em}.brand b{color:#b00015}nav{display:flex;gap:8px;flex-wrap:wrap}nav a,.button{padding:10px 14px;border:1px solid #bdbdb5;border-radius:5px;text-decoration:none;font-size:14px}nav a[aria-current]{background:#a90016;color:white;border-color:#a90016}.button{background:#a90016;color:white;border-color:#a90016;display:inline-block}main{max-width:1350px;margin:auto;padding:38px 4%}.eyebrow{font-size:12px;letter-spacing:.18em;color:#a90016;font-weight:bold}h1{font-size:clamp(32px,5vw,64px);margin:8px 0 12px}p{line-height:1.65}.workspace{display:grid;grid-template-columns:minmax(0,2fr) minmax(230px,1fr);gap:18px;margin-top:26px}.panel{border:1px solid #c7c6bf;border-radius:10px;background:#fff;overflow:hidden}.stage{background:#e5e3dc;padding:clamp(16px,4vw,48px);display:grid;place-items:center;min-height:200px}.stage img{width:100%;height:auto;display:block;box-shadow:0 2px 12px #0002}.panel-head,.detail{padding:18px}.panel-head{display:flex;justify-content:space-between;border-bottom:1px solid #ddd;font-size:12px;letter-spacing:.1em}.detail h2{margin:4px 0 10px}.meta{color:#666;font-size:13px}.collection{margin-top:36px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px}.card{background:white;border:1px solid #ccc;border-radius:7px;padding:8px;text-align:left;cursor:pointer;color:inherit}.card img{width:100%;display:block;aspect-ratio:3;object-fit:contain;background:white}.card span{display:block;padding:8px 3px;font-size:14px}.card[aria-pressed=true]{outline:2px solid #a90016;border-color:#a90016}button:focus-visible,a:focus-visible{outline:3px solid #ad3451;outline-offset:3px}footer{margin-top:36px;border-top:1px solid #ccc;padding-top:18px;color:#666;font-size:13px}@media(max-width:700px){.workspace{grid-template-columns:1fr}header{gap:12px}main{padding-top:22px}}

.preview-window{width:100%;aspect-ratio:3;overflow:hidden;background:white;box-shadow:0 2px 12px #0002}
.stage .preview-window img{width:100%;height:100%;box-shadow:none;transform-origin:center}
.size-controls{border:0;border-top:1px solid #ddd;padding:16px 0 0;margin:18px 0 0;min-width:0}
.size-controls legend{font-weight:600;padding:0 8px 0 0}.size-controls output{color:#a90016}
.size-controls input[type=range]{width:100%;accent-color:#a90016}
.margin-fields,.presets{display:flex;gap:8px;margin:10px 0}.margin-fields label{flex:1;min-width:0;font-size:12px;color:#666}
.margin-fields input,select{width:100%;border:1px solid #bbb;border-radius:5px;padding:8px;background:white;color:#222}
.presets button{flex:1;padding:6px 2px;background:white;border:1px solid #bbb;border-radius:4px;cursor:pointer}
.presets button[aria-pressed=true]{border-color:#a90016;color:#a90016}
#download{cursor:pointer;border:0}#export-status{min-height:1.4em;font-size:13px;color:#666}

.workspace{align-items:start;grid-template-rows:auto 1fr}
.workspace>.panel:first-child{grid-column:1;grid-row:1}
.workspace>.detail{grid-column:2;grid-row:1 / span 2}
.workspace>.collection{grid-column:1;grid-row:2;margin-top:0;min-width:0}
@media(max-width:700px){.workspace{grid-template-rows:auto}.workspace>.panel:first-child,.workspace>.detail,.workspace>.collection{grid-column:1;grid-row:auto}}
.preview-modes{display:flex;gap:6px;padding:8px 16px;flex-wrap:wrap}.preview-modes button{border:1px solid #ccc;background:white;border-radius:5px;padding:6px 10px;cursor:pointer}.preview-modes button[aria-pressed=true]{color:#a90016;border-color:#a90016}</style><script src="exporter.js" defer></script><script src="press-canvas.js" defer></script><script src="press-size.js?v=50" defer></script></head><body>
<header><a class="brand" href="./">ANIMATION <b>DISPLAY</b></a><nav aria-label="系列"><a href="./">中国财富出版社</a><a href="logistics.html">物流研究</a><a href="press-motion.html" aria-current="page">微信顶图</a></nav><a class="button" href="#" id="download-all">下载全部 ZIP</a></header>
<main><p class="eyebrow">WECHAT HEADER — MOTION STUDIES</p><h1>微信顶图 · 动效选集</h1><p>中国财富出版社标识的 40 款循环动效，支持 60 fps 流畅预览与 50 fps GIF 下载。选择一款预览，或下载单张用于公众号正文顶图。</p>
<section class="workspace" aria-label="动效预览与下载"><div class="panel"><div class="panel-head"><span><span id="preview-label">60 FPS 流畅预览</span></span><span id="number"></span></div><div class="preview-modes" role="group" aria-label="预览格式"><button type="button" id="mode-smooth" aria-pressed="true">流畅预览 · 60 fps</button><button type="button" id="mode-gif" aria-pressed="false">GIF 实际效果 · 50 fps</button></div><div class="stage"><div class="preview-window"><img id="player" alt="当前动效预览"></div></div></div><div class="panel detail"><p class="eyebrow">CURRENT EFFECT</p><h2 id="title"></h2><p id="description"></p><p class="meta" id="meta"></p>

<fieldset class="size-controls"><legend>GIF 画布尺寸与比例</legend>
<label for="canvas-ratio">画布比例</label>
<select id="canvas-ratio"><option value="3:1">3:1 · 原始横幅</option><option value="16:9">16:9 · 宽屏</option><option value="4:3">4:3</option><option value="2:1">2:1</option><option value="1:1">1:1 · 方形</option><option value="9:16">9:16 · 竖屏</option><option value="custom">自定义</option></select>
<div class="margin-fields"><label>宽度（px）<input id="canvas-w" type="number" min="64" max="2048" value="960"></label><label>高度（px）<input id="canvas-h" type="number" min="64" max="2048" value="320"></label></div>
<label><input id="canvas-lock" type="checkbox" checked> 锁定宽高比</label>
<label for="canvas-fit">画面适配</label><select id="canvas-fit"><option value="contain">完整显示 · 白底留边</option><option value="cover">填满画布 · 居中裁切</option></select>
<p class="meta" id="canvas-info">960 × 320 px</p><p class="meta" id="canvas-error" role="status"></p>
</fieldset>
<fieldset class="size-controls"><legend>标识大小 <output id="scale-value">100%</output></legend>
<input id="logo-scale" type="range" min="40" max="120" step="1" value="100" aria-label="标识大小百分比">
<div class="margin-fields"><label>左右留白（px）<input type="number" id="margin-x" min="-2048" max="2048" step="1"></label>
<label>上下留白（px）<input type="number" id="margin-y" min="-2048" max="2048" step="1"></label></div>
<div class="presets"><button type="button" data-scale="80">80%</button><button type="button" data-scale="90">90%</button><button type="button" data-scale="100">原始</button><button type="button" data-scale="110">110%</button></div>
<p class="meta">标识按当前画布中心等比缩放。留白联动显示估算值，负值表示超出画布。</p>
<p class="meta" id="size-warning" hidden>放大可能裁切边缘，请检查预览。</p>
</fieldset>
<label for="export-format">下载格式</label><select id="export-format"><option value="gif">GIF · 50 fps</option><option value="mp4">MP4 · 60 fps</option></select>
<p><button type="button" class="button" id="download">下载 GIF</button></p><p id="export-status" role="status" aria-live="polite"></p><p><a href="press-still.png" download>下载静态 PNG</a></p></div>
<section class="collection"><h2>切换动效</h2><div class="grid" id="grid"></div></section></section><footer>中国财富出版社 · 960 × 320 PX · 4.32 秒循环</footer></main>
<script>
const items=[{"file": "01-sweep.gif", "name": "光轨疾行", "bytes": 1606360, "desc": "细光沿阅读方向扫过，依次显露标识。"}, {"file": "02-tide.gif", "name": "逐浪跃升", "bytes": 2135907, "desc": "波浪沿横幅起伏，带出文字与图形。"}, {"file": "03-gates.gif", "name": "对开揭幕", "bytes": 1036979, "desc": "标识从中央向两侧展开。"}, {"file": "04-fold.gif", "name": "折页翻转", "bytes": 1602007, "desc": "竖向分片依次翻转，呈现折页效果。"}, {"file": "05-ripple.gif", "name": "涟漪扩散", "bytes": 1083736, "desc": "红色环形波纹向外扩散。"}, {"file": "06-lanes.gif", "name": "错层拼合", "bytes": 1173700, "desc": "横向条带交错滑入并拼合。"}, {"file": "07-mosaic.gif", "name": "像素汇聚", "bytes": 1028227, "desc": "像素方块逐步汇聚成完整标识。"}, {"file": "08-focus.gif", "name": "景深聚焦", "bytes": 3417881, "desc": "从柔焦逐渐变为清晰。"}, {"file": "09-silk.gif", "name": "丝带交织", "bytes": 2134911, "desc": "红色丝带交织掠过横幅。"}, {"file": "10-scan.gif", "name": "扫描显影", "bytes": 744351, "desc": "扫描光线经过后显露标识。"}, {"file": "11-halo.gif", "name": "环形光晕", "bytes": 1188322, "desc": "多层环形光晕向外展开。"}, {"file": "12-spotlight.gif", "name": "聚光掠影", "bytes": 1349806, "desc": "暖色聚光从横幅上方掠过。"}, {"file": "13-embers.gif", "name": "升腾微光", "bytes": 2190612, "desc": "细小光点随光带升腾。"}, {"file": "14-refraction.gif", "name": "棱镜折射", "bytes": 975740, "desc": "彩色折射边缘短暂错开后复位。"}, {"file": "15-shutter.gif", "name": "旋转光扇", "bytes": 794862, "desc": "旋转光扇扫过并显露标识。"}, {"file": "16-blinds.gif", "name": "竖向百叶", "bytes": 1713894, "desc": "竖向百叶依次打开。"}, {"file": "17-comb.gif", "name": "斜纹显影", "bytes": 1108073, "desc": "斜纹光带依次扫过。"}, {"file": "18-split.gif", "name": "左右合拢", "bytes": 1887047, "desc": "左右两部分滑入并合拢。"}, {"file": "19-scatter.gif", "name": "方块汇聚", "bytes": 1701475, "desc": "分散方块逐渐拼合。"}, {"file": "20-glints.gif", "name": "星芒闪烁", "bytes": 1217198, "desc": "星芒依次闪烁，标识恢复清晰。"}, {"file": "21-ink.gif", "name": "水墨晕染", "desc": "墨色从多个墨点向外晕开。", "bytes": 2164639}, {"file": "22-type.gif", "name": "逐字排印", "desc": "文字按阅读顺序逐段排印。", "bytes": 354774}, {"file": "23-page.gif", "name": "书页掀开", "desc": "右侧书页弯曲翻开，露出标识。", "bytes": 1418831}, {"file": "24-spring.gif", "name": "弹性归位", "desc": "标识轻微弹起后稳稳归位。", "bytes": 2181380}, {"file": "25-stamp.gif", "name": "朱印落定", "desc": "标识像印章一样落下，红色印圈散开。", "bytes": 2864297}, {"file": "26-curtain.gif", "name": "帷幕升起", "desc": "柔和的竖向帷幕向上收起。", "bytes": 1445457}, {"file": "27-diamond.gif", "name": "菱格铺陈", "desc": "菱形网格依次展开。", "bytes": 3115160}, {"file": "28-orbit.gif", "name": "环轨旋入", "desc": "标识沿轻微弧线旋入画面。", "bytes": 3231431}, {"file": "29-ribbon.gif", "name": "折纸展开", "desc": "横幅沿折线逐段展平。", "bytes": 617254}, {"file": "30-inkline.gif", "name": "红线托起", "desc": "红色细线托起标识，随后收回。", "bytes": 2311291}, {"file": "31-hourglass.gif", "name": "沙漏流转", "desc": "从中央向上下两侧流动显影。", "bytes": 572074}, {"file": "32-chevron.gif", "name": "箭羽推进", "desc": "双向箭羽形光带依次推进。", "bytes": 1096051}, {"file": "33-tiles.gif", "name": "瓷片旋展", "desc": "小方片绕中心翻转展开。", "bytes": 871984}, {"file": "34-spot.gif", "name": "双灯交汇", "desc": "两束柔光交汇，逐渐照亮文字。", "bytes": 3503548}, {"file": "35-spiral.gif", "name": "螺旋展卷", "desc": "旋转的螺旋线带出标识。", "bytes": 1053576}, {"file": "36-bounce.gif", "name": "阶梯跃入", "desc": "分段标识依次轻跃归位。", "bytes": 1193749}, {"file": "37-weave.gif", "name": "经纬织合", "desc": "横纵细线交替编织出标识。", "bytes": 1314859}, {"file": "38-lens.gif", "name": "镜片掠影", "desc": "圆形镜片掠过并短暂放大画面。", "bytes": 1081082}, {"file": "39-shards.gif", "name": "晶片归集", "desc": "斜切晶片从不同方向汇合。", "bytes": 1287714}, {"file": "40-seal.gif", "name": "金线描边", "desc": "金色轮廓沿标识边缘渐显后淡出。", "bytes": 2267426}];
let previewMode='smooth', currentItem=null;
function showPreview(){
 if(!currentItem)return;
 const player=document.getElementById('player');
 player.src='press-'+currentItem.file.replace('.gif',previewMode==='smooth'?'.webp':'.gif?v=50');
 player.alt=currentItem.name+(previewMode==='smooth'?' 60 fps 流畅预览':' GIF 预览');
 document.getElementById('mode-smooth').setAttribute('aria-pressed',String(previewMode==='smooth'));
 document.getElementById('mode-gif').setAttribute('aria-pressed',String(previewMode==='gif'));
 document.getElementById('preview-label').textContent=previewMode==='smooth'?'60 FPS 流畅预览':'GIF · 50 FPS';
}
document.getElementById('mode-smooth').onclick=()=>{previewMode='smooth';showPreview()};
document.getElementById('mode-gif').onclick=()=>{previewMode='gif';showPreview()};
const grid=document.getElementById('grid');
const pad=n=>String(n+1).padStart(2,'0');
const buttons=items.map((item,i)=>{
 const b=document.createElement('button');b.className='card';b.type='button';b.setAttribute('aria-pressed','false');
 const picture=document.createElement('picture'), still=document.createElement('source');
 still.media='(prefers-reduced-motion: reduce)';still.srcset='press-still.png';
 const image=document.createElement('img');image.src='press-'+item.file.replace('.gif','-thumb.webp');image.alt='';image.loading='lazy';image.width=240;image.height=80;
 picture.append(still,image);
 const label=document.createElement('span');label.textContent=pad(i)+' · '+item.name;b.append(picture,label);b.addEventListener('click',()=>select(i,true));grid.append(b);return b;
});
function select(i,change){
 const item=items[i],url='press-'+item.file; window.currentPressUrl=url;
 currentItem=item;showPreview();
 document.getElementById('number').textContent=pad(i)+' / '+items.length;document.getElementById('title').textContent=item.name;
 document.getElementById('description').textContent=item.desc;
 document.getElementById('meta').textContent='GIF · 50 fps · 960 × 320 · 4.32 秒 · '+(item.bytes/1000000).toFixed(2)+' MB';
 const a=document.getElementById('download');a.href=url;a.download=item.file;
 buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)));
 if(window.pressDownloadRefresh) window.pressDownloadRefresh();
 if(change) history.replaceState(null,'','#'+item.file.replace('.gif',''));
}
function fromHash(){const i=items.findIndex(v=>v.file.replace('.gif','')===location.hash.slice(1));select(i<0?0:i,false)}
window.addEventListener('hashchange',fromHash);fromHash();
</script></body></html>
"""
SCRIPT = r"""(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const W = 960, H = 320, artW = 893, artH = 225;
  const min = .4, max = 1.2;
  let scale = 1, controller = null;
  const clamp = v => Math.max(min, Math.min(max, v));
  function update(value, source) {
    scale = clamp(value);
    $('logo-scale').value = Math.round(scale * 100);
    $('scale-value').textContent = Math.round(scale * 100) + '%';
    const c=window.pressCanvas, f=c.baseScale;
    if (source !== 'x') $('margin-x').value = Math.round((c.width - artW * f * scale) / 2);
    if (source !== 'y') $('margin-y').value = Math.round((c.height - artH * f * scale) / 2);
    window.pressLogoScale=scale; c.preview();
    document.querySelectorAll('[data-scale]').forEach(b => b.setAttribute('aria-pressed', String(Math.abs(+b.dataset.scale / 100 - scale) < .0005)));
    $('size-warning').hidden = artW*f*scale<=c.width && artH*f*scale<=c.height;
    refresh();
  }
  function refresh() {
    const a = $('download'), custom = Math.abs(scale - 1) > .0005 || window.pressCanvas.custom, mp4 = $('export-format').value === 'mp4';
    a.textContent = controller ? '取消导出' : custom || mp4 ? '导出 ' + (mp4 ? 'MP4' : 'GIF') + ' · ' + Math.round(scale * 100) + '%' : '下载 GIF';
  }
  window.pressDownloadRefresh = refresh;
  $('logo-scale').addEventListener('input', e => update(+e.target.value / 100, 'range'));
  window.pressScaleSync=()=>update(scale);
  for (const [id, art, source] of [['margin-x',artW,'x'],['margin-y',artH,'y']]) {
    $(id).addEventListener('input', e => {
      const c=window.pressCanvas, size=source==='x'?c.width:c.height;
      if (e.target.value !== '' && Number.isFinite(+e.target.value)) update((size - 2 * +e.target.value) / (art*c.baseScale), source);
    });
    $(id).addEventListener('change', () => update(scale));
  }
  document.querySelectorAll('[data-scale]').forEach(b => b.addEventListener('click', () => update(+b.dataset.scale / 100)));
  $('export-format').addEventListener('change', refresh);
  async function gifToMp4(url, factor, progress, signal) {
    if (!('VideoEncoder' in window) || !('VideoFrame' in window)) throw new Error('当前浏览器不支持视频编码，请选择 GIF。');
    const OW=pressCanvas.width, OH=pressCanvas.height;
    if(OW%2||OH%2) throw new Error('MP4 宽高须为偶数，请调整尺寸。');
    const config = {codec:'avc1.42001f',width:OW,height:OH,framerate:60,bitrate:2500000, avc:{format:'avc'}};
    if (!(await VideoEncoder.isConfigSupported(config)).supported) throw new Error('当前浏览器不支持 H.264，请选择 GIF。');
    if (!('ImageDecoder' in window) || !(await ImageDecoder.isTypeSupported('image/webp'))) throw new Error('当前浏览器不支持 60 fps 视频解码，请使用新版 Chrome 或 Edge，或下载 GIF。');
    const response = await fetch(url.replace('.gif','.webp'),{signal}); if (!response.ok) throw new Error('无法读取流畅预览');
    const decoder = new ImageDecoder({data:await response.arrayBuffer(),type:'image/webp'});
    await decoder.tracks.ready;
    const frameCount=decoder.tracks.selectedTrack.frameCount;
    const src = document.createElement('canvas'), dst = document.createElement('canvas');
    src.width=W;src.height=H;dst.width=OW;dst.height=OH;
    const sc = src.getContext('2d'), dc = dst.getContext('2d');
    const chunks = [];
    let description, failure;
    const encoder = new VideoEncoder({output(c,m) {
      const data = new Uint8Array(c.byteLength); c.copyTo(data);
      chunks.push({data,timestamp:c.timestamp,type:c.type});
      if (m?.decoderConfig?.description && !description) description = m.decoderConfig.description;
    },error(e){failure=e;}});
    encoder.configure(config);
    const count=Math.round(4.32*60);
    let index=0,end=0,decoded=null;
    try {
      for(let i=0;i<count;i++){
        if(signal.aborted)throw new DOMException('已取消','AbortError');
        if(failure)throw failure;
        const t=i*1e6/60;
        while(!decoded || (t>=end && index<frameCount)){
          decoded?.close();
          const result=await decoder.decode({frameIndex:index++});
          decoded=result.image;
          end=(decoded.timestamp||0)+(decoded.duration||16667);
          if(end<=t && index<frameCount)continue;
          sc.drawImage(decoded,0,0,W,H);
          dc.fillStyle='#fff';dc.fillRect(0,0,OW,OH);dc.imageSmoothingQuality='high';
          pressCanvas.draw(dc,src,factor,OW,OH);
          break;
        }
        const frame=new VideoFrame(dst,{timestamp:Math.round(t),duration:Math.round(1e6/60)});
        encoder.encode(frame,{keyFrame:i%60===0});frame.close();
        while(encoder.encodeQueueSize>6){if(signal.aborted)throw new DOMException('已取消','AbortError');await new Promise(r=>setTimeout(r,5));}
        progress((i+1)/count*.95);
      }
      await encoder.flush();if(failure)throw failure;
    } finally {decoded?.close();decoder.close();if(encoder.state!=='closed')encoder.close();}
    if (!description) throw new Error('视频编码失败');
    return new Blob([LogoExporter.muxMp4({width:OW,height:OH,fps:60,chunks,description})],{type:'video/mp4'});
  }
  $('download').addEventListener('click', async e => {
    if (!controller && Math.abs(scale-1)<.0005 && !pressCanvas.custom && $('export-format').value==='gif') {
      const a=document.createElement('a'); a.href=window.currentPressUrl+'?v=50'; a.download=window.currentPressUrl.replace('press-',''); a.click(); return;
    }
    e.preventDefault();
    if (controller) { controller.abort(); return; }
    const url = window.currentPressUrl, factor=scale, format=$('export-format').value;
    controller = new AbortController(); refresh();
    const progress = p => { $('export-status').textContent='正在导出 '+Math.round(p*100)+'%'; };
    try {
      const blob = format==='gif' ? await (pressCanvas.custom ? pressCanvas.exportGif(url+'?v=50',factor,progress,controller.signal) : LogoExporter.exportGif(url+'?v=50',factor,progress,controller.signal)) : await gifToMp4(url,factor,progress,controller.signal);
      const href=URL.createObjectURL(blob), a=document.createElement('a');
      a.href=href; a.download=url.replace('.gif','-'+pressCanvas.width+'x'+pressCanvas.height+'-'+Math.round(factor*100)+'%.'+format); a.click();
      setTimeout(()=>URL.revokeObjectURL(href),30000);
      $('export-status').textContent='导出完成';
    } catch (err) { $('export-status').textContent=err.name==='AbortError'?'已取消':err.message; }
    finally { controller=null; refresh(); }
  });
  update(1);
})();

(() => {
  'use strict';
  const link=document.getElementById('download-all');
  if(!link)return;
  const table=new Uint32Array(256);
  for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xedb88320^(c>>>1):c>>>1;table[n]=c;}
  function crc32(bytes){let c=0xffffffff;for(const b of bytes)c=table[(c^b)&255]^(c>>>8);return (c^0xffffffff)>>>0;}
  function header(size){const b=new Uint8Array(size),v=new DataView(b.buffer);return {b,u16:(p,n)=>v.setUint16(p,n,true),u32:(p,n)=>v.setUint32(p,n,true)};}
  function zip(files){
    const parts=[],central=[];let offset=0,centralSize=0;
    const encoder=new TextEncoder();
    for(const {name,data} of files){
      const label=encoder.encode(name),crc=crc32(data),l=header(30),c=header(46);
      l.u32(0,0x04034b50);l.u16(4,20);l.u16(6,0x800);l.u16(12,33);l.u32(14,crc);l.u32(18,data.length);l.u32(22,data.length);l.u16(26,label.length);
      c.u32(0,0x02014b50);c.u16(4,20);c.u16(6,20);c.u16(8,0x800);c.u16(14,33);c.u32(16,crc);c.u32(20,data.length);c.u32(24,data.length);c.u16(28,label.length);c.u32(42,offset);
      parts.push(l.b,label,data);central.push(c.b,label);offset+=30+label.length+data.length;centralSize+=46+label.length;
    }
    const end=header(22);end.u32(0,0x06054b50);end.u16(8,files.length);end.u16(10,files.length);end.u32(12,centralSize);end.u32(16,offset);
    return new Blob([...parts,...central,end.b],{type:'application/zip'});
  }
  let busy=false;
  link.addEventListener('click',async e=>{
    e.preventDefault();if(busy)return;busy=true;
    const status=document.getElementById('export-status');
    try{
      const files=new Array(items.length);let next=0,done=0;
      async function worker(){
        while(next<items.length){
          const i=next++,name=items[i].file,r=await fetch('press-'+name+'?v=50');
          if(!r.ok)throw new Error('读取动效失败，请重试');
          files[i]={name,data:new Uint8Array(await r.arrayBuffer())};
          status.textContent='正在打包 '+(++done)+' / '+items.length;
        }
      }
      await Promise.all(Array.from({length:4},worker));
      const url=URL.createObjectURL(zip(files)),a=document.createElement('a');a.href=url;a.download='微信顶图-40款-50fps.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
      status.textContent='打包完成';
    }catch(err){status.textContent=err.message;}
    finally{busy=false;}
  });
})();
"""

if __name__ == "__main__":
    main()
