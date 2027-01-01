"""Standalone manual-source adapter. One child per mesh job."""
import subprocess,sys,json,os
from pathlib import Path
def files(paths):return [(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths]
class Components:
 key=None
 value=None
 def select(self,k):
  if self.key!=k:self.key=k;self.value=None
 def get(self,name,k,make):
  if self.value is None:self.value=make()
  return self.value
state=Components()
def serve(fn):
 fn(json.loads(sys.stdin.readline()))
class Worker:
 key=None
 proc=None
 def __init__(self,p):self.p=p
 def send(self,q,key,log):
  self.proc=subprocess.Popen([sys.executable,'-B','-u',str(self.p)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,encoding='utf8')
  self.proc.stdin.write(json.dumps(q)+'\n');self.proc.stdin.close()
  return self.proc
 def lines(self,p):
  yield from p.stdout
  if p.wait():raise RuntimeError('See worker log')
 def stop(self):
  if self.proc and self.proc.poll() is None:subprocess.run(['taskkill','/PID',str(self.proc.pid),'/T','/F'],capture_output=True)
