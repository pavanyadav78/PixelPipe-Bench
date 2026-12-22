# POST explained - builds the whole film as one continuous Blender timeline
import bpy, json, math, os, random
from mathutils import Vector as V, Matrix
HERE=os.path.dirname(os.path.abspath(__file__)); FPS=30; random.seed(7)
T=json.load(open(os.path.join(HERE,'timing.json'),encoding='utf8'))
START={};c=0.0
for n in range(1,12): START[n]=c; c+=T[str(n)]['dur']
TOTAL=c
def L(sc,frag,d=0.0,nth=0):
    hits=[a for a,b,s in T[str(sc)]['lines'] if frag.lower() in s.lower()]
    if len(hits)<=nth: raise KeyError((sc,frag,nth))
    return START[sc]+hits[nth]+d
def S(sc,d=0): return START[sc]+d
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene; coll=sc.collection
def F(t): return max(1,int(round(t*FPS))+1)
# ---------- keyframes
def fcs(idb):
    out=[]
    ad=idb.animation_data
    if ad and ad.action:
        for la in ad.action.layers:
            for st in la.strips:
                for cb in st.channelbags: out+=list(cb.fcurves)
    return out
INTERP=[]
def key(idb,path,t,val=None,interp='BEZIER',ease=None):
    if val is not None: setattr(idb,path,val)
    f=F(t); idb.keyframe_insert(path,frame=f); INTERP.append((idb,path,f,interp,ease))
def keysock(tree,sock,t,val,interp='BEZIER'):
    sock.default_value=val; f=F(t); sock.keyframe_insert('default_value',frame=f); INTERP.append((tree,sock.path_from_id('default_value'),f,interp,None))
def finish_keys():
    by={}
    for idb,p,f,i,e in INTERP: by.setdefault(idb.as_pointer(),(idb,{}))[1][(p,f)]=(i,e)
    for idb,m in by.values():
        for fc in fcs(idb):
            for k in fc.keyframe_points:
                r=m.get((fc.data_path,int(round(k.co[0]))))
                if r:
                    k.interpolation=r[0]
                    if r[1]: k.easing=r[1]
                    if r[0]=='BEZIER': k.handle_left_type=k.handle_right_type='AUTO_CLAMPED'
# ---------- materials
def mat(name,col,rough=.5,metal=0,em=0,emcol=None):
    m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF'] if 'Principled BSDF' in m.node_tree.nodes else [n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'][0]
    b.name='P'; b.inputs['Base Color'].default_value=(*col,1); b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal
    b.inputs['Emission Color'].default_value=(*(emcol or col),1); b.inputs['Emission Strength'].default_value=em
    m.diffuse_color=(*col,1); return m
def emat(name,col,st=1.0):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
    e=nt.nodes.new('ShaderNodeEmission'); e.name='E'; e.inputs[0].default_value=(*col,1); e.inputs[1].default_value=st
    o=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(e.outputs[0],o.inputs[0]); return m
def ekey(m,t,v,interp='BEZIER'):
    n=m.node_tree.nodes; s=n['E'].inputs[1] if 'E' in n else n['P'].inputs['Emission Strength']; keysock(m.node_tree,s,t,v,interp)
def hexc(h):
    r=[int(h[i:i+2],16)/255 for i in (0,2,4)]; return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in r)
CY,GR,RD,AM,WH,NV,VI=map(hexc,('22D3EE','34D399','FF3B3B','FFC247','F8FAFC','0B1526','8B7CFF'))
M=dict(pcb=mat('pcb',hexc('1C4560'),.45,.05),trace=mat('trace',hexc('2E7F8C'),.3,.6,.25,hexc('1C6C7A')),metal=mat('metal',hexc('C3CCD6'),.34,.75),dmetal=mat('dark_metal',hexc('5D6C80'),.38,.6),
 black=mat('black',hexc('11151B'),.4),plastic=mat('plastic',hexc('3A4658'),.5),gold=mat('gold',hexc('E8B04A'),.25,1),green=mat('substrate',hexc('1E6B4A'),.5),
 floor=mat('floor',hexc('16243A'),.35),silk=emat('silk',hexc('9FB6C9'),.55),lab=mat('label',hexc('DCE6F0'),.5),white=emat('white',WH,1),cy=emat('cy',CY,1),cyg=emat('cy_glow',CY,3.2),gr=emat('gr',GR,1),grg=emat('gr_glow',GR,2.6),
 rd=emat('rd',RD,1),rdg=emat('rd_glow',RD,4),am=emat('am',AM,1),amg=emat('am_glow',AM,3),vi=emat('vi',VI,1),plate=emat('plate',hexc('0A1424'),1),plate2=emat('plate2',hexc('16263C'),1),dim=emat('dim',hexc('3B4B60'),1),grey=emat('grey',hexc('A9BACB'),1),
 screen=mat('screen',(.003,.004,.006),.3),ram=mat('ram',hexc('3F5F95'),.38,.3),cardface=emat('cardface',hexc('F3F6FA'),.92),ink=emat('ink',hexc('14233A'),1),cubeb=mat('cube_blue',hexc('1C7FD6'),.35,0,.35),cubeg=mat('cube_green',hexc('19A974'),.35,0,.45),cuber=mat('cube_red',hexc('D93636'),.35,0,.6))
FB=bpy.data.fonts.load(os.path.join(HERE,'Poppins-Bold.ttf')); FS=bpy.data.fonts.load(os.path.join(HERE,'Poppins-SemiBold.ttf'))
M['screen'].node_tree.nodes['P'].inputs['Specular IOR Level'].default_value=.08
# ---------- geometry
def add(name,data,parent=None,loc=(0,0,0)):
    o=bpy.data.objects.new(name,data); coll.objects.link(o); o.location=loc
    if parent: o.parent=parent
    return o
def empty(name,loc=(0,0,0),parent=None): return add(name,None,parent,loc)
def mesh(name,v,f): me=bpy.data.meshes.new(name); me.from_pydata(v,[],f); me.update(); return me
CF=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
def cv(x,y,z,sx,sy,sz): return [(x+a*sx/2,y+b*sy/2,z+c*sz/2) for c in(-1,1) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))]
def boxes(name,lst,m,parent=None,loc=(0,0,0),bev=0):
    v=[];f=[]
    for b in lst: n=len(v); v+=cv(*b); f+=[tuple(i+n for i in q) for q in CF]
    o=add(name,mesh(name,v,f),parent,loc); o.data.materials.append(m)
    if bev: md=o.modifiers.new('b','BEVEL'); md.width=bev; md.segments=2; md.limit_method='ANGLE'
    return o
def box(name,loc,size,m,parent=None,bev=.04): return boxes(name,[(0,0,0,*size)],m,parent,loc,bev)
def cyl(name,loc,r,h,m,parent=None,n=48,rot=None,bev=0,r2=None):
    r2=r if r2 is None else r2; v=[];f=[]
    for i in range(n): a=2*math.pi*i/n; v+=[(r*math.cos(a),r*math.sin(a),-h/2),(r2*math.cos(a),r2*math.sin(a),h/2)]
    for i in range(n): j=(i+1)%n; f.append((2*i,2*j,2*j+1,2*i+1))
    f+= [tuple(2*i for i in reversed(range(n))),tuple(2*i+1 for i in range(n))]
    o=add(name,mesh(name,v,f),parent,loc); o.data.materials.append(m)
    for p in o.data.polygons[:n]: p.use_smooth=True
    if rot:o.rotation_euler=rot
    if bev: md=o.modifiers.new('b','BEVEL'); md.width=bev; md.segments=3; md.limit_method='ANGLE'
    return o
def ring(name,loc,r,w,m,parent=None,n=72,rot=None):
    v=[];f=[];k=10
    for i in range(n):
        a=2*math.pi*i/n
        for j in range(k): b=2*math.pi*j/k; R=r+w*math.cos(b); v.append((R*math.cos(a),R*math.sin(a),w*math.sin(b)))
    for i in range(n):
        for j in range(k): f.append((i*k+j,((i+1)%n)*k+j,((i+1)%n)*k+(j+1)%k,i*k+(j+1)%k))
    o=add(name,mesh(name,v,f),parent,loc); o.data.materials.append(m)
    for p in o.data.polygons:p.use_smooth=True
    if rot:o.rotation_euler=rot
    return o
def txt(body,loc,size,m,parent=None,al='CENTER',ex=0,rot=None,font=None,va='CENTER'):
    cu=bpy.data.curves.new('t','FONT'); cu.body=body; cu.font=font or FB; cu.size=size; cu.align_x=al; cu.align_y=va; cu.extrude=ex; cu.resolution_u=6; cu.materials.append(m)
    o=add('T_'+body[:14].replace('\n',' '),cu,parent,loc)
    if rot:o.rotation_euler=rot
    return o
def rrect(name,w,h,r,m,parent=None,loc=(0,0,0)):
    v=[];n=8
    for cx,cy,a0 in((w/2-r,h/2-r,0),(-w/2+r,h/2-r,90),(-w/2+r,-h/2+r,180),(w/2-r,-h/2+r,270)):
        for i in range(n+1): a=math.radians(a0+90*i/n); v.append((cx+r*math.cos(a),cy+r*math.sin(a),0))
    o=add(name,mesh(name,v,[tuple(range(len(v)))]),parent,loc); o.data.materials.append(m); return o
def tube(name,pts,r,m,res=6):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.bevel_depth=r; cu.bevel_resolution=4; sp=cu.splines.new('POLY'); P=smooth(pts); sp.points.add(len(P)-1)
    for p,q in zip(sp.points,P): p.co=(*q,1)
    cu.materials.append(m); return add(name,cu)
