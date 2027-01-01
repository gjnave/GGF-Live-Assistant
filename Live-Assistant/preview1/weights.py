import hashlib,json,os,sys,time,shutil,urllib.request,threading
from pathlib import Path
G=2**30
def store(root):
 pointer=root/'read-only-models.txt'
 return Path(pointer.read_text('utf8').strip()).resolve(strict=True) if pointer.exists() else root/'models'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(4*2**20),b''):h.update(block)
 return h.hexdigest()
def items(root,group):
 return [v for v in json.loads((root/'manifest.json').read_text()) if v['group']==group or (group=='pixal' and v['file'].startswith(('vae/','background_removal/')))]
def fetch(root,group,progress=print,cancel=None,floor=20):
 rows=items(root,group)
 def left(v):
  p=store(root)/v['file']
  return v['size']-(p.stat().st_size if p.exists() else 0)
 if not rows:raise ValueError('Unknown model group')
 free=shutil.disk_usage(root).free
 remain=sum(max(0,left(v)) for v in rows)
 if remain and (root/'read-only-models.txt').exists():raise ValueError('External models are read-only. Complete this set at its original location.')
 progress(f'{free/G:.2f} GiB free · {remain/G:.2f} GiB remaining')
 if remain and free<remain+floor*G:raise RuntimeError(f'Insufficient space to preserve {floor} GiB. Download paused.')
 for v in rows:
  p=store(root)/v['file']
  if not p.parent.exists():p.parent.mkdir(exist_ok=True,parents=True)
  if left(v)<0:raise ValueError('Unexpected existing file '+str(p))
  marker=p.with_suffix(p.suffix+'.source')
  if left(v) and p.exists() and (not marker.exists() or marker.read_text()!=v['sha256']):raise ValueError('Unrecognized partial file '+str(p))
  if not marker.exists() and not p.exists():marker.write_text(v['sha256'])
  for attempt in range(5):
   if not left(v):break
   start=v['size']-left(v)
   url=f"https://huggingface.co/{v['repo']}/resolve/{v['revision']}/{v['file']}"
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={'Range':f'bytes={start}-'} if start else {}),timeout=90) as resp:
     if start and (resp.status!=206 or not resp.headers.get('Content-Range','').startswith(f'bytes {start}-')):raise ValueError('Server refused resume')
     with p.open('ab' if p.exists() else 'xb') as f:
      last=0
      while True:
       if cancel and cancel.is_set():raise ValueError('Download paused')
       buf=resp.read(4*2**20)
       if not buf:break
       if f.tell()+len(buf)>v['size']:raise ValueError('Unexpected file size')
       if time.monotonic()-last>1:
        if shutil.disk_usage(root).free<floor*G+16*2**20:raise ValueError('Free space guard paused download')
        last=time.monotonic();progress(f"{p.name} · {f.tell()*100/v['size']:.1f}%")
       f.write(buf)
    if left(v):raise IOError('Short transfer')
   except OSError:
    if attempt==4:raise
    time.sleep(2+attempt)
  progress('Checking SHA-256 · '+p.name)
  if left(v) or digest(p)!=v['sha256']:raise ValueError('Checksum mismatch. Preserved file for review at '+str(p))
  progress('Verified '+p.name)
