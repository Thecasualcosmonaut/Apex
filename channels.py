"""GP Bikes version 12. Only current values and per-surface vote totals."""
from math import atan2,degrees
from collections import defaultdict
import struct
meta={
 b'evnt': ('<100s100s100s4i7f100s100s100sfi','Rider|Bike ID|Bike|Gears|Maximum RPM|Limiter RPM|Shift RPM|Optimal °C|Low alarm °C|High alarm °C|Capacity L|Fork travel m|Shock travel m|Steering lock °|Category|Track ID|Track|Length m|Event (1 testing, 2 race)'),
 b'sesn': ('<iiff100s','Session code|Weather (0 sunny, 1 cloudy, 2 rain)|Air °C|Track °C|Setup file'),
 b'lap ': ('<4i','Lap|Invalid flag|Lap ms|Best flag'),
 b'splt': ('<4i','Timing type|Split|Time ms|Gap to best ms (− faster, + slower)')}
def unpack(key,payload):
    fmt,names=meta[key]
    return dict(zip(names.split('|'),struct.unpack(fmt,payload),strict=True))
def wrap(x):return (x+180)%360-180
class Sense:
    def __init__(self):
        self.count=defaultdict(lambda:[0.,0.])
    def vote(self,key,value,reference,dt):
        self.count[key][int(value*reference>0)]+=dt
    def update(self,f,o,dt):
        if o is None or not .001<=dt<=.15 or f.speed<15:return
        if f.front_contact and f.rear_contact:
            h=degrees(atan2(f.vx,f.vz))
            turn=wrap(h-degrees(atan2(o.vx,o.vz)))/dt
            if abs(f.lean)>15 and 4<abs(turn)<85 and abs(f.rollrate)<15:
                for key in ('lean','leanrel','rider'):
                    value=getattr(f,key)
                    if abs(value)>(.15 if key=='rider' else 10):self.vote(key,value,turn,dt)
            if abs(wrap(h-f.yaw))<6 and abs(wrap(h+f.yaw))>25:self.vote('yaw',1,1,dt)
            elif abs(wrap(h+f.yaw))<6 and abs(wrap(h-f.yaw))>25:self.vote('yaw',1,-1,dt)
            if abs(f.vy/f.speed)>.065 and abs(f.lean)<10 and abs(f.pitch)>2 and abs(f.pitchrate)<5:
                self.vote('pitch',f.pitch,f.vy,dt)
        elif abs(f.pitchrel)>3 and abs(f.lean)<15:
            self.vote('pitchrel',f.pitchrel,1 if f.rear_contact else -1,dt)
        for key,rate in [('lean','rollrate'),('pitch','pitchrate'),('yaw','yawrate')]:
            delta=wrap(getattr(f,key)-getattr(o,key))/dt
            if abs(delta)>5 and abs(getattr(f,rate))>4 and (key=='lean' or abs(f.lean)<15):
                self.vote(rate,getattr(f,rate),delta,dt)
    def signs(self):
        result={}
        for k,(a,b) in self.count.items():
            if a+b>=.75 and max(a,b)>=.88*(a+b):result[k]=1 if b>a else -1
        for key,rate in [('lean','rollrate'),('pitch','pitchrate'),('yaw','yawrate')]:
            if rate in result:
                if key in result:result[rate]*=result[key]
                else:del result[rate]
        return result
def fmt(v):
    if v is None:return '—'
    if isinstance(v,bytes):v=v.split(b'\0')[0].decode('cp1252','replace')
    if isinstance(v,float):return f'{v:.5g}'
    return str(v).replace('\n',' ').replace('\r',' ') or '—'
def view(f,proxy,signs):
    out=['#Live channels   /   GP Bikes v12','~Estimates use eligible riding only. A dash means no current value.']
    def group(title,fields,note=''):
        out.append('*'+title+('    /    '+note if note else ''))
        out.append('     ·     '.join(label+'  '+fmt(getattr(f,key,None)) for key,label in fields))
    group('Telemetry',[('time','Time s'),('run','Run'),('pos','Track position')],'−1 position unavailable')
    group('Engine',[('rpm','RPM'),('gear','Gear'),('fuel','Fuel L'),('speedo','Dash m/s')],'0 neutral')
    group('Temperatures',[('engine_temp','Engine'),('water','Water')],'°C')
    group('Controls',[('request','Requested'),('throttle','Delivered'),('clutch','Clutch')],'0–1, clutch 0 engaged')
    group('Brake input',[('front_brake','Front'),('rear_brake','Rear')],'0 released → 1 full')
    group('Pressure',[('front_pressure','Front'),('rear_pressure','Rear')],'kPa')
    group('Steering',[('steer','Angle °'),('torque','Torque Nm')],'angle − right, + left • torque sign unverified')
    for title,keys,unit in [('Position','x y z','world m'),('Velocity','vx vy vz','world m/s'),('Acceleration','ax ay az','chassis G')]:
        group(title,list(zip(keys.split(),'XYZ')),unit+' • + right / up / forward, − opposite')
    out.append('*Chassis rotation matrix    /    signed axis projections')
    for i in range(3):out.append('Row '+str(i+1)+'     '+'     '.join(fmt(x) for x in (f.rot[i*3:i*3+3] if f else [None]*3)))
    out.append('*Orientation    /    degrees, rates in °/s, rider −1 to +1')
    for key,label in [('lean','Roll'),('leanrel','Ground roll'),('rollrate','Roll rate'),('rider','Rider lean'),('yaw','Yaw'),('yawrate','Yaw rate'),('pitch','Pitch'),('pitchrel','Ground pitch'),('pitchrate','Pitch rate')]:
        dirs=['nose up','nose down'] if key.startswith('pitch') else ['right','left']
        if signs.get(key)==-1:dirs.reverse()
        note='estimated + '+dirs[0]+' / − '+dirs[1] if key in signs else ('expected + right / − left' if key in ('lean','yaw') else 'direction unresolved')
        out.append(label+'    '+fmt(getattr(f,key,None))+'     ·     '+note)
    group('Length',[('fork_mm','Fork'),('shock_mm','Shock')],'mm • longer = extended')
    group('Shaft speed',[('fv','Fork'),('rv','Shock')],'mm/s • − compression, + extension')
    group('Wheel speed',[('front_speed','Front'),('rear_speed','Rear')],'m/s • + forward, − reverse')
    group('Material IDs',[('front_contact','Front'),('rear_contact','Rear')],'0 no contact')
    for end in ('front','rear'):group(end.title()+' tread',[(end+'_'+k,k.title()) for k in ('left','mid','right')],'°C')
    group('Status',[('crash','Detached'),('pit','Pit limiter')],'1 active')
    group('ECU',[('mode','Mode'),('mapping','Map'),('tc','TC'),('eb','EB'),('aw','AW')],'settings • BMW EB 0 strongest')
    group('ECU activity',[('ecu','Bit mask')],'1 TC / 2 EB / 4 AW')
    out.append('#Native feed   /   '+proxy.state)
    for key,title in zip(meta,['Event','Session','Lap','Split']):
        out.append('*'+title)
        values=proxy.values.get(key,{})
        out.extend(k+'    '+fmt(v) for k,v in values.items())
        if not values:out.append('~No packet available')
    return out