def smooth(pts,n=10):
    P=[V(p) for p in pts]; P=[P[0]]+P+[P[-1]]; o=[]
    for i in range(1,len(P)-2):
        a,b,c2,d=P[i-1:i+3]
        for k in range(n):
            t=k/n; o.append(.5*((2*b)+(-a+c2)*t+(2*a-5*b+4*c2-d)*t*t+(-a+3*b-3*c2+d)*t**3))
    return o+[P[-2]]
EPS=1e-4
def pop(o,t0,t1=None,s=1,d=.45,out=.25):
    if t0>0.05: key(o,'scale',0,(EPS,)*3,'CONSTANT'); key(o,'scale',max(0,t0-.001),(EPS,)*3,'BACK','EASE_OUT')
    key(o,'scale',t0+d,(s,)*3,'CONSTANT'); hide(o,t0,t1 and t1+out)
    if t1: key(o,'scale',t1,(s,)*3,'QUAD','EASE_IN'); key(o,'scale',t1+out,(EPS,)*3,'CONSTANT')
def hide(o,t0,t1=None):
    for q in [o]+list(o.children_recursive):
        if q.type=='EMPTY': continue
        if t0>0.05: key(q,'hide_render',0,True,'CONSTANT'); key(q,'hide_viewport',0,True,'CONSTANT')
        key(q,'hide_render',t0,False,'CONSTANT'); key(q,'hide_viewport',t0,False,'CONSTANT')
        if t1: key(q,'hide_render',t1,True,'CONSTANT'); key(q,'hide_viewport',t1,True,'CONSTANT')
def move(o,t,to,d=1.0,interp='CUBIC',ez='EASE_IN_OUT',frm=None):
    key(o,'location',t,frm if frm is not None else tuple(o.location),interp,ez); key(o,'location',t+d,to,'CONSTANT')
# ---------- camera path (one unbroken move)
cam=bpy.data.cameras.new('Cam'); cam.lens=35; cam.clip_start=.05; cam.clip_end=300; CAM=add('Camera',cam); sc.camera=CAM; TGT=empty('CamTarget')
c1=CAM.constraints.new('TRACK_TO'); c1.target=TGT; c1.track_axis='TRACK_NEGATIVE_Z'; c1.up_axis='UP_Y'
CPU=V((-1,2,0)); RAM=V((2.4,1.6,0)); GPU=V((-2.3,-2.6,0)); SSD=V((3.1,-1.9,0)); BIOS=V((1.7,-3.9,0)); LED=V((4.75,3.9,0)); PSU=V((12,1,0)); BTN=V((-11,-2,0)); MON=V((0,11,4.7)); BUZ=V((5.1,-3.9,0)); KB=V((-2,-9.6,0)); MOU=V((4.2,-9.4,0))
def sh(t,p,g,d=1.6,dr=5): return (t,V(p),V(g),d,dr)
WIDE=((0,-13.5,10),(0,2.2,1.4))
SH=[sh(0,(-11,-5.1,4.4),BTN+V((0,0.25,.9)),0,2),
 sh(1.5,(-2,-16,11.5),(0,1.6,2.6),1.9,6), sh(L(1,'If it fails',-.5),(0,-3.5,6.4),MON,1.5,4), sh(L(1,'Today',-.4),(-3,-10,8),(0,1,.8),1.7,-8), sh(L(1,'And remember',-.5),(5.3,0.2,2.6),LED+V((0,-.2,.2)),1.6,6),
 sh(S(2,-.5),(0,-10.5,6.2),(0,5,3.9),1.6,5), sh(L(2,'Think of',-.4),(-4,-11,9),(1.2,1,1),1.5,6), sh(L(2,'Processor?',-.5),(-2.4,-3.4,4.6),CPU+V((1.2,0,.3)),1.3,4), sh(L(2,'Memory?',-.5),(2.6,-4.2,4.2),RAM+V((1.0,0,.4)),1.1,4), sh(L(2,'Graphics?',-.5),(-3.2,-10,4.6),GPU+V((1.4,0,1.2)),1.2,4), sh(L(2,'If one',-.4),(1,-12.5,9.5),(1.4,1,1),1.5,-6),
 sh(L(3,'big board',-.4),(-5,-9.5,8.5),(0,0,.4),1.5,10), sh(L(3,'This is the processor',-.5),(-3.2,-3.0,4.4),CPU+V((0,0,.9)),1.5,8), sh(L(3,'metal box',-.6),(7.6,-8.2,5.6),PSU+V((0,0,2.2)),1.6,6), sh(L(3,'These sticks',-.6),(6.6,-3.6,4.2),RAM+V((0,0,1)),1.5,-7), sh(L(3,'graphics card',-.6),(-5.6,-9.6,4.8),GPU+V((0,0,1.7)),1.6,9), sh(L(3,'This is the SSD',-.6),(3.9,-6.4,3.6),SSD+V((0,0,.7)),1.5,7), sh(L(3,'tiny chip',-.6),(1.2,-6.1,2.3),BIOS+V((0,0,.45)),1.4,9),
 sh(S(4,-.5),(8.4,-12.2,5.6),PSU+V((.6,-1,1.9)),1.8,4), sh(L(4,'Twelve',-.9),(9.4,-15.6,7.4),PSU+V((-.6,0,4.2)),1.6,4), sh(L(4,'Power good',-.4),(7,-9.5,8),(6,1,2.6),1.3,0), sh(L(4,'Only now',-.5),(-2.6,-3.4,4.6),CPU+V((0,0,.6)),1.6,5),
 sh(S(5,1.2),(-3.6,-3.2,3.9),CPU+V((0,0,1.2)),1.5,7), sh(L(5,'just one thing',-.2),(3.4,-8.6,6.4),(.5,-1.0,.4),1.8,4), sh(L(5,'tiny examiner',-.3),(2.6,-6.5,2.5),BIOS+V((0,0,.6)),1.5,-8), sh(L(5,'The instructions flow',-.4),(3.6,-7.4,6.0),(.3,-.5,.4),2.0,-6),
 sh(S(6,-.4),(5.8,-4.4,4.4),RAM+V((-.2,0,1)),1.7,5), sh(L(6,'game of catch',-.5),(.9,-7.4,5.2),(.5,1.6,2.1),1.6,3), sh(L(6,'Why bother',-.4),(1.2,-6.6,4.8),(.2,1.6,2.2),1.4,4), sh(L(6,'adjusts its timing',-.4),(.6,-7.2,4.6),(1.2,1.8,2.4),1.5,-4), sh(L(6,'With brand new',-.4),(0,-9.2,6.4),(.6,4,3.5),1.6,4),
 sh(S(7,-.4),(0,-4.5,6.4),MON,1.7,4), sh(L(7,'finds the graphics',-.4),(-6.2,-9.2,4.4),GPU+V((0,0,1.3)),1.6,9), sh(L(7,'signal down',-.4),(-7.5,-5.5,7.6),(-3.6,6,2.4),1.6,4), sh(L(7,'The logo',-.7),(0,-3.2,6.0),MON,1.3,3), sh(L(7,'check the cable',-.9),(-6.8,4.2,3.2),(-3.4,10.4,1.7),1.5,6),
 sh(S(8,.8),(1.4,-18.6,7.2),KB+V((1.5,0,.2)),1.6,5), sh(L(8,'Drives?',-.5),(4.2,-6.2,3.6),SSD+V((0,0,.7)),1.3,4), sh(L(8,'Found it',.2),(-.8,-10.4,5.6),(0,5,3.9),1.5,3), sh(L(8,'All five',-.4),(.4,-10.0,5.6),(0,5,3.9),1.6,-2), sh(L(8,'POST is finished',-.4),(0,-3.4,6.0),MON,1.5,3),
 sh(S(9,-.4),(4.4,-7.4,6.0),(1.8,1.4,1.3),1.7,6), sh(L(9,'We take out',1.6),(-11,-6.4,4.6),BTN+V((0,0,.7)),1.3,3), sh(L(9,'The fans spin',-.5),(-4.6,-8.2,6.4),(-.8,1,1),1.2,5), sh(L(9,'But the screen',-.5),(0,-5,6.6),MON,1.3,4), sh(L(9,'sound and light',-.4),(6.6,-7.6,3.0),BUZ+V((0,0,.8)),1.5,-8), sh(L(9,'four tiny lights',-.8),(4.75,.2,3.0),LED+V((0,.1,.25)),1.6,3),
 sh(S(10,.2),(5.3,1.7,1.7),LED+V((-.3,0,.2)),1.8,4), sh(L(10,'That means memory',-.3),(5.4,-6.2,5.0),RAM+V((-1.7,0,1.1)),1.5,4), sh(L(10,'push the memory',-.3),(5.0,-5.4,4.2),RAM+V((-1.5,.2,1.0)),1.2,3), sh(L(10,'Press the button',-.5),(-11,-6.0,4.4),BTN+V((0,0,.7)),1.1,2), sh(L(10,'CPU, passed',-.6),(4.75,.4,2.8),LED+V((0,.1,.25)),1.1,3), sh(L(10,'there is the logo',-.5),(0,-3.6,6.1),MON,1.4,3),
 sh(S(11,-.3),(0,-9.6,6.6),(0,5,4.9),1.6,3), sh(L(11,'quick check',-.6),(6,-6,5.2),RAM+V((-.4,0,.9)),1.6,5), sh(L(11,'Power.',-.6),(0,-10.5,6.6),(0,4.4,3.6),1.5,3), sh(L(11,'every time you press',-.2),(-9,-9.5,6.6),BTN+V((0,0,1)),1.6,4), sh(L(11,'It may not be dead',-.3),(-11,-5.1,4.4),BTN+V((0,.25,.9)),1.8,2)]
