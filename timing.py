"""Lap timing from the live centerline wrap or native finish message."""
from math import hypot
from bisect import bisect_right
def stamp(s):
    m,ms=divmod(round(abs(s)*1000),60000)
    return f'{m:02d}:{ms/1000:06.3f}'
class Timing:
    def __init__(self):
        self.marks=[]
        self.seen=set()
        self.ids=set()
        self.dist=0.
        self.segment=0
        self.start=None
        self.reset_quality()
    def reset_quality(self):
        self.ids=set()
        self.surface_seconds={}
        self.gap=self.missing=0
        self.pit=self.jump=False
    def tick(self,f,old):
        self.ids.update({f.front_contact,f.rear_contact}-{0})
        if not old:
            self.start=dict(time=f.time,fuel=f.fuel,weather=f.weather,temp=f.track_temp,pos=f.pos)
            self.pit=bool(f.pit)
            return
        dt=f.time-old.time
        d=hypot(f.x-old.x,f.z-old.z)
        self.pit |= bool(f.pit)
        self.gap=max(self.gap,dt)
        if dt>.15:self.missing+=dt
        ids=frozenset((old.front_contact,old.rear_contact))-{0}
        if ids and dt<=.5:self.surface_seconds[ids]=self.surface_seconds.get(ids,0)+dt
        jump=d>max(12,3*dt*max(f.speed,old.speed))
        self.jump |= jump
        if dt>.5 or jump or f.crash or f.pit:
            self.segment+=1
            return
        self.dist+=d
        if .9<old.pos<=1 and 0<=f.pos<.1 and f.speed>4:
            span=1-old.pos+f.pos
            ratio=(1-old.pos)/span if span else .5
            self.mark(f.time-(1-ratio)*dt,(old.x+ratio*(f.x-old.x),old.z+ratio*(f.z-old.z)),f,self.dist-(1-ratio)*d,True)
    def mark(self,t,pt,f,d,wrap=False):
        if self.marks and t-self.marks[-1]['time']<5:return
        self.marks.append(dict(time=t,pt=pt,dist=d,seg=self.segment,number=self.marks[-1]['number']+1 if self.marks else 1,vector=(f.vx,f.vz),duration=0,wrap=wrap,fuel=f.fuel,weather=f.weather,temp=f.track_temp,ids=self.ids,
            surfaces=self.surface_seconds,pit=self.pit,jump=self.jump,gap=self.gap,missing=self.missing))
        self.reset_quality()
    def finish(self,f,num,ms,invalid=False):
        if not f or (num,ms) in self.seen:return
        self.seen.add((num,ms))
        if f.crash or f.pit or f.speed<4 or ms>1000*(f.time+1):return
        self.mark(f.time,(f.x,f.z),f,self.dist)
        if self.marks and abs(self.marks[-1]['time']-f.time)<2:
            m=self.marks[-1]
            m["invalid"]=bool(invalid)
            m['official']=True
            m['lap_number']=num
            if num>=1:
                m["number"]=num+1
                if len(self.marks)>1 and abs(m["time"]-self.marks[-2]["time"]-ms/1000)<1:self.marks[-2]["number"]=num
            m['duration']=ms/1000 if 10000<=ms<3600000 else 0
    def locate(self,events):
        times=[m['time'] for m in self.marks]
        for e in events:
            t=e['start']
            i=bisect_right(times,t)-1
            e['where']=''
            if i>=0:
                m=self.marks[i]
                elapsed=t-m['time']
                e['when']=f"L{m['number']}  "+stamp(elapsed)
                if m['seg']==e['seg']:
                    e['where']=f"~{max(0,e['dist']-m['dist']):,.0f} m from S/F"
                if i+1<len(times):
                    total=self.marks[i+1]['duration'] or times[i+1]-m['time']
                    e['total']=stamp(total)
            elif times:
                m=self.marks[0]
                left=times[0]-t
                if m['duration']>=left and m['number']>1:
                    e['when']=f"L{m['number']-1}  "+stamp(m['duration']-left)
                    e['total']=stamp(m['duration'])
                else:e['when']='S/F −'+stamp(left)
                if m['seg']==e['seg']:e['where']=f"~{max(0,m['dist']-e['dist']):,.0f} m to S/F"
            else:e['when']='Partial lap'
            if not e['where'] and 0<e['position']<=1:e['where']=f"{100*e['position']:.1f}% of lap"
        return self.marks[0] if times else None
