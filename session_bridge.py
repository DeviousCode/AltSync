"""AS4 transient identity bridge. Same 6-bit color cells, new header and timing.
No screenshots saved. Decodes only a bounded corner of the selected game window.
"""
from bridge import colors
from dataclasses import dataclass
from typing import NamedTuple
import re

PULSE_INTERVAL=15.0
SIGNAL_TIMEOUT=28.0
MAGIC=b'AS4!'
COLS,ROWS=20,6
TOL=28
HEADER=tuple(list(colors(MAGIC+b'\0\0'))[:5])
_HEADER_MASKS=tuple(bytes(255 if abs(value-channel)<=TOL else 0 for value in range(256)) for channel in HEADER[0])

def encode(first,last,realm,seq=0):
    fields=[s.encode('utf-8') for s in (first,last,realm)]
    if not 0<len(fields[0])<=24 or len(fields[1])>24 or len(fields[2])>32:raise ValueError('Invalid identity field length')
    data=(MAGIC+bytes([seq,*map(len,fields)])+b''.join(fields)).ljust(88,b'\0')
    return data+(sum((i+1)*v for i,v in enumerate(data))%65521).to_bytes(2,'big')

def read_cells(pixels):
    vals=[]
    for rgb in pixels:
        q=[round(c/85) for c in rgb[:3]]
        if any(not 0<=v<=3 or abs(c-v*85)>TOL for c,v in zip(rgb,q)):return None
        vals.append(q[0]*16+q[1]*4+q[2])
    if len(vals)!=120:return None
    data=bytearray()
    for i in range(0,120,4):
        a,b,c,d=vals[i:i+4];data.extend((a*4+b//16,(b%16)*16+c//4,(c%4)*64+d))
    if data[:4]!=MAGIC or sum((i+1)*v for i,v in enumerate(data[:88]))%65521!=int.from_bytes(data[88:],'big'):return None
    seq,n,m,k=data[4:8]
    if not (0<n<=24 and m<=24 and k<=32):return None
    try: fields=[data[8:8+n].decode(),data[8+n:8+n+m].decode(),data[8+n+m:8+n+m+k].decode()]
    except UnicodeDecodeError:return None
    if not fields[0].strip() or any(not c.isprintable() for s in fields for c in s):return None
    return dict(first=fields[0],last=fields[1],realm=fields[2],seq=seq)

class Anchor(NamedTuple):
    x:float
    y:float
    pitch:float
    cols:int=20

def near(rgb,expected):return abs(rgb[0]-expected[0])<=TOL and abs(rgb[1]-expected[1])<=TOL and abs(rgb[2]-expected[2])<=TOL

def _header_candidates(picture):
    """C-backed channel masks retain every toleranced header run, even 1px bars.

    Only the existing bounded capture buffer is examined; no screenshots saved.
    Pillow is already shipped with the companion for its dashboard/tray assets.
    """
    from PIL import Image,ImageChops
    image=Image.frombytes('RGB',(picture.width,picture.height),picture.bgra,'raw','BGRX')
    channels=image.split()
    mask=channels[0].point(_HEADER_MASKS[0])
    for channel,table in zip(channels[1:],_HEADER_MASKS[1:]):
        mask=ImageChops.darker(mask,channel.point(table))
    data=mask.tobytes();w=picture.width
    # Split rows so a run touching an edge cannot hide the next row's x=0.
    for y in range(picture.height):
        for match in re.finditer(b'\xff+',data[y*w:(y+1)*w]):
            yield match.start(),y

def _scan_frame(picture,previous=None,search=True):
    candidates=_header_candidates(picture) if hasattr(picture,'bgra') else None
    return scan(picture.pixel,picture.width,picture.height,previous,search,candidates=candidates)


def _color_profiles(picture):
    """Learn a shared display brightness curve from the five known header cells.

    Calibration requires red, gray, green, orange, and mid-green runs with
    consistent spacing. It does not infer a packet from arbitrary scene colors.
    """
    from PIL import Image,ImageChops
    image=Image.frombytes('RGB',(picture.width,picture.height),picture.bgra,'raw','BGRX')
    red,green,blue=image.split()
    red_mask=bytes(255 if 40<=v<=220 else 0 for v in range(256))
    zero_mask=bytes(255 if v<=TOL else 0 for v in range(256))
    mask=ImageChops.darker(red.point(red_mask),green.point(zero_mask))
    data=ImageChops.darker(mask,blue.point(zero_mask)).tobytes()
    w,h=picture.width,picture.height;pixel=image.getpixel;seen=set()
    for y in range(h):
        for match in re.finditer(b'\xff+',data[y*w:(y+1)*w]):
            end=match.start();runs=[];shades=[]
            for _ in range(5):
                if end>=w:break
                begin=end;color=pixel((begin,y))
                while end<w and end-begin<20 and all(abs(a-b)<=12 for a,b in zip(pixel((end,y)),color)):end+=1
                runs.append((begin,end));shades.append(color)
            if len(shades)!=5:continue
            a,b,c,d,e=shades;mid=sum(b)/3
            if not (max(b)-min(b)<=TOL and abs(a[0]-mid)<=TOL and
                    c[0]<=TOL and c[1]>=255-TOL and c[2]<=TOL and
                    d[0]>=255-TOL and abs(d[1]-mid)<=TOL and d[2]<=TOL and
                    e[0]<=TOL and mid+20<e[1]<235 and e[2]<=TOL):continue
            centers=[(start+stop-1)/2 for start,stop in runs]
            pitch=sum((i-2)*v for i,v in enumerate(centers))/10
            if not .85<=pitch<=16.3 or any(abs(v-(sum(centers)/5+(i-2)*pitch))>1.5 for i,v in enumerate(centers)):continue
            profile=(0,round(mid),e[1],255)
            if profile in seen:continue
            seen.add(profile)
            yield image,profile


def scan_frame(picture,previous=None,search=True):
    found,anchor=_scan_frame(picture,previous,search)
    if found or not search or not hasattr(picture,'bgra'):return found,anchor
    from types import SimpleNamespace
    for original,profile in _color_profiles(picture):
        table=[]
        for value in range(256):
            level=min(range(4),key=lambda i:abs(value-profile[i]))
            # Preserve rejection of colors too far from any calibrated level.
            table.append(level*85 if abs(value-profile[level])<=TOL else 42)
        corrected=original.point(table*3)
        calibrated=SimpleNamespace(width=picture.width,height=picture.height,
            bgra=corrected.tobytes('raw','BGRX'),pixel=lambda x,y:corrected.getpixel((x,y)))
        found,anchor=_scan_frame(calibrated,previous,search)
        if found:
            import logging
            logging.getLogger('AltSync.companion').info('Marker color calibration confirmed by checksum: %s',profile)
            return found,anchor
    return None,anchor

def decode_at(pixel,w,h,a):
    def cell(i):return int(a.x+(i%a.cols+.5)*a.pitch),int(a.y+(i//a.cols+.5)*a.pitch)
    x,y=cell(0);xx,yy=cell(119)
    if min(x,y)<0 or xx>=w or yy>=h:return None
    for i,expected in enumerate(HEADER):
        if not near(pixel(*cell(i)),expected):return None
    return read_cells(pixel(*cell(i)) for i in range(120))

def scan(pixel,w,h,previous=None,search=True,*,candidates=None):
    """Header-run based discovery; fractional UI scale, no fixed 6px assumption.
    Full search only near top-left; exact checksum gates all data.
    """
    if previous:
        found=decode_at(pixel,w,h,previous)
        if found:return found,previous
    if not search:return None,previous
    # Identify the first five color runs, allowing a narrow band of blended
    # edge pixels (DPI scaling, antialiasing or image resampling). Estimate
    # pitch from centers over several cells, then validate the entire packet.
    # Only scan the small expected origin region; skip duplicate row candidates.
    tried=set()
    for x,y in (candidates if candidates is not None else ((x,y) for y in range(h) for x in range(w))):
        if not near(pixel(x,y),HEADER[0]):continue
        if x and near(pixel(x-1,y),HEADER[0]):continue
        runs=[];end=x
        for i,c in enumerate(HEADER):
            begin=end
            while end<w and end-begin<20 and near(pixel(end,y),c):end+=1
            if end==begin:break
            runs.append((begin,end))
            if i==len(HEADER)-1:break
            # A transition can occupy one or two pixels on a scaled UI.
            gap=0
            while end<w and gap<3 and not near(pixel(end,y),HEADER[i+1]):
                end+=1;gap+=1
            if end>=w or not near(pixel(end,y),HEADER[i+1]):break
        if len(runs)!=5:continue
        centers=[(a+b-1)/2 for a,b in runs]
        p=sum((i-2)*v for i,v in enumerate(centers))/10
        if not .85<=p<=16.3 or any(abs(v-(sum(centers)/5+(i-2)*p))>1.5 for i,v in enumerate(centers)):continue
        x0=sum(centers)/5-2*p-p/2+.5
        # Find top of the header via run centers; then try independent
        # origin and pitch adjustments to avoid sampling blended edges.
        def row_matches(yy):
            return all(near(pixel(round(v),yy),c) for v,c in zip(centers,HEADER))
        top=y
        while top>0 and y-top<20 and row_matches(top-1):top-=1
        key=(tuple(runs),top)
        if key in tried:continue
        tried.add(key)
        for pitch in (p,*(p+d/40 for n in range(1,17) for d in (n,-n))):
            if not .9<=pitch<=16.3:continue
            for dx in (0,-.5,.5,-1,1,-1.5,1.5):
                for dy in (0,-.5,.5,-1,1):
                    for cols in (120,20):
                        a=Anchor(x0+dx,top+dy,pitch,cols)
                        found=decode_at(pixel,w,h,a)
                        if found:return found,a
        # A short header's rounded pixel runs cannot measure a fractional
        # pitch precisely enough for all 120 cells. The coarse 1/40 steps
        # above can drift by several pixels at the far end of a window-scaled
        # bar (for example 4/3 pixels per cell). Refine only a matching header,
        # using subpixel steps that drift at most 1/4 pixel across the packet.
        # Sample the known header row directly: horizontal scaling need not
        # equal the row's rendered height. Full packet checksum still gates
        # every accepted result; no enlarged capture or relaxed colors.
        mean=sum(centers)/len(centers)
        middle=round(p*480)
        for step in range(193):
            for units in ((middle,) if step==0 else (middle+step,middle-step)):
                pitch=units/480
                if not .9<=pitch<=16.3:continue
                origin=mean-2.5*pitch+.5
                for dx in (0,-.25,.25,-.5,.5,-.75,.75,-1,1):
                    a=Anchor(origin+dx,y+.5-pitch/2,pitch,120)
                    found=decode_at(pixel,w,h,a)
                    if found:return found,a
    return None,previous

@dataclass
class Session:
    """Only a new, validated pulse can renew the identity; a hidden frame is normal."""
    value:tuple|None=None
    seq:int|None=None
    seen:float|None=None
    def accept(self,frame,now):
        if not frame:return False
        value=(' '.join(filter(None,(frame['first'],frame['last']))),frame['realm'])
        if self.seq==frame['seq'] and self.value==value:return False
        self.value=value;self.seq=frame['seq'];self.seen=now;return True
    def current(self,now):
        if self.seen is None or now-self.seen>SIGNAL_TIMEOUT:return None
        return self.value
    def clear(self):self.value=None;self.seq=None;self.seen=None