SH.sort(key=lambda s:s[0]); POSE=[]
for i,(t,p,g,d,dr) in enumerate(SH):
    end=SH[i+1][0] if i+1<len(SH) else TOTAL
    arr=min(t+d,end-.05); R=Matrix.Rotation(math.radians(dr),3,'Z'); p2=g+R@(p-g)*.97
    for tt,pp in((arr,p),(end,p2)): key(CAM,'location',tt,pp); key(TGT,'location',tt,g)
    POSE.append((t,end,p,g))
def campos(t):
    r=POSE[0]
    for q in POSE:
        if q[0]<=t+.75: r=q
    return r[2]
# ---------- screen-facing labels and HUD
def dims(o): bpy.context.view_layer.update(); return o.dimensions.x
HUD=empty('HUD',parent=CAM); HUD.location=(0,0,-1)
def pose(t):
    q0=POSE[0]
    for q in POSE:
        if q[0]<=t: q0=q
    return q0[2],q0[3]
def label(main,sub,loc,t0,t1,col='cy',k=.034,fix=None):
    k*=1.22; p,g=pose(min(t0+1.0,(t0+t1)/2+.3)); f=(g-p).normalized(); rt=f.cross(V((0,0,1))).normalized(); up=rt.cross(f); d0=V(loc)-p; dep=max(.5,d0.dot(f)); x=d0.dot(rt)/dep; y=d0.dot(up)/dep
    e=empty('LBL_'+main[:10]); cn=e.constraints.new('COPY_ROTATION'); cn.target=CAM; h=empty('h',parent=e); z=k
    a=txt(main,(0,(.5*z if sub else 0),.001),z,M['white'],h); w=dims(a)
    if sub: b=txt(sub,(0,-.66*z,.001),z*.72,M[col],h,font=FS); w=max(w,dims(b))
    H=z*(2.95 if sub else 1.8); W=w+1.5*z; rrect('pl',W,H,.4*z,M['plate'],h); rrect('ed',W+.12*z,H+.12*z,.45*z,M[col],h,(0,0,-.0006))
    x=max(-.475+W/2,min(.475-W/2,x)); y=max(-.165+H/2,min(.262-H/2,y))
    if S(4)<=t0<S(9)-.6 and x-W/2<-.475+.36 and y+H/2>.185: y=.178-H/2
    dd=max(1.2,dep*.5); e.location=p+(f+rt*x+up*y)*dd; e.scale=(dd,)*3
    if fix: e.constraints.clear(); e.parent=HUD; e.location=(*fix,0); e.scale=(1,1,1)
    pop(h,t0,t1); return h
def hud(t0,t1,x,y): e=empty('hud',(x,y,0),HUD); return e
QN=['Is the power steady?','Is the processor awake?','Is the memory working?','Can we show a picture?','Who else is here?']
for q in range(5):
    n=q+4; h=hud(0,0,-.475,.238); a=txt(f'QUESTION {q+1} OF 5',(.018,.0215,.001),.019,M['cy'],h,'LEFT'); b=txt(QN[q],(.018,-.009,.001),.0335,M['white'],h,'LEFT'); w=dims(b)+.04
    rrect('p',w,.09,.01,M['plate'],h,(w/2,-.001,0))
    for j in range(5): cyl('dot',(.023+j*.0165,-.035,.001),.005,.0004,M['gr'] if j<q else M['cy'] if j==q else M['dim'],h,20)
    pop(h,S(n,.25),S(n+1,-.5))
def lines(rows,t1,x,y,title=None,step=.058,w=.31):
    h=hud(0,0,x,y); n=len(rows)+(1 if title else 0); rrect('p',w,n*step+.03,.012,M['plate'],h,(w/2,-(n*step)/2+step/2,0)); pop(h,rows[0][1]-.3 if not title else title[1],t1)
    i=0
    if title: txt(title[0],(.02,0,.001),.028,M['cy'],h,'LEFT'); i=1
    for r in rows:
        g=empty('r',(.02,-i*step,.001),h); txt(r[0],(.036,0,0),.0285,M['white'],g,'LEFT',font=FS)
        if not title: pop(g,r[1])
        for mk,tm,te in r[2]: mark(mk,g,(.01,0,0.0005),.013,tm,te)
        i+=1
    return h
def mark(kind,parent,loc,s,t0,t1=None):
    g=empty('mk',loc,parent); m=M['gr'] if kind=='ok' else M['rd'] if kind=='no' else M['am']
    if kind=='warn': txt('!',(0,0,0),s*2.6,m,g)
    else:
        bars=[((-.45,-.2),-45,.75),((.22,.1),50,1.5)] if kind=='ok' else [((0,0),45,1.7),((0,0),-45,1.7)]
        for (x,y),a,l in bars: b=boxes('b',[(0,0,0,l*s,.32*s,.02*s)],m,g,(x*s,y*s,0)); b.rotation_euler=(0,0,math.radians(a))
    pop(g,t0,t1,d=.3); return g
# ---------- the set
box('floor',(0,0,-.75),(160,160,.5),M['floor'],bev=0)
B=empty('BOARD'); box('pcb',(0,0,-.14),(12.2,9.8,.28),M['pcb'],B,.06)
zones=[(CPU.x,CPU.y,3.6,3.6),(RAM.x,RAM.y,2.4,6),(GPU.x,GPU.y,7,1.2),(SSD.x,SSD.y,4.2,1.2),(BIOS.x,BIOS.y,1.5,1.3),(LED.x,LED.y,2.6,1.7),(BUZ.x,BUZ.y,1.3,1.3),(-5.5,2.2,1.6,5),(5.6,.4,1.3,3.2),(-3.6,2,1.3,4),(-1,4.5,4.2,.9),(-3.2,-4.1,2.4,1.3)]
free=lambda x,y,p=0: all(abs(x-a)>w/2+p or abs(y-b)>h/2+p for a,b,w,h in zones)
tr=[]
for k in range(26):
    x=random.uniform(-5.6,4.2);y=random.uniform(-4.6,4.6);n=random.choice([4,6,8]);l1=random.uniform(1,3.5);l2=random.uniform(.6,2.4);sg=random.choice([-1,1])
    for i in range(n):
        o=i*.085
        if abs(x+l1)<5.9 and abs(y+o+sg*l2)<4.75 and abs(y+o)<4.75: tr+=[(x+l1/2,y+o,.004,l1,.028,.01),(x+l1-sg*o,y+o+sg*l2/2,.004,.028,l2,.01)]
boxes('traces',[t for t in tr if abs(t[0])<6],M['trace'],B)
sm=[[],[],[]];caps=[]
for k in range(900):
    x=random.uniform(-5.9,5.9);y=random.uniform(-4.7,4.7)
    if free(x,y,.1): r=random.choice([(.16,.08,.07),(.08,.16,.07),(.26,.2,.09),(.12,.12,.05)]); sm[k%3].append((x,y,r[2]/2,*r))
for q,m in zip(sm,('black','metal','plastic')): boxes('smd',q,M[m],B)
for x,y in [(-4.6,-.6),(-4.2,-.6),(-3.8,-.6),(.9,4.4),(1.2,4.4),(4.6,1.8),(4.6,1.4),(4.6,1.0),(-.2,-4.4),(.2,-4.4),(5.4,-1.2),(5.4,-1.6),(4.2,-3.0)]: cyl('cap',(x,y,.2),.13,.4,M['black'],B,24); cyl('capt',(x,y,.405),.11,.02,M['metal'],B,24)
boxes('vrm1',[(-3.6,2+i*.3-1.65,.45,.9,.2,.9) for i in range(12)]+[(-3.6,2,.1,.9,3.5,.2)],M['dmetal'],B,bev=.02)
boxes('vrm2',[(-1+i*.3-1.8,4.45,.4,.2,.6,.8) for i in range(13)]+[(-1,4.45,.1,3.8,.6,.2)],M['dmetal'],B,bev=.02)
boxes('io',[(-5.5,3.6,.55,1.1,1.1,1.1),(-5.5,2.4,.4,1.1,.9,.8),(-5.5,1.35,.5,1.1,.8,1)],M['metal'],B,bev=.03); boxes('iop',[(-5.5,2.4,.82,.9,.7,.04),(-5.5,3.6,1.12,.9,.9,.04)],M['black'],B)
box('chipset',(-3.2,-4.1,.2),(2.1,1.0,.4),M['dmetal'],B,.06); boxes('chipl',[(-3.2,-4.1+d,.405,1.7,.04,.01) for d in(-.3,-.15,0,.15,.3)],M['trace'],B)
box('atx',(5.6,.4,.35),(.6,2.6,.7),M['plastic'],B); 
for i in range(4): box('slot',(1.6+i*.4,1.6,.12),(.2,5.1,.24),M['black'],B,.03)
box('pcie',(-2.3,-2.6,.12),(6.0,.3,.24),M['black'],B,.03); box('m2',(1.35,-1.9,.1),(.25,.9,.2),M['black'],B,.02)
box('socket',CPU+V((0,0,.06)),(2.5,2.5,.12),M['plastic'],B,.05)
# CPU
R={}
R['cpu']=e=empty('CPU',CPU+V((0,0,.12))); box('sub',(0,0,.06),(2.0,2.0,.12),M['green'],e,.02); box('lid',(0,0,.2),(1.56,1.56,.18),M['metal'],e,.06); txt('CPU',(0,.12,.295),.42,M['ink'],e); txt('the thinker',(0,-.3,.295),.15,M['ink'],e,font=FS)
# RAM
for i,x in enumerate((2.0,2.8)):
    R[f'ram{i}']=e=empty(f'RAM{i}',(x,1.6,.2)); box('st',(0,0,.62),(.07,4.9,1.15),M['green'],e,.01); box('sp',(0,0,.72),(.17,4.7,.82),M['ram'],e,.04); boxes('pins',[(0,-2.3+j*.11,.06,.08,.07,.14) for j in range(42) if j!=20],M['gold'],e); boxes('lt',[(0,0,1.22,.1,4.7,.05)],M['cy'],e,bev=.01)
    txt('MEMORY',(.09,0,.74),.42,M['lab'],e,rot=(math.pi/2,0,math.pi/2)); txt('MEMORY',(-.09,0,.74),.42,M['lab'],e,rot=(math.pi/2,0,-math.pi/2))
