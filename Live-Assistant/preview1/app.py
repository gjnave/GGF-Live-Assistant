import os,sys,threading,webbrowser,time,traceback,json,mimetypes,shutil,subprocess,secrets,urllib.parse,contextlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from weights import fetch,items,store
here=Path(__file__).resolve().parent
base=here.parent.parent
live=(here/'live.py').exists()
for key in ['TEMP','TMP','HF_HOME','TORCH_HOME','NUMBA_CACHE_DIR','CUDA_CACHE_PATH','MPLCONFIGDIR','TRITON_CACHE_DIR','TORCHINDUCTOR_CACHE_DIR']:
 folder=base/'runtime'/key;folder.mkdir(parents=True,exist_ok=True);os.environ[key]=str(folder)
os.environ.update(HF_HUB_DISABLE_TELEMETRY='1',TRANSFORMERS_OFFLINE='1',HF_HUB_OFFLINE='1',DO_NOT_TRACK='1',NO_PROXY='127.0.0.1,localhost',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
if live:import live as engine
else:import studio as engine
lock=threading.Lock()
token=secrets.token_hex(24)
cancel=threading.Event()
dl=dict(busy=False,message='')
stats={}
last=time.monotonic()
def hardware():
 import psutil
 while True:
  try:
   info=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total,utilization.gpu','--format=csv,noheader,nounits'],creationflags=subprocess.CREATE_NO_WINDOW,timeout=5).decode().strip().split(', ')
   stats.update(gpu=info[0],used=int(info[1]),total=int(info[2]),util=int(info[3]))
  except Exception:stats.update(gpu='GPU unavailable')
  stats.update(ram=round(psutil.virtual_memory().available/2**30,1),free=round(shutil.disk_usage(base).free/2**30,2))
  time.sleep(1)
def download(g):
 try:fetch(base,g,lambda s:dl.update(message=s),cancel);dl.update(message='All files verified')
 except Exception as e:dl.update(message=str(e))
 finally:dl.update(busy=False)
def ready(g):
 for v in items(base,g):
  p=store(base)/v['file']
  if not p.exists() or p.stat().st_size!=v['size']:return False
 return True
def route(path,d):
 global last
 if path=='status':
  last=time.monotonic()
  return dict(stats=stats,download=dl,ready=ready('base'),pixal=not live and ready('pixal'),**engine.status())
 if path=='download':
  with lock:
   if dl['busy'] or engine.status()['running']:raise ValueError('Stop the current task first')
   cancel.clear();dl.update(busy=True,message='Checking storage')
   threading.Thread(target=download,args=(d['group'],),daemon=True).start()
 elif path=='pause':cancel.set()
 elif path in ('release','quit'):
  engine.release()
  if path=='quit':
   cancel.set();threading.Thread(target=app.shutdown,daemon=True).start()
 elif dl['busy'] and path not in ('events','stop'):raise ValueError('Finish or pause downloads first')
 else:return engine.action(path,d)
 return True
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def respond(self,body,typ='application/json',code=200):
  if not isinstance(body,bytes):body=json.dumps(body).encode()
  self.send_response(code)
  self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)))
  self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
  self.send_header('X-Content-Type-Options','nosniff')
  self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'")
  self.end_headers();self.wfile.write(body)
 def process(self,post=False):
  try:
   if self.headers.get('Host')!=host or self.headers.get('Origin',origin)!=origin:return self.respond({},code=403)
   path=self.path.split('?',1)[0][1:]
   if post:
    if self.headers.get('X-GGF')!=token:return self.respond({},code=403)
    n=int(self.headers['Content-Length'])
    if n>96000000:raise ValueError('Upload too large')
    data=json.loads(self.rfile.read(n));return self.respond(route(path,data))
   if path=='':return self.respond((here/'index.html').read_bytes().replace(b'API_TOKEN',token.encode()),'text/html; charset=utf-8')
   if path=='favicon.ico':path='brain.png'
   if path in ('ui.js','ui.css','brain.png','viewer.js','mic.js'):p=here/path
   elif not live and path.startswith('media/') and self.path.endswith('?'+token):p=engine.media(path)
   else:return self.respond({},code=404)
   self.respond(p.read_bytes(),'text/javascript' if p.suffix=='.js' else mimetypes.guess_type(p)[0] or 'application/octet-stream')
  except (ConnectionError,BrokenPipeError):pass
  except Exception as e:self.respond(dict(error=str(e)),code=400)
 def do_GET(self):self.process()
 def do_POST(self):self.process(True)
def watch():
 while True:
  time.sleep(3)
  if time.monotonic()-last>45 and not dl['busy'] and not engine.status()['running']:
   app.shutdown();return
  if live and time.monotonic()-last>15:engine.release()
if __name__=='__main__':
 port=18755 if live else 18756
 host=f'127.0.0.1:{port}';origin='http://'+host
 ThreadingHTTPServer.allow_reuse_address=False
 app=ThreadingHTTPServer(('127.0.0.1',port),Handler)
 for f in (hardware,watch):threading.Thread(target=f,daemon=True).start()
 print(origin,flush=True)
 if '--headless' not in sys.argv:webbrowser.open(origin)
 try:app.serve_forever()
 except KeyboardInterrupt:pass
 finally:cancel.set();engine.release();app.server_close()
