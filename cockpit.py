"""Contextual home, recording and review panels."""
from math import hypot
import tkinter as tk
from tkinter import font
from timing import stamp
from statistics import median
from insights import targets_for
BG='#101415';PANEL='#181e20';INK='#f2f5ed';MUTE='#a2b0af';LIME='#bcf769'
DIV='#303a3c';AQUA='#89dacf';AMBER='#f3bb80';FONT='Segoe UI'
def fit(c,s,width,pt=10,bold=False):
    f=font.Font(root=c,family=FONT,size=pt,weight='bold' if bold else 'normal')
    if f.measure(s)<=width:return s
    lo,hi=0,len(s)
    while lo<hi:
        k=(lo+hi+1)//2
        if f.measure(s[:k]+'…')<=width:lo=k
        else:hi=k-1
    return s[:lo]+'…'
def trace(c,lines,events,box,focus=None,mark=None):
    left,top,w,h=box
    pts=[p for seg in lines for p in seg]+[e['point'] for e in events]
    if not pts or min(w,h)<20:return []
    xs,zs=zip(*pts);cx=(max(xs)+min(xs))/2;cz=(max(zs)+min(zs))/2
    scale=min(w/max(1,max(xs)-min(xs)),h/max(1,max(zs)-min(zs)))
    def xy(pt):return left+w/2+(pt[0]-cx)*scale,top+h/2-(pt[1]-cz)*scale
    paths=[]
    for a,b in lines:
        if not paths or paths[-1][-1]!=a:paths.append([a])
        paths[-1].append(b)
    for path in paths:
        coords=[xy(pt) for pt in path]
        c.create_line(*coords,width=3,fill='#657875',joinstyle='round',capstyle='round')
    if mark:
        x,y=xy(mark['pt'])
        c.create_rectangle(x-3,y-3,x+3,y+3,outline=INK,width=2)
    positions=[xy(e['point']) for e in events]
    for x,y in positions:c.create_oval(x-2,y-2,x+2,y+2,fill=AMBER,outline='')
    if focus is not None and positions:x,y=positions[focus]
    elif lines:x,y=xy(lines[-1][-1])
    else:return positions
    c.create_oval(x-9,y-9,x+9,y+9,outline=LIME,width=1)
    c.create_oval(x-5,y-5,x+5,y+5,fill=LIME,outline=BG,width=2)
    return positions