# GPU
R['gpu']=e=empty('GPU',GPU+V((0,0,.2))); box('gp',(0,.1,1.2),(6.6,.1,2.1),M['green'],e,.01); box('shroud',(0,-.25,1.3),(6.7,.6,2.2),M['plastic'],e,.12); boxes('gg',[(-2.6+j*.13,.1,.06,.09,.11,.16) for j in range(40)],M['gold'],e); box('brk',(-3.42,-.1,1.2),(.06,1.0,2.5),M['metal'],e,.01); boxes('gl',[(0,-.2,2.42,5.6,.1,.05)],M['cy'],e)
FANS=[]
def fan(name,loc,r,parent,rot,blades=9):
    cyl('fr',loc,r*1.06,.05,M['black'],parent,rot=rot); g=empty(name,loc,parent); g.rotation_euler=rot; hh=empty('spin',(0,0,0),g); cyl('hub',(0,0,.08),r*.28,.14,M['dmetal'],hh)
    v=[];f=[]
    for b in range(blades):
        a=2*math.pi*b/blades; n=len(v)
        for rr,da,z in((.25,-.16,.04),(.25,.16,.13),(.96,.30,.13),(.96,-.06,.03)): v.append((r*rr*math.cos(a+da),r*rr*math.sin(a+da),z))
        f.append((n,n+1,n+2,n+3))
    o=add('bl',mesh('bl',v,f),hh); o.data.materials.append(M['ram']); md=o.modifiers.new('s','SOLIDIFY'); md.thickness=.02; ring('rr',(0,0,.06),r*1.02,.03,M['dmetal'],g); FANS.append(hh); return hh
for x in(-1.65,1.65): fan('gfan',(x,-.56,1.3),.92,e,(math.pi/2,0,0))
# cooler
R['cool']=e=empty('COOLER',CPU+V((0,0,.42))); box('cb',(0,0,.12),(1.5,1.5,.22),M['metal'],e,.04); boxes('fins',[(0,.1,.45+i*.11,2.3,1.5,.035) for i in range(20)],M['metal'],e); 
for x in(-.7,-.25,.25,.7): cyl('hp',(x,.1,1.4),.07,2.7,M['gold'],e,16)
fan('cfan',(0,-.75,1.5),1.08,e,(math.pi/2,0,0))
# SSD / BIOS / buzzer
R['ssd']=e=empty('SSD',SSD+V((0,0,.2))); box('s',(0,0,0),(3.3,.82,.08),M['green'],e,.01); boxes('sc',[(-.9,0,.09,.8,.62,.1),(.1,0,.09,.8,.62,.1),(1.1,0,.09,.7,.62,.1)],M['black'],e,bev=.02); box('sl',(0.05,0,.15),(2.7,.5,.01),M['lab'],e,0); txt('SSD',(0.05,0,.158),.34,M['ink'],e)
R['bios']=e=empty('BIOS',BIOS+V((0,0,.05))); box('b',(0,0,.13),(.8,.62,.2),M['black'],e,.03); boxes('bl',[(sx*.47,-.22+j*.147,.05,.18,.06,.05) for sx in(-1,1) for j in range(4)],M['metal'],e); txt('BIOS',(0,0,.236),.23,M['white'],e); cyl('d',(-.31,.22,.235),.03,.01,M['grey'],e,16)
cyl('buz',BUZ+V((0,0,.25)),.42,.5,M['black'],B,bev=.04); cyl('buzh',BUZ+V((0,0,.505)),.1,.02,M['dmetal'],B)
# check lights
LN=['CPU','DRAM','VGA','BOOT']; LM=[]; box('ledbase',LED+V((0,0,.02)),(2.15,.95,.05),M['black'],B,.02)
for i,n in enumerate(LN):
    m=mat('led_'+n,(.05,.05,.055),.3,0,0,RD); LM.append(m); box('led'+n,LED+V((-.78+i*.52,.16,.1)),(.24,.18,.13),m,B,.025)
def ledc(i,t,col,st):
    s=LM[i].node_tree.nodes['P']; keysock(LM[i].node_tree,s.inputs['Emission Color'],t,(*col,1),'CONSTANT'); keysock(LM[i].node_tree,s.inputs['Emission Strength'],t,st,'CONSTANT')
# PSU
e=empty('PSU',PSU); box('pb',(0,0,1.7),(4.6,4.2,3.4),M['dmetal'],e,.12); box('plab',(0,-2.11,.75),(3.6,.02,.9),M['black'],e,0); txt('POWER SUPPLY',(0,-2.13,.75),.38,M['lab'],e,rot=(math.pi/2,0,0)); fan('pfan',(0,-2.12,2.25),.85,e,(math.pi/2,0,0)); boxes('pl',[(0,-2.12,.12,3.6,.03,.04)],M['cy'],e)
PC=[(9.8,-.2,.8),(8.6,-.2,.5),(7.4,.2,.5),(6.4,.4,.95),(5.7,.4,.75)]
for k in(-1,0,1): tube('cable',[(x,y+k*.22,z) for x,y,z in PC],.1,M['plastic'])
WC=[(14.35,-.8,.5),(15.6,-2.6,-.3),(16,-5,-.35),(19,-6,-.35),(28,-5,-.35),(34,-4,-.35)]; tube('wall',WC,.14,M['black'])
# monitor
def monitor(name,loc,s,stand=True):
    e=empty(name,loc); e.scale=(s,)*3; box('bz',(0,.12,0),(12.4,.35,7.2),M['plastic'],e,.1); box('sc',(0,-.07,.05),(12.0,.03,6.75),M['screen'],e,0)
    if stand: box('neck',(0,.6,-4.2),(1.2,.4,2.6),M['dmetal'],e,.08); box('foot',(0,.4,-5.12),(4.6,2.4,.16),M['dmetal'],e,.08)
    return e
MO=monitor('MONITOR',MON,1)
X90=(math.pi/2,0,0)
def logo(parent,t0,t1,bt=1.5):
    g=empty('logo',(0,-.1,.0),parent); m=emat('logo',CY,1); m2=emat('logot',WH,1); ring('hx',(0,0,.75),1.35,.13,m,g,6,X90); ring('hx2',(0,0,.75),.62,.1,m,g,6,X90); txt('HELLO',(0,0,-1.65),.95,m2,g,rot=X90)
    for q in(m,m2): ekey(q,max(0,t0-.01),0); ekey(q,t0+bt*.35,2.4 if q is m else 1.4); ekey(q,t0+bt,1.5 if q is m else 1)
    hide(g,t0,t1); return g
def desktop(parent,t0,t1):
    g=empty('desk',(0,-.12,.05),parent); m=emat('dsk',hexc('1667C7'),.8); m.node_tree.nodes['E'].inputs[0].default_value=(*hexc('155FB8'),1); box('w',(0,0,0),(12,.01,6.75),m,g,0)
    m3=emat('dsk2',hexc('49A6FF'),1.0); 
    for i in range(4): ring('arc',(3.0,-.02,.35),.6+i*.6,.07,m3,g,64,X90)
    box('bar',(0,-.05,-3.12),(12,.01,.5),M['plate'],g,0)
    for i,cn in enumerate(('cy','gr','am','vi','white')): box('ic',(-1+i*.5,-.07,-3.12),(.3,.01,.3),M[cn],g,0); 
    for i,cn in enumerate(('am','cy','gr')): box('ic2',(-5.2,-.04,2.5-i*1.1),(.6,.01,.6),M[cn],g,0)
    txt('Good morning!',(-2.6,-.07,.4),.8,M['white'],g,rot=X90); hide(g,t0,t1); return g
