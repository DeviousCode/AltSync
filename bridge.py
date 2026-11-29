"""AS2 pixel protocol; no process memory, injection or input automation."""
import math

def colors(packet):
    for i in range(0,len(packet),3):
        a,b,c=packet[i:i+3]
        for v in (a//4,(a%4)*16+b//16,(b%16)*4+c//64,c%64):
            yield ((v//16)*85,((v//4)%4)*85,(v%4)*85)

def encode(first,last,realm,seq=0):
    fields=[v.encode('utf-8') for v in (first,last,realm)]
    if any(len(v)>n for v,n in zip(fields,(24,24,32))): raise ValueError('field too long')
    data=(b'AS2!'+bytes([seq,*map(len,fields)])+b''.join(fields)).ljust(88,b'\0')
    return data+(sum((i+1)*v for i,v in enumerate(data))%65521).to_bytes(2,'big')

def read_cells(pixels):
    vals=[]
    for pixel in pixels:
        q=[round(c/85) for c in pixel[:3]]
        if any(not 0<=v<=3 or abs(c-v*85)>27 for c,v in zip(pixel,q)): return None
        vals.append(q[0]*16+q[1]*4+q[2])
    if len(vals)!=120:return None
    data=bytearray()
    for i in range(0,120,4):
        a,b,c,d=vals[i:i+4]; data.extend((a*4+b//16,(b%16)*16+c//4,(c%4)*64+d))
    if data[:4]!=b'AS2!' or sum((i+1)*v for i,v in enumerate(data[:88]))%65521!=int.from_bytes(data[88:],'big'):return None
    seq,n,m,k=data[4:8]
    if not (0<n<=24 and m<=24 and k<=32):return None
    try:
        fields=[data[8:8+n].decode(),data[8+n:8+n+m].decode(),data[8+n+m:8+n+m+k].decode()]
    except UnicodeDecodeError:return None
    if not fields[0].strip() or any(not c.isprintable() for s in fields for c in s):return None
    return dict(first=fields[0],last=fields[1],realm=fields[2],seq=seq)

HEADER=list(colors(b'AS2'))
def scan(pixel,w,h,previous=None):
    def match(x,y,s):
        if x+19*s>=w or y+5*s>=h:return None
        for i,rgb in enumerate(HEADER):
            if any(abs(a-b)>27 for a,b in zip(pixel(x+i*s,y),rgb)):return None
        return read_cells(pixel(x+(i%20)*s,y+(i//20)*s) for i in range(120))
    if previous:
        result=match(*previous)
        if result:return result,previous
    for s in (6,5,7,4,8,3,9,10):
        for y in range(2,19):
            for x in range(2,19):
                result=match(x,y,s)
                if result:return result,(x,y,s)
    return None,None
