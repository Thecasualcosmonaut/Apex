"""BSB23 v1.1. Garage display values are not file indices."""
import struct
from selector import dose
from adapt import refine
supported='BSB23_BMW_M1000RR_23'
# offset, max index, zero point, slope, units
schema={
'Front compression':(68,25,25,-1,'clicks'),
'Front rebound':(72,25,25,-1,'clicks'),
'Front preload':(76,18,0,1,'mm'),
'Front oil':(84,18,60,10,'mm'),
'Rear spring':(88,70,85,.5,'N/mm'),
'Rear low-speed compression':(92,19,19,-1,'clicks'),
'Rear high-speed compression':(96,19,4.75,-.25,'turns'),
'Rear rebound':(100,19,19,-1,'clicks'),
'Rear preload':(104,15,0,1,'mm'),
'Rear ride height':(108,20,-10,1,'mm'),
'Engine braking':(224,9,0,1,''),
'Steering damper':(212,20,20,-1,'clicks'),
'Front pressure':(168,60,2,.01,'bar'),
'Rear pressure':(172,70,1.2,.01,'bar'),
'Fuel':(176,21,1,1,'L'),
'Left spring':(60,6,10,.5,'N/mm'),
'Right spring':(64,6,10,.5,'N/mm'),
'Rake angle':(40,6,23,.5,'°'),
'Steer offset':(44,10,-5,1,'mm'),
'Fork offset':(48,10,20,1,'mm'),
'Fork height':(80,20,20,-1,'mm'),
'Swingarm length index':(56,20,0,1,''),
'Rod length':(112,10,135,1,'mm'),
'Launch RPM':(232,12,9000,500,'rpm'),
'Launch disable gear':(236,6,0,1,'')}
def raw(b,key):return struct.unpack_from('<I',b,schema[key][0])[0]
def value(name,k):
    off,hi,zero,scale,unit=schema[name]
    if k>hi:return 'outside profile'
    v=zero+k*scale
    return (f'{v:.2f}' if unit in ('bar','N/mm') else f'{v:g}')+(' '+unit if unit else '')
def tire_rows(data):
    from benchmark import file_tires,CHART
    names=file_tires(data)
    if names is None:return ['~No tire mapping for this setup.']
    rows=[]
    for i,(end,name) in enumerate(zip(('Front','Rear'),names)):
        pressure=value(end+' pressure',raw(data,end+' pressure'))
        target=f'{name}    ·    {CHART[i][name]} °C target' if name else 'Unknown compound'
        rows.append(f'{end}    {target}    ·    {pressure}')
    return rows

def overview(b,model):
    if model!=supported:return ['#'+model,'Manual trials only. No confirmed file layout for this bike.']
    out=['#BSB23   /   BMW M 1000 RR','~Selected file · values shown in garage units. A trial always starts from this file.']
    out+=['*Tires']+tire_rows(b)
    for title,keys in [('Fork',['Left spring','Right spring','Front compression','Front rebound','Front preload','Front oil']),('Shock',['Rear spring','Rear low-speed compression','Rear high-speed compression','Rear rebound','Rear preload']),('Controls',['Engine braking','Steering damper']),('General',['Fuel']),('Geometry  /  estimated from file layout',['Rake angle','Steer offset','Fork offset','Fork height','Rear ride height','Swingarm length index','Rod length']),('Launch control',['Launch RPM','Launch disable gear'])]:
        out.append('*'+title)
        for key in keys:out.append(key+'     '+value(key,raw(b,key)))
    out+=['~Compression and rebound count from closed. Fewer clicks or turns give more damping.','~Brake hardware, gear ratios and other unverified settings are preserved.']
    return out