HC=[(-5.75,-2.7,1.3),(-7.2,-2.0,.6),(-8,2,-.3),(-7,7,-.3),(-5,9.9,.1),(-3.4,10.55,.9)]; tube('hdmi',HC,.1,M['plastic']); PLUG=box('plug',(-3.4,10.6,1.05),(.55,.3,.75),M['gold'],None,.04); box('pbody',(0,0,-.5),(.66,.4,.6),M['plastic'],PLUG,.05)
# keyboard + mouse
e=empty('KEYB',KB); box('kb',(0,0,-.28),(8,2.9,.34),M['plastic'],e,.1); boxes('keys',[(-3.6+i*.52,-.95+j*.5,.0,.42,.4,.22) for j in range(1,5) for i in range(15)]+[(-3.4,-.95,0,.8,.4,.22),(0,-.95,0,3.4,.4,.22),(3.1,-.95,0,1.4,.4,.22)],M['dmetal'],e,bev=.04); boxes('kl',[(0,0,-.12,7.8,2.7,.02)],M['cy'],e)
e=empty('MOUSE',MOU); o=cyl('ms',(0,0,-.15),.62,.5,M['plastic'],e,bev=.18); o.scale=(1,1.6,1); boxes('mw',[(0,.5,.13,.12,.4,.08)],M['cy'],e)
# power button
e=empty('BUTTON',BTN); cyl('ped',(0,0,-.05),2.1,.9,M['plastic'],e,96,bev=.1); cyl('ped2',(0,0,.45),1.75,.2,M['dmetal'],e,96,bev=.05); BR=mat('btn_ring',(.05,.05,.06),.3,0,.5,RD); ring('brg',(0,0,.58),1.36,.1,BR,e,96); CAP=cyl('cap',(0,0,.66),1.2,.36,M['metal'],e,96,bev=.08)
BI=emat('btn_icon',WH,1); CAPI=empty('ci',(0,0,.19),CAP); 
v=[];f=[];N=48
for i in range(N+1):
    a=math.radians(90+38+(284)*i/N)
    for rr in(.46,.6): v.append((rr*math.cos(a),rr*math.sin(a),0))
for i in range(N): f.append((2*i,2*i+1,2*i+3,2*i+2))
o=add('pi',mesh('pi',v,f),CAPI); o.data.materials.append(M['white']); boxes('pi2',[(0,.46,0,.14,.5,.01)],M['white'],CAPI)
def press(t,on=CY):
    key(CAP,'location',t,(0,0,.66),'QUAD'); key(CAP,'location',t+.12,(0,0,.5),'CONSTANT'); key(CAP,'location',t+.22,(0,0,.5),'BACK','EASE_OUT'); key(CAP,'location',t+.6,(0,0,.66),'CONSTANT')
    s=BR.node_tree; keysock(s,s.nodes['P'].inputs['Emission Color'],t+.12,(*on,1),'CONSTANT'); ekey(BR,t+.1,.5); ekey(BR,t+.22,9); ekey(BR,t+1.1,3)
    for j in range(3):
        m=emat('wave',CY,2); w=ring('wave',BTN+V((0,0,.2)),1.6,.018,m); a=t+.14+j*.16; hide(w,a,a+1.1); key(w,'scale',a,(1,1,1),'QUAD','EASE_OUT'); key(w,'scale',a+1.1,(5,5,1),'CONSTANT'); ekey(m,a,2.4,'LINEAR'); ekey(m,a+1.05,0)
def ringoff(t): s=BR.node_tree; ekey(BR,t-.2,3); ekey(BR,t,.5); keysock(s,s.nodes['P'].inputs['Emission Color'],t,(*RD,1),'CONSTANT')
# ---------- reusable actions
def flow(pts,t0,t1,n,trip,m=None,r=.1,mk=None):
    P=smooth(pts,6); D=[0]
    for a,b in zip(P,P[1:]): D.append(D[-1]+(b-a).length)
    for i in range(n):
        a=t0+(t1-t0-trip)*i/max(1,n-1)
        o=mk() if mk else cyl('fl',(0,0,0),r,r*1.2,m or M['cyg'],n=12,bev=r*.3)
        for q,d in zip(P,D): key(o,'location',a+trip*d/D[-1],q,'LINEAR')
        hide(o,a,a+trip)
def frame(o_loc,w,h,t0,t1,m='cyg',z=.06):
    g=empty('hl',V(o_loc)+V((0,0,z))); b=.07; boxes('f',[(0,h/2,0,w+b,b,.05),(0,-h/2,0,w+b,b,.05),(w/2,0,0,b,h,.05),(-w/2,0,0,b,h,.05)],M[m],g); pop(g,t0,t1); return g
HL=dict(cpu=(CPU,2.9,2.9),ram=(RAM+V((0,0,0)),1.75,5.5),gpu=(GPU,7.1,1.5),ssd=(SSD,3.7,1.15),bios=(BIOS,1.35,1.05),psu=(PSU+V((0,0,-.45)),5.1,4.7))
def hl(n,t0,t1,m='cyg'): return frame(HL[n][0],HL[n][1],HL[n][2],t0,t1,m)
def rise(n,t0,t1,dz=.9):
    for o in([R['ram0'],R['ram1']] if n=='ram' else [R[n]]):
        h=HOME[o.name]; move(o,t0,h+V((0,0,dz)),.8,frm=h); move(o,t1,h,.7,frm=h+V((0,0,dz)))
HOME={o.name:o.location.copy() for o in R.values()}
def card(t0,t1,loc,w,h,tilt=0):
    g=empty('card',loc); g.rotation_euler=(math.pi/2+tilt,0,0); rrect('c',w,h,.18,M['plate'],g); rrect('ce',w+.1,h+.1,.2,M['cy'],g,(0,0,-.02)); return g
# fans: spin only when powered
def spin(t0,t1,rate=9):
    for h in FANS: SP.setdefault(h.name,(h,[]))[1].append((t0,t1,rate))
SP={}
# ========== 1 HOOK
EX=dict(cpu=2.1,ram0=3.2,ram1=3.8,gpu=2.6,cool=5.2,ssd=1.8,bios=1.5); AWAY=V((0,2,26))
for n,dz in EX.items():
    o=R[n]; h=HOME[o.name]; up=h+V((0,0,dz)); key(o,'location',0,h,'CONSTANT'); key(o,'location',.9,h,'BACK','EASE_OUT'); key(o,'location',2.2,up,'SINE'); key(o,'location',L(1,'If it fails',-.75),up+V((0,0,.3)),'CUBIC'); key(o,'location',L(1,'If it fails',.1),h,'CONSTANT')
press(.3)
h=hud(0,0,0,.185); txt('Your PC takes a',(0,.026,.001),.04,M['white'],h); a=txt('SECRET EXAM',(0,-.026,.001),.062,M['am'],h); rrect('p',dims(a)+.07,.14,.016,M['plate'],h); pop(h,0,L(1,'If it fails',-.7))
logo(MO,L(1,'If it passes',-.1),L(1,'and you never',-.2) if False else L(1,'If it passes',1.4)); desktop(MO,L(1,'If it passes',1.4),L(1,'Today',.9))
label('Exam failed','black screen',MON+V((0,-.4,0)),L(1,'If it fails',.6),L(1,'If it passes',-.3),'rd',.045)
for i in range(4): ledc(i,0,RD,0)
ledc(1,L(1,'And remember',.2),RD,14)
label('Remember this light',None,LED+V((-.1,.5,1.0)),L(1,'And remember',1.3),S(2,-.6),'rd')
ledc(1,S(2,.8),RD,0)
key(R['cool'],'location',S(2,.2),HOME['COOLER'],'CUBIC','EASE_IN'); key(R['cool'],'location',S(2,1.6),HOME['COOLER']+AWAY,'CONSTANT')
# ========== 2 WHAT IS POST
for i,(c_,w_,fr,d_) in enumerate(zip('POST',('Power','On','Self','Test'),('Power-On Self','Power-On Self','Power-On Self','Power-On Self'),(0,.35,.7,1.05))):
    g=empty('L'+c_,(-4.8+i*3.2,5.5,4.9)); txt(c_,(0,0,0),3.1,M['white'],g,ex=.22,rot=X90); t=L(2,'The exam is called',.9)+i*.16
    key(g,'location',t,(-4.8+i*3.2,5.5,12),'BOUNCE','EASE_OUT'); key(g,'location',t+.9,(-4.8+i*3.2,5.5,4.9),'CONSTANT'); hide(g,t,L(2,'No teacher',-.1)); key(g,'scale',L(2,'No teacher',-.4),(1,1,1)); key(g,'scale',L(2,'No teacher',-.1),(EPS,)*3)
    w=txt(w_,(-4.8+i*3.2,5.2,2.95),.92,M['cy'],rot=X90); pop(w,L(2,'Power-On Self',.1+d_),L(2,'No teacher',-.35))
label('It runs the moment you switch on',None,(0,2.5,-2.5),L(2,'because it runs',1.0),L(2,'because the computer',-.1),'am'); label('The computer checks itself',None,(0,2.5,-2.5),L(2,'because the computer',.8),L(2,'No teacher',-.3),'am')
for i,(tx,fr) in enumerate((('No teacher','No teacher'),('No internet','No internet'),('Not even Windows','Not even'))):
    g=card(0,0,(-4.6+i*4.6,4.4,4.4),4.3,2.3); txt(tx,(0,-.5,.03),.5,M['white'],g); mark('no',g,(0,.42,.03),.36,L(2,fr,.25),None); pop(g,L(2,fr,-.05),L(2,'Think of',-.5))
for j in range(3):
    z_=txt('z',(1.6+j*.9,10.8,4+j*.95+1.4),1.0+j*.35,M['grey'],rot=X90); pop(z_,L(2,'still asleep',.1+j*.25),L(2,'Think of',-.3))
