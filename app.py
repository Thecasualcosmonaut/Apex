"""Apex • Windows desktop. Optional analysis snapshots."""
from pathlib import Path
from collections import deque
import tkinter as tk
from tkinter import filedialog as fd,messagebox as mb,ttk
import struct,socket,time,math,charts,sessionfile,insights
from copy import deepcopy
from live import Finder
from engine import filename,leaf,bike_key
import proxy,channels,track,garage,performance
from engine import warning,BMW_ID,Recording,decode,read_setup,bike,digest,differences,clock
from dynamics import LABELS,ISSUES,AVAILABLE,REASON,HINT
from selector import Selector
import brand,cockpit,adviser,scopeui,coach
from engine import versioned,still_available
from cockpit import BG,PANEL,INK,MUTE,LIME,AMBER,AQUA
EDGE='#252d30'
FONT='Segoe UI'
def label(p,t,size=10,c=INK,bold=False,**kw):
    return tk.Label(p,text=t,font=(FONT,size,'bold' if bold else 'normal'),fg=c,bg=p['bg'],anchor='w',**kw)
def button(p,t,cmd,primary=False):
    b=tk.Button(p,text=t,command=cmd,bg=LIME if primary else EDGE,fg=BG if primary else INK,activebackground='#dbffa9' if primary else '#41535c',activeforeground=BG if primary else INK,disabledforeground='#75818b',font=(FONT,10,'bold'),bd=0,relief='flat',padx=16,pady=8,cursor='hand2',highlightthickness=0)
    if not primary:
        def over(e):
            b.original=b['bg']
            if b['state']=='normal':b.config(bg='#344042')
        b.bind('<Enter>',over)
        b.bind('<Leave>',lambda e:b.config(bg=getattr(b,'original',EDGE)))
    return b
def row(p,color=None,pad=0):
    box=tk.Frame(p,bg=color or p['bg']);box.pack(fill='x',pady=pad);return box
def entry(p,v,width=8):
    return tk.Entry(p,textvariable=v,width=width,relief='flat',bg=EDGE,fg=INK,insertbackground=LIME,font=(FONT,10))
def stp():
    return fd.askopenfilename(title='Select GP Bikes setup',filetypes=[('GP Bikes setup','*.stp')])
HELP={
'BEST LAP':'Fastest complete valid lap in this run. Trends shows exclusions and consistency.',
'ON ROAD':'Time used for analysis after the surface, speed, pit and crash filters.',
'SETUP INDEX':'100 starts neutral. Stability updates after the 2 s crash filter. The first run with three clean laps sets the reference. Higher is better. Pace uses median time plus half the median absolute deviation (MAD), with a small penalty for time showing symptoms.',
'LEAN ANGLE':'Bike lean in degrees, shown as a magnitude for either corner direction. Live data shows the signed reading and surface IDs.',
'RIDING PHASE':'Apex groups inputs into braking, cornering and drive phases. It compares similar phases to avoid treating every hard input as a setup problem.',
'INCIDENTS':'A sustained telemetry symptom. Several symptoms can overlap. Scroll the incident list to move the marker along the track.',
'Detail':'The selected change and supporting measurements. Open Track for the incident location.',
'Evidence':'Ranked trials include supporting measurements and a target to check next run. Only the changes confirmed at export are written.',
'Overview':'Timing evidence ranks first, then repeated symptoms. Select Export .stp to review and write up to three supported changes. Manual trials and optional alternatives stay out. A paired spring step changes both legs equally and counts once.',
'Balance':'Pitch is the signed angle relative to the road. Compare changes in the same speed band with similar fuel. Zero is not a target. Rider sag is suspension settling under bike and rider weight, measured in the garage. Rear shock motion alone cannot give rear wheel sag.',
'Trends':'Click a section to locate it. Apex matches passes by speed, lean, gear, throttle, fuel and temperatures. A clean phase has none of the listed symptoms. Compare runs at similar pace. MAD describes typical lap scatter around the median. Smaller means more consistent.',
'Garage':'Click numbers are garage values. On the supported BMW, fewer damping clicks mean more damping. Both fork spring rates change by the same amount, preserving any original difference.',
'Channels':'Raw live measurements are for troubleshooting. Signs are inferred where possible. Missing values are not treated as zero.',
'Incidents':'Hotspots group nearby incidents across laps. Numbers show frequency rank, not turn number. Select an area to review individual events. Brake and throttle show median time from section entry to cross 10% and 40%. MAD measures variation. Section summaries use complete filtered passes. Prior time differences use paired clean laps only.',
'Run settings':'Tune suggests changes. Export .stp is a separate, manual action. A/B compares two setups. Fork and shock limits are calibrated minimum lengths in mm, not total travel.',
'Rider sag':'Enter garage readings with Rider checked, in mm, before each run. Apex keeps the first recorded value as reference and flags drift of 2 mm or more. Recheck after spring or preload changes.',
'Tires':'Auto reads the matched BSB23 BMW setup. Without a file it checks setup name tags like F-SC1 R-SC0. Unsaved tire swaps require a manual selection. A numeric target overrides the chart. Reached means at least 2 continuous seconds within ±5 °C, using the median of three tread zones. This is a review threshold, not a compound specification.'}
def helpdot(parent,topic,side='left'):
    c=tk.Canvas(parent,width=19,height=19,bg=parent['bg'],highlightthickness=0,cursor='hand2',takefocus=1)
    c.create_oval(1,1,17,17,outline=MUTE)
    c.create_text(9,9,text='?',font=(FONT,9,'bold'),fill=INK)
    def explain(e):
        key=topic() if callable(topic) else topic
        w=tk.Toplevel(c);w.title('Apex  /  '+('Live data' if key=='Channels' else key));w.configure(bg=PANEL);w.transient(c.winfo_toplevel())
        label(w,"Live data" if key=="Channels" else key,12,LIME,True).pack(anchor='w',padx=18,pady=(15,5))
        body=label(w,HELP.get(key,HELP['Overview']),10)
        body.config(justify='left',wraplength=355);body.pack(padx=18,pady=6)
        button(w,'Got it',w.destroy).pack(anchor='e',padx=15,pady=12)
        w.bind('<Escape>',lambda e:w.destroy());w.resizable(False,False)
        w.geometry('+%d+%d'%(max(0,min(c.winfo_rootx(),c.winfo_screenwidth()-420)),max(0,min(c.winfo_rooty()+20,c.winfo_screenheight()-320))))
        w.focus_set()
    c.bind('<Button-1>',explain);c.bind('<Return>',explain)
    c.pack(side=side,padx=3)