class Panel(tk.Canvas):
    def __init__(self,master,app,side=False):
        super().__init__(master,bg=PANEL,highlightthickness=0,bd=0,height=1,width=282 if side else 1)
        self.app=app;self.side=side;self.xy=[];self.focus=None
        self.bind('<Configure>',lambda e:self.paint())
        self.bind('<Button-1>',self.tap)
        self.lastkey=None;self.targets=[];self.selected=-1
        if side:
            self.config(takefocus=True)
            self.bind('<Motion>',self.motion)
            self.bind('<Leave>',lambda e:self.delete('hover'))
            self.bind('<FocusOut>',lambda e:self.delete('hover'))
            self.bind('<Down>',lambda e:self.cycle(1))
            self.bind('<Up>',lambda e:self.cycle(-1))
            self.bind('<Return>',lambda e:self.targets[self.selected][4]() if 0<=self.selected<len(self.targets) else None)
    def cycle(self,d):
        if self.targets:
            self.selected=(self.selected+d)%len(self.targets)
            self.highlight(self.selected)
    def highlight(self,i):
        self.delete('hover')
        if i>=0:
            x,y,u,v,_=self.targets[i]
            self.create_rectangle(x+1,y+1,u-2,v-2,outline='#5e7973',tags='hover')
    def hit(self,e):
        return next((i for i,(x,y,u,v,fn) in enumerate(self.targets) if x<=e.x<u and y<=e.y<v),-1)
    def motion(self,e):
        i=self.hit(e);self.config(cursor='hand2' if i>=0 else 'arrow');self.highlight(i)
    def text(self,x,y,s,size=10,color=INK,bold=False,anchor='w',**kw):
        return self.create_text(x,y,text=s,font=(FONT,size,'bold' if bold else 'normal'),fill=color,anchor=anchor,**kw)
    def rule(self,x,y,w):self.create_line(x,y,x+w,y,fill=DIV)
    def tap(self,e):
        a=self.app
        if not self.side and not a.rec and e.y>self.winfo_height()-80:
            if e.x<self.winfo_width()*.06+150:a.open_session()
            elif e.x>self.winfo_width()*.94-150:a.select()
            return
        if not self.side and a.rec and e.x>self.winfo_width()*.6 and e.y>self.winfo_height()-65 and self.winfo_height()>418:
            a.display('Trends');return
        if self.side:
            i=self.hit(e)
            if i>=0:self.targets[i][4]()
    def paint(self):
        w=self.winfo_width();h=self.winfo_height()
        if w<40 or h<60:return
        self.delete('all');self.xy=[]
        if self.side:
            if self.app.review:self.summary(w,h)
        elif self.app.rec:self.live(w,h)
        else:self.home(w,h)
    def home(self,w,h):
        a=self.app;mid=int(h*.53);pad=int(w*.055)
        active=bool(a.current and a.last)
        # Original apex and offset lines. No circuit data is shown before riding.
        x=int(.56*w);unit=.44*w
        for k in range(16,-1,-1):
            d=k*h*.007
            coords=[(x+unit*1.14,-26+d),(x+unit*.65,-5+d),(x+unit*.27,mid*.43+d),
                (x+unit*.16,mid*.91+d),(x+unit*.26,mid*1.14+d),(x+unit*.72,mid*.63+d),(x+unit*1.14,mid*.63+d)]
            self.create_line(*coords,smooth=True,splinesteps=40,width=2 if k==0 else 1,fill=LIME if k==0 else '#394c42' if k<7 else '#293731')
        self.text(pad,mid*.30,'GP BIKES     /     TELEMETRY',9,LIME,True)
        self.text(pad,mid*.52,'Ready to ride.' if not active else 'Bike connected.',29 if w>860 else 24,INK,True)
        if a.path or a.sock:
            self.text(pad,mid*.77,fit(self,a.file.cget('text') if active or a.path else 'Waiting for GP Bikes',w*.49,11),11,MUTE)
        if a.manual and not active:
            from benchmark import file_tires,CHART
            names=file_tires(a.manual[1])
            if names:
                for i,(end,name) in enumerate(zip(('Front','Rear'),names)):
                    desc=f'{name}   ·   {CHART[i][name]} °C target' if name else 'Unknown compound'
                    self.text(pad,mid*.77+34+i*24,end+'    '+desc,10,AQUA)
        self.rule(pad,h-81,w-2*pad)
        self.text(pad,h-42,'Open session   ›',11,AQUA,True)
        self.text(w-pad,h-42,'Load setup   ›',11,MUTE,True,'e')
        if not self.lastkey:self.bind('<Motion>',self.home_pointer);self.lastkey=True
    def home_pointer(self,e):
        self.config(cursor='hand2' if not self.app.rec and e.y>self.winfo_height()-80 and (e.x<self.winfo_width()*.06+150 or e.x>self.winfo_width()*.94-150) else 'arrow')
    def live(self,w,h):
        a=self.app;s=a.rec.session;road=s.selected;f=s.prev
        split=int(w*.60);x=split+23;rhs=w-x-24
        self.create_line(split,20,split,h-20,fill=DIV)
        self.text(23,30,fit(self,a.rec.track or 'Track map',split-48,13,True),13,INK,True)
        if road.lines:
            trace(self,road.lines,road.events[-200:],(38,66,split-76,h-130),mark=s.timing.marks[-1] if s.timing.marks else None)
        else:
            self.text(split/2,h*.45,'Waiting for movement' if f else 'Waiting for GP Bikes',15,INK,True,'center')

        runs=[item for part in a.rec.parts for item in part['starts']]+road.samples.starts
        self.text(23,h-24,(f"{len(runs)} starts   ·   Last to 60 km/h   {runs[-1]['t60']:.3f} s   ·   {runs[-1]['rpm']:,} rpm" if runs else f'{s.moving:.0f} s on road    ·    2 s delay'),9,AQUA if runs else MUTE)
        rows=getattr(a,'lap_audit',[])
        clean=[v for v in rows if not v['reason']]
        m=s.timing.marks[-1] if s.timing.marks else None
        self.text(x,29,('LAP  '+str(m['number']) if m else 'RUN TIME'),9,MUTE,True)
        elapsed=(f.time-m['time'] if f and m else s.total)
        self.text(x,62,stamp(elapsed),22,INK,True)
        self.text(x,95,f"{len(clean)} clean    ·    Best "+(stamp(min(t['time'] for t in clean)) if clean else '—'),10,AQUA)
        if rows:
            reason=rows[-1]['reason']
            self.text(x,119,fit(self,reason or 'Last lap   '+stamp(rows[-1]['time']),rhs,9),9,AMBER if reason else MUTE)
        y=145
        self.rule(x,y,rhs)
        for k,(title,value,color) in enumerate([('Throttle',f.request if f and a.current else 0,LIME),('Front brake',f.front_brake if f and a.current else 0,AMBER)]):
            at=y+25+39*k
            self.text(x,at,title,10,INK);self.text(x+rhs,at,f'{value:.0%}',10,MUTE,False,'e')
            self.create_rectangle(x,at+13,x+rhs,at+17,fill=DIV,outline='')
            self.create_rectangle(x,at+13,x+rhs*max(0,min(1,value)),at+17,fill=color,outline='')
        if h>339:
            from benchmark import tires
            specs=tires(a.rec)
            targets=targets_for(a.rec)
            self.rule(x,249,rhs)
            self.text(x,274,'TREAD TEMPERATURE',9,MUTE,True)
            for i,n in enumerate(['Front','Rear']):
                temp=median((f.front_left,f.front_mid,f.front_right) if not i else (f.rear_left,f.rear_mid,f.rear_right)) if f and a.current else 0
                t=targets[i];text='—' if not temp else f'{temp:.0f} °C'
                if t and temp:text+= '    '+('cold' if temp<t-5 else 'hot' if temp>t+5 else 'in range')
                self.text(x,301+i*26,n+'  '+(specs[i][0] or '?'),10,INK)
                self.text(w-24,301+i*26,text,10,(LIME if abs(temp-t)<=5 else AMBER) if t and temp else MUTE,True,'e')
        if h>418:
            self.rule(x,h-65,rhs)
            self.text(x,h-34,'Review laps in Trends  ›',10,AQUA)
    def evidence(self,extra=False):
        if extra:self.app.expanded.add('extras')
        self.app.display('Evidence')
        if extra:
            ranges=self.app.box.tag_ranges('extras')
            if ranges:self.app.box.yview(ranges[0])
    def summary(self,w,h):
        import adviser,re
        from dynamics import ISSUES
        a=self.app;rec,r,assessment=a.review
        events=r['events'];laps=[v['time'] for v in r.get('audit',[]) if not v['reason']]
        actions=r.get('trials',[])[:3];c=r.get('coach',{})
        self.targets=[];self.configure(bg=BG)
        self.create_rectangle(0,0,w,h,fill=BG,outline='')
        def area(x,y,end,bottom,fn):
            self.targets.append((x,y,end,bottom,fn))
        def card(x,y,end,bottom,color=PANEL):
            self.create_rectangle(x,y,end,bottom,fill=color,outline='')
        def text(x,y,title,width,pt=10,color=INK,bold=False,anchor='w'):
            self.text(x,y,fit(self,str(title),max(1,width),pt,bold),pt,color,bold,anchor)
        tight=h<565 or w<840
        pad=18 if tight else 25
        top=106 if tight else 123
        left=int(w*.435);right=left+12
        span=w-right-2*pad
        bottom=h-1
        card(0,0,w,top-12)
        rides=r.get('rides',[])
        attempts=[s for part in rides for s in part['starts']]
        if len(attempts)>=2 and not laps:
            import benchmark
            from statistics import median
            groups=benchmark.groups(rides)
            text(pad,27,'LAUNCH BENCHMARK',w-2*pad,10,AQUA,True)
            text(pad,top*.53,f"{len(attempts)} starts",w*.5,21,INK,True)
            text(pad,top-25,"1 → 60 km/h   ·   observed RPM",w-2*pad,10,MUTE)
            text(w-pad,top*.5,'All attempts   ›',180,10,LIME,True,'e')
            area(0,0,w,top-12,lambda:a.display('Trends'))
            card(0,top,w,h-48)
            cols=(pad,int(w*.32),int(w*.54),int(w*.69),int(w*.84))
            for j,title in enumerate(('RPM  /  STARTS','MEDIAN','BEST','SLIP','LIFT')):
                text(cols[j],top+26,title,w*.17,9,MUTE,True)
            count=max(1,int((h-top-98)/66))
            longest=max(median(v['t60'] for v in rows) for _,rows in groups)
            for i,(key,rows) in enumerate(groups[-count:]):
                y=top+64+i*66
                mid=median(v['t60'] for v in rows)
                text(pad,y,f"{key[-1]:,}    × {len(rows)}",cols[1]-pad*2,13,INK,True)
                text(pad,y+21,key[-2] or 'Unnamed setup',cols[1]-pad*2,9,MUTE)
                for j,v in enumerate((mid,min(v['t60'] for v in rows),median(v['spin60'] for v in rows),median(v['lift60'] for v in rows)),1):
                    text(cols[j],y,f"{v:.3f} s" if j<=2 else f"{v:.2f} s",w*.145,12 if j==1 else 10,INK if j<3 else MUTE,True)
                card(cols[1],y+18,w-pad,y+22,DIV)
                card(cols[1],y+18,cols[1]+(w-pad-cols[1])*mid/max(longest,.001),y+22,AQUA if len(rows)<3 else LIME)
            area(0,top,w,h-48,lambda:a.display('Trends'))
            text(pad,h-23,'First-gear slip and lift to 60 km/h    ·    Trends for 100 km/h and individual starts',w-2*pad-106,9,MUTE)
            text(w-pad,h-23,'Analysis  ›',100,9,AQUA,True,'e')
            area(0,h-48,w,h,self.evidence)
            return
        # No score placeholder when a run has no qualifying observations.
        score=r.get('index') if r.get('moving_s',0)>0 else None
        label='Setup index'
        x=pad
        text(x,24,label,150,10,MUTE,True)
        text(x,top*.51,f'{score:.2f}' if score is not None else '—',140,22 if tight else 26,INK,True)
        pts=c.get('points')
        status=r.get('comparison_status','')
        certain=status in ('Improved','Worse')
        subtitle=(f'{status}   {sum(pts):+.2f}' if pts and certain else status or 'Provisional')
        if not status and assessment and not pts and '·' in assessment[0]:subtitle=assessment[0].split('·')[-1].strip()
        if score is not None:text(x,top-26,subtitle,155,9,AQUA if status=='Improved' else AMBER if status=='Worse' else MUTE)
        history=c.get('history',[])
        if len(history)>=2:
            vs=[v for n,v in history];delta=max(.5,max(vs)-min(vs))
            path=[(155+(left-185)*j/(len(vs)-1),top*.58-35*(v-(min(vs)+max(vs))/2)/delta) for j,v in enumerate(vs)]
            self.create_line(*path,width=2,fill=AQUA)
            for xx,yy in path:self.create_oval(xx-3,yy-3,xx+3,yy+3,fill=AQUA,outline=PANEL)
        self.create_line(left,18,left,top-30,fill=DIV)
        x=right+pad
        text(x,24,'Best lap' if laps else 'On track',160,10,MUTE,True)
        text(x,top*.51,stamp(min(laps) if laps else r.get('moving_s',0)),170,18 if tight else 21,INK,True)
        text(x,top-26,f"{len(laps)} clean lap"+('' if len(laps)==1 else 's'),160,9,MUTE)
        if len(laps)>1 and max(laps[-14:])-min(laps[-14:])>.001:
            values=laps[-14:];gap=4;end=w-pad;start=max(x+147,end-24*len(values))
            width=(end-start)/len(values)
            for j,v in enumerate(values):
                bx=start+j*width;by=top-31
                size=26+30*(max(values)-v)/max(.2,max(values)-min(values))
                card(bx,by-size,bx+width-gap,by,LIME if v==min(laps) else '#536463')
        elif laps:
            text(w-pad,top*.51,'L'+str(next(v['number'] for v in r['audit'] if not v['reason'] and v['time']==min(laps))),85,12,MUTE,True,'e')
        rides=r.get('rides',[])
        runs=[s for ride in rides for s in ride['starts']]
        if runs or len(rides)>1:
            card(right,0,w,top-12)
            text(x,24,'Launch benchmark' if runs else 'Separate rides',span,10,MUTE,True)
            if runs:
                best=min(runs,key=lambda s:s['t60'])
                text(x,top*.51,f"{best['t60']:.3f} s   ·   {best['rpm']:,} rpm",span,16,INK,True)
                text(x,top-26,f"Best to 60 km/h    ·    {len(runs)} starts    ›",span,10,AQUA)
            else:
                text(x,top*.51,f"{len(rides)} rides",span,17,INK,True)
                text(x,top-26,"Latest ride shown    ·    Compare   ›",span,10,AQUA)
        area(0,0,w,top-12,lambda:a.display('Trends'))
        card(0,top,left,bottom)
        text(pad,top+29,rec.track or 'Track',left-2*pad,15,INK,True)
        name=rec.live_name or (rec.path.name if rec.path else '')
        text(pad,top+53,name,left-2*pad,10,MUTE)
        focus=next((f.get('focus') for f,_,_ in actions if f.get('focus') is not None and 0<=f['focus']<len(events)),0 if events else None)
        reps=a.map.reps[:3]
        shown=[events[i] for i in reps]
        if r['lines'] or events:
            selected=a.map.owner.get(focus,0)
            self.xy=trace(self,a.map.lines,shown,(pad+10,top+86,left-2*pad-20,h-top-177),min(selected,2) if selected<3 and reps else 0 if reps else None,r.get('line'))
        else:self.text(left/2,(top+h)/2,'No track positions',11,MUTE,False,'center')
        def track():
            a.display('Incidents')
            if self.xy:
                mx=self.winfo_pointerx()-self.winfo_rootx();my=self.winfo_pointery()-self.winfo_rooty()
                k=min(range(len(self.xy)),key=lambda j:hypot(self.xy[j][0]-mx,self.xy[j][1]-my))
                a.map.all=False;a.map.overview();a.map.pick(k if hypot(self.xy[k][0]-mx,self.xy[k][1]-my)<24 else 0)
        area(0,top,left,h-52,track)
        n=len(a.map.groups)
        text(pad,h-70,(str(n)+' area'+('' if n==1 else 's')+'   ›') if n else 'Track   ›',left-2*pad,10,AQUA,True)
        self.rule(pad,h-49,left-2*pad)
        tires=r.get('balance',{}).get('tires',[])
        for j,(n,state,detail,share) in enumerate(tires):
            xx=pad+j*(left-2*pad)/2
            spec=r.get('rubber',())[j][0] if r.get('rubber') else ''
            if spec:n=spec
            ok=state=='Reached'
            tint=LIME if ok else AMBER if state in ('Below','Above') else MUTE
            self.create_oval(xx,h-27,xx+7,h-20,fill=tint,outline='')
            text(xx+14,h-24,n+'  '+{'Reached':'In range','Below':'Cold','Above':'Hot','No tread data':'—','Briefly in range':'Brief'}.get(state,state),(left-2*pad)/2-15,9,INK)
        area(0,h-50,left,h,lambda:a.display('Balance'))
        card(right,top,w,bottom)
        x=right+pad
        exported=r.get('exported')
        verdict=trial_title(r)
        title='Setup saved' if exported else verdict or ('Suggested changes' if actions else 'Run review')
        text(x,top+29,title,span,15,INK,True)
        feedback=r.get('decision') or r.get('feedback')
        line=exported or (feedback[0] if feedback else 'Match setup to check export options' if r.get('matchable') else '')
        chart=r.get('chart') if not exported else None
        if verdict and not exported:
            line=(r.get('feedback') or ['Previous trial'])[0].split('   ·   ')[-1]
        if line:
            text(x,top+55,line,span if not chart else span-170,10,MUTE,True)
            if chart:
                old,new=chart[1:3];edge=w-pad
                text(edge,top+42,'Symptom time',115,8,MUTE,False,'e')
                text(edge,top+59,f'{old:.1%} → {new:.1%}',115,9,INK,True,'e')
                for j,val in enumerate((old,new)):
                    yy=top+45+10*j
                    card(edge-161,yy,edge-115,yy+5,DIV)
                    if val:card(edge-161,yy,edge-161+46*val/max(old,new,.001),yy+5,MUTE if not j else AQUA if new<old else AMBER)
            area(right,top+43,w,top+69,a.copy_setup if exported else self.evidence)
        start=top+(76 if line else 56)
        end=bottom-55
        if actions:
            row=min(114,(end-start)/len(actions))
            for j,(f,step,data) in enumerate(actions):
                y=start+j*row;key=f['issue']
                channel=adviser.channel(f)
                parts=step.split('   ·   ')
                short=parts[0].removeprefix(channel).strip()
                if not short and len(parts)>1:short=parts[1]
                if not step.startswith(channel):short=step
                if f.get('pair'):short=parts[1] if len(parts)>1 else short
                if exported:state='Saved' if step in r.get('written_steps',[]) else 'Skipped'
                elif f.get('excluded_export'):state='Export off'
                else:state='Manual' if data is None and not a.pending else ''
                symptom=ISSUES[key] if 0<=key<len(ISSUES) else f.get('phase','')
                detail=f.get('input_note') or f.get('cold') or ('Check sag' if f.get('sag_warning') else '')
                if not detail:
                    n=f.get('returns',0)
                    chart=f.get('chart')
                    if chart and chart[0]=='trigger' and chart[4]:
                        detail=f"{symptom}   ·   {chart[1]:g}{chart[4]}"
                    else:detail=symptom+(f'   ·   {n} passes' if n>1 else '')
                    if f.get('manual') and key>=100:detail=f.get('metric') or symptom
                if state:detail=state+'   ·   '+detail
                self.rule(x,y,span)
                text(x,y+row*.29,channel,span-42,12 if tight else 13,INK,True)
                text(w-pad,y+row*.29,'›',20,16,MUTE,True,'e')
                text(x,y+row*.56,short,span,11,LIME if not exported else AQUA,True)
                text(x,y+row*.82,detail,span,9,MUTE)
                area(right,y,w,y+row,lambda n=j:self.inspect(n))
            if end-(start+len(actions)*row)>67 and c.get('positive'):
                caption=c['positive'][0]
                text(x,end-46,'Worth repeating',span,10,AQUA,True)
                text(x,end-23,caption,span,9,INK)
                area(right,end-66,w,end,lambda:a.section(c['links'][caption]))
        else:
            y=(start+end)/2
            reason=r.get('reason','')
            if not r.get('moving_s'):head='No riding data'
            elif rec.conflicting_bike:head='Setup changed during the run'
            elif r.get('matchable'):head='Setup not matched'
            elif not any(v>=2 for v in rec.scope.values()):head='Suggestions off'
            elif r.get('eligible'):head='No new changes'
            else:head='No changes yet'
            text(x,y-30,head,span,15,INK,True)
            if feedback:reason=feedback[1] if len(feedback)>1 else ''
            if r.get('moving_s') and r.get('eligible') and not feedback and not r.get('matchable'):
                reason='No repeatable setup issue' if not events else 'No clear adjustment from this run'
            if not r.get('moving_s'):reason='No usable laps or track sections'
            text(x,y+2,reason,span,10,MUTE)
        self.rule(x,end,span)
        text(x,h-27,'Analysis   ›',span/2,10,AQUA,True)
        area(right,end,right+(w-right)/2,h,self.evidence)
        n=len(r.get('extras',[]))
        if n:
            text(w-pad,h-27,f'{n} alternatives   ›' if n>1 else '1 alternative   ›',span/2,10,MUTE,True,'e')
            area(right+(w-right)/2,end,w,h,lambda:self.evidence(True))
    def inspect(self,j):
        import coach,adviser
        a=self.app;r=a.review[1];f,step,data=r['trials'][j]
        content=['#'+step,f['metric']]
        if f.get('chart'):content.append(f['chart'])
        for key in ['input_note','cold','reference']:
            if f.get(key):content.append(f[key])
        if not f.get('manual'):content.append('*'+coach.expectation(f))
        if f.get('sag_warning'):content.append('Check sag before adjusting.')
        if f.get('focus') is not None and 0<=f['focus']<len(r['events']):
            k=f['focus'];content.append(('jump',k,r['events'][k]['when']+'   View on track'))
        a.pages['Detail']=content
        a.display('Detail')