lines([('Processor',0,[('ok',L(2,'Present',.1,0),None)]),('Memory',0,[('ok',L(2,'Present',.1,1),L(2,'If one',.5)),('no',L(2,'If one',.9),L(2,'That is POST',-.2)),('ok',L(2,'That is POST',.2),None)]),('Graphics',0,[('ok',L(2,'Present',.1,2),None)])],S(3,-.4),.15,.21,('ATTENDANCE',L(2,'Before the lesson',.2)))
hl('cpu',L(2,'Present',0,0),L(2,'Memory?',.2),'grg'); hl('ram',L(2,'Present',0,1),L(2,'Graphics?',.2),'grg'); hl('gpu',L(2,'Present',0,2),L(2,'If one',0),'grg'); hl('ram',L(2,'If one',.9),L(2,'That is POST',.3),'rdg')
label('POST = roll call','for computer parts',(-1,1,3.6),L(2,'That is POST',.1),S(3,.1))
# ========== 3 MEET THE CLASS
label('Motherboard','the school building',(0,0.2,1.9),L(3,'big board',.6),L(3,'This is the processor',-.3))
frame((0,0,0),12.5,10.1,L(3,'big board',.4),L(3,'This is the processor',-.3),z=-.05)
for n,fr,nx,m_,s_,o_ in(('cpu','This is the processor','metal box','Processor (CPU)','does the thinking',(0,.6,2.3)),('ram','These sticks','graphics card','Memory (RAM)',"the desk for today's work",(0,.4,3.1)),('gpu','graphics card','This is the SSD','Graphics card','draws the picture',(0,0,4.1)),('ssd','This is the SSD','tiny chip','SSD','the cupboard for your files',(0,.3,1.9)),('bios','tiny chip',None,'BIOS chip','the examiner',(0,.2,1.45))):
    a=L(3,fr); b=(L(3,nx) if nx else S(4))-.5; rise(n,a+.1,b-.1,.9 if n!='bios' else .4); hl(n,a+.1,b); label(m_,s_,HL[n][0]+V(o_),a+.6,b if n!='bios' else L(3,'On newer',-.1))
hl('psu',L(3,'metal box'),L(3,'These sticks',-.5)); label('Power supply','the canteen: it feeds everyone',PSU+V((0,0,4.5)),L(3,'metal box',.6),L(3,'These sticks',-.5))
label('Also called UEFI','on newer computers',BIOS+V((0,.2,1.45)),L(3,'On newer',.3),S(4,-.5))
# ========== 4 POWER
flow(list(reversed(WC)),L(4,'takes electricity',.2),L(4,'Power good',0),22,1.4,M['amg'],.16)
pn=card(0,0,PSU+V((0,.6,6.0)),6.4,4.6); pop(pn,L(4,'Twelve',-.5),L(4,'Only now',-.1)); label('Wall electricity','goes in',PSU+V((3.4,-2,1.8)),L(4,'takes electricity',.6),L(4,'Twelve',-.6),'am')
TP=L(4,'When they are steady'); TC=L(4,'still climbing')
for i,(vt,fr) in enumerate((('12 V','Twelve'),('5 V','Five volts'),('3.3 V','Three point'))):
    g=empty('bar',(-2+i*2,0,.03),pn); rrect('bg',.9,2.9,.15,M['plate2'],g,(0,.35,0)); txt(vt,(0,-1.65,.02),.5,M['white'],g); t=L(4,fr); fm=emat('fill',AM,1.0); fl=empty('fl',(0,-1.05,.02),g); boxes('f',[(0,1.2,0,.66,2.4,.02)],fm,fl); pop(g,t-.05)
    pts=[(t+.1,.02),(t+.7,.35),(TC-1,.3+.05*i),(TC,.45)]+[(TC+.3+k*.35,(.78+.2*(-1)**(k+i)*max(0,1-k/9))) for k in range(int((TP-TC)/.35)+1)]+[(TP+.2,.82),(TP+.9,.82)]
    for a,b in sorted(pts): key(fl,'scale',a,(1,b,1))
    keysock(fm.node_tree,fm.node_tree.nodes['E'].inputs[0],0,(*AM,1),'CONSTANT'); keysock(fm.node_tree,fm.node_tree.nodes['E'].inputs[0],TP+.5,(*GR,1),'CONSTANT')
tl=boxes('tgt',[(0,.92,.06,6.0,.05,.02)],M['gr'],pn); pop(tl,L(4,'Too low',-.5))
for tx,yy,fr in(('TOO LOW',-.75,'Too low'),('TOO HIGH',1.62,'Too high')): q=empty('tg',(0,yy,.09),pn); txt(tx,(0,0,.01),.42,M['white'],q); rrect('tp',2.9,.62,.12,M['rd'],q); pop(q,L(4,fr),L(4,fr,2.0))
label('Wait...',None,PSU+V((-5.4,0,5.2)),L(4,'So everyone waits',0),TP+.6,'am',.034,(-.33,.03))
label('POWER GOOD',None,PSU+V((-5.4,0,5.2)),L(4,'Power good',0),L(4,'Only now',.2),'gr',.05,(0,.11))
flow(PC+[(4.4,.2,.12),(3.6,-1.2,.12),(1,-1.2,.12),(-.6,.2,.15),tuple(CPU+V((0,0,.3)))],L(4,'one signal',.2),L(4,'Only now',1.4),12,1.6,M['grg'],.12); hl('cpu',L(4,'Only now',.8),S(5,1.2),'grg')
spin(.4,L(1,'Today',3)); spin(L(4,'Power good'),S(9,0))
# ========== 5 PROCESSOR
label('Awake!','but it knows almost nothing',CPU+V((0,.5,2.1)),L(5,'When the processor',.5),L(5,'It does not know',-.2))
label('Keyboard?',None,CPU+V((-1.7,.3,1.9)),L(5,'It does not know',.3),L(5,'just one thing',-.1),'rd'); label('Windows?',None,CPU+V((1.9,.3,1.9)),L(5,'never heard',.3),L(5,'just one thing',-.1),'rd')
hl('cpu',S(5,1.2),L(5,'tiny examiner',-.2))
BP=[tuple(BIOS+V((0,0,.25))),(1.32,-3.2,.3),(1.32,-1.9,.5),(1.32,-.6,.3),(.2,-.1,.3),(-1,.4,.3),tuple(CPU+V((0,0,.42)))]
tb=tube('bus',[(x,y,z-.1) for x,y,z in BP],.045,M['cyg']); hide(tb,L(5,'just one thing',.6),S(6,-.6)); flow(list(reversed(BP)),L(5,'just one thing',.8),L(5,'tiny examiner',.4),5,1.6)
hl('bios',L(5,'just one thing',1.2),S(6,-.6)); label('First instruction','is stored here',BIOS+V((0,.3,1.6)),L(5,'tiny examiner',.7),L(5,'On many newer',-.1))
label('Security check','Is the program genuine?',BIOS+V((0,.3,1.6)),L(5,'On many newer',.8),L(5,'Good.',-.15),'am'); label('Genuine',None,BIOS+V((0,.3,1.6)),L(5,'Good.',.05),L(5,'The instructions flow',-.2),'gr')
def ib():
    return box('ins',(0,0,0),(.3,.3,.3),M['cubeb'],None,.04)
flow(BP,L(5,'The instructions flow',0),S(6,.2),16,1.7,mk=ib)
label('Instructions',None,(1.4,-1.6,1.4),L(5,'The instructions flow',1.2),S(6,-.5))
# ========== 6 MEMORY
label('How big?',None,(1.1,1.6,2.5),L(6,'how big',1.6),L(6,'game of catch',-.2)); label('How fast?',None,(3.9,1.6,2.5),L(6,'how big',2.6),L(6,'game of catch',-.2)); hl('ram',S(6,1.6),L(6,'game of catch',0))
def bit(d,m): 
    g=empty('bit'); box('bb',(0,0,0),(.78,.78,.78),m,g,.1); txt(d,(0,-.395,0),.62,M['white'],g,rot=X90); txt(d,(0,0,.395),.62,M['white'],g); return g
CF_=CPU+V((.3,-.2,1.0)); RF=RAM+V((0,-.2,1.7)); th=L(6,'One, zero',0,0); bk=L(6,'One, zero',0,1)
for i,d in enumerate('1010'):
    a=th+i*.45; row=V((-.35+i*1.0,1.2,3.3)); g=bit(d,M['cubeb']); t_in=L(6,'It throws',.3)+i*.2; st=V((-2.6+i*.95,1.2,2.3))
    hide(g,t_in,bk+i*.45+.05); key(g,'scale',t_in,(EPS,)*3,'BACK','EASE_OUT'); key(g,'scale',t_in+.4,(1,1,1),'CONSTANT'); key(g,'location',t_in,st,'CONSTANT')
    key(g,'location',a,st,'LINEAR')
    for k in range(1,9): u=k/8; key(g,'location',a+.75*u,st.lerp(RF,u)+V((0,0,4*1.5*u*(1-u))),'LINEAR')
    key(g,'scale',a+.55,(1,1,1)); key(g,'scale',a+.8,(.02,)*3)
    g=bit(d,M['cubeg']); a=bk+i*.45; en=V((-2.6+i*.95,1.2,2.3)); hide(g,a,L(6,'adjusts its timing',-.2))
    key(g,'scale',a,(.05,)*3); key(g,'scale',a+.3,(1,1,1),'CONSTANT')
    for k in range(9): u=k/8; key(g,'location',a+.75*u,RF.lerp(en,u)+V((0,0,4*1.5*u*(1-u))),'LINEAR')
    if i==2: key(g,'scale',L(6,'even one number',1.2),(1,1,1)); key(g,'scale',L(6,'even one number',1.5),(EPS,)*3)
    key(g,'scale',L(6,'adjusts its timing',-.5),(1,1,1) if i!=2 else (EPS,)*3); key(g,'scale',L(6,'adjusts its timing',-.2),(EPS,)*3)
