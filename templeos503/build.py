#!/usr/bin/env python3
"""Build the TempleOS-Korean 5.03 USB image.  No root needed.

  build.py --iso TempleOS.ISO --ko ko.json --work DIR prep
  build.py ... kernel      compile the kernel inside QEMU/KVM
  build.py ... usb         write DIR/TempleOS-Korean-503-x61-usb.img
"""
import argparse,os,shutil,struct,subprocess,sys
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
import redsea as R, line_pitch
RAM_BLKS=0x20000          # 64 MB RAM disk
LBA=2048
BASE='''Adam/Gr/GrGlbls.HC Adam/Gr/GrInitB.HC Adam/Gr/GrScrn.HC Adam/DolDoc/DocRecalc.HC Adam/MakeAdam.HC
Adam/ADefine.HC StartOS.HC HomeSys.HC Once.HC Doc/Start.DD Doc/StandBy.DD'''.split()
ap=argparse.ArgumentParser()
for o in 'iso ko work'.split(): ap.add_argument('--'+o,required=True)
ap.add_argument('step',choices=['prep','kernel','usb']); a=ap.parse_args()
W=lambda *p: os.path.join(a.work,*p)
run=lambda *c: subprocess.run([sys.executable,*c],check=True)
SKIP={'/Kernel/Kernel.BIN.Z'}

def orig(): return R.read(open(a.iso,'rb').read())[0]
def names(t): return {p[:-2] if p.endswith('.Z') else p for p,n in t.walk() if not n.isdir}
def tree(extra={}):
    t=orig()
    for d,_,fs in os.walk(W('stage')):
        for f in sorted(fs):
            p=os.path.join(d,f); t.put(os.path.relpath(p,W('stage')),open(p,'rb').read())
    for p,b in extra.items(): t.put(p,b)
    return t

def prep():
    # Sources come from the ISO itself.  The GitHub snapshot went through CRLF->LF
    # conversion, which corrupts sprites embedded in .HC/.DD files.
    t=orig(); have=names(t); src=W('src')
    for d in ('stage','kr','src'): shutil.rmtree(W(d),ignore_errors=True)
    for p,n in t.walk():
        if n.isdir or not (p.endswith(('.HC.Z','.HH.Z','.DD.Z','.PRJ.Z')) or p.endswith(('.HC','.HH','.DD'))): continue
        q=p[:-2] if p.endswith('.Z') else p
        os.makedirs(os.path.dirname(src+q),exist_ok=True)
        open(src+q,'wb').write(R.expand(n.data) if p.endswith('.Z') else n.data)
    run(H+'/apply503.py','--src',src,'--out',W('kr'),'--map',a.ko)
    for f in os.listdir(H+'/docs'):
        o=open(src+'/Doc/'+f,'rb').read(); k=open(H+'/docs/'+f,'rb').read()
        if b'\0' in o and b'\0' not in k: k+=o[o.index(b'\0'):]   # keep embedded sprites
        open(W('kr/Doc',f),'wb').write(k)
    def stage(rel,frm):
        os.makedirs(os.path.dirname(W('stage',rel)),exist_ok=True); shutil.copyfile(os.path.join(frm,rel),W('stage',rel))
    for f in BASE+[p[1:] for p in line_pitch.EDITS]: stage(f,src)
    for d,_,fs in os.walk(W('kr')):
        for f in fs:
            rel=os.path.relpath(os.path.join(d,f),W('kr'))
            assert '/'+rel in have,rel
            stage(rel,W('kr'))
    run(H+'/patch_korean.py',W('stage'),'--template',H+'/templates')
    line_pitch.apply(lambda p:open(W('stage')+p,'rb').read(),lambda p,b:open(W('stage')+p,'wb').write(b))
    run(H+'/applymap_c.py',H+'/ko503.json',W('stage/Once.HC'),W('stage/HomeSys.HC'))
    run(H+'/applymap.py',H+'/ko503.json',W('stage/Doc/StandBy.DD'))

