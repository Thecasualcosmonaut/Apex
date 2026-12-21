"""Resolve telemetry identities only inside local GP Bikes setup locations."""
import os, threading, time
from pathlib import Path
from engine import filename,leaf,bike_key,bike,read_setup

def roots():
    docs=[Path.home()/'Documents']
    if os.name=='nt':
        try:
            import ctypes
            buf=ctypes.create_unicode_buffer(32768)
            if ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,buf)==0 and buf.value:
                docs.append(Path(buf.value))
        except (AttributeError,OSError):pass
    for name in ('OneDrive','OneDriveConsumer','OneDriveCommercial'):
        if os.getenv(name):docs.append(Path(os.environ[name])/'Documents')
    for doc in dict.fromkeys(docs):
        for game in ('GP Bikes','GPBikes'):
            base=doc/'PiBoSo'/game
            for name in ('profiles','setups'):
                yield base/name

def parts(s):
    return tuple(p.casefold() for p in s.replace(chr(92),'/').split('/') if p and p not in ('.','..'))

def lookup(identity,locations=None):
    setup,model,track=identity
    target=filename(setup)
    if not target or not bike_key(model):return None,'Waiting for setup and bike'
    matches={}
    hints=parts(setup)[:-1]
    for root in (roots() if locations is None else locations):
        for folder,dirs,files in os.walk(root,followlinks=False):
            dirs[:]=[d for d in dirs if not os.path.isjunction(os.path.join(folder,d))]
            for name in files:
                if not name.lower().endswith('.stp') or filename(name)!=target:continue
                p=Path(folder)/name
                try:
                    if p.is_symlink() or p.stat().st_size!=244:continue
                    data=read_setup(p)
                    if bike_key(bike(data))!=bike_key(model):continue
                    parents=parts(folder)
                    depth=0
                    for a,b in zip(reversed(hints),reversed(parents)):
                        if a!=b:break
                        depth+=1
                    rank=(depth,int(bool(track) and leaf(track).casefold() in parents))
                    matches[p.resolve()]=(rank,data)
                except (ValueError,OSError):continue
    if not matches:return None,'Setup file not found'
    top=max(v[0] for v in matches.values())
    choices=[(p,d) for p,(r,d) in matches.items() if r==top]
    if len(choices)!=1:return None,'Multiple matches'
    return choices[0],'Live'

class Finder:
    def __init__(self):
        self.locations=None
        self.job=None;self.key=None;self.result=None;self.next=0
    def search(self,identity):
        if identity!=self.key:
            self.key=identity;self.result=None;self.next=0
        now=time.monotonic()
        if now>=self.next and (not self.job or not self.job.is_alive()):
            def work():
                try:found=lookup(identity,self.locations)
                except (OSError,ValueError):found=(None,'Cannot read setup folder')
                if self.key==identity:
                    self.result=found
                    self.next=time.monotonic()+(30 if found[0] else 5)
            self.job=threading.Thread(target=work,daemon=True)
            self.job.start()
        return self.result or (None,'Locating file…')
