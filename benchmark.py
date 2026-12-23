"""Per-attempt timing and tire provenance. No raw sample storage."""
import re
from math import hypot
from statistics import median

# Pirelli garage chart supplied with the BSB bike. The order below is the wheel0/wheel1 order from the BSB23 package.
CHART=({'SCQ':105,'SC0':100,'SC1':95,'SC2':90,'RAIN':75,'INTERMEDIATE':85},
       {'SCQ':120,'SCX':115,'SC0':110,'SC1':105,'RAIN':75,'INTERMEDIATE':85})

ORDER=(('SCQ','SC0','SC1','SC2','RAIN','INTERMEDIATE'),
       ('SCQ','SCX','SC0','SC1','RAIN','INTERMEDIATE'))

def file_tires(data):
    import struct
    from engine import BMW_ID,bike_key,bike
    if not data:return None
    try:
        if bike_key(bike(data))!=bike_key(BMW_ID):return None
    except (ValueError,UnicodeError):return None
    # 160/164 are separate fields. Never edit compound or set indices.
    return tuple(wheel[n] if n<len(wheel) else '' for wheel,n in zip(ORDER,struct.unpack_from('<II',data,152)))

def saved_tires(rec):
    from engine import BMW_ID,bike_key
    if getattr(rec,'conflict','') or getattr(rec,'conflicting_bike',False):return None
    if bike_key(rec.model)!=bike_key(BMW_ID):return None
    return file_tires(getattr(rec,'base',None))

def tires(rec):
    name=getattr(rec,'live_name','') or (rec.path.name if getattr(rec,'path',None) else '')
    tokens=re.findall(r'(?<![A-Z0-9])(?:(FRONT|REAR|F|R)[ _=-]*)?(SC[O01XQ2]|RAIN|INTERMEDIATE)(?![A-Z0-9])',name.upper())
    labels=['','']
    for tag,code in tokens:
        if tag:labels[int(tag.startswith('R'))]=code.replace('SCO','SC0')
    if tokens==[('','SCX')]:labels[1]='SCX'
    if len(tokens)==2 and not any(labels):
        labels=[t.replace('SCO','SC0') for _,t in tokens]
    from engine import BMW_ID,bike_key
    if (getattr(rec,'base',None) and getattr(rec,'conflict','')) or getattr(rec,'conflicting_bike',False):
        labels=['','']
    else:
        labels=saved_tires(rec) or labels
    out=[]
    for i,(choice,temp) in enumerate(zip(getattr(rec,'compounds',['Auto']*2),getattr(rec,'targets',None) or [None]*2)):
        if temp:out.append(('Custom',temp));continue
        if choice=='Auto':
            choice=labels[i] if bike_key(rec.model)==bike_key(BMW_ID) else ''
        out.append((choice,CHART[i][choice]) if choice in CHART[i] else ('',None))
    return tuple(out)

def boundary(prev,f):
    if prev is None:return False
    if f.crash and f.run==prev.run:return False
    dt=f.time-prev.time
    return (prev.run!=f.run or dt<-.5 or
            (dt>=0 and (f.speed<3 or abs(f.speed-prev.speed)>3 or f.gear!=prev.gear) and hypot(f.x-prev.x,f.z-prev.z)>max(15,4+2*max(prev.speed,f.speed)*dt)) or
            (0<dt<=.15 and prev.speed>12 and f.speed<2) or dt>5)

def take(obs,f,dt):
    # Time from a rolling 1 km/h threshold. RPM is observed, never inferred LC setting.
    if f.speed<1/3.6 and f.gear==1 and f.request>.25 and f.rpm>1500:
        a=obs.launch
        if not a or a['moving']:a=obs.launch=dict(moving=False,spin=0.,lift=0.,second=0.,rpms=[])
        a['rpms']=(a['rpms']+[f.rpm])[-15:]
        a.update(at=f.time,prev=f.speed,x=f.x,z=f.z)
        return
    a=obs.launch
    if not a:return
    if not a['moving']:
        if f.time-a['at']>.5 or f.gear!=1:
            obs.launch=None;return
        if f.speed<1/3.6:return
        a['start']=a['at']+(f.time-a['at'])*(1/3.6-a['prev'])/(f.speed-a['prev'])
        a['rpm']=round(median(a.pop('rpms')))
        a['moving']=True
    elapsed=f.time-a['start']
    if elapsed>12 or f.speed<.2:
        obs.launch=None;return
    if f.speed>6 and f.request>.45 and f.rear_contact:
        slip=f.rear_speed>1.18*f.speed
        if f.gear==1:
            if slip:a['spin']+=dt
            if not f.front_contact:a['lift']+=dt
        if f.gear==2 and (slip or not f.front_contact):a['second']+=dt
    for speed,key in ((60,'t60'),(100,'t100')):
        if key not in a and a['prev']<speed/3.6<=f.speed:
            a[key]=elapsed-(f.time-a['at'])*(f.speed-speed/3.6)/(f.speed-a['prev'])
            if key=='t60':
                a['heading']=(f.vx/f.speed,f.vz/f.speed)
                a['spin60'],a['lift60']=a['spin'],a['lift']
                obs.starts.append(a)
            elif f.gear>=3:obs.launch=None
    if 't100' in a and f.gear>=3:obs.launch=None
    a.update(prev=f.speed,at=f.time)

