import sys, math, json, subprocess, cairo, numpy as np
sys.path.insert(0,'/tmp/v4')
import base as B
from base import *
CH, NCH = int(sys.argv[1]), int(sys.argv[2])
BEAT=0.5
def q(x): return math.ceil(x/BEAT)*BEAT
# ---------- 3D pack ----------
def proj(p3,yaw,pitch,cx,cy,f=1100,dist=1500):
    x,y,z=p3; c,s=math.cos(yaw),math.sin(yaw); x,z=x*c-z*s,x*s+z*c
    c,s=math.cos(pitch),math.sin(pitch); y,z=y*c-z*s,y*s+z*c
    k=f/(dist+z); return (cx+x*k,cy+y*k,z)
def box(x0,y0,z0,w,h,d):
    v=[(x0+dx*w,y0+dy*h,z0+dz*d) for dx in (0,1) for dy in (0,1) for dz in (0,1)]
    F=[((0,1,3,2),(-1,0,0)),((4,6,7,5),(1,0,0)),((0,4,5,1),(0,-1,0)),((2,3,7,6),(0,1,0)),((0,2,6,4),(0,0,-1)),((1,5,7,3),(0,0,1))]
    return v,F
def rot_n(n,yaw,pitch):
    x,y,z=n; c,s=math.cos(yaw),math.sin(yaw); x,z=x*c-z*s,x*s+z*c
    c,s=math.cos(pitch),math.sin(pitch); y,z=y*c-z*s,y*s+z*c; return (x,y,z)
def pack3d(ctx,cx,cy,yaw,pitch,heat,t,assemble,scale=1.0):
    faces=[]
    cw,chh,cd,g=95,200,150,22; n=6; X0=-(n*cw+(n-1)*g)/2
    for i in range(n):
        a=eo(seg(assemble,i*0.1,0.35+i*0.1)); drop=-500*(1-a)
        v,F=box(X0+i*(cw+g),-chh/2+drop,-cd/2,cw,chh,cd)
        for idx,nn in F: faces.append((v,idx,nn,'cell',a,i))
        tv,tF=box(X0+i*(cw+g)+cw/2-18,-chh/2-16+drop,-20,36,16,40)
        for idx,nn in tF: faces.append((tv,idx,nn,'term',a,i))
    for i in range(n-1):
        a=eo(seg(assemble,0.75,0.95)); x=X0+i*(cw+g)+cw/2-8
        v,F=box(x,-chh/2-26-60*(1-a),-14,cw+g+16,10,28)
        for idx,nn in F: faces.append((v,idx,nn,'bus' if i!=2 else 'bad',a,i))
    L=(-0.4,-0.8,-0.45); Ln=math.sqrt(sum(c*c for c in L)); L=tuple(c/Ln for c in L)
    drawn=[]
    for v,idx,nn,kind,a,i in faces:
        rn=rot_n(nn,yaw,pitch)
        if rn[2]>0.02: continue
        P=[proj(((v[k][0])*scale,v[k][1]*scale,v[k][2]*scale),yaw,pitch,cx,cy) for k in idx]
        z=sum(p[2] for p in P)/4
        drawn.append((z,P,rn,kind,a))
    drawn.sort(key=lambda d:-d[0])
    for z,P,rn,kind,a in drawn:
        lam=max(0,-(rn[0]*L[0]+rn[1]*L[1]+rn[2]*L[2])); sh=0.35+0.65*lam
        if kind=='cell': base_c=(0.50,0.53,0.58)
        elif kind=='term': base_c=(0.85,0.86,0.88)
        elif kind=='bus': base_c=(0.80,0.81,0.83)
        else: base_c=tuple(0.80+(B.RED[j]*1.25-0.80)*heat for j in range(3))
        c=tuple(min(1,x*sh) for x in base_c)
        ctx.new_path(); ctx.move_to(P[0][0],P[0][1]); [ctx.line_to(p[0],p[1]) for p in P[1:]]; ctx.close_path()
        ctx.set_source_rgba(*c,a); ctx.fill_preserve(); ctx.set_source_rgba(*c,a); ctx.set_line_width(0.8); ctx.stroke()
    # hot spot
    xb=X0+2*(cw+g)+cw+g/2; hp=proj((xb*scale,(-chh/2-21)*scale,0),yaw,pitch,cx,cy)
    if heat>0.01:
        pass
        for k in range(6):
            ph=(t*0.8+k/6)%1; hx=hp[0]+(k-2.5)*18; hy=hp[1]-20-150*ph
            ctx.set_source_rgba(*B.RED,heat*(1-ph)*0.9); ctx.set_line_width(3); ctx.move_to(hx,hy); ctx.curve_to(hx+12,hy-14,hx-12,hy-28,hx,hy-42); ctx.stroke()
    return hp

