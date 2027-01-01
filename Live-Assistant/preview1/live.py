from pathlib import Path
import time,threading,json,socket,subprocess,os,queue,contextlib,base64,urllib.request,uuid
from websockets.sync.client import connect
import manual as core
from weights import items,store
root=Path(__file__).resolve().parents[2]
native=root/'native/bin/llama-omni-server.exe'
events=queue.Queue(96)
lock=threading.RLock()
engine=None;ws=None;epoch=0;owner=None;loads=0;pending=0
meta=dict(running=False,message='Stopped',pid=None,loads=0)
def emit(data):
 try:events.put_nowait(data)
 except queue.Full:raise RuntimeError('Audio queue full. Stop and reconnect.')
def stop():
 global epoch,ws,owner,pending
 with lock:
  epoch+=1;client,ws=ws,None;owner=None;pending=0
  meta.update(running=False,message='Stopped')
  while not events.empty():
   with contextlib.suppress(queue.Empty):events.get_nowait()
  if client:
   with contextlib.suppress(Exception):client.send('{"type":"session.close"}');client.close()
def release():
 global engine
 with lock:
  stop()
  if engine and engine.poll() is None:
   engine.terminate();engine.wait(12)
  engine=None;core.state.select(None);meta.update(pid=None,message='Unloaded')
def spawn(layers,ctx):
 global engine,loads
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 model=store(root)/'MiniCPM-o-5_5-mix_q3gud_im.gguf'
 env={k:v for k,v in os.environ.items() if not k.startswith(('OMNI_','LLAMA_ARG_'))}
 env['PATH']=str(native.parent)+os.pathsep+env['PATH']
 for folder in (root/'.venv/Lib/site-packages/nvidia').glob('*/bin'):
  env['PATH']=str(folder)+os.pathsep+env['PATH']
 diag=open(root/'runtime'/('synthetic-'+uuid.uuid4().hex+'.log'),'xb') if os.getenv('GGF_SYNTHETIC_TEST')=='1' else subprocess.DEVNULL
 engine=subprocess.Popen([str(native),'--host','127.0.0.1','--port',str(port),'-m',model.as_posix(),'-ngl',str(layers),'-c',str(ctx),'-t','8'],cwd=root/'upstream',env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=diag,stderr=subprocess.STDOUT)
 if diag!=subprocess.DEVNULL:diag.close()
 loads+=1;meta.update(pid=engine.pid,loads=loads)
 return port
def run(seq,d):
 global ws,pending
 try:
  start=time.monotonic();voice=d['mode']=='voice'
  layers=int(d.get('layers',99));ctx=int(d.get('context',8192))
  if not 0<=layers<=99 or ctx not in (4096,8192,16384):raise ValueError('Invalid GPU or context settings')
  if not native.is_file():raise ValueError('Native omni engine not compiled. Voice and chat are unavailable in this build.')
  files=[native,root/'manifest.json']
  for v in items(root,'base'):
   p=store(root)/v['file']
   if not p.exists() or p.stat().st_size!=v['size']:raise ValueError('Verify weights in Settings first.')
   files.append(p)
  key=(core.files(files),layers,ctx,voice)
  with lock:
   if seq!=epoch:return
   if engine and engine.poll() is None and core.state.key!=key:
    engine.terminate();engine.wait(8)
   if engine and engine.poll() is not None:core.state.select(None)
   core.state.select(key)
   port=core.state.get('omni',key,lambda:spawn(layers,ctx))
  for _ in range(80):
   if seq!=epoch:return
   if engine.poll()!=None:raise RuntimeError(f'Omni server exited ({engine.returncode}). Check local CUDA runtime and engine version.')
   try:
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=.5) as response:
     if json.load(response).get('engine')=='comni':break
   except OSError:time.sleep(.15)
  else:raise RuntimeError('Omni server did not become ready')
  with connect(f'ws://127.0.0.1:{port}/backend',proxy=None,open_timeout=12,close_timeout=2,ping_interval=None,max_size=16000000) as conn:
   if seq!=epoch:return
   cfg=dict(mode='full_duplex' if voice else 'turn_based',use_tts=voice,system_prompt=d.get('instructions','')[:1200],config={'temperature':max(.1,min(1.5,float(d.get('temperature',.7))))})
   if voice:
    cfg['system_prompt']='Streaming Omni Conversation.'
    cfg['config'].update(force_listen_count=2,ls_decision_mode='binary',speak_threshold=.55)
   conn.send(json.dumps(dict(type='session.init',payload=cfg)))
   while seq==epoch:
    msg=json.loads(conn.recv(timeout=180));kind=msg.get('type')
    if seq!=epoch:return
    if kind=='session.created':
     with lock:
      if seq!=epoch:return
      ws=conn;meta.update(message='Listening' if voice else 'Chat ready')
     emit(dict(kind='ready',seconds=round(time.monotonic()-start,3),mode=d['mode']))
    elif kind=='response.output.delta':
     if msg.get('kind')=='listen':pending=max(0,pending-1)
     emit({k:msg[k] for k in ('kind','text','audio','unit_index','input_id','metrics') if k in msg})
    elif kind=='response.done':
     pending=max(0,pending-1);emit(dict(kind='done',metrics=msg.get('metrics'),unit=msg.get('unit_index')))
    elif kind in ('session.closed','error','session.error'):raise RuntimeError(str(msg.get('reason') or msg.get('error') or kind)[:250])
 except Exception as e:
  with lock:
   if seq==epoch:release();emit(dict(kind='error',message=str(e)[:320] or 'Native session closed'))
def action(path,d):
 global owner,pending
 with lock:
  if path=='start':
   if owner and owner!=d['client']:raise ValueError('A different tab owns this session.')
   stop();owner=d['client'];meta.update(running=True,message='Opening local model…')
   threading.Thread(target=run,args=(epoch,d),daemon=True).start()
  elif owner is not None and owner!=d.get('client'):raise ValueError('Session belongs to another tab')
  elif path=='stop':stop()
  elif path=='events':
   result=[]
   while not events.empty() and len(result)<32:result.append(events.get_nowait())
   return result
  elif path=='unit':
   if not ws:raise ValueError('Start a session first')
   if pending>=5:raise ValueError('Processing fell behind. Stop and try audio only.')
   unit=dict(input_id=uuid.uuid4().hex)
   if 'text' in d:
    unit.update(messages=[dict(role='user',content=str(d['text'])[:4096])],streaming=True,generation=dict(max_new_tokens=256))
   else:
    if len(base64.b64decode(d['pcm'],validate=True))!=64000:raise ValueError('Expected 1 second of mono float32 audio')
    unit.update(audio_base64=d['pcm'],sample_rate=16000,video_frames=[d['image']] if d.get('image') else [],max_slice_nums=1)
   pending+=1;ws.send(json.dumps(dict(type='input.append',input=unit)))
  else:raise ValueError('Unknown command')
 return True
def status():return dict(meta,compiled=native.exists())