def close(rec):
    s=rec.session
    s.finalize()
    for i in list(s.selected.active):s.selected.close(i)
    if not s.first:return
    from performance import audit
    laps=[l['time'] for l in audit(s) if not l['reason']]
    good=s.roads or (sum(s.distance.values()) and max(s.distance.values())>=.8*sum(s.distance.values()))
    starts=s.selected.samples.starts if good else []
    course=s.selected.course
    splits=[]
    if good and course.gates:
        s.ref=list(course.gates)
        for q in course.passes:
            splits.append((course.gates[q['id']],course.gates[q['end']],q['serial'],q['start'],
                           q['elapsed'],3.6*(q['v']+q['gain']),q['wheelspin']))
    if starts or splits or s.moving>=.5:
        rec.parts.append(dict(splits=splits,setup=rec.live_name,seconds=s.moving,events=len(s.selected.events),
            laps=len(laps),best=min(laps,default=None),starts=starts,track=rec.track,bike=rec.model,
            tires=tires(rec),weather=s.prev.weather,road=s.road))

def groups(parts):
    buckets=[]
    for part in parts:
        for a in part['starts']:
            key=(part['bike'],part['track'],part['weather'],part['road'],part['tires'],part['setup'],round(a['rpm']/250)*250)
            for k,rows in buckets:
                b=rows[0]
                if k==key and hypot(a['x']-b['x'],a['z']-b['z'])<10 and sum(u*v for u,v in zip(a['heading'],b['heading']))>.94:
                    rows.append(a);break
            else:buckets.append((key,[a]))
    return buckets

def lines(parts):
    if not parts:return []
    out=['#Launch benchmarks'] if any(p['starts'] for p in parts) else []
    if out:
        out+=['~Observed pre-launch RPM grouped to 250 rpm. Times start at 1 km/h. Compare similar starts.']
        for key,rows in groups(parts):
            times=[a['t60'] for a in rows]
            mid=median(times)
            full=[a['t100'] for a in rows if 't100' in a]
            out+= [f"*{key[-1]:,} rpm   ·   {len(times)} starts   ·   {key[-2] or 'Unnamed setup'}",
                   f"60 km/h   {mid:.3f} s median   ·   best {min(times):.3f} s   ·   "+(f"MAD {median(abs(t-mid) for t in times):.3f} s" if len(times)>=3 else 'Early sample')]
            if full:out.append(f"100 km/h   {median(full):.3f} s median   ·   {len(full)} completed")
            out.append(f"~First gear to 60   ·   slip {median(a['spin60'] for a in rows):.2f} s   ·   lift {median(a['lift60'] for a in rows):.2f} s median")
        out+=['#Individual starts']
        for n,a in enumerate((a for p in parts for a in p['starts']),1):
            out.append(f"{n:02}   ·   {a['rpm']:,} rpm   ·   60 in {a['t60']:.3f} s"+(f"   ·   100 in {a['t100']:.3f} s" if 't100' in a else ''))
    if len(parts)>1:
        out+=['#Separate rides','~Track, setup changes and Index use the latest ride with data.']
        for n,p in enumerate(parts,1):
            out.append(f"{n:02}   {p['setup'] or 'Ride'}   ·   {p['seconds']:.1f} s   ·   {p['events']} incidents   ·   {p['laps']} clean laps"+(f"   ·   best {p['best']:.3f} s" if p['best'] else ''))
    return out

def corner(parts,entry,exit_gate,highlight=None):
    """Use continuous directed crossings only. Never bridge two checkpoint runs."""
    groups={}
    if entry==exit_gate:return []
    for part in parts:
        key=tuple(part.get(k) for k in ('setup','tires','weather','bike','track','road'))
        chain=None
        for a,b,serial,t,elapsed,speed,spin in part.get('splits',()):
            if a==entry:
                chain=(a,serial,t,0.,0.)
                path=[]
            if not chain:continue
            prev,segment,end,duration,slip=chain
            if a!=prev or serial!=segment or abs(t-end)>.001 or elapsed<=0:
                chain=None
                continue
            path.append((a,b))
            duration+=elapsed
            slip+=spin
            if b==exit_gate:
                if highlight is not None:highlight.update(path)
                groups.setdefault(key,[]).append((duration,speed,slip))
                chain=None
            else:chain=(b,serial,t+elapsed,duration,slip)
    return [(key,len(rows),*map(median,zip(*rows))) for key,rows in groups.items()]