g=bit('?',M['cuber']); g.location=(-2.6+1.9,1.2,2.3); pop(g,L(6,'even one number',1.4),L(6,'adjusts its timing',-.4))
label('Match!',None,(-1.2,1.2,3.7),L(6,'A match',0),L(6,'Why bother',0),'gr',.045); label('One wrong number','a game can crash',(-1.0,1.2,4.0),L(6,'even one number',1.8),L(6,'adjusts its timing',-.4),'rd')
tm=card(0,0,(1.1,2.6,3.2),6.6,2.2); txt('TIMING',(0,.62,.03),.42,M['cy'],tm); rrect('tr',5.8,.5,.2,M['plate2'],tm,(0,-.3,.02)); rrect('ok',1.0,.5,.1,M['gr'],tm,(0,-.3,.03)); kn=boxes('kn',[(0,0,0,.16,.85,.04)],M['white'],tm,(0,-.3,.06)); t0=L(6,'adjusts its timing',.5); pop(tm,L(6,'adjusts its timing',.1),L(6,'With brand new',-.3))
for k in range(13): key(kn,'location',t0+k*.55,(2.6*(-1)**k*max(0,1-k/9),-.3,.06))
label('Memory training',None,(1.1,2.2,.9),L(6,'called memory training',.5),L(6,'With brand new',-.3))
pb=card(0,0,(0,6.5,4.6),8.2,2.9); txt('First time? This can take minutes',(0,.75,.03),.42,M['white'],pb); rrect('b0',7,.5,.2,M['plate2'],pb,(0,-.2,.02)); fi=empty('fi',(-3.4,-.2,.04),pb); boxes('b1',[(3.4,0,0,6.8,.34,.02)],M['am'],fi); a=L(6,'With brand new',.6)
for tt,x in((a,.02),(a+2.4,.22),(a+5,.4),(a+9,.62)): key(fi,'scale',tt,(x,1,1))
txt('The black screen is normal',(0,-.95,.03),.34,M['grey'],pb,font=FS); pop(pb,a-.3,S(7,-.5)); label("Don't pull the plug!",None,(0,5.8,2.2),L(6,'Do not pull',0),S(7,-.4),'rd',.045)
# ========== 7 GRAPHICS
label('Still black',None,MON+V((0,-.4,0)),L(7,'Until now',.6),L(7,'finds the graphics',-.2),'grey'); hl('gpu',L(7,'finds the graphics',.3),L(7,'signal down',.4)); label('Graphics card','wakes up',GPU+V((0,0,3.5)),L(7,'finds the graphics',.9),L(7,'own small program',-.1)); label('Its own small program',None,GPU+V((0,0,3.5)),L(7,'own small program',.2),L(7,'signal down',-.2),'vi')
flow(HC,L(7,'signal down',.1),L(7,'The logo',.3),14,1.5,r=.17)
label('First light!',None,MON+V((-4.2,-.5,-2.3)),L(7,'hardest questions',.2),L(7,'One tip',-.2),'gr')
t=L(7,'cable is loose',-1.0) if False else L(7,'Sometimes',0); tp=L(7,'check the cable',-.1)
key(PLUG,'location',0,(-3.4,10.6,1.05),'CONSTANT'); key(PLUG,'location',tp+.6,(-3.4,10.6,1.05)); key(PLUG,'location',tp+1.0,(-3.4,10.35,.45)); key(PLUG,'location',t+1.2,(-3.4,10.35,.45)); key(PLUG,'location',t+1.9,(-3.4,10.6,1.05),'CONSTANT')
logo(MO,L(7,'The logo',-.15),tp+.95,1.2); logo(MO,t+1.9,L(8,'POST is finished',.9),.8); label('Check the cable first',None,(-3.4,9.6,3.0),tp+1.3,S(8,.7),'am')
# ========== 8 DEVICES
label('Keyboard','present',KB+V((0,0,1.5)),L(8,'Keyboard?',.1),L(8,'Drives?',-.4),'gr'); label('Mouse','present',MOU+V((0,0,1.5)),L(8,'Mouse?',.1),L(8,'Drives?',-.4),'gr')
frame(KB+V((0,0,-.4)),8.4,3.3,L(8,'Present',0,0),L(8,'Drives?',-.3),'grg'); frame(MOU+V((0,0,-.4)),1.9,2.6,L(8,'Present',0,1),L(8,'Drives?',-.3),'grg')
hl('ssd',L(8,'Drives?',.2),L(8,'Found it',1.2),'grg'); label('Drive','present',SSD+V((0,.3,1.6)),L(8,'Drives?',.3),L(8,'Now the examiner',.2),'gr')
label('Looking for Windows...',None,SSD+V((0,.3,1.7)),L(8,'Now the examiner',.6),L(8,'Found it',-.1),'am'); label('Found it!',None,SSD+V((0,.3,1.7)),L(8,'Found it',0),L(8,'report card',-.5),'gr',.045)
rc=empty('report',(0,5.2,4.4)); rc.rotation_euler=X90; rrect('p',6.6,6.4,.25,M['cardface'],rc); rrect('p2',6.8,6.6,.28,M['cy'],rc,(0,0,-.03)); txt('REPORT CARD',(0,2.55,.03),.58,M['ink'],rc); boxes('ln',[(0,2.05,.02,5.8,.05,.01)],M['ink'],rc); t=L(8,'report card',-.2); pop(rc,t,L(8,'POST is finished',-.2)); GI=emat('gink',hexc('0E9F6E'),1)
for j,w_ in enumerate(('Power','Processor','Memory','Graphics','Devices')): txt(w_,(-2.6,1.45-j*.78,.03),.48,M['ink'],rc,'LEFT',font=FS); k=mark('ok',rc,(2.3,1.45-j*.78,.03),.28,t+.5+j*.28)
for q in rc.children_recursive:
    if q.name.startswith('b') and q.type=='MESH' and q.data.materials[0]==M['gr']: q.data.materials[0]=GI
st=txt('PASSED',(.2,-2.55,.05),.8,GI,rc); st.rotation_euler=(0,0,.1); pop(st,t+2.2)
label('No keyboard?','just a warning',(-5.7,4.6,4.9),L(8,'missing keyboard',.2),L(8,'All five',.2),'am',.025,(-.375,.05)); label('No memory?','the exam stops',(5.7,4.6,4.9),L(8,'missing memory',.2),L(8,'All five',.2),'rd',.025,(.375,.05))
label('Just a few seconds',None,(5.7,4.6,4.9),L(8,'All five',.8),L(8,'POST is finished',-.3),'cy',.022,(.375,.05))
desktop(MO,L(8,'POST is finished',.9),S(9,1.0))
# ========== 9 FAILURE
key(R['cool'],'location',S(9,-.3),HOME['COOLER']+AWAY,'CUBIC','EASE_OUT'); key(R['cool'],'location',S(9,1.1),HOME['COOLER'],'CONSTANT')
ringoff(S(9,1)); o=R['ram1']; hm=HOME['RAM1']; out=hm+V((1.0,-1.2,3.2)); t=L(9,'We take out',0)
for nm in('ram0','ram1'):
    o=R[nm]; hm=HOME[o.name]; d_=0 if nm=='ram1' else .25; move(o,t+d_,hm+V((0,0,2.2)),.8,frm=hm); key(o,'location',t+d_+.8,hm+V((0,0,2.2)),'CUBIC'); key(o,'location',t+d_+1.7,hm+V((3.4,1.5,9)),'CONSTANT')
hl('ram',t+.5,L(9,'The fans spin',-.3),'rdg'); press(L(9,'We take out',2.75)); spin(L(9,'The fans spin',-.6),L(10,'Switch off',.3)); label('Fans spin, lights glow',None,(-1.2,1,4.6),L(9,'The fans spin',.4),L(9,'But the screen',-.2)); label('But no picture',None,MON+V((0,-.4,1.2)),L(9,'But the screen',.6),L(9,'How can a computer',0),'rd',.045)
qm=txt('?',(0,10.75,4.8),5,M['am'],rot=X90); pop(qm,L(9,'How can a computer',.2),L(9,'sound and light',-.1))
bt=[L(9,'sound and light',.9),L(9,'Some computers',.2)]+[L(9,'Some computers',1.0+k*.55) for k in range(3)]+[L(9,'The codes',.3+k*.9) for k in range(3)]; BEEPS=bt
for b in bt:
    for j in range(3): m=emat('snd',AM,2); w=ring('snd',BUZ+V((0,0,.6)),.45,.014,m); a=b+j*.12; hide(w,a,a+.9); key(w,'scale',a,(1,1,1),'QUAD','EASE_OUT'); key(w,'scale',a+.9,(3,3,3),'CONSTANT'); key(w,'location',a,BUZ+V((0,0,.6)),'LINEAR'); key(w,'location',a+.9,BUZ+V((0,0,2.2)),'CONSTANT'); ekey(m,a,2.5,'LINEAR'); ekey(m,a+.88,0)
label('Beep... beep... beep','the number is a code',BUZ+V((0,.3,2.3)),L(9,'Some computers',.6),L(9,'The codes',-.1),'am'); label('Different for each brand','check the manual',BUZ+V((0,.3,2.3)),L(9,'The codes',.4),L(9,'four tiny lights',-.5),'am')
for i in range(4): ledc(i,L(9,'four tiny lights',.9+i*.22),AM,5); ledc(i,L(9,'CPU.',-.15),RD,0)
for i,n in enumerate(LN):
    t=L(9,n+'.',0) if n!='CPU' else L(9,'CPU.',0); g=empty('lt',LED+V((-.78+i*.52,-.2,.06))); txt(n,(0,0,0),.155,M['white'],g); pop(g,t)
    ledc(i,t,AM,9); ledc(i,t+.75,RD,0)
