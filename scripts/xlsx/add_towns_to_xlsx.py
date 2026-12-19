import struct, openpyxl, collections, math
d="shp/cb_2023_34_cousub_500k"
# dbf
b=open(d+".dbf","rb").read(); n,hl,rl=struct.unpack("<xxxxIHH",b[:12]); fields=[];o=32
while b[o]!=0x0D: fields.append((b[o:o+11].split(b"\0")[0].decode(),b[o+16])); o+=32
recs=[]
for i in range(n):
    r=b[hl+i*rl+1:hl+(i+1)*rl]; p=0; row={}
    for f,l in fields: row[f]=r[p:p+l].decode("latin1").strip(); p+=l
    recs.append(row)
# shp
s=open(d+".shp","rb").read(); o=100; polys=[]
while o<len(s):
    cl=struct.unpack(">ii",s[o:o+8])[1]*2; c=s[o+8:o+8+cl]; o+=8+cl
    bb=struct.unpack("<4d",c[4:36]); npart,npt=struct.unpack("<ii",c[36:44])
    parts=list(struct.unpack(f"<{npart}i",c[44:44+4*npart]))+[npt]
    pts=struct.unpack(f"<{2*npt}d",c[44+4*npart:44+4*npart+16*npt])
    rings=[[(pts[2*j],pts[2*j+1]) for j in range(parts[k],parts[k+1])] for k in range(npart)]
    polys.append((bb,rings))
assert len(polys)==len(recs)
def inside(x,y,rings):
    c=False
    for ring in rings:
        j=len(ring)-1
        for i in range(len(ring)):
            xi,yi=ring[i];xj,yj=ring[j]
            if (yi>y)!=(yj>y) and x<(xj-xi)*(y-yi)/(yj-yi)+xi: c=not c
            j=i
    return c
CTY={"001":"Atlantic","003":"Bergen","005":"Burlington","007":"Camden","009":"Cape May","011":"Cumberland","013":"Essex","015":"Gloucester","017":"Hudson","019":"Hunterdon","021":"Mercer","023":"Middlesex","025":"Monmouth","027":"Morris","029":"Ocean","031":"Passaic","033":"Salem","035":"Somerset","037":"Sussex","039":"Union","041":"Warren"}
dup=collections.Counter(r["NAME"] for r in recs)
def nm(r):
    if dup[r["NAME"]]<2: return r["NAME"]
    w=r["NAMELSAD"].split()
    return " ".join(w[:-1]) + " " + w[-1].capitalize()
cache={}
def loc(x,y):
    k=(round(x,6),round(y,6))
    if k in cache: return cache[k]
    res=None
    for (bb,rings),r in zip(polys,recs):
        if bb[0]<=x<=bb[2] and bb[1]<=y<=bb[3] and inside(x,y,rings): res=(nm(r),CTY.get(r["COUNTYFP"],"")); break
    if res is None:  # nearest vertex
        best=(1e9,None)
        for (bb,rings),r in zip(polys,recs):
            if bb[0]-.01<=x<=bb[2]+.01 and bb[1]-.01<=y<=bb[3]+.01:
                for ring in rings:
                    for px,py in ring:
                        dd=((px-x)*math.cos(math.radians(y)))**2+(py-y)**2
                        if dd<best[0]: best=(dd,r)
        km=math.sqrt(best[0])*111
        if best[1] is not None and km<0.2: res=(nm(best[1]),CTY[best[1]["COUNTYFP"]])
        elif x>-74.03 and 40.68<y<40.90 and x<-73.90: res=("New York, NY","New York")
        elif y>41.1: res=("Warwick, NY","Orange (NY)")
        else: res=("UNMATCHED %.1fkm"%km,"")
    cache[k]=res; return res
p="nj/NJ homebuying.xlsx"
wb=openpyxl.load_workbook(p); ws=wb["Timetable"]
ws["F1"]="Town"; ws["J1"]="County"; ws["J1"].font=openpyxl.styles.Font(bold=True); ws.column_dimensions["J"].width=14
for r in range(2,ws.max_row+1):
    t,c=loc(ws.cell(r,8).value,ws.cell(r,7).value)
    ws.cell(r,6,t); ws.cell(r,10,c)
wb.save(p)
print(len(cache)); print(collections.Counter(v[0] for v in cache.values() if "UNMATCHED" in v[0] or "NY" in v[0]))
for r in (2,3,50,5000,9000): print([ws.cell(r,c).value for c in (2,5,6,10)])