# Directions describe physical changes. Negative click deltas increase damping.
trials={0:('Rear sprocket',-1),2:('Rear sprocket',-1),16:('Rear high-speed compression',-1),1:('Engine braking',-1),4:('Front oil',1),5:('Rear low-speed compression',1),
6:('Front rebound',-1),7:('Rear rebound',-1),8:('Front rebound',1),9:('Rear rebound',1),
11:('Front compression',1),22:('Front compression',-1),23:('Rear high-speed compression',-1),
24:('Front oil',-1),25:('Rear sprocket',-1),26:('Rear sprocket',1),
17:('Front preload',1),28:('Steering damper',1),29:('Rear high-speed compression',1),
30:('Rear preload',1)}
def bike_model(model):return model.casefold().removesuffix('.pkz')
def recommend(base,model,reverse,net,findings,cap,catalog=None):
    bmw=bike_model(model)==supported.casefold() and bool(base)
    candidates=[];options={}
    for f in findings:
        i=f['issue']
        if i not in trials or i in net.memory.blocked:continue
        weight=net.memory.votes.get(i,0)
        if weight:
            f['score']*=1+.2*weight
            f['past']=weight
            if weight<0:
                f['auto']=False
                f['confidence']='Low'
                f['size']=1
        name,direction=trials[i];amount=dose(f)
        variant=None
        if f.get('pair'):
            direction=1 if i==17 else -1
            amount=1
            text=f"Front springs   {direction:+d} step each"
            if bike_model(model)==supported.casefold():
                text+=f"   ·   {direction*.5:+g} N/mm per leg"
            if bmw:
                starts=[raw(base,key) for key in ('Left spring','Right spring')]
                if any(not 0<=x<=6 or not 0<=x+direction<=6 for x in starts):continue
                text+='   ·   L / R  '+ ' / '.join(f'{10+(x+direction)*.5:g}' for x in starts)
                if f.get('auto',True):
                    data=bytearray(base)
                    struct.pack_into('<II',data,60,*(x+direction for x in starts))
                    variant=bytes(data)
        elif bmw and name in schema:
            off,limit,zero,scale,unit=schema[name]
            start=raw(base,name)
            if start>limit:continue
            if i==1:
                if f.get('eb') is not None and f['eb']!=start:
                    if 0<=f['eb']<limit:
                        start=f['eb'];f['auto']=False
                    else:continue
                direction=1
            if reverse and 'rebound' in name:direction=-direction
            end=max(0,min(limit,start+direction*amount))
            if end==start:continue
            if f.get('auto',True):
                data=bytearray(base);struct.pack_into('<I',data,off,end);variant=bytes(data)
            steps=(end-start)*(-1 if scale<0 else 1)
            word='click' if unit=='clicks' else 'step'
            text=f"{name}   {steps:+d} {word}{'s' if abs(steps)>1 else ''}   ·   {value(name,start)} → {value(name,end)}"
        elif name=='Rear sprocket':text=f'Rear sprocket   {direction*amount:+d} '+('tooth' if amount==1 else 'teeth')
        else:
            if bike_model(model)==supported.casefold() and name in schema:
                _,limit,zero,scale,unit=schema[name]
                delta=amount*direction*(-1 if scale<0 or i==1 else 1)
                word='click' if unit=='clicks' else 'step'
                text=f"{name}   {delta:+d} {word}{'s' if amount!=1 else ''}"
                if unit in ('mm','turns'):text+=f'   ({abs(scale)*delta:+g} {unit})'
            else:
                what='fork end-stroke support' if i in (4,24) else name.lower()
                damping='compression' in what or 'rebound' in what or i==28
                if damping:what+=' damping'
                word='click' if damping and 'high-speed' not in name else 'step'
                text=('Increase ' if direction>0 else 'Reduce ')+what+f" by {amount} {word}"+('s' if amount!=1 else '')
        f['writable']=variant is not None
        options[id(f)]=(f,text,variant)
        candidates.append(f)
    if catalog is not None:
        for row in options.values():
            f=row[0]
            key='Front springs' if f.get('pair') else trials[f['issue']][0]
            if key not in catalog or catalog[key][0]['score']<f['score']:catalog[key]=row
    ranked=net.choose(candidates,trials,min(6,cap))
    return [options[id(f)] for f in ranked]