class App:
    def __init__(self,root):
        self.root=root;root.configure(bg=BG);root.title('Apex 3.0 Preview 6   /   GP Bikes')
        self.icon=tk.PhotoImage(data=brand.ICON)
        root.iconphoto(True,self.icon)
        self.nextpaint=0;self.lap_audit=[]
        root.geometry(f'{min(1080,max(800,root.winfo_screenwidth()-100))}x{min(840,max(640,root.winfo_screenheight()-90))}');root.minsize(800,630)
        self.sock=self.rec=self.proposal=None
        self.index=performance.Index();self.net=Selector();self.compare={};self.learning=None
        self.finder=Finder();self.manual=None;self.active_key=None
        self.path='';self.alt='';self.mode='Tune';self.profile='';self.cap=3
        self.roads='';self.ends=['',''];self.reverse=False
        self.compounds=['Auto','Auto'];self.planned=0;self.inputs=['']*4;self.expanded=set()
        self.reset()
        outer=tk.Frame(root,bg=BG);outer.pack(fill='both',expand=True,padx=21,pady=13)
        self.header=h=row(outer);h.pack_configure(pady=(0,9))
        logo=tk.Canvas(h,bg=BG,width=46,height=34,bd=0,highlightthickness=0)
        logo.pack(side='left')
        logo.create_polygon(1,29,18,4,29,4,12,29,fill=LIME)
        logo.create_polygon(17,29,29,11,41,29,fill=LIME)
        label(h,'APEX',17,INK,True).pack(side='left')
        self.go=button(h,'Start run',self.toggle,True)
        self.go.pack(side='right',padx=(15,0))
        more=tk.Menubutton(h,text='Tools  ▾',bg=BG,fg=MUTE,activebackground=EDGE,activeforeground=LIME,
            font=(FONT,10,'bold'),cursor='hand2',padx=9,pady=8,relief='flat',takefocus=True)
        more.pack(side='right')
        self.tools=tk.Menu(more,tearoff=False,bg=PANEL,fg=INK,activebackground=EDGE,activeforeground=LIME,font=(FONT,10))
        more.config(menu=self.tools)
        self.tools.add_command(label='Load setup…',command=self.select)
        self.tools.add_command(label='Setup channels…',command=lambda:scopeui.Picker(self))
        self.tools.add_command(label='Run settings…',command=self.options)
        self.tools.add_separator()
        self.tools.add_command(label='Start listening',command=self.listen)
        for title,page in [('Live data','Channels'),('Garage','Garage'),('Balance & tires','Balance'),('Analysis','Evidence')]:
            self.tools.add_command(label=title,command=lambda t=page:self.display(t))
        self.session=tk.Menubutton(h,text='Session  ▾',bg=BG,fg=INK,activebackground=EDGE,activeforeground=LIME,
            font=(FONT,10,'bold'),cursor='hand2',padx=9,pady=8,relief='flat',takefocus=True)
        self.session.pack(side='right')
        menu=self.menu=tk.Menu(self.session,tearoff=False,bg=PANEL,fg=INK,activebackground=EDGE,activeforeground=LIME,font=(FONT,10))
        self.session.config(menu=menu)
        menu.add_command(label='Open session…',accelerator='Ctrl+O',command=self.open_session)
        menu.add_command(label='Save session…',accelerator='Ctrl+S',command=self.save_session)
        menu.add_separator()
        menu.add_command(label='Clear session',command=self.request_clear)
        root.bind('<Control-s>',lambda event:self.save_session())
        root.bind('<Control-o>',lambda event:self.open_session())
        self.state=label(h,'●   OFFLINE',9,MUTE,True);self.state.pack(side='left',padx=15)
        self.status=status=row(outer,BG,4);status.pack_forget()
        self.rate=label(status,'UDP 3001',9,MUTE)
        self.rate.pack(side='right')
        self.line=label(status,'',9,MUTE,width=1)
        self.line.pack(side='left',expand=True,fill='x')
        self.heat_refresh=0
        self.metrics=[];self.titles=[]
        self.strip=r=row(outer);r.pack_forget()
        for title in ['SPEED   /   KM/H','RIDING PHASE','LEAN ANGLE','INCIDENTS','SETUP INDEX']:
            cell=tk.Frame(r,bg=BG);cell.pack(side='left',expand=True,fill='x')
            hdr=tk.Frame(cell,bg=BG,height=21);hdr.pack(anchor='w')
            titlelabel=label(hdr,title,9,MUTE,True);titlelabel.pack(side='left');self.titles.append((titlelabel,title))
            if title in HELP:helpdot(hdr,lambda t=titlelabel:t.cget('text'))
            item=label(cell,'—',16,INK,True);item.pack(anchor='w')
            self.metrics.append(item)

        self.scope=adviser.defaults()
        self.file=label(outer,'Auto-detect setup',10,INK,True,width=1)
        self.nav=r=row(outer,pad=7)
        self.tabs={}
        for t in ['Overview','Incidents','Trends','Balance','Garage','Channels','Evidence','Detail']:
            b=button(r,dict(Overview='Summary',Incidents='Track',Channels='Live data',Evidence='Analysis',Detail='Change').get(t,t),lambda name=t:self.display(name));b.pack(side='left',padx=(0,5))
            b.config(padx=9);self.tabs[t]=b
        self.tabhelp=tk.Frame(r,bg=BG,width=1,height=1);self.tabhelp.pack(side='left')
        helpdot(self.tabhelp,lambda:self.tab)
        self.pending=None;self.review=None;self.restored=False;self.notice_until=0
        self.matchbtn=button(r,'Match setup',self.resolve,True)
        self.savebtn=button(r,'Export .stp…',self.review_export,True)
        self.dash=cockpit.Panel(outer,self)
        self.side=cockpit.Panel(outer,self,True)
        self.map=track.Track(outer);self.signs={};self.refresh=0
        pane=self.pane=tk.Frame(outer,bg=PANEL);pane.pack(fill='both',expand=True)
        self.sty=ttk.Style(root)
        if 'clam' in self.sty.theme_names():self.sty.theme_use('clam')
        self.sty.configure('Vertical.TScrollbar',background='#465557',troughcolor=PANEL,bordercolor=PANEL,arrowcolor=MUTE,lightcolor=PANEL,darkcolor=PANEL,arrowsize=11)
        bar=ttk.Scrollbar(pane);bar.pack(side='right',fill='y')
        self.box=tk.Text(pane,wrap='word',bg=PANEL,fg=INK,font=(FONT,11),height=4,padx=16,pady=12,bd=0,highlightthickness=0,spacing1=2,spacing3=2,yscrollcommand=bar.set)
        self.box.pack(fill='both',expand=True);bar.config(command=self.box.yview)
        self.box.tag_configure('head',foreground=LIME,font=(FONT,12,'bold'))
        self.box.tag_configure('dim',foreground=MUTE)
        self.box.tag_configure('sub',foreground=INK,font=(FONT,10,'bold'))
        self.box.tag_configure('action',foreground=INK,font=(FONT,12,'bold'),spacing1=12,spacing3=3)
        self.box.tag_configure('focuslink',foreground=AQUA,font=(FONT,9,'bold'),spacing1=2,spacing3=6)
        self.box.tag_configure('saved',foreground=AQUA,font=(FONT,10,'bold'),spacing3=9)
        self.box.tag_bind('saved','<Button-1>',lambda e:self.copy_setup())
        self.box.tag_bind('saved','<Enter>',lambda e:self.box.config(cursor='hand2'))
        self.box.tag_bind('saved','<Leave>',lambda e:self.box.config(cursor='arrow'))
        self.foot=label(outer,'',9,MUTE)
        self.tab='Overview'
        self.intro()
        root.bind('<Control-Return>',lambda e:self.toggle() if not root.grab_current() else None)
        root.bind('<Escape>',lambda e:self.display('Overview') if self.tab!='Overview' and not root.grab_current() else None)
        self.side.bind('<Escape>',lambda e:self.display('Overview'))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.poll()
    def intro(self):
        self.pages={'Overview':['#Ready for a baseline','The Index starts at 100. Riding stability updates live. Your first run with three clean laps sets the reference.',
          'Load a generated setup to compare symptoms. Keep Apex open. Clear resets learning.',
          '~No logs   /   New setups only   /   No TC or anti-wheelie changes'],
          'Incidents':['#No incidents yet','Timed events appear here after a run.'],
          'Balance':['#Chassis and tires','Enter rider sag and tire targets in Options. Finish a run to check them.'],'Trends':['#Riding trends','Finish a run for drive, braking and lap consistency.']}
        self.display('Overview')
    def copy_setup(self):
        if self.review and self.review[1].get('exported'):
            self.root.clipboard_clear()
            self.root.clipboard_append(self.review[1]['exported'])
            self.notice='Setup filename copied';self.notice_until=time.monotonic()+3
    def section(self,key):
        if key in self.map.sections:
            self.display('Incidents')
            self.map.show_section(key)
    def jump(self,k):
        if self.map.events:
            self.display('Incidents');self.map.choose(k)
    def request_clear(self):
        if self.rec:
            if self.rec.rows and not mb.askyesno('Discard this run?', 'Discard the active recording? Previous comparison history will stay in memory.'):return
            self.rec=None;self.lock(False);self.drop();self.intro()
            for m in self.metrics:m.config(text='—')
        elif not self.review or mb.askyesno('Reset Apex?', 'Clear this review and its comparison history? Saved files stay on disk.'):
            self.clear()
    def navigation(self):
        visible=['Overview']
        if self.review:visible+=['Incidents','Trends']
        elif self.sock and not self.rec:visible+=['Channels']
        if self.tab not in visible:visible.append(self.tab)
        key=(tuple(visible),bool(self.proposal or self.pending),bool(self.review),bool(self.rec),self.tab,bool(self.sock),bool(self.manual))
        if key==getattr(self,'navkey',None):return
        self.navkey=key
        self.tools.entryconfigure(4,label='Stop listening' if self.sock else 'Start listening')
        for i in (0,2,4):self.tools.entryconfigure(i,state='disabled' if self.rec else 'normal')
        self.tools.entryconfigure(7,state='normal' if self.rec or self.review or self.manual else 'disabled')
        self.tools.entryconfigure(8,state='normal' if self.review else 'disabled')
        if self.tab=='Channels' or (self.sock and not self.review):
            self.status.pack(after=self.header,fill='x',pady=(0,7))
        else:self.status.pack_forget()
        for b in self.tabs.values():b.pack_forget()
        self.tabhelp.pack_forget()
        self.tabhelp.pack(side='left')
        self.tabhelp.pack_propagate(True)
        for t in visible:
            b=self.tabs[t]
            b.config(text=('Summary' if self.review else 'Ride') if t=='Overview' else b['text'])
            b.pack(side='left',before=self.tabhelp,padx=(0,5))
        if self.tab=='Overview':self.tabhelp.pack_forget()
        if len(visible)==1:self.nav.pack_forget()
        else:self.nav.pack(fill='x',after=self.status if self.status.winfo_manager() else self.header,pady=(0,12))
        muted=bool(self.review and (self.proposal or self.pending))
        self.go.config(text='Finish run' if self.rec else 'Next run' if self.review else 'Start run',
            bg=EDGE if muted else INK if self.rec else LIME,fg=INK if muted else BG)
    def display(self,name):
        y=self.box.yview()[0] if name==self.tab and (name=='Channels' or (name=='Overview' and self.rec)) else 0
        self.tab=name
        if name=='Overview':self.side.selected=-1
        for t,b in self.tabs.items():
            b.original=PANEL if t==name else BG
            b.config(bg=b.original,fg=LIME if t==name else MUTE)
        self.menu.entryconfigure(0,state='disabled' if self.rec else 'normal')
        self.menu.entryconfigure(1,state='normal' if self.review or self.rec else 'disabled')
        self.menu.entryconfigure(3,label='Discard run…' if self.rec else 'Clear session…',state='normal' if self.review or self.rec or self.index.base else 'disabled')
        self.navigation()
        for (lab,original),reviewname in zip(self.titles,('CLEAN LAPS','BEST LAP','ON ROAD','INCIDENTS','SETUP INDEX')):
            lab.config(text=reviewname if self.review else original)
        if self.rec and name=='Overview':self.strip.pack(fill='x',after=self.header,pady=(4,10))
        else:self.strip.pack_forget()
        self.dash.pack_forget();self.side.pack_forget()
        if not self.review:self.side.delete('all');self.side.xy=[];self.side.targets=[]
        if name=='Overview' and not self.review:
            self.pane.pack_forget();self.map.pack_forget()
            for child in self.box.winfo_children():child.destroy()
            self.box.config(state='normal');self.box.delete('1.0','end');self.box.config(state='disabled')
            self.dash.pack(fill='both',expand=True);self.dash.paint()
            return
        if name=='Overview' and self.review:
            self.box.config(state='normal');self.box.delete('1.0','end');self.box.config(state='disabled')
            for child in self.box.winfo_children():child.destroy()
            self.pane.pack_forget();self.map.pack_forget()
            self.side.pack(fill='both',expand=True);self.side.paint()
            return
        if name=='Evidence':self.pages[name]=self.pages['Overview']
        if name=='Incidents':
            self.pane.pack_forget()
            self.map.pack(fill='both',expand=True)
            (self.map.cards if self.map.cards.winfo_manager() else self.map.list).focus_set()
            return
        self.map.pack_forget()
        self.pane.pack(fill='both',expand=True)
        if name=='Channels':
            live=self.last and time.monotonic()-self.last<1
            self.pages[name]=channels.view(self.current if live else None,self.proxy,self.rec.session.selected.sense.signs() if self.rec else self.signs)
        else:self.pages.pop('Channels',None)
        for child in self.box.winfo_children():child.destroy()
        self.box.config(state='normal',cursor='arrow');self.box.delete('1.0','end')
        if name=='Balance' and not self.rec and not self.review:
            self.pages[name]=(['#Setup tires','~'+self.manual[0].name]+garage.tire_rows(self.manual[1])+
                ['~Targets come from the saved setup. Ride to measure tread temperatures.'] if self.manual else ['#Load a setup to inspect tires.'])
        if name=='Garage':
            try:
                data=self.review[0].base if self.review and not self.review[0].conflict else self.manual[1] if self.manual and not self.review and not self.rec else read_setup(self.path) if self.path and not self.review else None
                self.pages[name]=garage.overview(data,bike(data)) if data else ['#Waiting for a saved live setup.']
            except Exception as ex:self.pages[name]=['#Setup unavailable',str(ex)]
            if self.review and 'guide' in self.review[1]:self.pages[name]=adviser.view(self.review[1])+self.pages[name]
        def toggle(key):
            self.expanded.symmetric_difference_update({key})
            y=self.box.yview()[0]
            self.display(name)
            self.box.yview_moveto(y)
        rows=[]
        for item in self.pages.get(name,[]):
            if isinstance(item,tuple) and item[0]=='fold':
                _,key,caption,content=item
                rows.append(('toggle',key,caption))
                if key in self.expanded:rows.extend(content)
            else:rows.append(item)
        for line in rows:
            if isinstance(line,tuple) and line[0] in ('jump','section'):
                _,k,caption=line
                key=line[0]+str(k).replace(' ','')
                fn=self.jump if line[0]=='jump' else self.section
                self.box.tag_bind(key,'<Button-1>',lambda e,n=k,action=fn:action(n))
                self.box.tag_bind(key,'<Enter>',lambda e:self.box.config(cursor='hand2'))
                self.box.tag_bind(key,'<Leave>',lambda e:self.box.config(cursor='arrow'))
                self.box.insert('end',caption+'  ›\n',('focuslink',key))
                continue
            if isinstance(line,tuple):
                _,key,caption=line
                self.box.tag_configure(key,foreground='#77d7e1',font=(FONT,10,'bold'),spacing1=8,spacing3=5)
                self.box.tag_bind(key,'<Button-1>',lambda e,k=key:toggle(k))
                self.box.tag_bind(key,'<Enter>',lambda e:self.box.config(cursor='hand2'))
                self.box.tag_bind(key,'<Leave>',lambda e:self.box.config(cursor='arrow'))
                self.box.insert('end',('▾  ' if key in self.expanded else '▸  ')+caption+'\n',key)
                continue
            if isinstance(line,list):
                charts.draw(self.box,line)
                continue
            tag={'#':'head','~':'dim','*':'sub'}.get(line[:1])
            if line.startswith('*Saved '):tag='saved'
            if line.startswith('*0') and line[1:3].isdigit():tag='action'
            self.box.insert('end',(line[1:] if tag else line)+'\n',tag or '')
        self.box.config(state='disabled');self.box.yview_moveto(y)
    def reset(self):
        self.proxy=proxy.Proxy();self.arrivals=deque();self.source=None
        self.packets=self.bad=self.frames=0;self.last=None;self.current=None
    def listen(self):
        if self.rec:return
        if self.sock:
            self.sock.close();self.sock=None;self.reset();self.tools.entryconfigure(4,label='Start listening')
            self.finder=Finder();self.active_key=None
            if not self.manual:
                self.path=self.profile=''
                if not self.restored:self.file.config(text='Auto-detect setup',fg=MUTE)
            else:self.file.config(text=self.manual[0].name,fg=MUTE)
            self.line.config(text='Listener stopped.')
            if self.tab=='Channels' and not self.review:self.display('Overview')
            self.navigation();return
        self.reset()
        try:
            self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            self.sock.bind(('127.0.0.1',3001));self.sock.setblocking(False)
            self.tools.entryconfigure(4,label='Stop listening');self.navigation()
        except OSError as e:
            if self.sock:self.sock.close()
            self.sock=None;mb.showerror('UDP 3001 unavailable',str(e))
    def follow(self,f):
        rec=self.rec
        if not rec and (self.restored or self.pending):return
        if rec and (not rec.auto or rec.stopped or rec.conflicting_bike):return
        if rec:
            key=(rec.live_setup,rec.model,rec.track)
        else:
            key=(f.setup,f.bike,f.track)
        setup,model,track_id=key
        if not filename(setup) or not bike_key(model):
            if not self.manual and not (rec and rec.base):
                self.path=self.profile=''
                self.file.config(text=leaf(setup) or 'Waiting for live setup',fg=MUTE)
            return
        if rec and rec.base:
            from benchmark import tires
            pair=' / '.join(t or '?' for t,_ in tires(rec))
            self.file.config(text='Live  ·  '+rec.path.name+'    '+pair,fg=LIME)
            return
        old=self.path
        if not rec and self.active_key and self.active_key!=key:
            self.finder=Finder()
        self.active_key=key
        result=None
        if self.manual:
            p,data=self.manual
            if filename(p.name)==filename(setup) and bike_key(bike(data))==bike_key(model):
                result=(p,data);status='Live'
            else:self.manual=None
        if not result:result,status=self.finder.search(key)
        if rec:rec.lookup_status=status
        if result:
            p,data=result
            if rec:rec.bind(p,data)
            self.path=str(p);self.profile=bike(data)
            self.file.config(text='Live  ·  '+p.name,fg=LIME)
        else:
            self.path=self.profile=''
            self.file.config(text=leaf(setup)+'  ·  '+status,fg=AMBER)
        if old!=self.path and self.tab=='Garage':self.display('Garage')
    def select(self):
        p=stp()
        if not p:return
        if self.pending:return self.resolve(p)
        try:
            data=read_setup(p);self.profile=bike(data);self.manual=(Path(p),data)
        except Exception as e:mb.showerror('Setup',str(e));return
        self.path=p;self.review=None;self.restored=False
        self.file.config(text=Path(p).name,fg=MUTE)
        self.map.load([],[],{});self.signs={};self.intro();self.display("Garage")
        self.drop()
    def drop(self):
        self.pending=None;self.matchbtn.pack_forget()
        self.proposal=None;self.savebtn.pack_forget()
    def save_session(self):
        if not self.rec and not self.review:
            mb.showinfo('Save session','Start a run or open a session first.');return
        name=fd.asksaveasfilename(parent=self.root,title='Save Apex session',defaultextension='.apex',
            initialfile=time.strftime('Apex-%Y%m%d-%H%M%S.apex'),filetypes=[('Apex session','*.apex')])
        if not name:return
        try:
            if self.rec:
                # Evaluate an independent copy, leaving the live filters and learning untouched.
                rec,index,comparison=deepcopy((self.rec,self.index,self.compare))
                rec.session.pending.clear()
                rec.session.last_dt=0
                r=rec.finish()
                assessment=index.report(rec,r)
                if r.get('proposal'):r['checkpoint']=True
            else:
                rec,r,assessment=self.review
                index,comparison=self.index,self.compare
            if r.get('proposal') and not r.get('exported'):r=dict(r,checkpoint=True)
            options=dict(incident_open=self.map.mode=='events',scope=self.scope,planned=self.planned,targets=self.inputs[2:],roads=self.roads,ends=self.ends,reverse=self.reverse,cap=self.cap)
            state=sessionfile.capture(rec,r,assessment,index,comparison,options,self.map.idx)
            sessionfile.save(name,state)
            self.notice='Saved   ·   '+Path(name).name
            self.notice_until=time.monotonic()+6
        except Exception as ex:mb.showerror('Session not saved',str(ex))
    def open_session(self):
        if self.rec:return
        name=fd.askopenfilename(parent=self.root,title='Open Apex session',filetypes=[('Apex session','*.apex')])
        if not name:return
        try:
            state,index,rec=sessionfile.load(name)
            settings=state['settings']
            scope=adviser.settings(settings.get('scope'))
            roads,ends,reverse,cap=(settings[k] for k in ('roads','ends','reverse','cap'))
            parse_ids(roads);parse_limits(ends)
            if cap not in (1,2,3):raise ValueError('Invalid setup limit.')
            r=state['report'];assessment=state['assessment']
            if self.review and not mb.askyesno('Open session','Replace the current analysis with '+Path(name).name+'?'):return
            self.clear()
            self.set_scope(scope);rec.scope=dict(scope)
            self.index=index;self.net=rec.net;self.compare=state['comparison']
            self.roads,self.ends,self.reverse,self.cap=roads,ends,reverse,cap
            self.planned=settings.get('planned',0)
            self.inputs=['']*4;self.compounds=['Auto','Auto']
            self.mode='Tune';self.alt=''
            self.restored=True
            self.manual=None;self.profile=rec.model;self.path=''
            self.file.config(text='Session  ·  '+(rec.live_name or Path(name).stem),fg=LIME)
            self.metrics[4].config(text=performance.badge(assessment,r))
            self.show_run(rec,r,assessment)
            if r.get('matchable') or r.get('checkpoint'):
                self.pending=(rec,r,assessment)
                self.matchbtn.pack(side='right',padx=4)
            self.map.choose(int(state['position']))
            if not settings.get('incident_open'):self.map.overview()
            self.notice_until=0
        except Exception as ex:mb.showerror('Cannot open session',str(ex))
    def options(self):
        w=tk.Toplevel(self.root);w.title('Apex  /  Options');w.config(bg=BG);w.transient(self.root)
        w.grab_set()
        outer=tk.Frame(w,bg=BG);outer.pack(padx=18,pady=12)
        h=row(outer);label(h,'Run settings',14,LIME,True).pack(side='left');helpdot(h,'Run settings')
        mode=tk.StringVar(value=self.mode);cap=tk.IntVar(value=self.cap)
        def radios(p,values,var):
            for x in values:tk.Radiobutton(p,text=str(x),value=x,variable=var,bg=BG,fg=INK,selectcolor=EDGE,activebackground=BG,activeforeground=LIME,font=(FONT,10)).pack(side='left')
        r=row(outer,pad=3);radios(r,['Tune','A/B'],mode);label(r,'     Max changes',10,MUTE).pack(side='left');radios(r,[1,2,3],cap)
        alt=tk.StringVar(value=self.alt)
        def picker(title,v):
            r=row(ab_box,pad=2)
            label(r,title,9).pack(side='left')
            def pick():
                a=stp()
                if a:v.set(a)
            button_small=tk.Button(r,text='Browse',bg=EDGE,fg=INK,bd=0,padx=9,command=pick)
            button_small.pack(side='right')
            entry(r,v,29).pack(side='right',padx=6,ipady=2)
        ab_box=tk.Frame(outer,bg=BG)
        def switch(*args):
            if mode.get()=='A/B':ab_box.pack(fill='x',before=surface_row)
            else:ab_box.pack_forget()
        surface_row=row(outer,pad=6)
        mode.trace_add('write',switch)
        switch()
        picker('Other setup for A/B',alt)
        r=surface_row
        vals=[tk.StringVar(value=i) for i in [self.roads]+self.ends]
        for v,name in zip(vals,['Road IDs','Fork limit (mm)','Shock limit (mm)']):
            label(r,name,9,MUTE).pack(side='left');entry(r,v).pack(side='left',padx=5,ipady=3)
        label(outer,'Blank road IDs use the dominant surface. Fork and shock limits are optional.',9,MUTE).pack(anchor='w')
        fuel=row(outer,pad=4);planned=tk.StringVar(value=str(self.planned or ''))
        label(fuel,'Planned laps',10,INK,True).pack(side='left')
        entry(fuel,planned,6).pack(side='left',padx=8)
        label(fuel,'Optional fuel estimate includes one reserve lap.',9,MUTE).pack(side='left')
        fields=[tk.StringVar(value=x) for x in self.inputs]
        for idx,title,unit in [(0,'Rider sag','mm'),(2,'Tires','°C')]:
            h=row(outer,pad=4)
            label(h,title,10,INK,True).pack(side='left');helpdot(h,title)
            for j,n in enumerate(('Front','Rear')):
                label(h,n+' '+unit,9,MUTE).pack(side='left',padx=7)
                entry(h,fields[idx+j],6).pack(side='left',ipady=3)
        from benchmark import CHART
        h=row(outer,pad=4)
        label(h,'BSB tires',10,INK,True).pack(side='left')
        choices=[tk.StringVar(value=v) for v in self.compounds]
        for i,n in enumerate(('Front','Rear')):
            label(h,n,9,MUTE).pack(side='left',padx=7)
            ttk.Combobox(h,textvariable=choices[i],values=['Auto',*CHART[i]],state='readonly',width=14).pack(side='left')
        label(outer,'Auto reads the saved BSB23 BMW setup. Manual selections and °C apply to one run.',9,MUTE).pack(anchor='w')
        label(outer,'Garage direction',11,LIME,True).pack(anchor='w',pady=(12,2))
        label(outer,'Apex can try up to three settings, one to three steps each.',9,MUTE).pack(anchor='w')
        rev=tk.BooleanVar(value=self.reverse)
        tk.Checkbutton(outer,text='Invert rebound response (override BMW damping table)',variable=rev,bg=BG,fg=INK,selectcolor=EDGE,activebackground=BG,activeforeground=LIME).pack(anchor='w',pady=5)
        def apply():
            try:
                roads=vals[0].get()
                if any(i<=0 for i in parse_ids(roads)):raise ValueError('Use positive surface IDs.')
                ends=[v.get() for v in vals[1:]]
                parse_limits(ends)
                values=[v.get().strip() for v in fields]
                if any(v and not 0<float(v)<(150 if i<2 else 200) for i,v in enumerate(values)):raise ValueError('Check sag and tire targets.')
                laps=int(planned.get().strip() or '0')
                if not 0<=laps<=999:raise ValueError('Check planned laps.')
                self.planned=laps
                self.compounds=[v.get() for v in choices]
                self.inputs=values
                for i,v in enumerate(choices):
                    if v.get()!='Auto' and v.get() not in CHART[i]:raise ValueError('Invalid tire selection.')
                self.roads=roads;self.ends=ends;self.cap=cap.get()
                self.mode=mode.get();self.alt=alt.get();self.reverse=rev.get()
                w.destroy()
            except Exception as e:mb.showerror('Options',str(e),parent=w)
        button(outer,'Apply options',apply,True).pack(anchor='e')
    def lock(self,on):
        self.navkey=None
        self.go.config(text='Finish run' if on else 'Start run',bg='#f4f6ee' if on else LIME)
        self.navkey=None
    def clear(self):
        self.lap_audit=[];self.expanded.clear()
        self.compounds=['Auto','Auto'];self.inputs=['']*4
        self.rec=None;self.drop();self.review=None;self.restored=False;self.notice_until=0;self.index=performance.Index();self.net=Selector();self.learning=None;self.compare.clear()
        self.map.load([],[],{});self.signs={}
        if not self.path:self.file.config(text='Auto-detect setup',fg=MUTE)
        self.lock(False);self.intro()
        for m in self.metrics:m.config(text='—')
    def toggle(self):
        if self.rec:return self.finish()
        if not self.sock:self.listen()
        if not self.sock:return
        self.lap_audit=[]
        try:
            ab=self.mode=='A/B'
            if ab and not self.alt:raise ValueError('Choose the other setup in Options.')
            if not ab:self.compare.clear();self.learning=None
            if not ab:
                self.finder=Finder()
                if self.manual:
                    p,_=self.manual
                    try:self.manual=(p,read_setup(p))
                    except (OSError,ValueError):self.manual=None
            path=self.path if ab or (self.manual and not self.current) else None
            self.rec=Recording(self.compare,path,self.cap,parse_limits(self.ends),self.alt if ab else None,parse_ids(self.roads),self.net,self.reverse)
            self.rec.prior=self.index.last
            self.rec.scope=dict(self.scope)
            self.rec.planned=self.planned
            self.rec.sag=parse_limits(self.inputs[:2])
            self.rec.targets=parse_limits(self.inputs[2:]) if any(self.inputs[2:]) else None
            self.rec.compounds=self.compounds;self.compounds=['Auto','Auto']
            self.inputs=['']*4
        except Exception as e:mb.showerror('Start run',str(e));return
        self.review=None;self.restored=False;self.drop();self.lock(True)
        for m in self.metrics:m.config(text='—')
        self.map.load([],[],{});self.signs={}
        self.metrics[4].config(text='100.00')
        self.pages={'Overview':['#Analyzing in RAM','A two-second delay protects the analysis from pre-crash data.','~Finish to see click changes. Single events are manual trials only.']}
        self.display('Overview')
    def set_scope(self,values):
        self.scope=adviser.settings(values)
        self.nextpaint=0
        self.tools.entryconfigure(1,label='Setup channels…'+('  •' if self.scope!=adviser.defaults() else ''))
        if self.rec:self.rec.scope=dict(self.scope)
        elif self.review:
            rec,r,assessment=self.review
            rec.scope=dict(self.scope)
            if 'guide' not in r or r.get('exported'):return
            tab=self.tab;pos=self.map.idx
            self.savebtn.pack_forget()
            if rec.path and rec.base and not rec.trial and not rec.conflict and r.get('eligible') and still_available(rec.path,rec.base):
                rec.propose(r,refresh=True)
            else:
                r['proposal']=None
                adviser.rank(rec,r,None if rec.conflict else rec.base)
                if self.restored and rec.base and r.get('eligible') and not r.get('comparison') and any(d for f,t,d in r['trials']):
                    r['checkpoint']=True
                    self.pending=(rec,r,assessment)
                    self.matchbtn.pack(side='right',padx=4)
                r['trials']=[(f,t,None) for f,t,d in r['trials']]
            self.show_run(rec,r,assessment)
            self.map.choose(pos)
            if tab!='Overview':self.display(tab)
    def review_export(self):
        if not self.proposal or not self.review:return
        rec,r,_=self.review
        try:dest=next(versioned(self.proposal.path))
        except OSError as e:mb.showerror('Export unavailable',str(e));return
        w=tk.Toplevel(self.root);w.title('Apex  /  Export setup');w.config(bg=BG);w.transient(self.root)
        w.grab_set();w.resizable(False,False)
        frame=tk.Frame(w,bg=BG);frame.pack(padx=22,pady=18)
        heading=label(frame,'New setup',14,INK,True);heading.pack(anchor='w')
        label(frame,'Source   ·   '+self.proposal.path.name,10,MUTE).pack(anchor='w',pady=(4,12))
        label(frame,'New file   ·   '+dest.name,10,LIME,True).pack(anchor='w',pady=(0,9))
        choices={}
        for f,text,data in r['trials']:
            if data is None:
                label(frame,('Export off   ·   ' if f.get('excluded_export') else 'Manual only   ·   ')+text,9,MUTE).pack(anchor='w',pady=4);continue
            flag=tk.BooleanVar(value=True)
            choices[f['issue']]=flag
            tk.Checkbutton(frame,text=text,variable=flag,bg=BG,fg=INK,activebackground=BG,activeforeground=LIME,selectcolor=EDGE,font=(FONT,10,'bold')).pack(anchor='w',pady=4)
        label(frame,'Saved beside the original. Your source file stays unchanged.',9,MUTE).pack(anchor='w',pady=12)
        buttons=row(frame)
        def write():
            selected=[k for k,v in choices.items() if v.get()]
            if not selected:return mb.showinfo('Export','Select at least one change.',parent=w)
            if self.save(selected):w.destroy()
        confirm=button(buttons,'Write new .stp',write,True);confirm.pack(side='right')
        def update(*_):
            count=sum(v.get() for v in choices.values())
            heading.config(text=f"New setup   ·   {count} change"+('' if count==1 else 's'))
            confirm.config(state='normal' if count else 'disabled',bg=LIME if count else EDGE)
        for flag in choices.values():flag.trace_add('write',update)
        update()
        button(buttons,'Cancel',w.destroy).pack(side='right',padx=8)
        w.bind('<Escape>',lambda e:w.destroy())
    def save(self,selected=None):
        if not self.proposal:return
        try:
            from engine import plan,Proposal
            original=self.proposal
            rec,r,_=self.review
            chosen=list(original.ids if selected is None else selected)
            allowed={f['issue'] for f,t,d in r['trials'] if d is not None and self.scope.get(adviser.channel(f))==3 and rec.scope.get(adviser.channel(f))==3}
            if not chosen or not set(chosen)<=set(original.ids).intersection(allowed):raise ValueError('Select only eligible primary changes.')
            rows=[(f,t,d) for f,t,d in r['trials'] if d is not None and f['issue'] in chosen]
            data,ids=plan(original.base,{f['issue']:d for f,t,d in rows},chosen,rec.cap)
            if ids!=chosen:raise ValueError('Selection contains conflicting changes.')
            p=Proposal(original.path,original.base,data,ids,original.tag)
            if original.learning:
                memory,context,episodes,_=original.learning
                p.learning=memory,context,episodes,', '.join(adviser.channel(f) for f,t,d in rows)
            out=p.save()
            original.written=True
            r['exported']=out.name;r['written_steps']=[text for f,text,d in rows]
            r['proposal']=None;r.pop('checkpoint',None)
            lines=self.pages['Overview']
            lines[:]=[x for x in lines if not (isinstance(x,str) and 'No file written yet.' in x)]
            at=1 if lines and lines[0].startswith('#Recommended') else 0
            lines[at:at]=['*Saved '+out.name+'    ·    Copy name',('fold','written','Written changes',r['written_steps'])]
            self.compare.clear();self.alt=str(p.path);self.drop();self.display('Overview')
            return True
        except Exception as e:mb.showerror('Setup unchanged',str(e))
    def finish(self):
        rec,self.rec=self.rec,None
        self.lock(False)
        try:
            if self.current and rec.auto and not rec.base:
                self.rec=rec
                try:self.follow(self.current)
                finally:self.rec=None
            r=rec.finish()
            assessment=self.index.report(rec,r)
            self.metrics[4].config(text=performance.badge(assessment,r))
            rec.session=None
            for k in ('passes','gates'):r.pop(k,None)
            if r.get('matchable'):
                self.pending=(rec,r,assessment)
                self.matchbtn.pack(side='right',padx=4)
            self.show_run(rec,r,assessment)
        except Exception as e:mb.showerror('Evaluation',str(e))
    def resolve(self,p=None):
        if not self.pending:return
        rec,r,assessment=self.pending
        opts={'initialdir':str(rec.path.parent)} if rec.path else {}
        p=p or fd.askopenfilename(title='Match '+(rec.live_name or 'recorded setup'),filetypes=[('GP Bikes setup','*.stp')],**opts)
        if not p:return
        try:
            data=read_setup(p)
            if rec.model and bike_key(bike(data))!=bike_key(rec.model):raise ValueError('Choose a setup for '+rec.model)
            if r.get('checkpoint') and rec.base!=data:raise ValueError('Choose the unchanged setup from the saved run.')
            alias=filename(Path(p).name)!=rec.reported_setup
            if alias and not mb.askyesno('Confirm setup',f"GP Bikes reported {rec.live_name or 'no setup name'}.\nUse {Path(p).name} as the setup you rode?"):return
            rec.match(p,allow_alias=alias)
            insights.matched_tires(rec,r)
            r.pop('checkpoint',None)
            rec.propose(r)
            self.path=p;self.profile=rec.model;self.manual=(rec.path,rec.base);self.file.config(text=rec.path.name)
            self.drop();r.pop('matchable',None)
            if alias:self.restored=True
            self.show_run(rec,r,assessment)
        except Exception as ex:mb.showerror('Setup unchanged',str(ex))
    def show_run(self,rec,r,assessment):
        try:
            self.expanded.clear()
            self.review=(rec,r,assessment)
            self.side.focus=None
            self.proposal=r['proposal']
            lines=['#'+r['reason'],f"~{len(r['events'])} incidents    /    {r['moving_s']:.1f} s eligible    /    {r['excluded']:.1f} s excluded    /    Road {r['roads']}"]
            self.signs=r['signs']
            advice={}
            cost=r['cost']
            score=f'{cost:.3f} s/min   ·   Estimated loss' if cost is not None else 'Estimated loss   /   More evidence needed'
            lines.insert(1,'~'+score)
            if rec.conflict or rec.conflicting_bike:
                lines.insert(1,'*Match setup to select the file you rode. No file written.' if r.get('matchable') else '~No file written. Check the bike and setup before your next run.')
                if rec.conflict and rec.conflict!=r['reason']:lines.insert(0,'#'+rec.conflict)
                lines+=assessment[:2]
            else:lines=assessment[:2]+lines
            if rec.stopped and not rec.conflicting_bike:lines.insert(0,'~'+rec.stopped)
            decisions=r.get('trials',[])
            if decisions:
                if '#Recommended garage changes' in lines:lines.remove('#Recommended garage changes')
                top=['#Recommended changes   /   '+str(len(decisions))]
                details=[]
                for rank,(f,step,variant) in enumerate(decisions,1):
                    i=f['issue']
                    for start in f['event_ids']:advice[start,i]=step
                    if f.get('manual'):
                        top.extend([f'*{rank:02}    '+step+'   ·   manual trial',f['metric'],'~'+f['reference']])
                        if 'focus' in f and f['focus']<len(r['events']):top.append(('jump',f['focus'],'View incident'))
                        details.extend(['*'+f['channel'],f['metric'],'~'+f['reference']])
                        continue
                    if f.get('incident'):
                        n=f['affected']
                        evidence=f"{n} event{'s' if n!=1 else ''}   ·   {f['duration']:.2f} s total   ·   {f['example']}"
                        level=f"{n} event{'s' if n!=1 else ''}   ·   {f['duration']:.2f} s total"
                        sizing='Preliminary trial. No matched time comparison.'
                        if f.get('severity') and i not in (4,5,25,26):sizing=f"Median severity {f['severity']:.2f}× trigger. No matched time comparison."

                    else:
                        evidence=f"{f['affected']}/{f['total']} passes   ·   +{f['loss']:.3f} s median"
                        level=evidence
                        sizing=f"Clean-pass MAD {f['spread']:.3f} s   ·   loss threshold {f['noise']:.3f} s   ·   observed loss {f['loss']/f['noise']:.1f}× threshold"

                    top.append(f'*{rank:02}    '+step+('   ·   export off' if f.get('excluded_export') else '   ·   manual trial' if variant is None else ''))
                    top.extend([f['metric'],'~'+f['phase']+'   ·   '+level+'   ·   '+f.get('confidence','Low')+' confidence'])
                    top.append('~'+coach.expectation(f))
                    if f.get('input_note'):top.append('~'+f['input_note'])
                    if f.get('cold'):top.append('~'+f['cold'])
                    if 'focus' in f and 0<=f['focus']<len(r['events']):
                        e=r['events'][f['focus']]
                        location=(f"{f['returns']} passes here    ·    " if f.get('returns',0)>1 else '')
                        top.append(('jump',f['focus'],location+e['when']+'    View incident'))
                    if f.get('sag_warning'):top.append('~Check sag first. This trial may increase the drift.')
                    details.append('*'+ISSUES[i]+'   /   '+evidence)
                    if f.get('chart'):details.append(f['chart'])
                    if f.get('reference'):details.append('~'+f['reference'])
                    if f.get('past'):top.append('~Prior single-setting trials '+('support this direction.' if f['past']>0 else 'worsened this symptom. Manual review only.'))
                    details.extend(['~'+sizing,REASON[i]])
                extra=r.get('extras',[])
                if extra:
                    more=['~Separate trials only. These are excluded from the setup file.']
                    for rank,(f,text,_) in enumerate(extra,len(decisions)+1):
                        more.extend([f'*{rank:02}    '+text,f['metric'],'~'+f.get('reference',f['phase'])])
                        if f.get('sag_warning'):more.append('~Check sag before trying this change.')
                    top.append(('fold','extras',f'Optional changes   ·   {len(extra)}',more))
                top.append(('fold','reason','Why these changes?',details))
                if len(r.get('guide',{}))>len(decisions)+len(extra):top.append('~Garage shows additional alternatives by setting.')
                if r.get('matchable'):top.insert(1,'*Match setup to check which changes can be exported.')
                lines=top+[('fold','runinfo','Run details',lines)]
            if r.get('feedback'):
                trial=['#Previous trial']+r['feedback']+([r['chart']] if r.get('chart') else [])
                if decisions:lines+=[('fold','previous','Previous trial   ·   '+r['feedback'][0],trial)]
                else:lines=trial+lines
            if r.get('outcomes'):lines.append(('fold','targets','Results by adjustment',r['outcomes']))
            if r.get('decision'):
                title,proof,tip=r['decision']
                lines=['#'+title,proof,'~'+tip]+lines
            if self.proposal:
                self.savebtn.pack(side='right',padx=6)
                lines.insert(1,f'~{len(self.proposal.ids)} eligible for export   ·   No file written yet.')
            if r.get('comparison'):lines.append(r['comparison'])
            if self.mode=='A/B' and r['reason'].startswith('A  ·') and not r.get('switched'):
                r['switched']=True
                self.path,self.alt=self.alt,self.path
                self.file.config(text=Path(self.path).name)
            if not decisions and cost is not None:lines.append('~Lower is better. Repeated losses per timed minute, with overlaps counted once.')
            seen={item[0]['issue'] for item in list(r.get('trials',[]))+list(r.get('extras',[]))}
            restricted=any(level<2 for level in rec.scope.values())
            for f in ([] if restricted else r['findings']):
                i=f['issue']
                if (f['gate'],i,f['phase']) in advice or i in seen or f['score']<=0:continue
                seen.add(i)
                if len(seen)>3:break
                i=f['issue']
                tip=HINT.get(i) or 'Review the incident on the map before changing setup.'
                advice[f['gate'],i,f['phase']]=tip
                lines.extend([f"*Review only   ·   {ISSUES[i]}   /   {f['phase']}",f"{tip}   ·   +{f['loss']:.3f} s on {f['affected']}/{f['total']} passes"])
            if not decisions and not r['findings'] and r['events']:
                totals={}
                for e in r['events']:
                    n,t=totals.get(e['index'],(0,0))
                    totals[e['index']]=(n+1,t+e['duration'])
                for i,(n,t) in sorted(totals.items(),key=lambda kv:-kv[1][1])[:3]:
                    lines.append(f'*{ISSUES[i]}   ·   {n} events   /   {t:.2f} s')
                    if not restricted:lines.append('~'+(HINT.get(i) or REASON[i]))
                lines.append('Open Incidents to locate each event.')
            if not r['line'] and r['events']:lines.append('~No finish crossing detected. Cross the line with timing packets enabled for lap times.')
            balance,trends=insights.pages(r)
            chassis,progress=coach.pages(r)
            balance+=chassis
            c=r.get('coach',{})
            if c.get('style'):progress.append(('fold','baseline','Your riding baseline',coach.baseline(r)))
            if c.get('positive'):
                item=c['positive'][0]
                lines.append(('section',c['links'][item],'Worth repeating   ·   '+item))
            trends=progress+(['#Adjustment review']+r['outcomes'] if r.get('outcomes') else [])+trends
            if 'balance' in r:
                if not decisions:lines.append('*'+insights.tireline(r))
                if any(f.get('pair') or f['issue'] in (17,30) for f,t,v in decisions):
                    lines.append('~Check rider sag before and after this trial. See Balance.')
            import benchmark
            trends=benchmark.lines(r.get('rides',[]))+trends
            trends+=['#Setup performance']+assessment+r.get('lap_lines',[])
            if not decisions and not r.get('feedback') and r.get('events'):lines.append('~See Trends for lap details and Balance for chassis checks.')
            if self.restored and not self.proposal:
                if r.get('exported'):
                    lines.insert(0,'*Previously saved   ·   '+r['exported'])
                    if r.get('written_steps'):lines.insert(1,('fold','written','Written changes',r['written_steps']))
                elif r.get('checkpoint'):lines.insert(0,'*Match setup to review file export options.')
                lines.insert(0,'~Saved session   /   '+rec.track+'   ·   '+rec.model)
            if restricted:
                for e in r['events']:
                    advice.setdefault((e['start'],e['index']),'Telemetry only')
            self.map.load(r['lines'],r['events'],advice,r['line'],r.get('sections'),r.get('section_xy'),rec.track,len(r.get('audit',[])))
            self.map.set_bench(r.get('rides',[]))
            if '#Setup performance' in trends:
                pos=trends.index('#Setup performance')
                trends=trends[:pos]+[('fold','performance','Score details',assessment),('fold','times','Lap times',r.get('lap_lines',[]))]
            self.pages={'Overview':lines,'Balance':balance,'Trends':trends}
            self.display('Overview')
            self.metrics[3].config(text=str(len(r['events'])))
            self.metrics[4].config(text=performance.badge(assessment,r))

        except Exception as e:mb.showerror('Evaluation',str(e))
    def poll(self):
        now=time.monotonic()
        for _ in range(250 if self.sock else 0):
            try:p=self.sock.recv(65535)
            except BlockingIOError:break
            except OSError:
                self.clear();self.listen();break
            self.packets+=1;self.arrivals.append(now)
            kind='Bridge' if p[:4] in (b'GPB1',b'LAP1') else 'Native'
            if self.source and self.source!=kind:continue
            meta=None
            try:
                if kind=='Native':
                    p=self.proxy.parse(p)
                    meta=self.proxy.metadata
                    if self.rec:
                        event=self.proxy.values.get(b'evnt',{})
                        self.rec.session.motor=tuple(event.get(k,0) for k in ('Gears','Limiter RPM','Shift RPM'))
                    if p is None:self.bad+=1;continue
                    if not p:continue
                f=self.rec.receive(p,meta) if self.rec else decode(p,meta)
            except (ArithmeticError,ValueError,IndexError,struct.error):
                self.bad+=1;continue
            if f:
                self.frames+=1;self.current=f;self.source=kind;self.last=now
            elif p[:4] not in (b'LAP1',b'FIN1'):self.bad+=1
        while self.arrivals and now-self.arrivals[0]>1:self.arrivals.popleft()
        live=self.last is not None and now-self.last<1
        state='OFFLINE' if not self.sock else 'LIVE' if live else 'SIGNAL LOST' if self.last else 'LISTENING'
        self.state.config(text='' if self.review or not self.sock else '●   '+('RECORDING' if self.rec and live else state),fg=LIME if live else AMBER if self.sock else MUTE)
        self.rate.config(text='' if not self.sock else f"UDP 3001     ·     {self.packets:,} packets     ·     {len(self.arrivals)} / s"+(f'   ·   {self.bad} unknown' if self.bad else ''))
        self.navigation()
        if not live:
            self.line.config(text='Waiting for GP Bikes' if self.sock else '',fg=MUTE)
            self.current=None
            if self.sock and not self.manual and not self.restored and not self.pending and not self.review:self.file.config(text='Auto-detect setup',fg=MUTE)
            self.metrics[0].config(text='—');self.metrics[2].config(text='—')
            if self.last:self.line.config(text='Waiting for fresh data.')
        if live:
            f=self.current
            self.metrics[0].config(text=f'{3.6*f.speed:.0f}')
            self.metrics[2].config(text=f'{abs(f.lean):.1f}°')
            self.follow(f)
            message=warning(f,self.path,self.profile) if self.path else ''
            self.line.config(fg=AMBER if message else MUTE,text=message or f"{f.bike or 'GP Bikes'}    /    {f.track or 'Track unknown'}")
        if self.review and not self.rec:
            recorded,result,_=self.review
            self.line.config(text='   /   '.join(x for x in (recorded.track,recorded.model,recorded.live_name) if x) or 'Run review',fg=MUTE)
            laps=[l for l in result.get('audit',[]) if not l['reason']]
            self.metrics[0].config(text=str(len(laps)))
            self.metrics[1].config(text=clock(min(l['time'] for l in laps)) if laps else '—')
            self.metrics[2].config(text=clock(result['moving_s']))
        if self.rec:
            s=self.rec.session
            self.metrics[1].config(text=s.selected.phase.name if live else '—')
            self.metrics[3].config(text=str(len(s.selected.events)))
            assessment,report=performance.preview(self.index,self.rec)
            self.lap_audit=report['audit']
            self.metrics[4].config(text=performance.badge(assessment,report))
            if now>self.heat_refresh or 'Balance' not in self.pages:
                self.heat_refresh=now+.75
                self.pages['Balance']=['#Tire temperature   /   live']+['*'+n+'    '+state+'    '+detail for n,state,detail,share in insights.tires_for(self.rec)]+['~Filtered riding only. Finish for chassis and sag comparisons.']
                if self.tab=='Balance':self.display('Balance')
            self.pages['Trends']=assessment+report['lap_lines']
            view=assessment[:3]+['~Live   ·   2 s crash filter   /   Finish locks the clean-lap score.']+report['lap_lines'][-3:]
            if self.pages.get('Overview')!=view:
                self.pages['Overview']=view
                if self.tab=='Trends':self.display(self.tab)
        if self.tab=='Overview' and not self.review and now>self.nextpaint:
            self.nextpaint=now+(.25 if self.rec else .6)
            self.dash.paint()
        if self.tab=='Channels' and now>self.refresh:
            self.refresh=now+.35;self.display('Channels')
        note=self.notice if now<self.notice_until else self.rec.rejected if self.rec else ''
        if note:
            self.foot.config(text=note,fg=AMBER if self.rec else AQUA)
            if not self.foot.winfo_manager():self.foot.pack(side='bottom',fill='x',after=self.header,pady=(7,0))
        else:self.foot.pack_forget()
        self.root.after(50,self.poll)
    def close(self):
        self.clear()
        if self.sock:self.sock.close()
        self.root.destroy()

def parse_ids(txt):
    return {int(x.strip()) for x in txt.split(',') if x.strip()}
def parse_limits(values):
    limits=[float(x) if x.strip() else None for x in values]
    if any(x is not None and not 0<x<1500 for x in limits):raise ValueError('Check length limits.')
    return limits
if __name__=='__main__':
    root=tk.Tk();ui=App(root);root.mainloop()