def trial_title(r):
    feedback=r.get('feedback')
    if not feedback:return ''
    chart=r.get('chart')
    if not chart:return 'Retest'
    before,after=chart[1:3]
    matched=bool(r.get('decision'))
    status=r.get('comparison_status')
    if before and after>=1.2*before and status!='Improved':return 'Review previous setup'
    if matched and status=='Improved' and before and after<=.8*before:return 'Keep this setup'
    return 'Retest'

def next_check(r):
    if r.get('decision'):return r['decision'][2]
    if r.get('matchable'):return 'Select the setup you rode to check the actual click values.'
    if r.get('feedback') and 'Worsened' in r['feedback'][0]:return 'Recheck your previous setup before adding another change.'
    if r.get('trials'):
        from dynamics import ISSUES
        f,step,_=r['trials'][0]
        if f.get('manual'):return f['reference']
        if f.get('cold'):return 'Bring the rear tire into range and repeat the same exits.'
        if f.get('sag_warning') or f.get('pair'):return 'Recheck rider sag. Compare fork travel at the same brake markers.'
        if not f.get('incident'):
            return f"Repeat this section. Look for a smaller gap than {f['loss']:.2f} s at a similar entry speed."
        if f.get('similar',0)<2:return 'Repeat this section at a similar speed and load before changing setup.'
        return 'Check for less '+ISSUES[f['issue']].lower()+' at the same speed and load.'
    if not any(not x['reason'] for x in r.get('audit',[])):return 'Record a full clean lap to add pace to your score.'
    return 'Keep this setup. Check whether you can repeat the same pace.'
