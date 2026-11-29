import json,subprocess,sys,wave,numpy as np
VO,PFX,OUT=sys.argv[1:4]
tl=json.load(open('/tmp/v3/timeline.json')); TOTAL=tl['TOTAL']
SR=48000;N=int((TOTAL+0.3)*SR); rng=np.random.default_rng(2)
def add(b,s,at):
    i=int(at*SR); j=min(len(b),i+len(s))
    if 0<=i<len(b) and j>i: b[i:j]+=s[:j-i]
def env(n,a,r): x=np.arange(n)/SR; return np.minimum(x/a,1)*np.exp(-x/r)
music=np.zeros(N); beat=60/112
kx=np.arange(int(.35*SR))/SR; kick=np.sin(2*np.pi*(42+80*np.exp(-kx*30))*kx)*np.exp(-kx*10)
hn=int(.04*SR); hat=np.diff(np.concatenate([[0],rng.standard_normal(hn)*np.exp(-np.arange(hn)/SR*110)]))
roots=[55.0,43.65,49.0,41.2]
nb=int(TOTAL/beat)+1
for i in range(nb):
    s=i*beat; bar=i//4
    if s>4: add(music,0.7*kick,s)
    add(music,0.12*hat,s+beat/2)
    n=int(beat*SR); x=np.arange(n)/SR; f=roots[bar%4]
    if s>4: add(music,0.18*np.tanh(1.5*np.sin(2*np.pi*f*x))*env(n,0.01,0.3),s)
    # soft pluck arpeggio
    for k,m in enumerate([4,6,8]):
        nn=int(0.4*SR); xx=np.arange(nn)/SR; add(music,0.035*np.sin(2*np.pi*f*m*xx)*np.exp(-xx*7),s+k*beat/3)
for bar in range(nb//4+1):
    f=roots[bar%4]*2; n=int(4*beat*SR); x=np.arange(n)/SR
    add(music,sum(np.sin(2*np.pi*f*m*x) for m in (1,1.5,2,3))/4*0.05*np.minimum(x/0.6,1)*np.minimum((4*beat-x)/0.6,1),bar*4*beat)
fx=np.zeros(N)
for kind,at in tl['sfx']:
    at=max(0,at)
    if kind=='whoosh':
        n=int(.55*SR); x=np.arange(n)/SR; w=np.convolve(rng.standard_normal(n),np.ones(10)/10,'same')*np.sin(np.pi*x/.55)**2*.35; add(fx,w,at)
    elif kind=='tick':
        n=int(.05*SR); x=np.arange(n)/SR; add(fx,.3*np.sin(2*np.pi*2400*x)*np.exp(-x*70),at)
    elif kind in('alarm','alarm2'):
        for k in range(4):
            n=int(.16*SR); x=np.arange(n)/SR; add(fx,.16*np.sin(2*np.pi*(1050 if k%2 else 1350)*x)*np.minimum(1,(0.16-x)*60),at+k*.2)
    elif kind=='ping':
        n=int(1.2*SR); x=np.arange(n)/SR; add(fx,.25*(np.sin(2*np.pi*1320*x)+.5*np.sin(2*np.pi*1980*x))*np.exp(-x*4),at)
    elif kind=='hit':
        n=int(.9*SR); x=np.arange(n)/SR; add(fx,.7*np.sin(2*np.pi*(38+70*np.exp(-x*18))*x)*np.exp(-x*5),at)
voice=np.zeros(N)
for k,at in tl['vo_at']:
    raw=subprocess.run(['ffmpeg','-v','error','-i',f'{VO}/{PFX}{k}.wav','-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True,check=True).stdout
    add(voice,np.frombuffer(raw,np.float32).astype(float),at)
voice=voice/(np.abs(voice).max()+1e-9)*0.85
ve=np.convolve(np.abs(voice),np.ones(int(.3*SR))/int(.3*SR),'same'); duck=1-0.6*np.clip(ve/0.04,0,1)
mix=voice+0.6*music*duck+0.7*fx; fd=int(1.5*SR); mix[-fd:]*=np.linspace(1,0,fd); mix=mix/np.abs(mix).max()*0.89
with wave.open('/tmp/v3/audio.wav','wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.stack([mix,mix],1)*32767).astype(np.int16).tobytes())
lines=dict(json.load(open('/tmp/vo/script.json')))
def ts(s): return f"0:{int(s//60):02d}:{s%60:05.2f}"
def d(f): return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
ass=["[Script Info]","PlayResX: 1440","PlayResY: 900","","[V4+ Styles]","Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV","Style: S,Inter,26,&H00E1E8EC,&H00140F0B,&H00140F0B,0,1,2,0,2,160,160,22","","[Events]","Format: Layer, Start, End, Style, Text"]
for k,at in tl['vo_at']: ass.append(f"Dialogue: 0,{ts(at)},{ts(at+d(f'{VO}/{PFX}{k}.wav')+0.15)},S,{lines[k]}")
open('/tmp/v3/subs.ass','w').write('\n'.join(ass))
subprocess.run(['ffmpeg','-v','error','-y','-i','/tmp/v3/video.mp4','-i','/tmp/v3/audio.wav','-vf','ass=/tmp/v3/subs.ass','-c:v','libx264','-preset','medium','-crf','19','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],check=True)
print('done')
