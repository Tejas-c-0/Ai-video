import numpy as np, wave
rate=48000
t=np.arange(6*rate)/rate
rng=np.random.default_rng(25)
n=rng.normal(size=len(t))
def tone(f):return np.sin(2*np.pi*f*t)
mix=.012*n+.065*(tone(55)+tone(82.41)+tone(110))*np.minimum(t*4,1)
for beat in [0,.75,1.5,2.17,2.55,2.78,3,4.5,5.25]:
    u=np.maximum(t-beat,0)
    mix+=.36*np.sin(2*np.pi*(48*u+4*(1-np.exp(-u*45))))*np.exp(-u*11)
for beat in [1.5,2.17,3,4.5]:
    u=t-beat
    mix+=.26*np.exp(-((u+.07)/.15)**2)*np.convolve(n,np.ones(16)/4,'same')
    for f in [884,1320,2077,4129]:
        mix+=.045*np.sin(2*np.pi*f*u)*(u>0)*np.exp(-np.maximum(u,0)*4)
u=np.maximum(t-3,0)
mix+=np.exp(-u*4)*(u>0)*(.35*n+.66*tone(42)+.26*tone(64))
mix*=np.clip((6-t)*2,0,1)*np.clip(t*100,0,1)
with wave.open('score.wav','wb') as w:
    w.setparams((1,2,rate,0,'NONE',''))
    w.writeframes((np.tanh(mix)*28000).astype('<i2').tobytes())