ledc(1,L(9,'stays on',.2),RD,14); label('Stuck here',None,LED+V((-.26,.45,.95)),L(9,'stays on',.8),S(10,.3),'rd')
# ========== 10 THE FIX
label('DRAM = memory',None,LED+V((-.26,.4,.62)),L(10,'It says DRAM',.1),L(10,'That means memory',-.1),'rd',.042); hl('ram',L(10,'That means memory',.2),L(10,'push the memory',.4),'rdg')
lines([('Switch off',L(10,'Switch off',0),[('ok',L(10,'Switch off',.5),None)]),('Unplug the power',L(10,'Unplug',0),[('ok',L(10,'Unplug',.7),None)]),('First time? Ask an adult',L(10,'Ask an adult',0),[('ok',L(10,'Ask an adult',.9),None)]),('Push until it clicks',L(10,'push the memory',0),[('ok',L(10,'push the memory',2.0),None)])],L(10,'Press the button',-.2),-.475,.22,w=.43)
ringoff(L(10,'Switch off',.2)); ledc(1,L(10,'Switch off',.2),RD,0); CLICK=L(10,'push the memory',1.75)
for nm in('ram0','ram1'):
    o=R[nm]; hm=HOME[o.name]; d_=.15 if nm=='ram1' else 0; a=L(10,'So we know',0)+d_; key(o,'location',a,hm+V((0,0,9)),'CUBIC','EASE_OUT'); key(o,'location',a+1.3,hm+V((0,0,1.6)),'SINE'); key(o,'location',L(10,'push the memory',.2)+d_,hm+V((0,0,1.3)),'CUBIC','EASE_IN'); key(o,'location',CLICK-.15+d_,hm+V((0,0,.18)),'QUAD'); key(o,'location',CLICK+d_,hm,'CONSTANT')
label('Click!',None,RAM+V((0,0,2.6)),CLICK+.05,L(10,'Press the button',-.4),'gr',.05); hl('ram',CLICK,L(10,'Press the button',.2),'grg'); press(L(10,'Press the button',.45)); spin(L(10,'Press the button',.6),TOTAL)
for i,fr in enumerate(('CPU, passed','Memory, passed','Graphics, passed','Boot, passed')): ledc(i,L(10,fr,-.1),AM,9); ledc(i,L(10,fr,.55),GR,8)
logo(MO,L(10,'there is the logo',-.05),L(11,'No logo at all',-.5),1.2); label('You solved it!',None,MON+V((-4.2,-.5,-2.3)),L(10,'You just solved',.1),S(11,-.3),'gr',.042)
# ========== 11 TRICK + ENDING
E1=L(11,'quick check',-.9)
for x,fr,tl_,c_,ad,at in((-3.5,'No logo at all','No logo','rd','Check the parts','Check the parts'),(3.5,'You see the logo','Logo, but no Windows','gr','Check the drive or Windows','Check the drive')):
    g=empty('mm',(x,5,6.2)); q=empty('bk',(0,.45,-1.15),g); q.rotation_euler=X90; rrect('c',6.85,6.3,.2,M['plate'],q); rrect('ce',6.95,6.4,.22,M['dim'],q,(0,0,-.02)); m=monitor('mini',(0,0,0),.5,False); m.parent=g; bpy.context.view_layer.update(); hh=g
    if c_=='gr': q=empty('lg',(0,-.1,0),m); ring('h',(0,0,.5),1.6,.15,M['cy'],q,6,X90); txt('HELLO',(0,0,-2.1),1.1,M['white'],q,rot=X90)
    txt(tl_,(0,-.1,-2.4),.56,M[c_],g,rot=X90); pop(g,L(11,fr,-.2) if c_=='rd' else L(11,fr,-.1),E1)
    a=txt(ad,(x,4.9,3.05),.46,M['white'],rot=X90,font=FS); pop(a,L(11,at,0),E1)
label('A quick check','not a full health test',RAM+V((-.4,0,3.2)),L(11,'quick check',.8),L(11,'A weak part',.2),'am'); hl('ram',L(11,'A weak part',.2),L(11,'Power.',-.5),'amg'); label('A weak part can still pass',None,RAM+V((-.4,0,3.2)),L(11,'A weak part',.5),L(11,'Power.',-.4),'am')
for i,w_ in enumerate(('Power','Processor','Memory','Graphics','Devices')):
    g=card(0,0,(-5.4+i*2.7,4.4,4.6),2.5,2.4); txt(str(i+1),(0,.45,.03),1.0,M['cy'],g); txt(w_,(0,-.65,.03),.39,M['white'],g); pop(g,L(11,w_+'.',-.1),L(11,'every time you press',.2))
h=hud(0,0,0,.185); txt("Send this to a friend whose PC won't start",(0,0,.001),.036,M['white'],h); rrect('p',.72,.085,.016,M['plate'],h); pop(h,L(11,'So send this',.3),L(11,'It may not be dead',-.2))
h=hud(0,0,0,.185); txt('Not dead. Just stuck',(0,.026,.001),.04,M['white'],h); a=txt('on ONE QUESTION',(0,-.024,.001),.056,M['am'],h); rrect('p',dims(a)+.07,.14,.016,M['plate'],h); pop(h,L(11,'It may just',.0))
# ---------- captions (burned in, readable with the sound off)
for a,b,tx in json.load(open(os.path.join(HERE,'captions.json'),encoding='utf8')):
    h=hud(0,0,0,-.238); o=txt(tx,(0,0,.001),.0285,M['white'],h,font=FB); rrect('cp',dims(o)+.036,.05,.01,M['plate'],h); hide(h,a,b)
# ---------- fans
for h_,iv in SP.values():
    a=0; key(h_,'rotation_euler',0,(0,0,0),'LINEAR')
    for t0,t1,r in sorted(iv): key(h_,'rotation_euler',t0,(0,0,a),'LINEAR'); a+=r*(t1-t0); key(h_,'rotation_euler',t1,(0,0,a),'CONSTANT')
# ---------- lights and look
def area(n,loc,tgt,size,pw,col):
    l=bpy.data.lights.new(n,'AREA'); l.size=size; l.energy=pw; l.color=col; o=add(n,l,None,loc); o.rotation_euler=(V(tgt)-V(loc)).to_track_quat('-Z','Y').to_euler(); return o
area('key',(-9,-12,16),(0,0,0),9,7200,(1,.95,.88)); area('fill',(14,-8,12),(2,0,0),10,4200,(.7,.85,1)); area('rim',(0,17,15),(0,1,1),12,5200,(.6,.8,1)); area('btnl',(-15,-7,8),BTN,4,1300,(1,1,1))
w=bpy.data.worlds.new('W'); sc.world=w; w.use_nodes=True; bg=[n for n in w.node_tree.nodes if n.type=='BACKGROUND'][0]; bg.inputs[0].default_value=(*hexc('2A4468'),1); bg.inputs[1].default_value=.9
finish_keys()
for o in bpy.data.objects:
    if o.type in('MESH','FONT','CURVE') and o.data.materials and 'E' in o.data.materials[0].node_tree.nodes: o.visible_shadow=False
r=sc.render; r.resolution_x,r.resolution_y=3840,2160; r.fps=FPS; sc.frame_start=1; sc.frame_end=F(TOTAL)-1; r.engine='BLENDER_EEVEE'
ee=sc.eevee; ee.taa_render_samples=8; ee.use_raytracing=True; ee.ray_tracing_method='SCREEN'; ee.ray_tracing_options.resolution_scale='2'; ee.use_shadows=True; ee.shadow_ray_count=1; ee.shadow_step_count=4
sc.view_settings.view_transform='Khronos PBR Neutral'; sc.render.film_transparent=False
nt=bpy.data.node_groups.new('Comp','CompositorNodeTree'); nt.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor'); sc.compositing_node_group=nt
rl=nt.nodes.new('CompositorNodeRLayers'); gl=nt.nodes.new('CompositorNodeGlare'); go=nt.nodes.new('NodeGroupOutput'); gl.inputs['Type'].default_value='Bloom'; gl.inputs['Threshold'].default_value=1.3; gl.inputs['Strength'].default_value=.45; gl.inputs['Size'].default_value=.45
nt.links.new(rl.outputs[0],gl.inputs[0]); nt.links.new(gl.outputs[0],go.inputs[0]); r.compositor_device='GPU'
for i in range(1,12): sc.timeline_markers.new(f'{i}',frame=F(START[i]))
for f in bpy.data.fonts: 
    if f.filepath!='<builtin>': f.pack()
ev=dict(total=TOTAL,frames=sc.frame_end,start=START,beeps=BEEPS,press=[.3,L(9,'We take out',2.75),L(10,'Press the button',.45)],click=CLICK,ding=[L(2,'Present',0,i) for i in range(3)]+[L(8,'Present',0,i) for i in range(3)]+[L(4,'Power good'),L(6,'A match'),L(7,'The logo'),L(8,'Found it'),L(10,'there is the logo')]+[L(10,x,.55) for x in('CPU, passed','Memory, passed','Graphics, passed','Boot, passed')],whoosh=[s[0] for s in SH[1:]])
json.dump(ev,open(os.path.join(HERE,'events.json'),'w'))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE,'POST_Explained.blend'))
print('BUILT',TOTAL,sc.frame_end,len(bpy.data.objects))
