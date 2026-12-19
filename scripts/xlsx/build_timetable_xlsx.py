import pandas as pd, openpyxl, datetime
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation
DATE="20261216"; AM=9*3600; PM=18*3600; WIN=90*60
BUS="101 102 105 107 108 109 111 112 113 114 115 116 117 119 120 121 122 123 124 125 126 127 128 129 130 131 132 133 135 136 137 138 139 144 145 148 151 153 154 155 156 157 158 159 160 161 162 163 164 165 166 167 168 171 175 177 178 181 182 186 188 190 191 192 193 194 195 196 197 198 199 319 320 321 324 355".split()
def secs(s):
    h,m,x=s.split(":"); return int(h)*3600+int(m)*60+int(x)
def load(k):
    cd=pd.read_csv(f"{k}/calendar_dates.txt",dtype=str)
    act=set(cd[(cd.date==DATE)&(cd.exception_type=="1")].service_id)
    tr=pd.read_csv(f"{k}/trips.txt",dtype=str); rt=pd.read_csv(f"{k}/routes.txt",dtype=str)
    tr=tr[tr.service_id.isin(act)].merge(rt[["route_id","route_short_name","route_long_name"]],on="route_id")
    st=pd.read_csv(f"{k}/stop_times.txt",usecols=["trip_id","arrival_time","departure_time","stop_id","stop_sequence"],dtype=str)
    st=st[st.trip_id.isin(tr.trip_id)].copy(); st["seq"]=st.stop_sequence.astype(int)
    stops=pd.read_csv(f"{k}/stops.txt",dtype=str).set_index("stop_id")
    return tr,st,stops
rows=[];trips=[];missing=[]
for k,nyc_names in (("rail",{"NEW YORK PENN STATION"}),("bus",{"PORT AUTHORITY BUS TERMINAL","GW BRIDGE BUS TERMINAL","THE BATTERY"})):
    tr,st,stops=load(k)
    if k=="bus": tr=tr[tr.route_short_name.isin(BUS)]; st=st[st.trip_id.isin(tr.trip_id)]
    st["name"]=st.stop_id.map(stops.stop_name)
    st=st.sort_values(["trip_id","seq"])
    g=st.groupby("trip_id")
    info=pd.DataFrame({"first":g.name.first(),"last":g.name.last(),"n":g.size(),"t0":g.departure_time.first(),"tN":g.arrival_time.last()})
    inb=info[info["last"].isin(nyc_names)&~info["first"].isin(nyc_names)].copy(); inb["dir"]="AM"; inb["end"]=inb["first"]; inb["tnyc"]=inb.tN.map(secs)
    out=info[info["first"].isin(nyc_names)&~info["last"].isin(nyc_names)].copy(); out["dir"]="PM"; out["end"]=out["last"]; out["tnyc"]=out.t0.map(secs)
    c=pd.concat([inb,out]).join(tr.set_index("trip_id")[["route_short_name","route_long_name","trip_headsign"]])
    c["target"]=c.dir.map({"AM":AM,"PM":PM}); c["dist"]=(c.tnyc-c.target).abs()
    c=c[c.dist<=WIN]
    c=c.sort_values(["n","dist"],ascending=[False,True]).groupby(["route_short_name","dir","end"]).head(1)
    if k=="bus": missing+= [r for r in BUS if r not in set(c.route_short_name)]
    keyf=(lambda x:x) if k=="rail" else (lambda x:(int(x),))
    c=c.reset_index().sort_values(["route_short_name","dir","end"],key=lambda s:s.map(lambda v:(0,int(v)) if str(v).isdigit() else (1,v)) if s.name=="route_short_name" else s)
    for r in c.itertuples():
        s=st[st.trip_id==r.trip_id]
        nj=r.end.title() if k=="rail" else r.end
        nyc="NY Penn" if k=="rail" else ("Port Authority" if "PORT" in (r.first+r.last) else ("GW Bridge" if "GW" in (r.first+r.last) else "Battery/Lower Manhattan"))
        njn=nj if k=="rail" else nj.title()
        route=r.route_long_name if k=="rail" else r.route_short_name
        path=f"{njn} → {nyc}" if r.dir=="AM" else f"{nyc} → {njn}"
        label=f"{'Train' if k=='rail' else 'Bus'} {route} | {'AM' if r.dir=='AM' else 'PM'} | {path} | departs {r.t0[:5]} (#{r.trip_id})"
        first=len(rows)+2
        for x in s.itertuples():
            sm=stops.loc[x.stop_id]; t=secs(x.departure_time)
            rows.append(["Train" if k=="rail" else "Bus",r.route_long_name if k=="rail" else r.route_short_name,label,x.seq,
              x.name.title() if k=="rail" else x.name,(x.name.title() if k=="rail" else ""),float(sm.stop_lat),float(sm.stop_lon),t/86400])
        trips.append([label,first,len(s)])
