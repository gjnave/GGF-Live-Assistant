"use strict";
const $=id=>document.getElementById(id),token=document.querySelector('meta[name=ggf]').content;
let closed=false,prior='',first=true;
function log(t){if(!t||prior===t)return;prior=t;$('log').textContent=(new Date().toLocaleTimeString()+'  '+t+'\n'+$('log').textContent).slice(0,4800)}
function fail(e){$('err').textContent=e.message||String(e);log($('err').textContent)}
async function api(name,data={}){
 const r=await fetch('/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-GGF':token},body:JSON.stringify(data)});
 const v=await r.json();if(!r.ok)throw Error(v.error||'Restart the app and refresh this page.');return v
}
function click(id,fn){$(id).onclick=async()=>{try{$('err').textContent='';await fn()}catch(e){fail(e)}}}
click('settingsButton',()=>{$('settings').open=!$('settings').open});
click('download',()=>api('download',{group:'base'}));click('pause',()=>api('pause'));
click('release',async()=>{localStop();await api('release');log('Models released')});
click('quit',async()=>{closed=true;localStop();await api('quit');document.body.textContent='App closed. You can close this tab.'});
async function poll(){
 if(closed)return;
 try{const s=await api('status'),g=s.stats;
 $('stat').textContent=g.gpu?g.gpu+' · '+(g.used??'—')+' / '+(g.total??'—')+' MiB VRAM · '+g.ram+' GiB RAM available · '+g.free+' GiB disk free':'Checking hardware…';
 $('progress').textContent=s.download.message;
 $('download').disabled=s.download.busy||s.running;$('pause').disabled=!s.download.busy;
 $('model').textContent=s.ready?'Base files present':'Base files incomplete';
 if(first&&!s.ready)$('settings').open=true;
 update(s);first=false;
 }catch(e){if(!closed){localStop();fail(e)}}
 if(!closed)setTimeout(poll,1050)
}
window.addEventListener('unhandledrejection',e=>fail(e.reason));