def s_hook2(ctx,p,t,d):
    temp=30+25*eio(seg(p,0.04,0.55)); hot=temp>=54.99
    if hot:
        ctx.set_source_rgb(*B.RED); ctx.paint(); c=(1,1,1)
    else: c=B.INK
    # edge gauge
    fr=(temp-30)/25
    ctx.new_path(); ctx.rectangle(0,H-H*fr,26,H*fr); ctx.set_source_rgba(*(c if hot else B.RED),1); ctx.fill()
    text(ctx,f'{temp:4.1f}',W/2+150,520,300,c,1,black=True,mono=True,align='r')
    text(ctx,'°C',W/2+170,520,130,c,1,black=True)
    if not hot:
        text(ctx,'Pack temperature, one delivery scooter',W/2,640,30,B.MUT,eo(seg(p,0.05,0.15)),align='c')
    else:
        text(ctx,'The alarm fires here.',W/2,640,40,c,eo(seg(p,0.56,0.62)),bold=True,align='c')
        text(ctx,'By then the pack is already at its cut-off.',W/2,700,32,c,0.9*eo(seg(p,0.68,0.8)),align='c')
def s_problem3d(ctx,p,t,d):
    text(ctx,'Inside the pack',120,130,30,B.MUT,eo(seg(p,0.06,0.14)))
    yaw=-0.75+0.9*eio(seg(p,0,1)); pitch=-0.42-0.05*math.sin(t*0.7)
    heat=eio(seg(p,0.15,0.6))
    hp=pack3d(ctx,W/2-40,400,yaw,pitch,heat,t,seg(p,0.02,0.12),scale=1.12)
    if heat>0.05:
        a=eo(seg(p,0.17,0.21)); text(ctx,'Loose busbar',hp[0]+90,hp[1]-158,28,B.INK,a,bold=True)
        text(ctx,f'+{int(160*heat)} mΩ',hp[0]+90,hp[1]-104,52,B.RED,a,black=True,mono=True)
        line(ctx,[(hp[0]+8,hp[1]-12),(hp[0]+80,hp[1]-96)],B.INK,1.5,0.6*a)
    cx,cy,cw2,ch=170,640,1000,150
    a=eo(seg(p,0.45,0.55)); line(ctx,[(cx,cy+ch),(cx+cw2,cy+ch)],B.MUT,2,a)
    text(ctx,'Pack temperature',cx,cy-12,22,B.MUT,a)
    yl=cy+ch-ch*(55-30)/30; line(ctx,[(cx,yl),(cx+cw2,yl)],B.RED,2,0.8*a,[10,8]); text(ctx,'55°C',cx+cw2+12,yl+8,22,B.RED,a)
    qq=seg(p,0.48,0.93); pts=[]
    for i in range(int(200*qq)+1):
        u=i/200; T=33+20*u**2.2+0.6*math.sin(u*40); pts.append((cx+cw2*u,cy+ch-ch*(T-30)/30))
    line(ctx,pts,B.INK,4)
    if qq>0: dot(ctx,*pts[-1],8,B.INK)
    text(ctx,'You find out last.',cx+cw2,cy-14,40,B.INK,eo(seg(p,0.84,0.94)),black=True,align='r')

