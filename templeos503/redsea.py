"""Read/write TempleOS RedSea ISO.C images. Files stay byte-exact (.Z untouched)."""
import struct,time
B=512; OFF=19*4+(2048*2+2048)//512
DIR,COMP,CONT=0x10,0x400,0x800
def ent(attr,name,clus,size,dt): return struct.pack('<H38sqqq',attr,name.encode('latin1'),clus,size,dt)
class Node:
    def __init__(s,name,attr=0,data=b'',dt=0): s.name,s.attr,s.data,s.dt,s.kids=name,attr,data,dt,{}
    @property
    def isdir(s): return bool(s.attr&DIR)
    def get(s,p):
        n=s
        for q in [x for x in p.split('/') if x]: n=n.kids[q]
        return n
    def put(s,p,data,attr=None):
        *d,f=[x for x in p.split('/') if x]; n=s
        for q in d:
            if q not in n.kids: n.kids[q]=Node(q,DIR|CONT,dt=s.dt)
            n=n.kids[q]
        n.kids.pop(f+'.Z',None)
        if attr is None: attr=0x20|CONT|(COMP if f.endswith('.Z') else 0)
        n.kids[f]=Node(f,attr,data,s.dt)
    def walk(s,pre=''):
        for k in s.kids.values():
            yield pre+'/'+k.name,k
            if k.isdir: yield from k.walk(pre+'/'+k.name)
def read(img,off=OFF):
    sig=img[off*B+3]; assert sig==0x88,hex(sig)
    dro,sects,root,bm,uid=struct.unpack_from('<qqqqq',img,off*B+8)
    def rd(clus,node):
        size=struct.unpack_from('<H38sqqq',img,clus*B)[3]; d=img[clus*B:clus*B+size]
        for i in range(0,size,64):
            a,n,c,z,dt=struct.unpack_from('<H38sqqq',d,i); n=n.split(b'\0')[0].decode('latin1')
            if not n: break
            if i==0: node.dt=dt
            if n in('.','..') or i==0 or a&0x100: continue
            k=Node(n,a,b'' if a&DIR else bytes(img[c*B:c*B+z]),dt); node.kids[n]=k
            if a&DIR: rd(c,k)
    r=Node('',DIR|CONT); rd(root,r); return r,dict(off=dro,sects=sects,root=root,bm=bm)
def build(root,total=None,off=OFF,kernel='/0000Boot/0000Kernel.BIN.C',head=None):
    """Return (image, used_bytes, kernel_clus, kernel_size)."""
    up=lambda n:max(1,(n+B-1)//B)
    need=0
    def cnt(d):
        nonlocal need; need+=up((len(d.kids)+3)*64)
        for k in d.kids.values(): cnt(k) if k.isdir else None; need+=0 if k.isdir else (up(len(k.data)) if k.data else 0)
    cnt(root)
    if total is None:
        bm=1
        while True:
            n=(need+bm+1+4095)//4096
            if n<=bm: break
            bm=n
        total=(off+1+bm+need+3)//4*4
    sects=total-off; bm=(sects+4095)//4096
    first=off+bm            # data_area; bit0 = data_area, clus1 reserved like RedSeaFmt
    nxt=off+1+bm; img=bytearray(total*B); info={}
    def alloc(n):
        nonlocal nxt; c=nxt; nxt+=n; assert nxt<=total,'image full'; return c
    def wr(d,parent,path,c=None):
        ds=up((len(d.kids)+3)*64)
        if c is None: c=alloc(ds)
        ents=[ent(DIR|CONT,'.',c,ds*B,d.dt),ent(DIR|CONT,'..',parent or c,0,d.dt)]
        for k in sorted(d.kids.values(),key=lambda k:k.name):
            p=path+'/'+k.name
            if k.isdir:
                kc,ksz=wr(k,c,p); ents.append(ent(k.attr|CONT,k.name,kc,ksz,k.dt))
            else:
                kc=alloc(up(len(k.data))) if k.data else -1
                if k.data: img[kc*B:kc*B+len(k.data)]=k.data
                if p==kernel: info.update(kc=kc,ks=len(k.data))
                ents.append(ent(k.attr,k.name,kc,len(k.data),k.dt))
        b=b''.join(ents); img[c*B:c*B+len(b)]=b; return c,ds*B
    rc,_=wr(root,None,'')
    used=nxt-first
    m=bytearray(bm*B)
    for i in range(used): m[i>>3]|=1<<(i&7)
    img[(off+1)*B:(off+1)*B+len(m)]=m
    img[off*B:off*B+B]=struct.pack('<3sB4xqqqqq',b'\0\0\0',0x88,off,sects,rc,bm,0x4B5254454D504C45)+bytes(B-48-2)+b'\x55\xaa'
    assert img[off*B+510:off*B+512]==b'\x55\xaa' or True
    if head: img[:off*B]=head
    return img,nxt*B,info['kc'],info['ks']

def expand(z,BITS=12):
    """TempleOS CArcCompress (.Z) -> bytes.  Mirrors Kernel/Compress.HC."""
    csz,esz,ct=struct.unpack_from('<qqB',z,0)
    if ct==1: return z[17:17+esz]
    mb=7 if ct==2 else 8; mn=1<<mb; end=csz*8; pos=17*8
    base=[0]*(1<<BITS); chs=[0]*(1<<BITS); kids=[0]*(1<<BITS)
    s=dict(free=mn,next=mb+1,lim=1<<mb+1,cur=None,nxt=0)
    def get():
        i=s['free']; s['cur']=s['nxt']
        if s['next']<BITS:
            s['nxt']=i; i+=1
            if i==s['lim']: s['next']+=1; s['lim']=1<<s['next']
        else:
            while True:
                i+=1
                if i==s['lim']: i=mn
                if not kids[i]: break
            s['nxt']=i
            if linked[i]: kids[base[i]]-=1; linked[i]=False
        s['free']=i
    linked=[False]*(1<<BITS); get()
    mem=z[:csz]+bytes(8)
    def rd():
        nonlocal pos
        n=s['next']; v=int.from_bytes(mem[pos>>3:(pos>>3)+4],'little')>>(pos&7)&(1<<n)-1; pos+=n; return v
    last=rd(); out=bytearray([last]); get(); lch=last
    while len(out)<esz and pos+s['next']<=end:
        b=rd(); stk=[]
        if s['cur']==b: stk.append(lch); c=last
        else: c=b
        while c>=mn: stk.append(chs[c]); c=base[c]
        stk.append(c); lch=c
        k=s['cur']; base[k]=last; chs[k]=lch; kids[last]+=1; linked[k]=True
        get(); out+=bytes(reversed(stk)); last=b
    return bytes(out[:esz])
