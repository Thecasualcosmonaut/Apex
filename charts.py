"""Small inline charts. Numeric measurements stay in the accompanying text."""
import tkinter as tk
BG='#192024';RAIL='#34434a';MUTED='#aec1c9';MINT='#c2fa78';BLUE='#72d4df';GOLD='#ffbd79'
def draw(parent,chart):
    kind,*data=chart
    h={'history':90,'share':24,'compare':54,'trigger':36,'bins':16}[kind]
    width=max(280,parent.winfo_width()-48)
    if kind=="history":width=max(320,min(640,parent.winfo_toplevel().winfo_width()-155))
    c=tk.Canvas(parent,height=h,width=width,bg=BG,bd=0,highlightthickness=0)
    def render(w):
        c.delete('all')
        def text(x,y,s,color=MUTED,anchor='w'):
            c.create_text(x,y,text=s,anchor=anchor,font=('Segoe UI',9),fill=color)
        def line(x,y,end,color,weight=6):
            if end>x:c.create_line(x,y,end,y,fill=color,width=weight,capstyle='round')
        if kind=='history':
            runs=data[0];lo=min(v for n,v in runs);hi=max(v for n,v in runs)
            margin=max(.1,(hi-lo)*.15)
            def y(v):return 65-43*(v-lo+margin)/(hi-lo+2*margin)
            pts=[(24+(w-48)*i/(len(runs)-1),y(v)) for i,(n,v) in enumerate(runs)]
            c.create_line(*pts,fill=BLUE,width=2)
            for i,((name,v),(x,z)) in enumerate(zip(runs,pts)):
                c.create_oval(x-3,z-3,x+3,z+3,fill=MINT,outline='')
                if i in (0,len(pts)-1) or w/len(pts)>60:text(x,z-14,f'{v:.2f}',MINT,'center')
            text(1,79,'Setup Index   ·   last '+str(len(runs))+' comparable runs')
            text(w-3,79,'Latest',MINT,'e')
        elif kind=='share':
            ratio,caption=data
            text(0,11,caption)
            line(114,11,w-57,RAIL)
            line(114,11,114+(w-171)*ratio,BLUE)
            text(w-3,11,f'{ratio:.0%}',MINT,'e')
        elif kind=='trigger':
            actual,limit,normal,unit=data
            scale=max(actual,limit*1.25,normal or 0)*1.08
            def pos(v):return 8+v/scale*(w-16)
            line(8,9,w-8,RAIL)
            line(8,9,pos(actual),GOLD)
            x=pos(limit)
            c.create_line(x,0,x,18,width=2,fill='#fff')
            if normal is not None:
                x=pos(normal);c.create_oval(x-4,5,x+4,13,fill=BLUE,outline=BG)
            text(3,26,'Measured',GOLD)
            text(98,26,'│ Trigger','#fff')
            if normal is not None:text(w-5,26,f'● Clean {normal:.2f}{unit}',BLUE,'e')
        elif kind=='compare':
            before,after=data
            for i,v in enumerate((before,after)):
                y=13+25*i
                text(3,y,'Before' if not i else 'After')
                line(74,y,w-74,RAIL,8)
                line(74,y,74+(w-148)*min(1,v),BLUE if not i else MINT if after<before else GOLD,8)
                text(w-3,y,f'{v:.1%}',anchor='e')
        else:
            x=0
            for val,col in zip(data,('#db8959','#f6c18d','#53616a','#6dc6c8','#6496de')):
                end=x+(w-2)*val/max(.001,sum(data))
                if end>x:c.create_rectangle(x,2,end,14,fill=col,outline='')
                x=end
    render(width)
    c.bind('<Configure>',lambda e:render(e.width))
    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):
        c.bind(event,lambda e:parent.yview_scroll(-3 if e.num==4 or e.delta>0 else 3,'units'))
    parent.window_create('end',window=c,stretch=False)
    parent.insert('end','\n')
