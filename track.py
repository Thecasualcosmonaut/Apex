"""One area per cluster. Individual incidents and section data remain available."""
import tkinter as tk
from tkinter import ttk
from collections import Counter
from statistics import median
from math import hypot,cos,sin,pi
import re
from dynamics import HINT
from cockpit import PANEL,MUTE,LIME,INK,AQUA,AMBER,BG,FONT,DIV,fit
import corners

def lap(e):
    m=re.match(r'L(\d+)\b',e.get('when',''))
    return int(m[1]) if m else None

def outline(lines):
    # Prefer one complete, continuous circuit over many overlapping racing lines.
    if len(lines)<80:return lines
    chains=[]
    for a,b in lines:
        if not chains or chains[-1][-1]!=a:chains.append([a])
        chains[-1].append(b)
    longest=max(chains,key=len)
    x,z=longest[0];u,v=longest[1][0]-x,longest[1][1]-z
    dis=0
    for j,(a,b) in enumerate(zip(longest,longest[1:]),1):
        dx,dz=b[0]-a[0],b[1]-a[1]
        dis+=hypot(dx,dz)
        if dis<350 or hypot(b[0]-x,b[1]-z)>9 or u*dx+v*dz<.86*hypot(dx,dz)*hypot(u,v):continue
        route=longest[:j+1]
        grid={(int(p[0]//15),int(p[1]//15)) for p in route}
        if all(any((int(p[0]//15)+i,int(p[1]//15)+k) in grid for i in (-1,0,1) for k in (-1,0,1)) for p,q in lines):
            return list(zip(route,route[1:]))+[(b,(x,z))]
        break
    return lines

def smooth_trace(canvas,chains,project,w,h):
    # Rasterize one soft-edged ribbon on resize. Cursor motion reuses the image.
    if w*h>4800000:return None
    import math
    bg=(20,27,28)
    pixels=bytearray(bytes(bg)*(w*h))
    palette=[(0,(177,205,202)),(1.6,(177,205,202)),(2.65,(45,62,64)),(4,(45,62,64)),(5.3,(14,19,20)),(7,bg)]
    brush={}
    shades={}
    for a in range(4):
        for b in range(4):
            stamps=[]
            for dx in range(-7,8):
                for dy in range(-7,8):
                    d=hypot(dx-a/4,dy-b/4)
                    if d>=7:continue
                    k=round((7-d)*16)
                    for (r,p),(s,q) in zip(palette,palette[1:]):
                        if d<=s:
                            shades[k]=bytes(round(i+(j-i)*(d-r)/(s-r)) for i,j in zip(p,q))
                            break
                    stamps.append((dy*w+dx,k))
            brush[a,b]=stamps
    samples=set()
    for chain in chains:
        x,y=project(chain[0])
        for pt in chain[1:]:
            u,v=project(pt)
            count=max(1,math.ceil(hypot(u-x,v-y)*1.4))
            for j in range(count+1):
                samples.add((round(4*(x+(u-x)*j/count)),round(4*(y+(v-y)*j/count))))
            if len(samples)>24000:return None
            x,y=u,v
    field={}
    for u,v in samples:
        x,a=divmod(u,4);y,b=divmod(v,4);i=y*w+x
        if not (8<=x<w-8 and 8<=y<h-8):continue
        for offset,k in brush[a,b]:
            index=i+offset
            if k>field.get(index,0):field[index]=k
    for i,k in field.items():pixels[3*i:3*i+3]=shades[k]
    return tk.PhotoImage(master=canvas,data=f'P6\n{w} {h}\n255\n'.encode()+pixels,format='PPM')

class Track(tk.Frame):
    def __init__(self,parent):
        super().__init__(parent,bg=BG)
        self.canvas=tk.Canvas(self,bg='#141b1c',highlightthickness=0,width=1,height=1,cursor='hand2')
        self.canvas.pack(side='left',fill='both',expand=True)
        side=tk.Frame(self,bg=PANEL,width=308)
        side.pack(side='right',fill='y',padx=(10,0));side.pack_propagate(False)
        def lab(pt,fg=INK,bold=False):
            return tk.Label(side,bg=PANEL,fg=fg,font=(FONT,pt,'bold' if bold else 'normal'),anchor='w',justify='left',wraplength=272)
        self.title=lab(14,INK,True);self.title.pack(fill='x',padx=15,pady=(16,3))
        self.sub=lab(9,MUTE);self.sub.pack(fill='x',padx=15,pady=(0,13))
        self.action=tk.Button(side,bg=DIV,fg=INK,activebackground=LIME,activeforeground=BG,relief='flat',bd=0,highlightthickness=0,font=(FONT,10,'bold'),cursor='hand2',pady=8,command=self.toggle)
        self.action.pack(side='bottom',fill='x',padx=15,pady=(6,14))
        self.note=lab(10,AQUA);self.note.pack(side='bottom',fill='x',padx=15,pady=(4,8))
        self.detail=lab(10);self.detail.pack(side='bottom',fill='x',padx=15,pady=4)
        self.heading=lab(11,INK,True);self.heading.pack(side='bottom',fill='x',padx=15,pady=(12,2))
        frame=tk.Frame(side,bg=PANEL);frame.pack(fill='both',expand=True,padx=8)
        self.rh=90;self.pos={}
        self.cards=tk.Canvas(frame,bg=PANEL,highlightthickness=0,bd=0,width=1,height=1,cursor='hand2',takefocus=True)
        self.cards.bind('<Configure>',self.cards_draw)
        self.cards.bind('<Button-1>',self.card_click)
        self.cards.bind('<B1-Motion>',self.scrub)
        self.cards.bind('<Right>',lambda e:self.step(1) if self.mode=='events' else self.toggle())
        self.cards.bind('<Left>',lambda e:self.step(-1) if self.mode=='events' else self.overview())
        self.cards.bind('<Home>',lambda e:self.step(-len(self.events)))
        self.cards.bind('<End>',lambda e:self.step(len(self.events)))
        self.cards.bind('<Return>',lambda _:self.toggle())
        self.more=tk.Button(side,text='All areas',command=self.show_all,fg=AQUA,bg=PANEL,activeforeground=INK,activebackground=DIV,relief='flat',bd=0,cursor='hand2',font=(FONT,10,'bold'))
        self.list=tk.Listbox(frame,width=1,height=2,bg=PANEL,fg=INK,font=(FONT,10),highlightthickness=0,bd=0,selectbackground='#304536',selectforeground=LIME,activestyle='none',exportselection=False)
        self.bar=ttk.Scrollbar(frame,command=self.list.yview)
        self.list.pack(side='left',fill='both',expand=True)
        self.list.config(yscrollcommand=self.scroll)
        self.list.bind('<<ListboxSelect>>',self.selected)
        self.list.bind('<Double-Button-1>',lambda _:self.toggle() if self.mode=='areas' else None)
        self.list.bind('<Return>',lambda _:self.toggle())
        self.list.bind('<Right>',lambda _:self.toggle() if self.mode=='areas' else None)
        self.list.bind('<Left>',lambda _:self.overview())
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.canvas.bind('<Button-1>',self.nearest)
        for w in [self.cards,self.list,self.canvas,self.title,self.note,self.detail]:
            w.bind('<MouseWheel>',lambda e:self.step(-1 if e.delta>0 else 1))
            w.bind('<Button-4>',lambda e:self.step(-1))
            w.bind('<Button-5>',lambda e:self.step(1))
            w.bind('<Down>',lambda e:self.step(1))
            w.bind('<Up>',lambda e:self.step(-1))
        self.load([],[],{})
    def scroll(self,a,b):
        if self.cards.winfo_manager():self.bar.pack_forget();return
        if float(a)>0 or float(b)<1:
            if not self.bar.winfo_manager():self.bar.pack(side='right',fill='y')
        else:self.bar.pack_forget()
        self.bar.set(a,b)
    def load(self,lines,events,advice,line=None,sections=None,points=None,trackname='',lap_count=0):
        self.ready=False;self.trackname=trackname;self.all=False;self.freq=[];self.pos={}
        self.sections=sections or {};self.points=points or {};self.projected={};self.chosen=None
        self.line=line;self.lines=outline(lines);self.events=events;self.advice=advice;self.idx=0
        self.groups=corners.group(events,lines) if events else []
        self.counts={};self.reps=[];self.owner={};self.labels=[]
        def info(g):
            ids={lap(events[i]) for i in g}-{None}
            return len(ids)
        self.groups.sort(key=lambda g:(-info(g),-len(g),events[g[0]]['start']))
        for k,g in enumerate(self.groups):
            for pos,i in enumerate(g):self.owner[i]=k;self.pos[i]=pos
            hits=Counter(events[i]['issue'] for i in g)
            self.counts[k]=hits
            x,z=(median(events[i]['point'][axis] for i in g) for axis in (0,1))
            rep=min(g,key=lambda i:hypot(events[i]['point'][0]-x,events[i]['point'][1]-z))
            self.reps.append(rep)
            n=info(g)
            amount=(f'{n} lap'+('s' if n!=1 else '')) if n else f'{len(g)} event'+('s' if len(g)!=1 else '')
            self.freq.append((n or len(g),amount.split(' ',1)[1]))
            self.labels.append(f'  {k+1:02}    '+fit(self.canvas,hits.most_common(1)[0][0],146,10)+'    ·    '+amount)
        self.maximum=max([a for a,b in self.freq]+[1,lap_count])
        self.area=0;self.mode='areas';self.overview();self.draw()
    def show_all(self):
        self.all=not self.all;self.overview()
    def rows(self,items):
        self.cards.pack_forget();self.more.pack_forget()
        if not self.list.winfo_manager():self.list.pack(side='left',fill='both',expand=True)
        self.list.delete(0,'end')
        if items:self.list.insert('end',*items)
    def highlight(self,i):
        self.list.selection_clear(0,'end');self.list.selection_set(i);self.list.activate(i);self.list.see(i)
    def overview(self):
        self.mode='areas';self.chosen=None;self.rows(self.labels if self.all else [])
        self.canvas.config(cursor='hand2')
        n=len(self.groups)
        if n>3:
            self.more.config(highlightthickness=0,text='Top three' if self.all else f'All {n} areas   ›')
            self.more.pack(side='top',after=self.title,anchor='w',padx=13)
        if n and not self.all:
            self.list.pack_forget();self.bar.pack_forget()
            self.cards.pack(fill='both',expand=True)
        self.title.config(text=('All areas' if self.all else 'Hotspots') if n else 'No incidents')
        self.sub.config(text='')
        self.action.config(text='View incidents   ›',state='normal' if n else 'disabled')
        if n:self.pick(self.area)
        else:
            for w in (self.heading,self.detail,self.note):w.config(text='')
            self.marker()
        if self.winfo_ismapped():(self.cards if self.cards.winfo_manager() else self.list).focus_set()
        return 'break'
    def pick(self,k):
        if not self.groups:return
        self.area=k=max(0,min(k,len(self.groups)-1));g=self.groups[k]
        self.idx=self.reps[k]
        if self.all:self.highlight(k)
        e=self.events[self.idx]
        self.heading.config(text=f'Area {k+1:02}' if self.all else '')
        self.detail.config(text='\n'.join(f'{issue}    ×{n}' for issue,n in self.counts[k].most_common(3)) if self.all else '')
        self.note.config(text=e.get('where',''))
        self.action.config(text=f'Explore {len(g)} incident'+('s' if len(g)!=1 else '')+'   ›')
        self.marker()
    def toggle(self):
        if self.mode=='areas' and self.groups:self.choose(self.groups[self.area][0])
        else:self.overview()
        (self.cards if self.cards.winfo_manager() else self.list).focus_set()
        return 'break'
    def selected(self,event):
        sel=self.list.curselection()
        if sel and self.mode=='areas':self.pick(sel[0])
        elif sel and self.mode=='events':self.choose(self.groups[self.area][sel[0]])
    def step(self,n):
        if self.mode=='areas':
            if len(self.groups)==1 and len(self.events)>1:self.choose(self.groups[0][min(max(n,0),len(self.events)-1)])
            else:self.pick(self.area+n)
        elif self.mode=='events':
            g=self.groups[self.area];self.choose(g[max(0,min(len(g)-1,self.pos[self.idx]+n))])
        return 'break'
    def nearest(self,e):
        def d(pt):return hypot(pt[0]-e.x,pt[1]-e.y)
        (self.cards if self.cards.winfo_manager() else self.list).focus_set()
        if self.mode=='areas' and self.badges:
            k=min(self.badges,key=lambda i:d(self.badges[i]))
            if d(self.badges[k])<=12:
                if self.area==k:self.toggle()
                else:self.pick(k)
                return
        best=min(range(len(self.xy)),key=lambda i:d(self.xy[i]),default=None)
        if best is not None and d(self.xy[best])<=10:
            if self.mode=='areas' and best==self.reps[self.owner[best]]:self.pick(self.owner[best])
            else:self.choose(best)
        elif self.projected:
            key=min(self.projected,key=lambda k:d(self.projected[k]))
            if d(self.projected[key])<=max(24,self.radius):self.show_section(key)
    def show_section(self,key):
        if key not in self.sections:return
        self.mode='section';self.chosen=key;self.rows([])
        details=self.sections[key]
        self.title.config(text=f'Section {key[0]+1}')
        self.sub.config(text='Timing detail')
        self.heading.config(text=details[0].split('   ·   ',1)[-1])
        self.detail.config(text='\n\n'.join(details[1:]))
        self.note.config(text='')
        self.action.config(text='‹   All areas',state='normal')
        self.marker()
    def choose(self,i):
        if not self.events:return
        self.idx=i=max(0,min(i,len(self.events)-1));k=self.owner[i];g=self.groups[k]
        if self.mode!='events':
            self.rows([])
            self.list.pack_forget();self.bar.pack_forget()
            self.cards.pack(fill='both',expand=True)
        self.chosen=None;self.mode='events';self.area=k
        if self.winfo_ismapped():self.cards.focus_set()
        e=self.events[i]
        self.title.config(text=f'Area {k+1:02}')
        self.sub.config(text=e['where'] or '');self.cards_draw()
        self.heading.config(text=e['phase'])
        self.detail.config(text=f"{e['duration']:.2f} s   ·   {e['peak']:.1f}{e['unit']}   ·   Gear {e['gear']}")
        tip=self.advice.get((e['start'],e['index'])) or self.advice.get((e.get('gate'),e['index'],e['phase'])) or HINT.get(e['index'],'')
        self.note.config(text=tip.split('   ·   ')[0])
        self.action.config(text='‹   All areas',state='normal')
        self.marker()
    def cards_draw(self,*_):
        c=self.cards;c.delete('all')
        w=c.winfo_width();h=c.winfo_height()
        if w<60 or h<60:return
        if self.mode=='events':
            g=self.groups[self.area];e=self.events[self.idx];n=self.pos[self.idx]
            cy=min(158,h*.54);self.cy=cy
            def text(x,y,t,pt,fg,bold=False):
                c.create_text(x,y,text=t,fill=fg,font=(FONT,pt,'bold' if bold else 'normal'))
            text(w/2,cy*.26,fit(c,e['issue'],w-25,13,True),13,INK,True)
            text(w/2,cy*.65,e['when'],16,LIME,True)
            c.create_line(18,cy,w-18,cy,fill=DIV,width=5,capstyle='round')
            x=18+(w-36)*n/max(1,len(g)-1)
            if n:c.create_line(18,cy,x,cy,fill=AQUA,width=4,capstyle='round')
            c.create_oval(x-6,cy-6,x+6,cy+6,fill=LIME,outline=PANEL)
            text(w/2,cy+36,f'{n+1}  /  {len(g)}',10,MUTE,True)
            for xx,char,ok in [(26,'‹',n>0),(w-26,'›',n+1<len(g))]:
                c.create_rectangle(xx-18,cy+20,xx+18,cy+52,fill=DIV,outline='')
                text(xx,cy+34,char,16,INK if ok else MUTE)
            if h>cy+105 and e.get('section') in self.sections:text(w/2,cy+87,'Timing details   ›',10,AQUA,True)
            return
        self.rh=min(112,(h-14)/3)
        for j,k in enumerate(self.featured()):
            y=6+self.rh*j;active=k==self.area;fg=LIME if active else INK
            if active:c.create_rectangle(0,y,w,y+self.rh-4,fill='#24312d',outline='')
            c.create_text(18,y+22,text=f'{k+1:02}',fill=fg,font=(FONT,10,'bold'))
            c.create_text(38,y+22,anchor='w',text=fit(c,self.counts[k].most_common(1)[0][0],w-72,11,True),fill=INK,font=(FONT,11,'bold'))
            c.create_text(w-15,y+22,text='›',fill=MUTE,font=(FONT,15))
            n,unit=self.freq[k]
            c.create_text(38,y+self.rh*.50,anchor='w',text=f'{n} {unit}'+(f'   ·   {len(self.counts[k])} symptoms' if len(self.counts[k])>1 else ''),fill=fg if active else MUTE,font=(FONT,10))
            yy=y+self.rh*.76
            c.create_line(38,yy,w-22,yy,width=4,fill='#3b494a',capstyle='round')
            c.create_line(38,yy,38+(w-60)*min(1,n/self.maximum),yy,width=4,fill=LIME if active else '#87a8a3',capstyle='round')
    def featured(self):
        return list(range(min(3,len(self.groups)))) if self.area<3 else [0,1,self.area]
    def scrub(self,e):
        if self.mode!='events' or abs(e.y-self.cy)>20:return
        g=self.groups[self.area];q=min(1,max(0,(e.x-18)/max(1,self.cards.winfo_width()-36)))
        self.choose(g[round(q*(len(g)-1))])
    def card_click(self,e):
        self.cards.focus_set()
        if self.mode=='events':
            w=self.cards.winfo_width()
            if abs(e.y-self.cy)<=20:self.scrub(e)
            elif abs(e.y-self.cy-36)<18:
                if e.x<54 or e.x>w-54:self.step(-1 if e.x<54 else 1)
            elif abs(e.y-self.cy-87)<18:self.show_section(self.events[self.idx].get('section'))
            return
        j=int((e.y-6)//self.rh)
        if 0<=j<len(self.featured()):
            k=self.featured()[j]
            if k==self.area:self.toggle()
            else:self.pick(k)
    def marker(self):
        c=self.canvas;c.delete('cursor');self.badges={}
        if not getattr(self,'ready',False):return
        w,h=c.winfo_width(),c.winfo_height()
        def dot(x,y):
            for radius,color in [(11,'#334c37'),(8,LIME),(5,BG),(3,LIME)]:
                c.create_oval(x-radius,y-radius,x+radius,y+radius,fill=color,outline='',tags='cursor')
        if self.mode=='section':
            if self.chosen in self.projected:dot(*self.projected[self.chosen])
            return
        if not self.events:return
        if self.mode=='events':
            dot(*self.xy[self.idx])
            e=self.events[self.idx]

            return
        if not self.all:self.cards_draw()
        reserved=[self.sf] if self.sf else []
        for k in self.featured():
            x,y=self.xy[self.reps[k]]
            chosen=k==self.area;fg=LIME if chosen else '#a8c4c1'
            if chosen:
                ix=min(range(len(self.route)),key=lambda j:hypot(self.route[j][0]-x,self.route[j][1]-y),default=None)
                if ix is not None:
                    for direction in (-1,1):
                        path=[self.route[ix]];length=0;j=ix
                        while 0<=j+direction<len(self.route) and length<22:
                            j+=direction;p=self.route[j];d=hypot(p[0]-path[-1][0],p[1]-path[-1][1])
                            if d>max(15,12*self.scale):break
                            path.append(p);length+=d
                        if len(path)>1:c.create_line(*path,fill=fg,width=5,capstyle='round',tags='cursor')
            def score(pt):
                u,v=pt
                if not (20<u<w-20 and 54<v<h-18):return -10000
                gap=min((hypot(u-a,v-b) for a,b in reserved),default=99)
                clearance=min((hypot(u-a,v-b) for a,b in self.sparse),default=55)
                return min(45,gap)*2+min(clearance,30)+.025*hypot(u-w/2,v-h/2)-.2*hypot(u-x,v-y)
            u,v=max(((x+d*cos(t*pi/8),y+d*sin(t*pi/8)) for d in (35,52,75) for t in range(16)),key=score)
            self.badges[k]=(u,v);reserved.append((u,v))
            c.create_line(x,y,u,v,fill=fg,width=1,tags='cursor')
            c.create_oval(x-4,y-4,x+4,y+4,fill=fg,outline=BG,tags='cursor')
            c.create_oval(u-14,v-14,u+14,v+14,fill=fg if chosen else '#203033',outline=fg,tags='cursor')
            c.create_text(u,v,text=str(k+1),fill=BG if chosen else INK,font=(FONT,10,'bold'),tags='cursor')
    def draw(self):
        c=self.canvas;c.delete('all');self.ready=False;self.background=None;self.xy=[];self.route=[];self.sparse=[];self.badges={}
        w=c.winfo_width();h=c.winfo_height()
        if min(w,h)<110:return
        pts=[p for s in self.lines for p in s]+[e['point'] for e in self.events]
        if not pts:
            c.create_text(w/2,h/2,text='No track positions',fill=MUTE);return
        if self.line:pts.append(self.line['pt'])
        xs,zs=zip(*pts);cx=(max(xs)+min(xs))/2;cz=(max(zs)+min(zs))/2
        scale=self.scale=min((w-105)/max(1,max(xs)-min(xs)),(h-148)/max(1,max(zs)-min(zs)))
        def project(p):return (w/2+(p[0]-cx)*scale,h/2+10-(p[1]-cz)*scale)
        self.xy=[project(e['point']) for e in self.events]
        self.projected={k:project(pt) for k,pt in self.points.items()}
        self.radius=65*scale
        self.route=[project(a) for a,b in self.lines];self.sparse=self.route[::max(1,len(self.route)//450)]
        chains=[]
        for a,b in self.lines:
            if not chains or chains[-1][-1]!=a:chains.append([a])
            chains[-1].append(b)
        self.background=smooth_trace(c,chains,project,w,h) if chains else None
        if self.background:c.create_image(0,0,image=self.background,anchor='nw')
        else:
            for chain in chains:
                c.create_line(*[project(p) for p in chain],width=4,fill='#92aaa8',joinstyle='round',capstyle='round')
        self.sf=None
        if self.line:
            x,y=project(self.line['pt']);self.sf=(x,y)
            for i in range(4):
                for j in range(3):
                    u=x-8+i*4;v=y-6+j*4
                    c.create_rectangle(u,v,u+4,v+4,fill=INK if (i+j)%2 else BG,outline='')
        c.create_text(19,25,text=fit(c,self.trackname or 'Track',w-42,14,True),font=(FONT,14,'bold'),fill=INK,anchor='w')
        self.ready=True;self.marker()