BUILD=b'''U0 KB()
{
  CBlkDev *bd=BlkDevNextFreeSlot('C',BDT_ATA);
  bd->unit=0; bd->base0=0x1F0; bd->base1=0x3F6;
  BlkDevAdd(bd,,FALSE,TRUE);
  Drv('C');
  DirMk("C:/Out");
  //boot drv B; mount B at sys_boot_blk; end; default cache; no options
  In("BBsys_boot_blk\\n0x%X\\n\\n\\n\\n");
  if (!Cmp("C:/Kernel/Kernel","C:/Kernel/Kernel",,':')) {
    Move("C:/Kernel/Kernel.BIN.Z","C:/Out/Kernel.BIN.C");
    Copy("C:/Kernel/Kernel.MAP.Z","C:/Out/Kernel.MAP.Z");
  }
}
KB;
OutU8(0x501,0x10);
'''
def kernel():
    b=orig(); b.put('/Once.HC',BUILD%RAM_BLKS); b.kids.get('Home') and None
    img,u,kc,ks=R.build(b); o=bytearray(open(a.iso,'rb').read()[:88*512])
    put=lambda off,f,v: struct.pack_into(f,o,off,v)
    # patch the stock DVD boot loader (LBA 21*4) with the kernel position
    ld=21*2048; code=bytes(o[ld:ld+2048]); lo,hi,cnt,sh=find_dvd(code,orig_k())
    put(ld+lo,'<I',kc>>2); put(ld+cnt,'<H',(ks+2047)//2048+(1 if kc&3 else 0)); put(ld+sh,'<H',kc&3)
    img[:88*512]=o; open(W('kb.iso'),'wb').write(img)
    d,u,_,_=R.build(tree(),total=LBA+0x30000,off=LBA); d[:512]=mbr(b'',0x30000); open(W('kb.raw'),'wb').write(d)
    r=subprocess.run(['timeout','280','qemu-system-x86_64','-machine','pc,accel=kvm','-cpu','host','-smp','1','-m','1G',
      '-drive','file='+W('kb.raw')+',format=raw,if=ide,index=0','-cdrom',W('kb.iso'),'-boot','d','-display','none',
      '-monitor','unix:'+W('kb.sock')+',server,nowait','-device','isa-debug-exit'])
    print('qemu exit',r.returncode)
    o,_=R.read(open(W('kb.raw'),'rb').read(),off=LBA)
    for f in ('Kernel.BIN.C','Kernel.MAP.Z'):
        x=o.get('/Out/'+f).data; open(W(f),'wb').write(x); print(f,len(x))
def orig_k():
    _,i=R.read(open(a.iso,'rb').read()); d=open(a.iso,'rb').read()
    t=orig(); k=t.get('/0000Boot/0000Kernel.BIN.C').data; return d.find(k)//512,len(k)
def find_dvd(code,k):
    kc,ks=k; cnt=(ks+2047)//2048+(1 if kc&3 else 0)
    pat=struct.pack('<IHH',kc>>2,cnt,kc&3); assert code.count(pat)==1,'DVD loader layout'
    i=code.find(pat); return i,i+2,i+4,i+6
def mbr(code,sects):
    m=bytearray(code[:446].ljust(446,b'\0'))
    def chs(l):
        c,r=divmod(l,255*63); h,s=divmod(r,63)
        return bytes([254,255,255]) if c>1023 else bytes([h,(s+1)|(c>>8&3)<<6,c&255])
    return bytes(m)+b'\x80'+chs(LBA)+b'\x88'+chs(LBA+sects-1)+struct.pack('<II',LBA,sects)+bytes(48)+b'\x55\xaa'
def usb():
    k=open(W('Kernel.BIN.C'),'rb').read()
    t=tree({'/0000Boot/0000Kernel.BIN.C':k,'/Kernel/Kernel.MAP.Z':open(W('Kernel.MAP.Z'),'rb').read()})
    img,used,kc,ks=R.build(t,total=RAM_BLKS)
    subprocess.run(['gcc','-m32','-c','-x','assembler-with-cpp',H+'/usbboot.S','-o',W('b.o')],check=True)
    subprocess.run(['ld','-m','elf_i386','-Ttext','0','--oformat','binary','-o',W('b.bin'),W('b.o')],check=True)
    b=bytearray(open(W('b.bin'),'rb').read()); assert len(b)==9*512 and ks<0x78000-0x7C00
    used=(used//512+63)//64*64; body=bytes(img[:used*512])
    s=sum(struct.unpack('<%dI'%(len(body)//4),body))&0xFFFFFFFF
    struct.pack_into('<6I',b,512+8,LBA,used,RAM_BLKS,kc*512,ks,s)
    out=bytearray((LBA+used)*512); out[:len(b)]=b; out[:512]=mbr(bytes(b[:446]),used); out[LBA*512:]=body
    open(W('TempleOS-Korean-503-x61-usb.img'),'wb').write(out); print('usb image',len(out),'RAM disk used',used*512)
{'prep':prep,'kernel':kernel,'usb':usb}[a.step]()