FAULTY=[0,3,5,6,9,11,12,14,17,18,20,22,25,27,28,31,33,34,36,39]
def s_bench3d(ctx,p,t,d):
    yaw=-0.55+0.75*eio(p); pitch=-0.62; cx,cy=W/2,600
    faces=[]; L=(-0.4,-0.8,-0.45); Ln=math.sqrt(sum(c*c for c in L)); L=tuple(c/Ln for c in L)
    ncaught=0
    for i in range(40):
        col_i,row=i%10,i//10; a=eo(seg(p,0.0+i*0.004,0.08+i*0.004))
        x0=-10*120/2+col_i*120+15; z0=-4*170/2+row*170+25
        lift=0; c=(0.36,0.38,0.42)
        if i in FAULTY:
            k=FAULTY.index(i); th=0.14+k*0.006; tc=0.30+k*0.0145
            h=eo(seg(p,th,th+0.05))
            c=tuple(c[j]+(B.RED[j]-c[j])*h for j in range(3))
            if p>=tc:
                u=seg(p,tc,tc+0.03); c=tuple(B.RED[j]+(0.97-B.RED[j])*eo(u) for j in range(3)); lift=-46*eo(u); ncaught+=1
        v,F=box(x0,-50+lift-300*(1-a),z0,90,50,120)
        for idx,nn in F:
            rn=rot_n(nn,yaw,pitch)
            if rn[2]>0.02: continue
            P=[proj(v[k_],yaw,pitch,cx,cy,f=1000,dist=1700) for k_ in idx]
            lam=max(0,-(rn[0]*L[0]+rn[1]*L[1]+rn[2]*L[2])); sh=0.45+0.55*lam
            faces.append((sum(q_[2] for q_ in P)/4,P,tuple(min(1,x*sh) for x in c),a))
    faces.sort(key=lambda f_:-f_[0])
    for z,P,c,a in faces:
        ctx.new_path(); ctx.move_to(P[0][0],P[0][1]); [ctx.line_to(q_[0],q_[1]) for q_ in P[1:]]; ctx.close_path()
        ctx.set_source_rgba(*c,a); ctx.fill_preserve(); ctx.set_line_width(0.8); ctx.stroke()
    text(ctx,'40 simulated packs · 20 with a hidden fault',120,120,26,B.MUT,eo(seg(p,0.03,0.1)))
    a=eo(seg(p,0.28,0.33)); text(ctx,f'{ncaught}/20',120,270,130,B.INK,a,black=True,mono=True); text(ctx,'faulty packs caught',124,312,26,B.MUT,a)
    a=eo(seg(p,0.52,0.58)); text(ctx,f'{7.4*eo(seg(p,0.52,0.66)):.1f} min',560,270,130,B.INK,a,black=True,mono=True); text(ctx,'median lead over the 55°C alarm',564,312,26,B.MUT,a)
    a=eo(seg(p,0.76,0.82)); text(ctx,'0',1180,270,130,B.RED,a,black=True,mono=True); text(ctx,'false alarms',1184,312,26,B.MUT,a)
NEXT=[('01','Pilot on real fleet BMS data'),('02','Per-cell models, not only per-pack'),('03','Service line tested on unseen cells'),('04','Alerts pushed to the rider app')]
def s_next(ctx,p,t,d):
    text(ctx,'What comes next',120,170,30,B.MUT,eo(seg(t,0.4,0.6)))
    for i,(n,l) in enumerate(NEXT):
        t0=0.6+i*0.5; r=eo((t-t0)/0.2)
        if t<t0: continue
        y=320+i*120
        ctx.save(); ctx.new_path(); ctx.rectangle(0,y-80,W,100); ctx.clip()
        text(ctx,n,120,y+70*(1-r),60,B.RED,1,black=True,mono=True); text(ctx,l,230,y+70*(1-r),60,B.INK,1,black=True); ctx.restore()