print(len(trips),"trips",len(rows),"rows; routes without weekday rush trips:",missing)
wb=openpyxl.load_workbook("/home/claude/nj/NJ homebuying.xlsx")
for n in("Timetable","Trips","Duration calculator"):
    if n in wb.sheetnames: del wb[n]
ws=wb.create_sheet("Timetable")
ws.append(["Mode","Route","Trip","Stop #","Stop","Town (trains)","Lat","Lon","Time"])
for r in rows: ws.append(r)
for c in ws[1]: c.font=Font(bold=True)
for row in ws.iter_rows(min_row=2,min_col=9,max_col=9):
    row[0].number_format="h:mm AM/PM"
for L,w in zip("ABCDEFGHI",[7,28,70,7,40,22,10,10,10]): ws.column_dimensions[L].width=w
ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
wt=wb.create_sheet("Trips"); wt.append(["Trip","First row","Stops"])
for t in trips: wt.append(t)
for c in wt[1]: c.font=Font(bold=True)
wt.column_dimensions["A"].width=90
wc=wb.create_sheet("Duration calculator",0)
N=len(trips)+1
wc["A1"]="Transit duration between two stops"; wc["A1"].font=Font(bold=True,size=14)
wc["A3"]="Trip (pick from list)"; wc["B3"]=trips[0][0]
wc["A4"]="First row (helper)"; wc["B4"]="=INDEX(Trips!$B:$B,MATCH($B$3,Trips!$A:$A,0))"
wc["A5"]="Stop count (helper)"; wc["B5"]="=INDEX(Trips!$C:$C,MATCH($B$3,Trips!$A:$A,0))"
wc["A7"]="From stop"; wc["B7"]=rows[trips[0][1]-2][4]
wc["A8"]="To stop"; wc["B8"]=rows[trips[0][1]-2+trips[0][2]-1][4]
rng="INDEX(Timetable!$E:$E,$B$4):INDEX(Timetable!$E:$E,$B$4+$B$5-1)"
wc["A10"]="From time"; wc["B10"]=f"=INDEX(Timetable!$I:$I,$B$4-1+MATCH($B$7,{rng},0))"
wc["A11"]="To time"; wc["B11"]=f"=INDEX(Timetable!$I:$I,$B$4-1+MATCH($B$8,{rng},0))"
for c in("B10","B11"): wc[c].number_format="h:mm AM/PM"
wc["A12"]="Duration (minutes)"; wc["B12"]="=ROUND((B11-B10)*1440,0)"; wc["A12"].font=wc["B12"].font=Font(bold=True)
wc["A14"]="Times are from one representative Wednesday (Dec 16, 2026) trip per route and end point: AM = arrives in Manhattan nearest 9:00, PM = leaves nearest 6:00 PM. A negative result means From is after To on this trip."
for L,w in (("A",24),("B",80)): wc.column_dimensions[L].width=w
dv=DataValidation(type="list",formula1=f"=Trips!$A$2:$A${N}",allow_blank=False); wc.add_data_validation(dv); dv.add("B3")
dv2=DataValidation(type="list",formula1="=OFFSET(Timetable!$E$1,$B$4-1,0,$B$5,1)"); wc.add_data_validation(dv2); dv2.add("B7"); dv2.add("B8")
wb.save("/home/claude/nj/NJ homebuying.xlsx")
