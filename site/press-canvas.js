(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const W=960,H=320;
  let width=W,height=H,fit='contain',ratio=3,locked=true;
  const valid=(w,h)=>Number.isInteger(w)&&Number.isInteger(h)&&w>=64&&h>=64&&w<=2048&&h<=2048&&w*h<=1500000;
  function preview(){
    const frame=document.querySelector('.preview-window'), img=$('player');
    frame.style.aspectRatio=width+' / '+height;
    const f=(fit==='cover'?Math.max:Math.min)(width/W,height/H);
    frame.style.position='relative';
    Object.assign(img.style,{position:'absolute',left:'50%',top:'50%',width:(W*f/width*100)+'%',height:(H*f/height*100)+'%',objectFit:'fill',transform:'translate(-50%,-50%) scale('+(window.pressLogoScale||1)+')'});
  }
  function render(){
    preview();
    $('canvas-info').textContent=width+' × '+height+' px';
    $('canvas-error').textContent='';
    window.pressDownloadRefresh?.();
    window.pressScaleSync?.();
  }
  function set(w,h){
    if(!valid(w,h)){ $('canvas-error').textContent='宽高须为 64–2048 px，且总像素不超过 150 万。'; return false; }
    width=w;height=h;$('canvas-w').value=w;$('canvas-h').value=h;render();return true;
  }
  $('canvas-ratio').addEventListener('change',e=>{
    if(e.target.value==='custom') return;
    const [a,b]=e.target.value.split(':').map(Number); ratio=a/b;
    const n=Math.floor(Math.min(W/a,2048/a,2048/b,Math.sqrt(1500000/(a*b))));
    set(n*a,n*b);
  });
  $('canvas-lock').addEventListener('change',e=>{locked=e.target.checked;ratio=width/height;});
  $('canvas-fit').addEventListener('change',e=>{fit=e.target.value;render();});
  for(const axis of ['w','h']){
    $('canvas-'+axis).addEventListener('change',()=>{
      const w=+$('canvas-w').value,h=+$('canvas-h').value;
      const nw=axis==='h'&&locked?Math.round(h*ratio):w;
      const nh=axis==='w'&&locked?Math.round(w/ratio):h;
      if(set(nw,nh)){if(!locked) ratio=width/height;$('canvas-ratio').value='custom';}
    });
  }
  function draw(ctx,source,scale,w=width,h=height){
    const f=(fit==='cover'?Math.max:Math.min)(w/W,h/H)*scale;
    ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality='high';
    ctx.drawImage(source,(w-W*f)/2,(h-H*f)/2,W*f,H*f);
  }
  async function exportGif(url,scale,progress,signal){
    const w=width,h=height, res=await fetch(url,{signal});
    if(!res.ok) throw new Error('无法读取 GIF');
    const gif=LogoExporter.decodeGif(await res.arrayBuffer());
    const src=document.createElement('canvas'),dst=document.createElement('canvas');
    src.width=W;src.height=H;dst.width=w;dst.height=h;
    const sc=src.getContext('2d'),dc=dst.getContext('2d',{willReadFrequently:true});
    const image=sc.createImageData(W,H),frames=[];
    const palette=(gif.palette||[]).slice(0,256);
    if(!palette.length) throw new Error('GIF 缺少全局调色板');
    if(!palette.some(c=>c[0]===255&&c[1]===255&&c[2]===255)) palette[palette.length<256?palette.length:255]=[255,255,255];
    const cache=new Int16Array(1<<18).fill(-1);
    function color(r,g,b){
      const key=((r>>2)<<12)|((g>>2)<<6)|(b>>2);
      if(cache[key]>=0)return cache[key];
      let best=0,dist=Infinity;
      for(let i=0;i<palette.length;i++){const c=palette[i],d=(r-c[0])**2+(g-c[1])**2+(b-c[2])**2;if(d<dist){dist=d;best=i;}}
      return cache[key]=best;
    }
    for(let i=0;i<gif.frames.length;i++){
      if(signal.aborted)throw new DOMException('已取消','AbortError');
      image.data.set(gif.frames[i].rgba);sc.putImageData(image,0,0);draw(dc,src,scale,w,h);
      const px=dc.getImageData(0,0,w,h).data,indices=new Uint8Array(w*h);
      for(let p=0,q=0;q<indices.length;p+=4,q++)indices[q]=color(px[p],px[p+1],px[p+2]);
      const last=frames[frames.length-1];
      if(last&&last.indices.every((v,j)=>v===indices[j]))last.delay+=gif.frames[i].delay;
      else frames.push({indices,delay:gif.frames[i].delay});
      gif.frames[i].rgba=null;
      if(i%4===0){progress(.9*i/gif.frames.length);await new Promise(r=>setTimeout(r,0));}
    }
    const bytes=LogoExporter.encodeGif(w,h,palette,frames);progress(1);
    return new Blob([bytes],{type:'image/gif'});
  }
  window.pressCanvas={get width(){return width},get height(){return height},get baseScale(){return (fit==='cover'?Math.max:Math.min)(width/W,height/H)},get custom(){return width!==W||height!==H||fit!=='contain'},preview,draw,exportGif};
  set(W,H);
})();
