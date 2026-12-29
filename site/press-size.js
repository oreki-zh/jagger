(() => {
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
    const response = await fetch(url,{signal}); if (!response.ok) throw new Error('无法读取 GIF');
    const gif = LogoExporter.decodeGif(await response.arrayBuffer());
    const src = document.createElement('canvas'), dst = document.createElement('canvas');
    src.width=W;src.height=H;dst.width=OW;dst.height=OH;
    const sc = src.getContext('2d'), dc = dst.getContext('2d');
    const img = sc.createImageData(W,H), chunks = [];
    let description, failure;
    const encoder = new VideoEncoder({output(c,m) {
      const data = new Uint8Array(c.byteLength); c.copyTo(data);
      chunks.push({data,timestamp:c.timestamp,type:c.type});
      if (m?.decoderConfig?.description && !description) description = m.decoderConfig.description;
    },error(e){failure=e;}});
    encoder.configure(config);
    const duration = gif.frames.reduce((s,f) => s + f.delay,0), count = Math.round(duration * 60 / 1000);
    let index = 0, end = gif.frames[0].delay, painted = -1;
    try {
      for (let i=0;i<count;i++) {
        if (signal.aborted) throw new DOMException('已取消','AbortError');
        if (failure) throw failure;
        while (index < gif.frames.length-1 && i*1000/60 >= end) { index++; end += gif.frames[index].delay; }
        if (index !== painted) {
          img.data.set(gif.frames[index].rgba); sc.putImageData(img,0,0);
          dc.fillStyle='#fff'; dc.fillRect(0,0,W,H); dc.imageSmoothingQuality='high';
          pressCanvas.draw(dc,src,factor,OW,OH); painted=index;
        }
        const frame = new VideoFrame(dst,{timestamp:Math.round(i*1e6/60),duration:Math.round(1e6/60)});
        encoder.encode(frame,{keyFrame:i%60===0}); frame.close();
        while (encoder.encodeQueueSize>6) { if (signal.aborted) throw new DOMException('已取消','AbortError'); await new Promise(r=>setTimeout(r,5)); }
        progress((i+1)/count*.95);
      }
      await encoder.flush(); if(failure) throw failure;
    } finally { if(encoder.state!=='closed') encoder.close(); }
    if (!description) throw new Error('视频编码失败');
    return new Blob([LogoExporter.muxMp4({width:OW,height:OH,fps:60,chunks,description})],{type:'video/mp4'});
  }
  $('download').addEventListener('click', async e => {
    if (!controller && Math.abs(scale-1)<.0005 && !pressCanvas.custom && $('export-format').value==='gif') {
      const a=document.createElement('a'); a.href=window.currentPressUrl; a.download=window.currentPressUrl.replace('press-',''); a.click(); return;
    }
    e.preventDefault();
    if (controller) { controller.abort(); return; }
    const url = window.currentPressUrl, factor=scale, format=$('export-format').value;
    controller = new AbortController(); refresh();
    const progress = p => { $('export-status').textContent='正在导出 '+Math.round(p*100)+'%'; };
    try {
      const blob = format==='gif' ? await (pressCanvas.custom ? pressCanvas.exportGif(url,factor,progress,controller.signal) : LogoExporter.exportGif(url,factor,progress,controller.signal)) : await gifToMp4(url,factor,progress,controller.signal);
      const href=URL.createObjectURL(blob), a=document.createElement('a');
      a.href=href; a.download=url.replace('.gif','-'+pressCanvas.width+'x'+pressCanvas.height+'-'+Math.round(factor*100)+'%.'+format); a.click();
      setTimeout(()=>URL.revokeObjectURL(href),30000);
      $('export-status').textContent='导出完成';
    } catch (err) { $('export-status').textContent=err.name==='AbortError'?'已取消':err.message; }
    finally { controller=null; refresh(); }
  });
  update(1);
})();
