import struct, io, math

def pack(f,*v):return struct.pack('>'+f,*v)
def string(s):
    raw=s.encode('utf8');return pack('H',len(raw))+raw
def B(n):return (1,n)
def I(n):return (3,n)
def L(n):return (4,n)
def S(n):return (8,n)
def C(d):return (10,d)
def LS(t,vals):return (9,(t,vals))
def LA(vals):return (12,vals)
def payload(t,v):
    if t in (1,2,3,4,5,6):return pack({1:'b',2:'h',3:'i',4:'q',5:'f',6:'d'}[t],v)
    if t==8:return string(v)
    if t==9:
        k,items=v;return pack('bi',k,len(items))+b''.join(payload(k,item) for item in items)
    if t==10:return b''.join(bytes([k])+string(s)+payload(k,a) for s,(k,a) in v.items())+b'\0'
    if t==12:return pack('i',len(v))+b''.join(pack('Q',int(i)) for i in v)
def root(d):return b'\x0a\0\0'+payload(10,d)
def packed(arr,bits):
    per=64//bits; a=[0]*math.ceil(len(arr)/per)
    for i,n in enumerate(arr):a[i//per]|=int(n)<<((i%per)*bits)
    return a
def readnbt(raw):
    f=io.BytesIO(raw); take=lambda fmt:struct.unpack('>'+fmt,f.read(struct.calcsize('>'+fmt)))[0]
    def st():return f.read(take('H')).decode('utf8')
    def tag(t):
        if t in range(1,7):return take({1:'b',2:'h',3:'i',4:'q',5:'f',6:'d'}[t])
        if t==7:
            length=take('i')
            if length<0:raise ValueError("Negative byte array length")
            data=f.read(length)
            if len(data)!=length:raise ValueError("Incomplete byte array")
            return data
        if t==8:return st()
        if t==9:
            k=take('B');return [tag(k) for _ in range(take('i'))]
        if t==10:
            out={}
            while (k:=take('B')):
                name=st();out[name]=tag(k)
            return out
        if t==11:return [take('i') for _ in range(take('i'))]
        if t==12:return [take('Q') for _ in range(take('i'))]
        raise ValueError(t)
    assert take('B')==10 and st()==''
    result=tag(10);assert f.tell()==len(raw);return result
