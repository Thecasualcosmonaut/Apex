"""Channel permissions. Disabling a prerequisite clears dependent permissions."""
import tkinter as tk
from tkinter import ttk
from cockpit import BG,PANEL,INK,MUTE,LIME,FONT,DIV
import adviser
GROUPS={
'Fork':['Front springs','Front compression','Front rebound','Front preload','Front oil'],
'Shock':['Rear spring','Rear low-speed compression','Rear high-speed compression','Rear rebound','Rear preload'],
'Geometry':['Steering damper','Rear ride height','Rake angle','Steer offset','Fork offset','Fork height','Swingarm pivot','Swingarm length index','Rod length'],
'Tires':['Front pressure','Rear pressure','Front compound','Rear compound'],
'Brakes':['Front leverage','Front master cylinder','Front disc','Rear master cylinder','Rear disc'],
'Engine & launch':['Engine braking','Engine mapping','Fuel','Launch RPM','Launch disable gear'],
'Drivetrain':['Rear sprocket','Front sprocket','Primary ratio','Slipper clutch']+[f'Gear {i} ratio' for i in range(1,7)]}
def change(level,column,checked,limit):
    return min(limit,max(level,column) if checked else min(level,column-1))

class Picker(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app.root)
        self.history=[];self.app=app;self.values=dict(app.scope);self.limits=adviser.defaults()
        self.title('Apex   /   Setup channels');self.transient(app.root);self.configure(bg=BG)
        self.geometry(f"700x{min(720,self.winfo_screenheight()-90)}");self.minsize(640,430)
        self.grab_set();self.bind('<Escape>',lambda _:self.destroy())
        def frame(parent,pad=0):
            f=tk.Frame(parent,bg=BG);f.pack(fill='x',pady=pad);return f
        def label(parent,title,size=10,color=INK,strong=False):
            return tk.Label(parent,text=title,bg=parent['bg'],fg=color,font=(FONT,size,'bold' if strong else 'normal'),anchor='w')
        def btn(p,title,fn,primary=False):
            return tk.Button(p,text=title,command=fn,bg=LIME if primary else DIV,fg=BG if primary else INK,relief='flat',bd=0,highlightthickness=0,font=(FONT,10,'bold'),cursor='hand2',padx=11,pady=6)
        body=tk.Frame(self,bg=BG);body.pack(fill='both',expand=True,padx=18,pady=14)
        title=frame(body)
        label(title,'Setup channels',15,INK,True).pack(side='left')
        self.undo_btn=btn(title,'Undo',self.undo);self.undo_btn.pack(side='right')
        self.bind('<Control-z>',lambda e:self.undo() if e.widget is not entry else None)
        label(body,'Export includes suggestions and analysis. A dash means manual adjustment only.',10).pack(anchor='w',pady=(5,0))
        tools=frame(body,10)
        self.query=tk.StringVar()
        label(tools,'Find',9,MUTE).pack(side='left')
        entry=tk.Entry(tools,textvariable=self.query,width=18,bg=PANEL,fg=INK,insertbackground=LIME,font=(FONT,10),relief='flat')
        entry.pack(side='left',padx=6,ipady=6)
        self.category=tk.StringVar(value='All groups')
        pick=ttk.Combobox(tools,state='readonly',values=['All groups',*GROUPS],textvariable=self.category,width=17)
        pick.pack(side='left',ipady=3)
        btn(tools,'Reset all',self.reset).pack(side='right')
        self.only=tk.BooleanVar()
        tk.Checkbutton(tools,text='Writable only',font=(FONT,9),variable=self.only,command=self.filter,
            bg=BG,fg=INK,selectcolor=PANEL,activebackground=BG,activeforeground=LIME,highlightthickness=0,bd=0).pack(side='left',padx=7)
        head=frame(body)
        self.shown=label(head,'',10,MUTE,True);self.shown.pack(side='left')
        tk.Frame(head,width=16,bg=BG).pack(side='right')
        self.columns={}
        for i,title in [(3,'Export'),(2,'Suggest'),(1,'Analyze')]:
            holder=tk.Frame(head,width=92,height=34,bg=BG);holder.pack(side='right');holder.pack_propagate(False)
            b=btn(holder,title,lambda j=i:self.bulk(j));b.pack(fill='both',expand=True,padx=2);self.columns[i]=b
        self.hint=label(body,'',9,MUTE);self.hint.pack(anchor='w',pady=(3,5))
        for col,b in self.columns.items():
            b.bind('<Enter>',lambda e,i=col:self.describe(i))
            b.bind('<Leave>',lambda e:self.describe())
        bottom=frame(body);bottom.pack_configure(side='bottom',pady=(10,0))
        self.count=label(bottom,'',9,MUTE);self.count.pack(side='left')
        btn(bottom,'Apply',self.apply,True).pack(side='right')
        btn(bottom,'Cancel',self.destroy).pack(side='right',padx=6)
        area=tk.Frame(body,bg=PANEL);area.pack(fill='both',expand=True)
        c=self.canvas=tk.Canvas(area,bg=PANEL,highlightthickness=0,bd=0)
        bar=ttk.Scrollbar(area,command=c.yview);bar.pack(side='right',fill='y')
        c.config(yscrollcommand=bar.set);c.pack(side='left',fill='both',expand=True)
        self.rows=tk.Frame(c,bg=PANEL);win=c.create_window(0,0,anchor='nw',window=self.rows)
        c.bind('<Configure>',lambda e:c.itemconfigure(win,width=e.width))
        self.rows.bind('<Configure>',lambda e:c.configure(scrollregion=c.bbox('all')))
        for key in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.bind(key,lambda e:c.yview_scroll(-1 if e.num==4 or e.delta>0 else 1,'units'))
        self.empty=label(self.rows,'No matching settings. Clear your filters to see all channels.',10,MUTE)
        self.restore=btn(self.rows,'Clear filters',self.unfilter)
        self.widgets={};self.flags={};self.headings={}
        for group,names in GROUPS.items():
            self.headings[group]=label(self.rows,group,10,LIME,True)
            for name in names:
                row=self.widgets[name]=tk.Frame(self.rows,bg=PANEL)
                label(row,name,10).pack(side='left',padx=8);row.pack_propagate(False);row.configure(height=32)
                for col in (3,2,1):
                    cell=tk.Frame(row,bg=PANEL,width=92,height=30);cell.pack(side='right');cell.pack_propagate(False)
                    if col>self.limits[name]:
                        label(cell,'—',10,MUTE).pack(expand=True);continue
                    flag=self.flags[name,col]=tk.BooleanVar()
                    tick=tk.Checkbutton(cell,variable=flag,command=lambda n=name,i=col:self.flip(n,i),
                       cursor='hand2',bg=PANEL,fg=LIME,activebackground=DIV,selectcolor='#283438',highlightthickness=1,highlightbackground=PANEL,highlightcolor=LIME,bd=0)
                    tick.pack(expand=True,fill='both')
                    tick.bind('<FocusIn>',lambda e,r=row:self.reveal(r))
        self.query.trace_add('write',self.filter);self.category.trace_add('write',self.filter)
        self.filter();self.refresh();entry.focus_set()
    def reveal(self,row):
        c=self.canvas;y=row.winfo_y();top=c.canvasy(0);h=c.winfo_height()
        if y<top or y+32>top+h:c.yview_moveto(max(0,y-h/2)/max(1,self.rows.winfo_height()))
    def describe(self,i=None):
        if i:
            names=[n for n in self.visible if self.limits[n]>=i]
            off=all(self.values[n]>=i for n in names)
            action=['','analysis and all permissions','suggestions and export','export'][i] if off else ['','analysis','suggestions and analysis','export, suggestions and analysis'][i]
            msg=('Disable ' if off else 'Enable ')+action+' for '+str(len(names))+' visible settings.'
        else:msg='Column buttons change all visible settings. You confirm exports separately.'
        self.hint.config(text=msg)
    def unfilter(self):
        self.only.set(False);self.query.set('');self.category.set('All groups')
    def filter(self,*_):
        self.visible=[]
        for item in self.rows.winfo_children():item.pack_forget()
        for group,names in GROUPS.items():
            if self.category.get() not in ('All groups',group):continue
            matches=[n for n in names if (not self.only.get() or self.limits[n]==3) and self.query.get().strip().casefold() in n.casefold()]
            if not matches:continue
            self.headings[group].pack(anchor='w',padx=8,pady=(8,3))
            for n in matches:self.widgets[n].pack(fill='x')
            self.visible.extend(matches)
        if not self.visible:
            self.empty.pack(pady=(28,12));self.restore.pack()
        self.shown.config(text=f'Settings   ·   {len(self.visible)}')
        self.canvas.yview_moveto(0)
        self.refresh()
    def undo(self):
        if self.history:self.values=self.history.pop();self.refresh()
    def remember(self):
        self.history=(self.history+[self.values.copy()])[-50:]
    def flip(self,n,i):
        self.remember()
        self.values[n]=change(self.values[n],i,self.flags[n,i].get(),self.limits[n]);self.refresh()
    def bulk(self,i):
        names=[n for n in self.visible if self.limits[n]>=i]
        if not names:return
        self.remember()
        on=not all(self.values[n]>=i for n in names)
        for n in names:self.values[n]=change(self.values[n],i,on,self.limits[n])
        self.refresh()
    def reset(self):
        if self.values!=self.limits:self.remember();self.values=self.limits.copy();self.refresh()
    def refresh(self):
        for (n,i),v in self.flags.items():v.set(self.values[n]>=i)
        self.undo_btn.config(state='normal' if self.history else 'disabled',disabledforeground=MUTE)
        self.describe()
        counts=[sum(v>=i for v in self.values.values()) for i in (1,2,3)]
        self.count.config(text='Analyze %d     ·     Suggest %d     ·     Export %d'%tuple(counts))
        for i,btn in self.columns.items():
            btn.config(state='normal' if any(self.limits[n]>=i for n in self.visible) else 'disabled')
    def apply(self):
        self.app.set_scope(self.values)
        self.destroy()