def evidence(report,scope=None):
    def enabled(i):
        if scope is None:return True
        return scope.get(trials[i][0],0)>0 or (i in (17,24) and scope.get('Front springs',0)>0)
    """Keep measured timing results first. Add independent symptoms without inventing a time cost."""
    timed=[f for f in report['findings'] if f['score']>0 and f['confounded']<=.5 and f['issue'] in trials and enabled(f['issue'])]
    verified=[]
    for f in timed:
        i=f['issue']
        found=[e for e in report['events'] if e['index']==i and e['phase']==f['phase'] and e.get('pass_start') in f['matched_starts']]
        if i==16 and not all(e.get('shock_impact') for e in found):continue
        if i==2 and any(e['duration']<.30 for e in found):continue
        metric=measure(i,found)
        if metric:
            candidate=dict(f,metric=metric,event_ids={e['start'] for e in found})
            refine(candidate,found,report['episodes'])
            verified.append(candidate)
    timed=verified
    measured={f['issue'] for f in timed}
    groups={}
    for e in report['events']:
        i=e['index']
        if i not in trials or not enabled(i) or i in measured or e['shift'] or e['swap']:continue
        if e['bump'] and i not in (6,7,16,22,23,29):continue
        if i==1 and not e['calibrated']:continue
        if i==16 and not e.get('shock_impact'):continue
        if i in (0,2) and (e['duration']<.3 or e['gear']>3):continue
        bucket=groups.setdefault(i,[])
        if bucket and e['start']-bucket[-1]['end']<1.0:continue
        bucket.append(e)
    candidates=[]
    for i,events in groups.items():
        peak=max(events,key=lambda e:e['duration'])
        n=len(events)
        dt=sum(e['duration'] for e in events)
        metric=measure(i,events)
        if not metric:continue
        candidates.append(dict(metric=metric,event_ids={e['start'] for e in events},issue=i,phase=peak['phase'],gate=peak.get('gate'),affected=n,
            confounded=0,score=.001,incident=True,duration=dt,
            eb=report.get('live_eb'),example=peak.get('when',''),auto=n>=2 and i not in (0,2,16)))
        refine(candidates[-1],events,report['episodes'])
    # An unresolved mix of opposite symptoms is not a direction.
    selected=[]
    for f in timed+candidates:
        name,direction=trials[f['issue']]
        rivals=[c for c in timed+candidates if trials[c['issue']]==(name,-direction)]
        if rivals and (f.get('incident') or any(not c.get('incident') for c in rivals)):continue
        selected.append(f)
    issues={x['index'] for x in report['events']}
    from insights import locate
    for f in selected:
        i=f['issue']
        repeats=f.get('similar',0)>=3
        if repeats and ((i==17 and 24 not in issues) or (i==24 and not issues.intersection({4,17}))):
            f['pair']=True
            f['size']=1
        name='Front springs' if f.get('pair') else trials[i][0]
        if scope is not None and not scope.get(name,0):continue
        locate(f,report)
        if f.get('input_note'):
            f.update(auto=False,confidence='Low',size=1)
        if i in (17,24,30):
            sag=report.get('balance',{}).get('sag_delta',[None,None])[int(i==30)]
            # More rate or preload usually reduces sag. Avoid compounding measured drift.
            if sag is not None and ((i in (17,30) and sag<=-2) or (f.get('pair') and i==24 and sag>=2)):
                f['auto']=False
                f['sag_warning']=True
    return [f for f in selected if scope is None or scope.get('Front springs' if f.get('pair') else trials[f['issue']][0],0)]

def measure(i,events):
    from statistics import median
    if not events:return ''
    n=len(events)
    peak=median(e['peak'] for e in events)
    dur=median(e['duration'] for e in events)
    kind='Median peak' if n>1 else 'Peak'
    if i in (4,5):
        limit=events[0]['limit']
        if limit is None:return ''
        return f"{'Median minimum' if n>1 else 'Minimum'} {'fork' if i==4 else 'shock'} length {limit-peak:.1f} mm   /   limit {limit:g} mm"
    if i==2:return f"{'Median' if n>1 else 'Measured'} front lift {dur:.2f} s   /   trigger 0.30 s"
    rules={
      0:('rear slip','%','11.5%'),1:('rear speed deficit','%','10%'),
      6:('fork recovery loss',' mm','6 mm over 3 dips'),7:('shock recovery loss',' mm','3 mm over 3 dips'),
      8:('fork swing minimum',' mm','7.8 mm over 3 swings'),9:('shock swing minimum',' mm','3.9 mm over 3 swings'),
      11:('fork compression speed',' mm/s','130 mm/s'),16:('rear slip after impact','%','11.5%'),
      17:('fork dive',' mm','55 mm'),22:('fork impact speed',' mm/s','95 mm/s'),
      23:('shock impact speed',' mm/s','65 mm/s'),24:('unused fork travel',' mm','30 mm'),
      25:('engine speed',' rpm','98.5% of limiter'),26:('engine speed',' rpm','60–82% of shift RPM'),
      28:('steering deflection','°','±0.7° with 4 reversals in 0.55 s'),
      29:('shock compression at limit',' mm/s','80 mm/s'),30:('rear squat',' mm','20 mm')}
    if i not in rules:return ''
    name,unit,threshold=rules[i]
    if i in (17,30) and events and all('trigger' in e for e in events):
        threshold=f"{median(e['trigger'] for e in events):.1f} mm"
    if i in (8,9):kind='Median' if n>1 else 'Measured'
    return f'{kind} {name} {peak:.2f}{unit}   /   trigger {threshold}'
