import tkinter as tk
from tkinter import ttk
from engine import clock
from dynamics import HINT,LABELS
PANEL='#192024'; MUTE='#a1b0b6'; LIME='#c2fa78'; INK='#eff4ef';ACC='#ffb277'
class Track(tk.Frame):
    def __init__(self,parent):
        super().__init__(parent,bg=PANEL)
        self.detail=tk.Label(self,bg='#101719',fg=INK,font=('Segoe UI',10),justify='left',anchor='w',padx=13,pady=7)
        self.canvas=tk.Canvas(self,bg='#12191c',highlightthickness=0,width=340,height=120)
        self.canvas.pack(side='left',fill='both',expand=True,padx=(8,0),pady=8)
        side=tk.Frame(self,bg=PANEL);side.pack(side='right',fill='both',expand=True,padx=12,pady=8)
        self.title=tk.Label(side,bg=PANEL,fg=LIME,font=('Segoe UI',11,'bold'),anchor='w')
        self.title.pack(fill='x')
        self.note=tk.Label(side,bg=PANEL,fg=INK,font=('Segoe UI',10),anchor='w',justify='left',height=3)
        self.note.pack(fill='x',side='bottom')
        self.list=tk.Listbox(side,width=36,height=3,bg=PANEL,fg=INK,font=('Segoe UI',11),highlightthickness=0,bd=0,selectbackground='#304536',selectforeground=LIME,activestyle='none',exportselection=False)
        bar=ttk.Scrollbar(side,command=self.scroll)
        bar.pack(side='right',fill='y')
        self.list.pack(fill='both',expand=True)
        self.list.config(yscrollcommand=bar.set)
        self.list.bind('<<ListboxSelect>>',self.selected)
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.canvas.bind('<Button-1>',self.nearest)
        for w in [self.list,self.canvas,self.title,self.note]:
            w.bind('<MouseWheel>',lambda e:self.step(-1 if e.delta>0 else 1))
            w.bind('<Button-4>',lambda e:self.step(-1))
            w.bind('<Button-5>',lambda e:self.step(1))
            w.bind('<Down>',lambda e:self.step(1))
            w.bind('<Up>',lambda e:self.step(-1))
        self.load([],[],{})
    def load(self,lines,events,advice,line=None,sections=None,points=None):
        self.sections=sections or {};self.points=points or {};self.projected={};self.chosen=None
        self.detail.pack_forget()
        if self.sections:
            self.detail.config(text='Click a track section for pass statistics.',height=3)
            self.detail.pack(side='bottom',fill='x',before=self.canvas)
            self.detail.bind('<MouseWheel>',lambda e:self.step(-1 if e.delta>0 else 1))
        self.line=line
        self.lines=lines;self.events=events;self.advice=advice;self.idx=0
        self.list.delete(0,'end')
        for e in events:self.list.insert('end','  '+e['when']+'    '+e['issue'])
        self.draw();self.choose(0)
    def selected(self,event):
        sel=self.list.curselection()
        if sel:self.choose(sel[0])
    def scroll(self,mode,amount,*units):
        if mode=='moveto':
            self.list.yview_moveto(float(amount))
            self.choose(round(float(amount)*len(self.events)))
        else:self.step(int(amount)*(5 if units[0]=='pages' else 1))
    def step(self,n):
        self.choose(self.idx+n)
        return 'break'
    def nearest(self,e):
        def distance(pt):return (pt[0]-e.x)**2+(pt[1]-e.y)**2
        best=min(range(len(self.xy)),key=lambda k:distance(self.xy[k]),default=None)
        if self.projected and (best is None or distance(self.xy[best])>100):
            key=min(self.projected,key=lambda k:distance(self.projected[k]))
            if distance(self.projected[key])<=max(24,self.radius)**2:
                self.show_section(key);return
        if best is not None:
            self.choose(best)
            self.list.focus_set()
    def show_section(self,key):
        self.chosen=key;self.list.selection_clear(0,'end')
        self.title.config(text=f'Section {key[0]+1}   ·   All passes')
        self.note.config(text='Times from section entry.\nMAD measures timing variation.\nBrake 10%   ·   Throttle 40%')
        self.marker();return
    def choose(self,i):
        if not self.events:
            self.title.config(text='No qualifying incidents')
            self.note.config(text='Click the track to inspect a section.' if self.sections else 'Ride a session and finish to review.')
            return
        self.idx=i=max(0,min(i,len(self.events)-1))
        self.list.selection_clear(0,'end');self.list.selection_set(i);self.list.activate(i);self.list.see(i)
        self.chosen=None
        e=self.events[i]
        self.title.config(text=f'{i+1} / {len(self.events)}    ·    {e["phase"]}')
        tip=self.advice.get((e['start'],e['index'])) or self.advice.get((e.get('gate'),e['index'],e['phase']))
        if not tip:tip=HINT.get(e['index'],'Review repeated passes before adjusting')
        tip=tip.split('   ·   ')[0]
        self.note.config(text=(e['where'] or 'Distance unavailable')+f"\n{e['duration']:.2f} s    ·    {e['peak']:.1f}{e['unit']}    ·    Gear {e['gear']}\n{tip}")
        self.marker()
    def marker(self):
        c=self.canvas;c.delete('cursor')
        e=self.events[self.idx] if self.events and self.chosen is None else {}
        key=self.chosen or e.get('section')
        details=self.sections.get(key,[])
        if details:
            chunks=[details[0],details[1]]
            if e:chunks[0]+=f"   ·   Symptom on {e.get('repeat',1)} passes"
            chunks[1]+='   ·   '+next((v for v in details if v.startswith('Slip')),'')
            chunks[0]+='   '+next((v for v in details if v.startswith('vs prior')),'')
            chunks.append('   ·   '.join(v for v in details[2:] if not v.startswith(('Slip','vs prior'))))
            self.detail.config(text='\n'.join(chunks))
        elif self.sections:self.detail.config(text='No complete pass at this point. Click another section.')
        if self.chosen in self.projected:
            x,y=self.projected[self.chosen]
            c.create_oval(x-8,y-8,x+8,y+8,outline=LIME,width=2,tags='cursor')
        if e:
            for j,item in enumerate(self.events):
                if key and key==item.get('section') and item['index']==e['index']:
                    sx,sy=self.xy[j]
                    c.create_oval(sx-5,sy-5,sx+5,sy+5,outline=LIME,tags='cursor')
            x,y=self.xy[self.idx]
            c.create_oval(x-10,y-10,x+10,y+10,outline=LIME,width=2,tags='cursor')
            c.create_oval(x-6,y-6,x+6,y+6,outline=PANEL,fill=LIME,tags='cursor')
            c.create_text(12,11,anchor='nw',text=self.events[self.idx]['when']+('  /  '+self.events[self.idx]['total'] if self.events[self.idx].get('total') else ''),fill=LIME,font=('Segoe UI',10,'bold'),tags='cursor')
    def draw(self):
        c=self.canvas;c.delete('all')
        w=max(1,c.winfo_width());h=max(1,c.winfo_height())
        pts=[p for line in self.lines for p in line]+[e['point'] for e in self.events]
        self.xy=[]
        if not pts:
            c.create_text(w/2,h/2,text='Waiting for track positions',fill=MUTE)
            return
        if self.line:pts.append(self.line["pt"])
        xs,zs=zip(*pts);cx=(max(xs)+min(xs))/2;cz=(max(zs)+min(zs))/2
        scale=max(.001,min((w-48)/max(1,max(xs)-min(xs)),(h-70)/max(1,max(zs)-min(zs))))
        def project(p):return (w/2+(p[0]-cx)*scale,h/2-(p[1]-cz)*scale)
        self.projected={k:project(pt) for k,pt in self.points.items()}
        self.radius=65*scale
        chains=[]
        for a,b in self.lines:
            if not chains or chains[-1][-1]!=a:chains.append([a])
            chains[-1].append(b)
        for chain in chains:c.create_line(*[project(p) for p in chain],width=3,fill='#66838a',joinstyle='round',capstyle='round')
        if self.line:
            x,y=project(self.line['pt'])
            dx,dz=self.line['vector']
            mag=max(1,(dx*dx+dz*dz)**.5)
            u,v=dx/mag,-dz/mag
            c.create_line(x+10*v,y-10*u,x-10*v,y+10*u,width=4,fill=INK)
            c.create_line(x,y,x+19*u,y+19*v,width=2,fill=INK,arrow='last')
            c.create_text(x+(-17 if x>w/2 else 17),y-14,text='S/F',anchor='e' if x>w/2 else 'w',fill=INK,font=('Segoe UI',10,'bold'))
        for e in self.events:
            x,y=project(e['point']);self.xy.append((x,y))
            size=min(7,2+e.get('repeat',1))
            c.create_oval(x-size,y-size,x+size,y+size,fill=ACC,outline='')
        c.create_text(12,h-10,text='Scroll incidents   ·   Click track for splits',fill=MUTE,anchor='sw',font=('Segoe UI',9))
        self.marker()
