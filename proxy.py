from pathlib import Path
from datetime import datetime
import re,os,tempfile,struct,time

def config(location):
    p=Path(location)
    root=p.parent if p.is_file() else p
    if root.name.lower()=='plugins':root=root.parent
    if root.name.lower()=='gpbikes' and (root.parent/'plugins'/'proxy_udp64.dlo').is_file() and not (root/'plugins'/'proxy_udp64.dlo').is_file():root=root.parent
    plugin=root/'plugins'/'proxy_udp64.dlo'
    if not plugin.is_file():raise ValueError('Choose the GP Bikes folder containing plugins/proxy_udp64.dlo.')
    ini=root/'proxy_udp.ini'
    if not ini.is_file():ini=root/'gpbikes'/'proxy_udp.ini'
    raw=ini.read_bytes()
    if not re.search(rb'(?im)^\[params\]\s*$',raw):raise ValueError('Missing [params] section.')
    new=raw
    for key,value in [(b'enable',b'1'),(b'ip',b'127.0.0.1:3001')]:
        pattern=rb'(?im)^([ \t]*'+key+rb'[ \t]*=[ \t]*)[^;#\s]+'
        new,n=re.subn(pattern,lambda m:m[1]+value,new)
        if n!=1:raise ValueError('Unrecognized proxy_udp.ini. No changes made.')
    line_end=b'\r\n' if b'\r\n' in raw else b'\n'
    if not re.search(rb'(?im)^[ \t]*info[ \t]*=',new):
        new=re.sub(rb'(?im)^\[params\]',lambda m:m[0]+line_end+b'info = 1',new,count=1)
    else:
        new=re.sub(rb'(?im)^([ \t]*info[ \t]*=[ \t]*)[^;#\s]+',lambda m:m[1]+b'1',new)
    return plugin,ini,raw,new

def apply(ini,raw,new):
    if raw==new:return None
    if ini.read_bytes()!=raw:raise ValueError('The INI changed. Select the folder again.')
    backup=ini.with_suffix('.ini.'+datetime.now().strftime('%Y%m%d%H%M%S%f')+'.bak')
    with backup.open('xb') as f:f.write(raw)
    with tempfile.NamedTemporaryFile(dir=ini.parent,delete=False) as tmp:
        tmp.write(new)
    try:os.replace(tmp.name,ini)
    finally:Path(tmp.name).unlink(missing_ok=True)
    return backup

# GP Bikes UDP Proxy, https://forum.piboso.com/index.php?topic=6063.0
# https://www.gp-bikes.com/downloads/gpb_proxy.c (data version 12)
from engine import HEADER
import channels
class Proxy:
    def __init__(self):
        self.run=1
        self.bike=self.track=self.setup=b''
        self.ms=None
        self.lap=None
        self.split_state=None
        self.first_ms=None
        self.state='Waiting for proxy_udp64.dlo'
        self.values={}
        self.last_meta={}
        self.metadata=(None,None,None)
    def parse(self,p):
        # None = unknown, empty bytes = known status/metadata, else internal frame.
        if p[:4]==b'lap\0' and len(p) in (20,21):
            p=b'lap \0'+p[-16:]
        if len(p)<5 or p[4]!=0:return None
        key=p[:4]
        payload=p[5:]
        if key in channels.meta and len(payload)==struct.calcsize(channels.meta[key][0]):
            self.values[key]=channels.unpack(key,payload)
        if key==b'evnt' and len(payload)==652:
            self.metadata=(tuple(x*1000 for x in struct.unpack_from('<ff',payload,332)),*self.metadata[1:])
            self.bike=payload[100:200].split(b'\0')[0]
            self.track=payload[444:544].split(b'\0')[0]
            self.last_meta[key]=time.monotonic()
            return b''
        if key==b'sesn' and len(payload)==116:
            self.metadata=(self.metadata[0],struct.unpack_from('<i',payload,4)[0],struct.unpack_from('<f',payload,12)[0])
            self.setup=payload[16:116].split(b'\0')[0]
            self.last_meta[key]=time.monotonic()
            return b''
        if key==b'splt' and len(payload)==16:
            state=struct.unpack_from('<i',payload)[0]
            prior,self.split_state=self.split_state,state
            if prior==1 and state==0 and self.ms is not None:return struct.pack('<4sI',b'FIN1',self.run)
            return b''
        if key==b'lap ' and len(payload)==16:
            num,invalid,ms,best=struct.unpack('<4i',payload)
            if self.ms is None or ms<=0:return b''
            identity=(num,ms)
            if identity==self.lap:return b''
            first=self.lap is None
            self.lap=identity
            # The proxy repeats its most recent result. Ignore a cached lap at connection.
            if first and self.ms-self.first_ms+500<ms:return b''
            return struct.pack('<4sI',b'LAP1',self.run)+payload
        if key!=b'data' or len(payload)<8:return None
        state,ms=struct.unpack_from('<ii',payload)
        if state==0:
            if self.ms is not None:self.__init_for_next()
            self.state='GP Bikes running • off track'
            return b''
        if state==1:
            self.state='GP Bikes paused'
            return b''
        if state!=2 or ms<0 or len(payload) not in (263,264):return None
        if self.ms is not None and ms+500<self.ms:self.__init_for_next()
        self.ms=ms
        if self.first_ms is None:self.first_ms=ms
        body=payload[8:]
        if len(body)==255:body=body[:235]+b'\0'+body[235:]
        now=time.monotonic()
        event=now-self.last_meta.get(b'evnt',-100)<4
        session=now-self.last_meta.get(b'sesn',-100)<4
        self.state='On track' if event and session else 'Waiting for event/session • check info = 1'
        return HEADER.pack(b'GPB1',self.run,ms/1000,-1,self.setup if session else b'',
                           self.bike if event else b'',self.track if event else b'')+body
    def __init_for_next(self):
        self.run+=1
        self.ms=self.lap=None
        self.split_state=None
        self.first_ms=None
        self.values.clear()
        self.last_meta.clear()
        self.metadata=(None,None,None)