SHOTS_C=[(0.0,1.5),(1.5,3.0),(3.0,4.0),(4.0,5.0),(5.0,6.0)]
CAPC=['18 minutes earlier.','20 of 20 caught. 0 false alarms.','Checked on 11.4M real NASA readings.','It watches the cause, not the heat.','']
def s_cold(ctx,p,t,d):
    i=max(k for k,(a_,b_) in enumerate(SHOTS_C) if t>=a_-1e-9); a_,b_=SHOTS_C[i]; u=(t-a_)/(b_-a_)
    setpal([PL,PD,PL,PD,PD][i])
    ctx.set_source_rgb(*B.BG); ctx.paint()
    z=1.10-0.10*eo((t-a_)/0.15)+0.05*u
    ctx.save(); ctx.translate(W/2,H/2); ctx.scale(z,z); ctx.translate(-W/2,-H/2)
    if i==0: s_race(ctx,0.08+0.92*u**0.8,t,d,0.42)
    elif i==1: s_bench3d(ctx,0.12+0.74*u,t,d)
    elif i==2: s_nasa(ctx,0.12+0.58*u,t,d)
    elif i==3:
        hp=pack3d(ctx,W/2-40,440,-0.75+0.8*u,-0.42,eo(u*1.4),t,1.0,scale=1.3)
        text(ctx,f'+{int(160*eo(u*1.4))} mΩ',hp[0]+90,hp[1]-104,60,B.RED,1,black=True,mono=True)
    else:
        text(ctx,'Ohmen',W/2,470,250,B.INK,1,black=True,align='c'); text(ctx,'catches a failing battery before it gets hot',W/2,570,38,B.RED,eo(u*3),bold=True,align='c')
    ctx.restore()
    if CAPC[i]:
        ctx.new_path(); ctx.rectangle(0,796,W,104); ctx.set_source_rgb(*B.BG); ctx.fill()
        r=eo((t-a_)/0.14); text(ctx,CAPC[i],W/2,862+18*(1-r),54,B.INK,r,black=True,align='c')
# ---------- palettes ----------
WHITE=(0.972,0.972,0.968); INKC=(0.055,0.06,0.07); VERM=(0.93,0.25,0.11)
PL=dict(BG=WHITE,INK=INKC,MUT=(0.42,0.45,0.49),DIM=(0.895,0.90,0.91),TEAL=INKC,RED=VERM,AMB=VERM)
PD=dict(BG=INKC,INK=WHITE,MUT=(0.62,0.65,0.69),DIM=(0.16,0.17,0.19),TEAL=WHITE,RED=(1.0,0.34,0.17),AMB=(1.0,0.34,0.17))
def setpal(P):
    for k,v in P.items(): setattr(B,k,v); globals()[k]=v
# ---------- timeline ----------
lines=dict(json.load(open('/tmp/vo/script.json'))); vd=B.vd
TL=[]
def add(fn,dd,vos,sf,word,pal,shake=()): TL.append((fn,q(dd),vos,sf,word,shake,pal))
add(s_cold,6.0,[],[],'',PL)
add(s_hook2,vd['01']+1.2,[('01',0.5)],[],'',PL,('hookalarm',))
add(s_problem3d,vd['02']+1.0,[('02',0.6)],[],'Heat.',PD)
add(s_idea,vd['03']+1.0,[('03',0.6)],[],'Cause.',PL)
add(s_condense,vd['04']+1.0,[('04',0.6)],[],'In the stream.',PL)
add(s_ui,4.5,[],[('tick',1.5),('tick',3.0)],'Live.',PD)
race_d=q(vd['05']+vd['06']+2.4); split=(vd['05']+0.9)/race_d
add(lambda c,p,t,d: s_race(c,p,t,d,split),race_d,[('05',0.6),('06',vd['05']+1.1)],[('ping',None)],'The race.',PL,('racealarm',))
add(s_bench3d,vd['07']+1.5,[('07',0.6)],[],'20 of 20.',PD)
add(s_nasa,vd['08']+1.0,[('08',0.6)],[],'Real cells.',PL)
add(s_cost,vd['09']+1.0,[('09',0.6)],[],'₹3.5',PL)
add(s_next,5.0,[],[],'Next.',PL)
add(s_end,max(5.0,vd['10']+3.0),[('10',0.6)],[],'',PD)
starts=[];T=0
for e in TL: starts.append(T); T+=e[1]
TOTAL=T
vo_at=[];sfx=[];shakes=[]
for (fn,dd,vos,sf,word,sh,pal),st in zip(TL,starts):
    for k,o in vos: vo_at.append((k,st+o))
    for kind,o in sf:
        if kind=='ping': o=dd*split*0.8
        sfx.append((kind,st+o))
    for s_ in sh:
        te=st+dd*0.55 if s_=='hookalarm' else st+dd*(split+(1-split)*0.6)
        shakes.append(te); sfx.append(('alarm',te)); sfx.append(('impact',te))
