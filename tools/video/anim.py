import cairo, math, json, subprocess, sys, wave, numpy as np
VO, PFX, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W,H,FPS=1440,900,25
BG=(0.043,0.059,0.078); INK=(0.925,0.91,0.882); MUT=(0.49,0.52,0.565); TEAL=(0.204,0.82,0.749); RED=(1,0.353,0.306); AMB=(0.957,0.698,0.243); DIM=(0.16,0.19,0.23)
lines=dict(json.load(open('/tmp/vo/script.json')))
def dur(f): return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
vd={k:dur(f'{VO}/{PFX}{k}.wav') for k in lines}
def eo(x): x=max(0,min(1,x)); return 1-(1-x)**3
def eio(x): x=max(0,min(1,x)); return 3*x*x-2*x*x*x
def seg(p,a,b): return max(0,min(1,(p-a)/(b-a))) if b>a else float(p>=a)
def col(c,a=1): return (*c,a)
def font(ctx,size,bold=False,mono=False):
    ctx.select_font_face('JetBrains Mono' if mono else 'Inter',cairo.FONT_SLANT_NORMAL,cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(size)
def text(ctx,s,x,y,size,c=INK,a=1,bold=False,mono=False,align='l'):
    font(ctx,size,bold,mono); e=ctx.text_extents(s)
    if align=='c': x-=e.x_advance/2
    elif align=='r': x-=e.x_advance
    ctx.set_source_rgba(*c,a); ctx.move_to(x,y); ctx.show_text(s); return e.x_advance
def rrect(ctx,x,y,w,h,r):
    ctx.new_sub_path(); ctx.arc(x+w-r,y+r,r,-math.pi/2,0); ctx.arc(x+w-r,y+h-r,r,0,math.pi/2); ctx.arc(x+r,y+h-r,r,math.pi/2,math.pi); ctx.arc(x+r,y+r,r,math.pi,1.5*math.pi); ctx.close_path()
def line(ctx,pts,c,w=3,a=1,dash=None):
    if len(pts)<2: return
    ctx.set_source_rgba(*c,a); ctx.set_line_width(w); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_dash(dash or [])
    ctx.move_to(*pts[0]); [ctx.line_to(*q) for q in pts[1:]]; ctx.stroke(); ctx.set_dash([])
def dot(ctx,x,y,r,c,a=1): ctx.new_path(); ctx.set_source_rgba(*c,a); ctx.arc(x,y,r,0,2*math.pi); ctx.fill()
def glow(ctx,x,y,r,c,a):
    ctx.new_path(); g=cairo.RadialGradient(x,y,0,x,y,r); g.add_color_stop_rgba(0,*c,a); g.add_color_stop_rgba(1,*c,0); ctx.set_source(g); ctx.arc(x,y,r,0,2*math.pi); ctx.fill()
def img(path):
    return cairo.ImageSurface.create_from_png(path)
SFX=[]  # (kind, abs time)
# ---------- scenes: draw(ctx,p,t,d) ----------
def s_hook(ctx,p,t,d):
    # thermometer
    x0,y0,hh=300,170,520; temp=30+25*eio(seg(p,0.05,0.55))
    rrect(ctx,x0-22,y0,44,hh,22); ctx.set_source_rgba(*DIM,1); ctx.fill()
    dot(ctx,x0,y0+hh+30,48,DIM)
    hot=temp>=55
    c=RED if hot else AMB
    lvl=(temp-25)/35
    rrect(ctx,x0-12,y0+hh-hh*lvl,24,hh*lvl+20,12); ctx.set_source_rgba(*c,1); ctx.fill(); dot(ctx,x0,y0+hh+30,36,c)
    for k in range(30,61,5):
        yy=y0+hh-hh*(k-25)/35; line(ctx,[(x0+30,yy),(x0+46,yy)],MUT,2); text(ctx,f'{k}',x0+56,yy+6,18,MUT,mono=True)
    if hot:
        f=seg(p,0.55,0.6); pulse=0.5+0.5*math.sin(t*14)
        glow(ctx,x0,y0+hh+30,160,RED,0.35*pulse)
    text(ctx,f'{temp:4.1f}°C',820,420,150,RED if hot else INK,bold=True,mono=True,align='c')
    if hot:
        a=eo(seg(p,0.56,0.64)); text(ctx,'BMS ALARM',820,520,44,RED,a,bold=True,mono=True,align='c')
        text(ctx,'the scooter is already at its cut-off',820,580,30,MUT,eo(seg(p,0.66,0.8)),align='c')
    # scooter
    sx=1500-900*eo(seg(p,0.0,0.5)) + (40*eo(seg(p,0.6,0.95)))
    sc(ctx,sx,780,MUT if hot else INK)
def sc(ctx,x,y,c):
    ctx.set_source_rgba(*c,1); ctx.set_line_width(5)
    ctx.new_path(); ctx.arc(x-60,y,24,0,2*math.pi); ctx.stroke(); ctx.new_path(); ctx.arc(x+70,y,24,0,2*math.pi); ctx.stroke()
    line(ctx,[(x-60,y),(x-20,y-10),(x+40,y-10),(x+70,y)],c,5); line(ctx,[(x+40,y-10),(x+60,y-80),(x+80,y-80)],c,5); ctx.new_path(); rrect(ctx,x-45,y-48,70,30,8); ctx.fill()
def s_problem(ctx,p,t,d):
    text(ctx,'inside the pack',120,150,26,MUT,eo(seg(p,0,0.1)),mono=True)
    ox,oy=150,260; cw,chh,g=110,180,24
    for i in range(6):
        a=eo(seg(p,i*0.03,0.1+i*0.03)); x=ox+i*(cw+g)
        rrect(ctx,x,oy+20*(1-a),cw,chh,14); ctx.set_source_rgba(*DIM,a); ctx.fill()
        rrect(ctx,x+cw/2-18,oy-14+20*(1-a),36,16,4); ctx.set_source_rgba(*MUT,a); ctx.fill()
    # busbars
    for i in range(5):
        x=ox+i*(cw+g)+cw/2; x2=x+cw+g; bad=(i==2)
        heat=eio(seg(p,0.2,0.85)) if bad else 0
        c=tuple(MUT[j]+(RED[j]-MUT[j])*heat for j in range(3))
        line(ctx,[(x,oy-6),(x2,oy-6)],c,10)
        if bad:
            glow(ctx,(x+x2)/2,oy-6,60+90*heat,RED,0.5*heat)
            for k in range(5):
                ph=(t*0.9+k/5)%1; hx=(x+x2)/2+(k-2)*22; hy=oy-30-110*ph
                ctx.set_source_rgba(*RED,heat*(1-ph)); ctx.set_line_width(3); ctx.move_to(hx,hy); ctx.curve_to(hx+10,hy-12,hx-10,hy-24,hx,hy-36); ctx.stroke()
            text(ctx,f'R  +{int(160*heat)} mΩ',(x+x2)/2,oy-150,34,RED,seg(p,0.2,0.3),bold=True,mono=True,align='c')
    # temperature chart
    cx,cy,cw2,ch=150,560,980,230
    line(ctx,[(cx,cy+ch),(cx+cw2,cy+ch)],MUT,2,eo(seg(p,0.3,0.4)))
    text(ctx,'pack temperature',cx,cy-10,22,MUT,eo(seg(p,0.3,0.4)),mono=True)
    yl=cy+ch-ch*(55-30)/30; line(ctx,[(cx,yl),(cx+cw2,yl)],RED,2,0.8*eo(seg(p,0.3,0.4)),[10,8]); text(ctx,'55°C',cx+cw2+12,yl+8,22,RED,eo(seg(p,0.3,0.4)),mono=True)
    q=seg(p,0.35,0.92); pts=[]
    for i in range(int(200*q)+1):
        u=i/200; T=33+20*u**2.2+0.6*math.sin(u*40); pts.append((cx+cw2*u,cy+ch-ch*(T-30)/30))
    line(ctx,pts,AMB,4)
    text(ctx,'you find out last',cx+cw2,cy-14,34,INK,eo(seg(p,0.8,0.92)),bold=True,align='r')
def s_idea(ctx,p,t,d):
    a=eo(seg(p,0,0.12)); text(ctx,'OHMEN',W/2,190,96,INK,a,bold=True,mono=True,align='c')
    text(ctx,'a live circuit model for every pack',W/2,245,28,TEAL,eo(seg(p,0.08,0.2)),align='c')
    # circuit path drawn on
    y=430; pts=[(260,y),(420,y)]
    zz=[(420+i*14,y+(-18 if i%2 else 18)) for i in range(1,10)]+[(560,y)]
    pts+=zz+[(640,y),(640,y-70),(900,y-70),(900,y),(980,y),(640,y),(640,y+70),(900,y+70),(900,y),(1180,y)]
    # simpler: draw sequential polyline progressively
    seqpts=[(260,y),(420,y)]+zz+[(640,y)]
    q=seg(p,0.15,0.55); L=len(seqpts)-1; n=q*L; part=seqpts[:int(n)+1]
    if int(n)<L: a0=seqpts[int(n)]; b0=seqpts[int(n)+1]; f=n-int(n); part.append((a0[0]+(b0[0]-a0[0])*f,a0[1]+(b0[1]-a0[1])*f))
    line(ctx,part,TEAL,5)
    rc=seg(p,0.4,0.6)
    if rc>0:
        ctx.set_source_rgba(*TEAL,eo(rc)); ctx.set_line_width(5)
        line(ctx,[(640,y),(640,y-70),(700,y-70)],TEAL,5,eo(rc)); line(ctx,[(820,y-70),(900,y-70),(900,y),(1180,y)],TEAL,5,eo(rc))
        line(ctx,[(640,y),(640,y+70),(745,y+70)],TEAL,5,eo(rc)); line(ctx,[(775,y+70),(900,y+70),(900,y)],TEAL,5,eo(rc))
        rrect(ctx,700,y-90,120,40,6); ctx.set_source_rgba(*TEAL,eo(rc)); ctx.set_line_width(5); ctx.stroke()
        line(ctx,[(745,y+45),(745,y+95)],TEAL,5,eo(rc)); line(ctx,[(775,y+45),(775,y+95)],TEAL,5,eo(rc))
    r0=66+0.8*math.sin(t*3)+0.4*math.sin(t*11)
    text(ctx,f'R0 {r0:5.1f} mΩ',490,y-50,26,INK,eo(seg(p,0.35,0.45)),mono=True,align='c')
    text(ctx,'R1 · τ',760,y-110,24,MUT,eo(seg(p,0.5,0.6)),mono=True,align='c')
    # stream
    sa=eo(seg(p,0.55,0.7)); line(ctx,[(200,700),(1240,700)],DIM,26,sa)
    for k in range(14):
        xx=200+((t*220+k*80)%1040); dot(ctx,xx,700,7,TEAL,sa)
    text(ctx,'every pack · every second · inside the stream',W/2,770,26,MUT,sa,mono=True,align='c')
NODES=[('ohmen-pulse','input connector',170,300,TEAL),('voltstream_.telemetry','topic',520,300,MUT),('ohmen-core','custom transform',870,300,TEAL),('ohmen-threshold','55°C rule',870,560,RED),('health · alerts · metrics','topics',1180,300,MUT),('baseline','topic',1180,560,MUT)]
EDGES=[(0,1),(1,2),(1,3),(2,4),(3,5)]
def s_condense(ctx,p,t,d):
    text(ctx,'LIVE ON CONDENSE',120,150,26,TEAL,eo(seg(p,0,0.08)),bold=True,mono=True)
    text(ctx,'workspace VoltStream · Hackathon Kafka cluster',120,190,24,MUT,eo(seg(p,0.03,0.12)),mono=True)
    order=[0,1,2,4,3,5]
    for idx,ni in enumerate(order):
        a=eo(seg(p,0.05+idx*0.1,0.15+idx*0.1)); nm,sub,x,y,c=NODES[ni]; w=250; h=86
        rrect(ctx,x-w/2,y-h/2+16*(1-a),w,h,12); ctx.set_source_rgba(*(DIM),a); ctx.fill()
        rrect(ctx,x-w/2,y-h/2+16*(1-a),w,h,12); ctx.set_source_rgba(*c,a*0.9); ctx.set_line_width(2.5); ctx.stroke()
        text(ctx,nm,x,y-4+16*(1-a),17 if len(nm)>16 else 24,INK,a,bold=True,mono=True,align='c'); text(ctx,sub,x,y+26+16*(1-a),18,MUT,a,align='c')
        if ni in (0,2,3): dot(ctx,x+w/2-18,y-h/2+18,6,TEAL,a*(0.6+0.4*math.sin(t*6)))
    for (i,j) in EDGES:
        a=eo(seg(p,0.15+0.08*max(i,j),0.3+0.08*max(i,j)))
        _,_,x1,y1,_=NODES[i]; _,_,x2,y2,_=NODES[j]
        if y1!=y2: pts=[(x1+125 if x1<x2 else x1,y1),(x1+175,y1),(x1+175,y2),(x2-125,y2)]
        else: pts=[(x1+125,y1),(x2-125,y2)]
        line(ctx,pts,MUT,2,0.6*a)
        # flowing dots
        if a>0.5:
            segs=list(zip(pts[:-1],pts[1:])); L=sum(math.dist(u,v) for u,v in segs)
            for k in range(4):
                s=((t*160+k*L/4)%L)
                for u,v in segs:
                    l=math.dist(u,v)
                    if s<=l: dot(ctx,u[0]+(v[0]-u[0])*s/l,u[1]+(v[1]-u[1])*s/l,5,RED if (i,j) in [(1,3),(3,5)] else TEAL,a); break
                    s-=l
    text(ctx,'same topic, two judges: physics vs the 55°C rule',W/2,760,30,INK,eo(seg(p,0.75,0.88)),align='c')
SHOTS=[('/tmp/vid/s1_canvas.jpg','3 apps · all Running',(380,55,1220,545)),('/tmp/vid/s3_topics.jpg','7 topics · team prefix voltstream_',None),('/tmp/vid/s4_health.jpg','voltstream_.health · live records',None)]
_shot={}
def s_ui(ctx,p,t,d):
    k=min(2,int(p*3)); q=p*3-k
    path,cap,crop=SHOTS[k]
    if path not in _shot:
        from PIL import Image
        im=Image.open(path).convert('RGB')
        if crop: im=im.crop(crop)
        r=min(1200/im.width,640/im.height); im=im.resize((int(im.width*r),int(im.height*r)),Image.LANCZOS); im.save('/tmp/v3/_s.png'); _shot[path]=img('/tmp/v3/_s.png')
    s=_shot[path]; z=1+0.05*q; a=eo(seg(q,0,0.15))
    ctx.save(); ctx.translate(W/2,450); ctx.scale(z,z); ctx.translate(-s.get_width()/2,-s.get_height()/2+30*(1-a))
    ctx.set_source_surface(s,0,0); ctx.paint_with_alpha(a); ctx.restore()
    rrect(ctx,W/2-330,800,660,56,28); ctx.set_source_rgba(*BG,0.9*a); ctx.fill()
    text(ctx,cap,W/2,838,26,TEAL,a,bold=True,mono=True,align='c')
    text(ctx,'REAL CONDENSE UI',120,90,20,MUT,1,mono=True)
def chart_xy(m,v,lo,hi,y0,h): return 140+1160*m/30, y0+h-h*(v-lo)/(hi-lo)
WARN_M=7.6; ALARM_M=WARN_M+17+59/60
def r0_at(m): return 66 if m<6 else 66+130*(1-math.exp(-(m-6)/5))
def temp_at(m): return 38+17*(m/ALARM_M)**1.6 if m<=ALARM_M else 55+0.3*(m-ALARM_M)
def s_race(ctx,p,t,d,split):
    # split: fraction of scene where VO05 ends
    mnow = WARN_M*1.25*eio(seg(p,0.05,split)) if p<split else WARN_M*1.25+(30-WARN_M*1.25)*eio(seg(p,split,split+(1-split)*0.6))
    text(ctx,'THE RACE · WB07-E103',120,110,24,MUT,1,bold=True,mono=True)
    # lane 1
    y1,h1=170,250; text(ctx,'Ohmen: resistance vs its own normal',140,y1-12,22,TEAL,1,mono=True)
    xa,ya=chart_xy(0,66*1.3,40,220,y1,h1); xb,_=chart_xy(30,0,40,220,y1,h1); line(ctx,[(xa,ya),(xb,ya)],AMB,2,0.9,[10,8]); text(ctx,'watch',xb+10,ya+6,18,AMB,mono=True)
    pts=[chart_xy(m/10,r0_at(m/10),40,220,y1,h1) for m in range(0,int(mnow*10)+1)]; line(ctx,pts,TEAL,4)
    # lane 2
    y2,h2=520,250; text(ctx,'plain rule: pack temperature',140,y2-12,22,RED,1,mono=True)
    xa,ya=chart_xy(0,55,30,60,y2,h2); line(ctx,[(xa,ya),(xb,ya)],RED,2,0.9,[10,8]); text(ctx,'55°C',xb+10,ya+6,18,RED,mono=True)
    pts=[chart_xy(m/10,temp_at(m/10),30,60,y2,h2) for m in range(0,int(mnow*10)+1)]; line(ctx,pts,AMB,4)
    if mnow>=6: x,_=chart_xy(6,0,0,1,0,0); text(ctx,'fault injected',x,y1+h1+26,18,MUT,1,mono=True,align='c'); line(ctx,[(x,y1),(x,y1+h1)],MUT,1,0.5,[4,6])
    if mnow>=WARN_M:
        x,y=chart_xy(WARN_M,r0_at(WARN_M),40,220,y1,h1); dot(ctx,x,y,9,TEAL); glow(ctx,x,y,60,TEAL,0.4)
        line(ctx,[(x,y1),(x,y2+h2)],TEAL,2,0.8)
        text(ctx,'OHMEN WARNS',x+12,y1+20,22,TEAL,1,bold=True,mono=True)
    if mnow>=ALARM_M:
        x,y=chart_xy(ALARM_M,55,30,60,y2,h2); dot(ctx,x,y,9,RED); glow(ctx,x,y,70,RED,0.5*(0.5+0.5*math.sin(t*12)))
        line(ctx,[(x,y1),(x,y2+h2)],RED,2,0.8); text(ctx,'55°C ALARM',x-12,y2+h2+30,22,RED,1,bold=True,mono=True,align='r')
    if mnow>WARN_M:
        xw,_=chart_xy(WARN_M,0,0,1,0,0); xn,_=chart_xy(min(mnow,ALARM_M),0,0,1,0,0); yb=470
        line(ctx,[(xw,yb),(xn,yb)],INK,3)
        lead=(min(mnow,ALARM_M)-WARN_M)*60; mm,ss=int(lead//60),int(lead%60)
        text(ctx,f'{mm}m {ss:02d}s',(xw+xn)/2,yb-12,40 if mnow<ALARM_M else 56,INK,1,bold=True,mono=True,align='c')
        if mnow>=ALARM_M: text(ctx,'earlier',(xw+xn)/2,yb+40,26,TEAL,eo(seg(p,0.9,0.97)),bold=True,align='c')
    text(ctx,'simulated time (min)',1300,y2+h2+60,18,MUT,1,mono=True,align='r')
def s_bench(ctx,p,t,d):
    text(ctx,'BENCHMARK · 20 FAULTY + 20 HEALTHY SIMULATED PACKS',120,150,22,MUT,1,mono=True)
    for i in range(40):
        a=eo(seg(p,0.05+i*0.008,0.1+i*0.008)); x=160+(i%10)*56; y=260+(i//10)*56; faulty=i<20
        c=(TEAL if faulty else DIM) if p>0.1+i*0.008 else DIM
        dot(ctx,x,y,18,c,a)
        if faulty and a>0.5: line(ctx,[(x-7,y),(x-2,y+6),(x+8,y-6)],BG,3,a)
    text(ctx,'caught',160,520,24,MUT,eo(seg(p,0.3,0.4)),mono=True)
    vals=[('20 / 20',f'{min(20,int(20*eo(seg(p,0.1,0.4))))} / 20','faulty packs caught',TEAL),('7.4 min',f'{7.4*eo(seg(p,0.35,0.6)):.1f} min','median, earlier than 55°C',INK),('0',f'{0}','false alarms on healthy packs',INK)]
    for k,(_,v,lab,c) in enumerate(vals):
        a=eo(seg(p,0.15+k*0.2,0.3+k*0.2)); y=280+k*170
        text(ctx,v,820,y+40,84,c,a,bold=True,mono=True); text(ctx,lab,820,y+85,26,MUT,a)
NASA=json.load(open('/home/user/ohmen/docs/nasa_replay.json'))
def s_nasa(ctx,p,t,d):
    text(ctx,'REAL DATA · NASA LAB CELLS · 11.4 M SAMPLES',120,150,22,MUT,1,mono=True)
    x0,y0,w,h=160,220,560,520
    line(ctx,[(x0,y0+h),(x0+w,y0+h)],MUT,2); line(ctx,[(x0,y0),(x0,y0+h)],MUT,2)
    text(ctx,'lab step read (mΩ)',x0+w/2,y0+h+44,20,MUT,1,mono=True,align='c'); 
    ctx.save(); ctx.translate(x0-40,y0+h/2); ctx.rotate(-math.pi/2); text(ctx,'Ohmen in-stream R0 (mΩ)',0,0,20,MUT,1,mono=True,align='c'); ctx.restore()
    pts=[(e['edge_mohm'],e['ohmen_mohm']) for c in NASA for e in c['epochs']]
    pts.sort(key=lambda q:q[0])
    n=int(len(pts)*eo(seg(p,0.1,0.6)))
    for (gx,gy) in pts[:n]:
        dot(ctx,x0+w*(gx-75)/70,y0+h-h*(gy-75)/35,6,TEAL,0.9)
    r=0.95*eo(seg(p,0.45,0.65)); text(ctx,f'r = {r:.2f}',x0+w-10,y0+40,44,INK,eo(seg(p,0.45,0.5)),bold=True,mono=True,align='r')
    # capacity bar
    bx,by=860,300; text(ctx,'cell capacity as it ages',bx,by-30,22,MUT,1,mono=True)
    cap=1.94-(1.94-1.06)*eio(seg(p,0.5,0.95)); fr=cap/1.94
    rrect(ctx,bx,by,420,70,10); ctx.set_source_rgba(*DIM,1); ctx.fill()
    rrect(ctx,bx,by,420*fr,70,10); ctx.set_source_rgba(*(TEAL if fr>0.86 else AMB),1); ctx.fill()
    text(ctx,f'{cap:.2f} Ah',bx+440,by+48,30,INK,1,bold=True,mono=True)
    xs=bx+420*0.86; line(ctx,[(xs,by-10),(xs,by+80)],AMB,2,1,[6,6])
    if fr<=0.861:
        a=eo(seg(p,0.7,0.78)); text(ctx,'SERVICE DUE · 86% of new',bx,by+130,30,AMB,a,bold=True,mono=True)
        text(ctx,'before the 80% end-of-life mark',bx,by+170,24,MUT,a)
def s_cost(ctx,p,t,d):
    v=3.5*eo(seg(p,0.05,0.4)); text(ctx,f'₹{v:.1f}',W/2,380,170,INK,1,bold=True,align='c')
    text(ctx,'per 1,000 vehicles per day',W/2,450,32,MUT,eo(seg(p,0.1,0.2)),align='c')
    text(ctx,'≈ ₹0.11 per scooter per month · 0 AI model calls · ₹0 per alert',W/2,540,30,TEAL,eo(seg(p,0.35,0.5)),align='c')
    text(ctx,'simulated fleet · real physics · limits stated in the repo',W/2,640,26,MUT,eo(seg(p,0.6,0.75)),mono=True,align='c')
def s_end(ctx,p,t,d):
    a=eo(seg(p,0,0.2)); text(ctx,'OHMEN',W/2,400,150,INK,a,bold=True,mono=True,align='c')
    text(ctx,'Resistance first. Temperature second.',W/2,480,40,TEAL,eo(seg(p,0.15,0.35)),align='c')
    text(ctx,'Team VoltStream · CFG-WVMG · Configure 2026',W/2,600,26,MUT,eo(seg(p,0.3,0.5)),mono=True,align='c')
    text(ctx,'github.com/oniondas/ohmen',W/2,645,26,MUT,eo(seg(p,0.3,0.5)),mono=True,align='c')
# ---------- timeline ----------
P=0.5
TL=[]  # (fn, dur, vo list[(k,offset)], sfx list[(kind,offset)])
TL.append((s_hook,vd['01']+1.2,[('01',0.3)],[('whoosh',0.0),('alarm',None)]))
TL.append((s_problem,vd['02']+0.8,[('02',0.3)],[('whoosh',-0.2)]))
TL.append((s_idea,vd['03']+0.9,[('03',0.3)],[('hit',0.0)]))
TL.append((s_condense,vd['04']+1.0,[('04',0.3)],[('whoosh',-0.2)]))
TL.append((s_ui,7.5,[],[('whoosh',-0.2),('tick',2.5),('tick',5.0)]))
race_d=vd['05']+vd['06']+2.6; split=(vd['05']+0.6)/race_d
TL.append((lambda c,p,t,d: s_race(c,p,t,d,split),race_d,[('05',0.3),('06',vd['05']+0.9)],[('whoosh',-0.2),('ping',None),('alarm2',None)]))
TL.append((s_bench,vd['07']+1.0,[('07',0.3)],[('whoosh',-0.2)]))
TL.append((s_nasa,vd['08']+1.0,[('08',0.3)],[('whoosh',-0.2)]))
TL.append((s_cost,vd['09']+1.0,[('09',0.3)],[('whoosh',-0.2)]))
TL.append((s_end,max(4.5,vd['10']+2.2),[('10',0.5)],[('hit',0.0)]))
starts=[];T=0
for fn,dd,_,_ in TL: starts.append(T); T+=dd
TOTAL=T
vo_at=[]; sfx=[]
for (fn,dd,vos,sf),st in zip(TL,starts):
    for k,o in vos: vo_at.append((k,st+o))
    for kind,o in sf:
        if o is None:
            if fn is s_hook: o=dd*0.55
            elif kind=='ping': o=dd*split*0.8
            elif kind=='alarm2': o=dd*(split+(1-split)*0.6)
        sfx.append((kind,st+o))
# ---------- render ----------
proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgra','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','/tmp/v3/video.mp4'],stdin=subprocess.PIPE)
surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,W,H); ctx=cairo.Context(surf)
NF=int(TOTAL*FPS)
for f in range(NF):
    tt=f/FPS; si=max(i for i,s in enumerate(starts) if s<=tt+1e-9); fn,dd,_,_=TL[si]; lt=tt-starts[si]; p=lt/dd
    ctx.set_source_rgb(*BG); ctx.paint()
    ctx.save(); fn(ctx,p,lt,dd); ctx.restore()
    # scene fade in/out
    fa=min(1,lt/0.25,(dd-lt)/0.25)
    if fa<1: ctx.set_source_rgba(*BG,1-fa); ctx.paint()
    text(ctx,'OHMEN · CFG-WVMG',W-40,50,16,MUT,0.8,mono=True,align='r')
    proc.stdin.write(bytes(surf.get_data()))
proc.stdin.close(); proc.wait()
json.dump({'vo_at':vo_at,'sfx':sfx,'TOTAL':TOTAL},open('/tmp/v3/timeline.json','w'))
print('TOTAL',round(TOTAL,1))
