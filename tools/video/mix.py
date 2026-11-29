import json,subprocess,sys,wave,numpy as np
OUT=sys.argv[1]; VO,PFX='/tmp/vo_c','c_'
tl=json.load(open('/tmp/v4/timeline.json')); TOTAL=tl['TOTAL']; starts=tl['starts']; durs=tl['durs']
SR=48000;N=int((TOTAL+0.5)*SR); rng=np.random.default_rng(3); BEAT=0.5
def add(b,s,at,g=1.0):
    i=int(at*SR); j=min(len(b),i+len(s))
    if i<0: s=s[-i:]; i=0
    if j>i: b[i:j]+=g*s[:j-i]
def tvec(d): return np.arange(int(d*SR))/SR
def lp(x,k): return np.convolve(x,np.ones(k)/k,'same')
ri=tl['race_i']; race_s=starts[ri]; ralarm=tl['race_alarm']; end_s=starts[-1]; hook_alarm=tl['shakes'][0]
def section(t):
    if t<starts[1]: return 'full'
    if t<hook_alarm: return 'intro'
    if t<starts[3]: return 'half'
    if race_s+1.0<=t<ralarm: return 'break'
    if t>=end_s: return 'end'
    return 'full'
# instruments
x=tvec(.4); KICK=np.sin(2*np.pi*(45+120*np.exp(-x*35))*x)*np.exp(-x*9); KICK[:200]+=rng.standard_normal(200)*0.3*np.exp(-np.arange(200)/40)
x=tvec(.25); CLAP=sum(np.concatenate([np.zeros(int(k*0.009*SR)),rng.standard_normal(len(x))[:len(x)-int(k*0.009*SR)]]) for k in range(3))*np.exp(-x*22)
CLAP=CLAP-lp(CLAP,6)
x=tvec(.05); HAT=(rng.standard_normal(len(x)))*np.exp(-x*120); HAT=HAT-lp(HAT,3)
x=tvec(.03); TICK=np.sin(2*np.pi*3200*x)*np.exp(-x*160)
chords=[(55.0,[220,261.63,329.63]),(43.65,[174.61,220,261.63]),(65.41,[261.63,329.63,392]),(49.0,[196,246.94,293.66])]
music=np.zeros(N); drums=np.zeros(N)
nb=int(TOTAL/BEAT)+2
for b in range(nb):
    s=b*BEAT; sec=section(s); bar=b//4; root,tri=chords[bar%4]
    if sec=='intro':
        add(drums,TICK,s,0.25); add(drums,TICK,s+0.25,0.12)
    if sec=='half':
        if b%4==0: add(drums,KICK,s,0.8)
        if b%4==2: add(drums,CLAP,s,0.35)
        add(drums,HAT,s+0.25,0.12)
    if sec=='full':
        add(drums,KICK,s,0.85)
        if b%2==1: add(drums,CLAP,s,0.4)
        for k in range(4): add(drums,HAT,s+k*0.125,0.10 if k%2 else 0.05)
    if sec=='break':
        # accelerating ticks toward the alarm
        frac=(s-race_s)/(ralarm-race_s); n=2 if frac<0.5 else (4 if frac<0.85 else 8)
        for k in range(n): add(drums,TICK,s+k*BEAT/n,0.18+0.2*frac)
    if sec in('half','full'):
        # sidechained saw bass, 8ths
        for k in range(2):
            x=tvec(.25); f=root*(1 if k==0 else 2)
            saw=2*((f*x)%1)-1; saw=lp(saw,18); env=(1-np.exp(-x/0.03))*np.exp(-x*5)
            add(music,saw*env,s+k*0.25,0.22)
    if sec in('full','end','break','half'):
        # pluck arpeggio 16ths
        if sec=='full' or sec=='end' or b%2==0:
            for k in range(2):
                f=tri[(b*2+k)%3]*(2 if sec=='break' else 1); x=tvec(.3)
                pl=(np.sin(2*np.pi*f*x)+0.3*np.sin(2*np.pi*2*f*x))*np.exp(-x*12)
                add(music,pl,s+k*0.25,0.05 if sec!='break' else 0.035)