race_i=6

F0=(720,450,1.0,0.0)
CAM0={0:[F0,(740,450,1.06,-1.0),(720,450,1.03,0.8),F0],
 1:[F0,(700,340,1.3,-1.5),(820,300,1.5,1.2),(760,330,1.3,-0.8),(670,690,1.3,0.8),(670,690,1.3,0),F0],
 2:[F0,(560,400,1.3,-1.0),(760,400,1.3,0.8),(720,640,1.25,0),F0],
 3:[F0,(350,330,1.5,-1.0),(700,300,1.5,0.8),(880,420,1.4,-0.8),(1050,430,1.4,0.8),F0,(720,600,1.2,0),F0],
 5:[F0,F0,(434,330,1.25,-0.8),(434,330,1.25,0.8),(434,300,1.5,-1.0),(460,300,1.6,0.6),F0,(800,450,1.15,0),(1000,520,1.35,-0.8),(1129,540,1.6,0.8),F0],
 7:[F0,(440,480,1.35,-1.0),(440,480,1.4,0.8),(1000,350,1.4,-0.6),(1000,400,1.45,0.6),F0],
 8:[F0,(720,380,1.25,-1.0),(720,520,1.25,0.8),F0]}
CAM={k+1:v for k,v in CAM0.items()}
def cam_at(si,lt):
    K=CAM.get(si,[F0]); b=int(lt/2.0)
    cur=K[b] if b<len(K) else F0; prev=K[b-1] if 0<b<=len(K) else F0
    u=eio(min(1,(lt-b*2.0)/0.2)); h=(lt-b*2.0)/2.0
    r_=[prev[i]+(cur[i]-prev[i])*u for i in range(4)]; r_[2]*=1+0.06*h; r_[0]+=18*h; return tuple(r_)
CAPS=[]
for k,at in vo_at:
    words=lines[k].split(); tot=sum(len(w)+1 for w in words); acc=0; chunk=[]
    for w in words:
        tw=at+vd[k]*0.97*acc/tot; acc+=len(w)+1; chunk.append((w,tw))
        if len(chunk)==3 or w[-1] in '.,?;:':
            CAPS.append((chunk,chunk[0][1],at+vd[k]*0.97*acc/tot)); chunk=[]
    if chunk: CAPS.append((chunk,chunk[0][1],at+vd[k]))
def captions(ctx,tt,c_main,c_hot):
    for chunk,t0,t1 in CAPS:
        if t0<=tt<t1+0.12:
            font(ctx,54,black=True); sp=ctx.text_extents('n').x_advance*0.55
            ws=[ctx.text_extents(w).x_advance for w,_ in chunk]; x=W/2-(sum(ws)+sp*(len(ws)-1))/2
            for i,((w,tw),ww) in enumerate(zip(chunk,ws)):
                if tt>=tw:
                    r=eo((tt-tw)/0.12); nxt=chunk[i+1][1] if i+1<len(chunk) else t1
                    text(ctx,w,x,862+18*(1-r),54,c_hot if tt<nxt else c_main,r,black=True)
                x+=ww+sp
            return