const client=crypto.randomUUID(),call=(path,data={})=>api(path,{client,...data});
let mic,video,output,input,worklet,volume,mode='',active=false,ready=false,busy=false,waiting='',generation=0,playAt=0,audios=new Set(),compiled=false;
let sent=Promise.resolve(),lastSpeech=0;
const enabled=()=>active&&mode==='voice'&&ready;
function devices(){
 return navigator.mediaDevices.enumerateDevices().then(list=>{
 for(const [id,kind] of [['mic','audioinput'],['speaker','audiooutput'],['camera','videoinput']]){
  const sel=$(id),prev=sel.value;sel.replaceChildren(new Option('System default',''));
  list.filter(d=>d.kind===kind&&d.deviceId&&d.deviceId!=='default').forEach((d,i)=>sel.add(new Option(d.label||kind+' '+(i+1),d.deviceId)));
  if([...sel.options].some(o=>o.value===prev))sel.value=prev
 }
 if(!('setSinkId' in AudioContext.prototype))$('speaker').disabled=true
 })
}
click('refresh',devices);
function lights(){
 for(const [id,name,on] of [['micLight','Mic',mic],['camLight','Camera',video&&video.camera],['shareLight','Screen',video&&!video.camera]]){
  $(id).textContent=name+(on?' live':' off');$(id).classList.toggle('on',!!on)}
 $('cam').disabled=$('share').disabled=!enabled();$('hide').disabled=!video;$('start').disabled=active||!compiled;$('send').disabled=mode==='voice'||busy||!compiled;
 for(const id of ['instructions','layers','context','temp','mic','speaker'])$(id).disabled=active;
}
function halt(stream){stream?.getTracks().forEach(t=>t.stop())}
function hide(){halt(video);video=null;$('screen').srcObject=null;$('screen').hidden=true;lights()}
function silence(){for(const s of audios)try{s.stop()}catch{}audios.clear();playAt=0}
function localStop(){
 generation++;active=ready=busy=false;mode=waiting='';halt(mic);mic=null;hide();silence();worklet?.disconnect();worklet=null;
 input?.close();output?.close();input=output=volume=null;lights();$('state').textContent='Stopped'
}
async function stop(){localStop();await call('stop')}
click('stop',stop);click('reset',async()=>{await stop();$('history').textContent=''});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&mode==='voice')stop()});
window.addEventListener('pagehide',()=>{localStop();fetch('/stop',{method:'POST',keepalive:true,headers:{'X-GGF':token},body:JSON.stringify({client})})});
async function share(camera){
 if(!enabled())return;hide();const id=generation;
 let s=camera?await navigator.mediaDevices.getUserMedia({video:$('camera').value?{deviceId:{exact:$('camera').value}}:true,audio:false}):await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
 if(id!==generation||document.hidden||!enabled()){halt(s);return}
 hide();video=s;video.camera=camera;
 s.getVideoTracks()[0].onended=()=>{if(video===s)hide()};
 $('screen').srcObject=s;$('screen').hidden=false;lights();await $('screen').play()
}
click('cam',()=>share(true));click('share',()=>share(false));click('hide',hide);
function frame(){
 const v=$('screen');if(!video||!v.videoWidth)return '';
 let c=document.createElement('canvas');c.width=Math.min(v.videoWidth,960);c.height=Math.round(c.width*v.videoHeight/v.videoWidth);
 c.getContext('2d').drawImage(v,0,0,c.width,c.height);return c.toDataURL('image/jpeg',.8).split(',')[1]
}
function speak(s){
 if(!output||!s)return;
 const f=new Float32Array(Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer);
 if(!f.length)return;
 let b=output.createBuffer(1,f.length,24000);b.copyToChannel(f,0);let source=output.createBufferSource();source.buffer=b;source.connect(volume);
 audios.add(source);source.onended=()=>audios.delete(source);playAt=Math.max(playAt,output.currentTime);source.start(playAt);playAt+=b.duration
}
$('volume').oninput=()=>{if(volume)volume.gain.value=Number($('volume').value)};
function append(text){$('history').textContent+=text;$('history').scrollTop=$('history').scrollHeight}
async function listen(id){
 if(id!==generation||document.hidden)return stop();
 const s=await navigator.mediaDevices.getUserMedia({video:false,audio:{deviceId:$('mic').value?{exact:$('mic').value}:undefined,echoCancellation:true,noiseSuppression:true}});
 if(id!==generation||document.hidden){halt(s);return}
 mic=s;lights();devices();mic.getTracks()[0].onended=stop;
 await input.audioWorklet.addModule('/mic.js');if(id!==generation)return;
 worklet=new AudioWorkletNode(input,'units');input.createMediaStreamSource(mic).connect(worklet);worklet.connect(input.destination);
 worklet.port.onmessage=e=>{
  if(!enabled()||document.hidden||id!==generation)return;
  if(e.data.reduce((s,x)=>s+x*x,0)>1.6)lastSpeech=performance.now();
  let data=new Uint8Array(e.data.buffer),str='';
  for(let i=0;i<data.length;i+=8000)str+=String.fromCharCode(...data.subarray(i,i+8000));
  const body={pcm:btoa(str),image:frame()};
  sent=sent.then(()=>{if(id===generation)return call('unit',body)}).catch(e=>{fail(e);stop()})
 }
}
async function events(id){
 try{
  while(active&&id===generation){
   const result=await call('events');
   for(const e of result){
    if(id!==generation)return;
    if(e.kind==='error')throw Error(e.message);
    if(e.kind==='ready'){
     ready=true;log('Session ready in '+e.seconds+' s');
     if(mode==='voice')await listen(id);else if(waiting)await call('unit',{text:waiting});waiting='';lights()
    }
    if(e.kind==='text')append(e.text);if(e.kind==='audio')speak(e.audio);
    if(e.kind==='listen'&&audios.size&&performance.now()-lastSpeech<1750)silence();
    if(e.kind==='done'){if(mode==='chat'){busy=false;lights()}if(e.metrics)log('Unit · '+Math.round(e.metrics.wall_clock_ms||0)+' ms · '+(e.metrics.vision_tokens||0)+' vision tokens')}
   }
   await new Promise(r=>setTimeout(r,75))
  }
 }catch(err){if(id===generation){fail(err);await stop()}}
}
async function start(type){
 const id=++generation;active=true;mode=type;lights();
 try{
  if(type==='voice'){
   output=new AudioContext();input=new AudioContext({sampleRate:16000});volume=output.createGain();volume.connect(output.destination);volume.gain.value=Number($('volume').value);
   await Promise.all([output.resume(),input.resume()]);if($('speaker').value)await output.setSinkId($('speaker').value)
  }
  if(id!==generation)return;
  await call('start',{mode,instructions:$('instructions').value,temperature:$('temp').value,layers:$('layers').value,context:$('context').value});events(id)
 }catch(e){localStop();throw e}
}
click('start',()=>start('voice'));click('send',async()=>{
 const text=$('prompt').value.trim();if(!text||busy)return;
 $('prompt').value='';append('\nYou · '+text+'\nAssistant · ');busy=true;lights();
 if(!active){waiting=text;await start('chat')}else await call('unit',{text})
});
$('prompt').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('send').click()}};
function update(s){
 compiled=s.compiled;$('state').textContent=s.message;lights();
 if(!compiled)$('model').textContent+=' · Native engine build incomplete';
 if(s.pid)log('Engine '+s.pid+' · starts '+s.loads)
}
devices();poll();