# pads per bar
for bar in range(nb//4+1):
    s=bar*4*BEAT; root,tri=chords[bar%4]; x=tvec(2.0)
    pad=sum(np.sin(2*np.pi*f*x*(1+d))+np.sin(2*np.pi*f*x*(1-d)) for f in tri for d in (0.003,))/6
    env=np.minimum(x/0.5,1)*np.minimum((2.0-x)/0.5,1)
    add(music,pad*env,s,0.06 if section(s)!='intro' else 0.04)
# drone intro
x=tvec(hook_alarm-starts[1]); add(music,np.sin(2*np.pi*55*x)*np.minimum(x/2,1)*0.12,starts[1])
fx=np.zeros(N)
def whoosh(at,d=0.5,g=0.35):
    x=tvec(d); n=rng.standard_normal(len(x)); cut=np.linspace(2,30,len(x)).astype(int)
    w=np.array(lp(n,8))*np.sin(np.pi*x/d)**2; add(fx,w,at-d*0.6,g)
def impact(at,g=0.8):
    x=tvec(1.6); add(fx,np.sin(2*np.pi*(32+90*np.exp(-x*14))*x)*np.exp(-x*2.8),at,g)
    n=rng.standard_normal(len(x))*np.exp(-x*9); add(fx,lp(n,4),at,0.25*g)
def riser(at,d):
    x=tvec(d); n=rng.standard_normal(len(x)); env=(x/d)**2.5
    sw=np.sin(2*np.pi*np.cumsum(200+1400*(x/d)**2)/SR)
    add(fx,(lp(n,5)*0.6+0.3*sw)*env,at-d,0.3)

def thock(at,g=0.5,f=520):
    x=tvec(.12); s_=np.sin(2*np.pi*(f*0.5+f*np.exp(-x*60))*x)*np.exp(-x*38); s_[:60]+=rng.standard_normal(60)*0.5*np.exp(-np.arange(60)/12); add(fx,s_,at,g)
def click(at,g=0.25):
    for dt in (0,0.045):
        x=tvec(.012); add(fx,rng.standard_normal(len(x))*np.exp(-x*500),at+dt,g)
def suck(at,d=0.22,g=0.22):
    x=tvec(d); n=rng.standard_normal(len(x)); n=n-lp(n,4); add(fx,n*(x/d)**3,at-d,g)
def blip(at,f,g=0.2):
    x=tvec(.16); add(fx,(np.sin(2*np.pi*f*x)+0.4*np.sin(2*np.pi*2*f*x))*np.exp(-x*26)*np.minimum(1,x*900),at,g)
def zap(at,d=0.5,g=0.3):
    x=tvec(d); car=np.sign(np.sin(2*np.pi*(90+900*x)*x+6*np.sin(2*np.pi*37*x))); gate=(np.sin(2*np.pi*31*x)>-0.2); add(fx,lp(car*gate,3)*np.exp(-x*5),at,g)
def ding(at,g=0.3):
    x=tvec(1.2); add(fx,(np.sin(2*np.pi*2093*x)+0.6*np.sin(2*np.pi*3136*x)+0.3*np.sin(2*np.pi*4186*x))*np.exp(-x*5),at,g)
for i,s in enumerate(starts):
    if i>1: suck(s); thock(s,0.6); x=tvec(.5); add(fx,np.sin(2*np.pi*(40+90*np.exp(-x*25))*x)*np.exp(-x*7),s,0.55); click(s+0.36,0.2)
    if i in (1,3,7,11): impact(s,0.7)
riser(hook_alarm,3.0); riser(ralarm,4.0); riser(starts[3],1.5)
for at in (0,1.5,3.0,4.0,5.0):
    thock(at,0.8,460); suck(at,0.18,0.2); impact(at,0.35)
for k in range(12): click(k*0.5+0.25,0.12)
for k in range(10): blip(1.9+k*0.1,[523.25,587.33,659.25,783.99,880.0][k%5]*(1+k//5),0.13)
zap(4.05,0.45,0.22)
scale=[523.25,587.33,659.25,783.99,880.0]
for k,at in enumerate(tl['catch']): blip(at,scale[k%5]*(1+k//5*0.5) if k<15 else scale[k%5]*2.5,0.16)
zap(tl['zap']); ding(tl['ding'])
for k,at in enumerate(tl['next']): thock(at,0.5,600); blip(at,[659.25,783.99,880,1046.5][k],0.14)
for kind,at in tl['sfx']:
    if kind=='alarm':
        for k in range(6):
            x=tvec(.14); f=1300 if k%2 else 980; add(fx,np.sign(np.sin(2*np.pi*f*x))*0.5*np.minimum(1,(0.14-x)*80)*np.minimum(1,x*400),at+k*0.17,0.10)
    elif kind=='impact': impact(at,1.0)
    elif kind=='tick': thock(at,0.5); click(at+0.05,0.2)
    elif kind=='ping':
        x=tvec(1.4); add(fx,(np.sin(2*np.pi*1320*x)+.5*np.sin(2*np.pi*1980*x))*np.exp(-x*3.5),at,0.22)
# number-ticks during counters (bench, cost)
for at in tl.get('cam',[]): click(at,0.16)
voice=np.zeros(N)
for k,at in tl['vo_at']:
    raw=subprocess.run(['ffmpeg','-v','error','-i',f'{VO}/{PFX}{k}.wav','-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True,check=True).stdout
    add(voice,np.frombuffer(raw,np.float32).astype(float),at)
voice=voice/(np.abs(voice).max()+1e-9)*0.9
ve=lp(np.abs(voice),int(.25*SR)); duck=1-0.55*np.clip(ve/0.035,0,1)
# sidechain music to kick
t=np.arange(N)/SR; ph=t%BEAT; sc=np.where(np.array([section(v) in('full','half') for v in np.arange(0,TOTAL+0.5,0.01)])[np.minimum((t/0.01).astype(int),int((TOTAL+0.49)/0.01))],1-0.6*np.exp(-ph/0.09),1)
bed=(music*sc+drums)*duck
mix=voice+0.75*bed+0.8*fx
fd=int(2.0*SR); mix[-fd:]*=np.linspace(1,0,fd)
mix=np.tanh(mix*1.1)/np.tanh(1.1); mix=mix/np.abs(mix).max()*0.95
with wave.open('/tmp/v4/audio_raw.wav','wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix*32767).astype(np.int16).tobytes())
subprocess.run(['ffmpeg','-v','error','-y','-i','/tmp/v4/audio_raw.wav','-af','loudnorm=I=-14:TP=-1.0:LRA=11,aformat=channel_layouts=stereo','-ar','48000','/tmp/v4/audio.wav'],check=True)
lines=dict(json.load(open('/tmp/vo/script.json')))
def ts(s): return f"0:{int(s//60):02d}:{s%60:05.2f}"
def d(f): return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
ass=["[Script Info]","PlayResX: 1440","PlayResY: 900","","[V4+ Styles]","Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV","Style: S,Inter,24,&H00F7F7F7,&H00120F0E,&H00120F0E,0,3,7,0,2,170,170,24","","[Events]","Format: Layer, Start, End, Style, Text"]
for k,at in tl['vo_at']: ass.append(f"Dialogue: 0,{ts(at)},{ts(at+d(f'{VO}/{PFX}{k}.wav')+0.15)},S,{lines[k]}")
open('/tmp/v4/subs.ass','w').write('\n'.join(ass))
open('/tmp/v4/list.txt','w').write(''.join(f"file '/tmp/v4/part{i}.mp4'\n" for i in range(4)))
subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i','/tmp/v4/list.txt','-c','copy','/tmp/v4/video.mp4'],check=True)
subprocess.run(['ffmpeg','-v','error','-y','-i','/tmp/v4/video.mp4','-i','/tmp/v4/audio.wav','-c:v','libx264','-preset','medium','-crf','25','-maxrate','4M','-bufsize','8M','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],check=True)
print('done')