cam_times=[st+b*2.0 for si_,st in enumerate(starts) for b in range(1,len(CAM.get(si_,[]))+1) if st+b*2.0<st+TL[si_][1]-0.5]
if CH==0:
    json.dump({'vo_at':vo_at,'sfx':sfx,'starts':starts,'durs':[e[1] for e in TL],'TOTAL':TOTAL,'shakes':shakes,'race_i':race_i,'race_alarm':shakes[1],'cam':cam_times,'catch':[starts[7]+TL[7][1]*(0.30+k*0.0145) for k in range(20)],'zap':starts[2]+TL[2][1]*0.15,'ding':starts[9]+0.5,'next':[starts[10]+0.6+i*0.5 for i in range(4)]},open('/tmp/v4/timeline.json','w'))
def card_col(si):
    pal=TL[si][6]
    if si==race_i: return VERM,(1,1,1)
    return pal['INK'],pal['BG']
COVER,HOLD,EXIT=0.16,0.34,0.2
FRAMES=None
NF=int(TOTAL*FPS); a0=NF*CH//NCH; a1=NF*(CH+1)//NCH
proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgra','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p',f'/tmp/v4/part{CH}.mp4'],stdin=subprocess.PIPE)
surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,W,H); ctx=cairo.Context(surf)
for f in range(a0,a1):
    tt=f/FPS; si=max(i for i,s in enumerate(starts) if s<=tt+1e-9); fn,dd=TL[si][0],TL[si][1]; lt=tt-starts[si]; p=lt/dd
    setpal(TL[si][6])
    sx=sy=0.0
    for te in shakes:
        if 0<=tt-te<0.8:
            A=14*math.exp(-(tt-te)*6); sx+=A*math.sin(tt*91); sy+=A*math.cos(tt*77)
    cx_,cy_,z,rot=cam_at(si,lt); z*=1.0+0.02*p
    ctx.set_source_rgb(*B.BG); ctx.paint()
    ctx.save(); ctx.translate(W/2+sx,H/2+sy); ctx.rotate(math.radians(rot)); ctx.scale(z,z); ctx.translate(-cx_,-cy_)
    fn(ctx,p,lt,dd); ctx.restore()
    hot=(si==1 and lt>=dd*0.55)
    if any(t0<=tt<t1+0.12 for _,t0,t1 in CAPS):
        ctx.new_path(); ctx.rectangle(0,796,W,104); ctx.set_source_rgb(*(B.RED if hot else B.BG)); ctx.fill()
    captions(ctx,tt,(1,1,1) if hot else B.INK,INKC if hot else B.RED)
    if si>0: text(ctx,'Ohmen · CFG-WVMG',W-40,52,17,B.MUT,0.9,align='r')
    # title card / wipe
    if si>0 and si+1<len(TL) and lt>dd-COVER:
        u=eio((lt-(dd-COVER))/COVER); bc,_=card_col(si+1)
        ctx.new_path(); ctx.rectangle(W*(1-u),0,W*u+2,H); ctx.set_source_rgb(*bc); ctx.fill()
    if si>1 and lt<HOLD+EXIT:
        bc,wc=card_col(si); u=eio(max(0,(lt-HOLD)/EXIT)); word=TL[si][4]
        ctx.save(); ctx.new_path(); ctx.rectangle(0,0,W*(1-u),H); ctx.clip()
        ctx.set_source_rgb(*bc); ctx.paint()
        if word:
            r=eo(lt/0.16); font(ctx,250,black=True); e=ctx.text_extents(word); sz=250*min(1,1180/e.x_advance)
            ctx.save(); ctx.new_path(); ctx.rectangle(0,H/2-sz*0.62,W,sz*0.95); ctx.clip()
            text(ctx,word,110-W*u*0.25,H/2+sz*0.28+sz*0.9*(1-r),sz,wc,1,black=True); ctx.restore()
        ctx.restore()
    pass
    if FRAMES is not None: FRAMES(f,surf)
    else: proc.stdin.write(bytes(surf.get_data()))
proc.stdin.close(); proc.wait()
print('chunk',CH,'done',a1-a0)
