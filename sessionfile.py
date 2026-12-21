"""Manual, portable analysis checkpoints. No executable objects or raw packet stream."""
import json,hashlib,os,tempfile,zlib
from pathlib import Path
from collections import deque
from engine import Recording,bike
from selector import Selector
from performance import Index

LIMIT=48*1024*1024
MAGIC=b'APEX-SESSION-1\n'
FIELDS='model track reported_setup live_name confirmed conflict conflicting_bike stopped cap reverse'.split()

def pack(x):
    if isinstance(x,bytes):return {'@b':x.hex()}
    if isinstance(x,dict):
        if all(isinstance(k,str) and not k.startswith('@') for k in x):
            return {k:pack(v) for k,v in x.items()}
        return {'@d':[[pack(k),pack(v)] for k,v in x.items()]}
    if isinstance(x,(tuple,set,frozenset)):
        return {'@t' if isinstance(x,tuple) else '@s':[pack(v) for v in x]}
    if isinstance(x,(list,deque)):return [pack(v) for v in x]
    return x
def unpack(d):
    if list(d)==['@b']:return bytes.fromhex(d['@b'])
    if list(d)==['@t']:return tuple(d['@t'])
    if list(d)==['@s']:return frozenset(d['@s'])
    if list(d)==['@d']:return dict(d['@d'])
    return d

def capture(rec,r,assessment,index,comparison,settings,position):
    # Drop section internals and file handles. Keep evidence for deferred matching.
    report={k:v for k,v in r.items() if k not in ('proposal','passes','gates')}
    return dict(run={k:getattr(rec,k) for k in FIELDS},report=report,assessment=assessment,
        setup=rec.base if not rec.conflict and not rec.conflicting_bike else None,
        index=vars(index),memory=vars(rec.net.memory),comparison=comparison,settings=settings,position=position)

def save(name,state):
    path=Path(name)
    if path.suffix.lower()!='.apex':raise ValueError('Use the .apex session extension.')
    raw=json.dumps(pack(state),allow_nan=False,separators=(',',':')).encode()
    if len(raw)>LIMIT:raise ValueError('Session exceeds 48 MB.')
    blob=MAGIC+hashlib.sha256(raw).digest()+zlib.compress(raw,3)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        try:
            f.write(blob);f.flush();os.fsync(f.fileno())
            f.close()
            os.replace(temp,path)
        finally:
            f.close()
            temp.unlink(missing_ok=True)
def load(name):
    path=Path(name)
    if path.suffix.lower()!='.apex' or path.stat().st_size>LIMIT+65536:raise ValueError('Select an Apex session.')
    blob=path.read_bytes()
    if not blob.startswith(MAGIC):raise ValueError('Unrecognized Apex session format.')
    cut=len(MAGIC)+32
    dec=zlib.decompressobj()
    raw=dec.decompress(blob[cut:],LIMIT+1)
    if not dec.eof or dec.unused_data or len(raw)>LIMIT or hashlib.sha256(raw).digest()!=blob[len(MAGIC):cut]:
        raise ValueError('Incomplete or corrupt session.')
    state=json.loads(raw,object_hook=unpack)
    net=Selector();idx=Index()
    for k in ('base','last','best'):setattr(idx,k,state['index'][k])
    for k in ('context','pending','votes','blocked','chart','history'):
        if k in state['memory']:setattr(net.memory,k,state['memory'][k])
    net.memory.blocked=set(net.memory.blocked)
    r=state['report'];m=state['run']
    rec=Recording({},None,m['cap'],r['limits'],model=net)
    for k in FIELDS:setattr(rec,k,m[k])
    rec.closed=True;rec.session=None
    if state['setup'] is not None:
        if bike(state['setup'])!=rec.model:raise ValueError('Stored bike and setup disagree.')
        rec.base=state['setup']
    r['proposal']=None
    if not isinstance(state['assessment'][0],str) or not isinstance(r['events'],list) or not isinstance(r['lines'],list):
        raise ValueError('Invalid session analysis.')
    return state,idx,rec
