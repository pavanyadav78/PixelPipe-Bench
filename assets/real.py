# Realistic pass: opens the timed film and upgrades materials, parts, light and camera. Animation is untouched.
import bpy, math, random, os, sys
from mathutils import Vector as V
HERE=os.path.dirname(os.path.abspath(__file__)); random.seed(11)
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE,'POST_Explained.blend'))
sc=bpy.context.scene; coll=sc.collection; O=bpy.data.objects; MT=bpy.data.materials
def hexc(h): r=[int(h[i:i+2],16)/255 for i in (0,2,4)]; return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in r)
def pbr(name,col,rough,metal=0,coat=0,coatr=.1,bump=None,var=0,aniso=0,new=False,stretch=(1,1,1),spec=.5):
    m=MT.new(name) if new or name not in MT else MT[name]; m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    p=N('ShaderNodeBsdfPrincipled'); p.name='P'; o=N('ShaderNodeOutputMaterial'); L(p.outputs[0],o.inputs[0]); I=p.inputs
    I['Base Color'].default_value=(*col,1); I['Roughness'].default_value=rough; I['Metallic'].default_value=metal; I['Coat Weight'].default_value=coat; I['Coat Roughness'].default_value=coatr; I['Anisotropic'].default_value=aniso; I['Specular IOR Level'].default_value=spec
    tc=N('ShaderNodeTexCoord'); mp=N('ShaderNodeMapping'); mp.inputs['Scale'].default_value=stretch; L(tc.outputs['Object'],mp.inputs[0])
    if var:   # uneven wear and fingerprints: roughness is never perfectly flat on a real part
        n=N('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=2.3; n.inputs['Detail'].default_value=6; L(tc.outputs['Object'],n.inputs['Vector']); r=N('ShaderNodeMapRange'); r.inputs['From Min'].default_value=.3; r.inputs['From Max'].default_value=.7; r.inputs['To Min'].default_value=max(.03,rough-var); r.inputs['To Max'].default_value=min(1,rough+var); L(n.outputs[0],r.inputs[0]); L(r.outputs[0],I['Roughness'])
    if bump:
        s,st=bump; n=N('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=s; n.inputs['Detail'].default_value=3; L(mp.outputs[0],n.inputs['Vector']); b=N('ShaderNodeBump'); b.inputs['Strength'].default_value=st; b.inputs['Distance'].default_value=.01; L(n.outputs[0],b.inputs['Height']); L(b.outputs[0],I['Normal'])
    return m
pbr('pcb',(.006,.010,.014),.38,0,.55,.18,(90,.10),.08)
pbr('trace',(.016,.030,.036),.34,.25,.55,.18)
pbr('metal',(.50,.51,.53),.32,1,bump=(55,.10),var=.03,stretch=(1,14,1))
pbr('dark_metal',(.055,.058,.063),.42,.85,bump=(70,.22),var=.06)
pbr('black',(.010,.010,.011),.42,bump=(80,.12),var=.06); pbr('plastic',(.014,.015,.017),.46,bump=(75,.16),var=.07)
pbr('gold',(.83,.56,.20),.24,1,var=.05); pbr('substrate',(.006,.055,.030),.36,0,.4,.2,(80,.05)); pbr('ram',(.16,.17,.185),.36,1,bump=(45,.16),var=.05,stretch=(1,1,18)); pbr('label',(.70,.71,.72),.5,bump=(60,.05))
pbr('screen',(.002,.002,.003),.12,0,.6,.06,spec=.35); pbr('cube_blue',(.02,.14,.45),.22,0,.6,.08); pbr('cube_green',(.015,.30,.10),.22,0,.6,.08); pbr('cube_red',(.50,.02,.02),.22,0,.6,.08)
alu=pbr('alu_black',(.045,.047,.052),.33,1,bump=(50,.14),var=.06,stretch=(16,1,1)); nick=pbr('nickel',(.60,.595,.58),.27,1,bump=(60,.05),var=.02); keyc=pbr('keycap',(.012,.012,.014),.55,bump=(110,.12),var=.08)
tan=pbr('mlcc',(.30,.19,.10),.45); tin=pbr('tin',(.62,.63,.65),.3,1); engr=pbr('engrave',(.10,.10,.10),.6,.6); blade=pbr('blade',(.018,.019,.022),.24,0,.3,.1); wirem=pbr('braid',(.012,.012,.013),.6,bump=(60,.8),stretch=(1,1,1))
def emi(name,col,st):
    m=MT.new(name); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); e=nt.nodes.new('ShaderNodeEmission'); e.name='E'; e.inputs[0].default_value=(*col,1); e.inputs[1].default_value=st; o=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(e.outputs[0],o.inputs[0]); return m
strip=emi('led_strip',hexc('7FE9FF'),5); dimstrip=emi('key_glow',hexc('2FA8D8'),.12); silk=pbr('silkprint',(.62,.64,.64),.55)
def setm(o,m): o.data.materials.clear(); o.data.materials.append(m)
base=lambda o:o.name.split('.')[0]
for o in list(O):
    b=base(o)
    if o.type in('MESH','CURVE'):
        if b in('lt','gl','pl','mw','kl') and o.data.materials[0].name.startswith('cy'): setm(o,strip if b!='kl' else dimstrip)
        elif b in('pi','pi2'): setm(o,strip)
        elif b in('vrm1','vrm2','chipset'): setm(o,alu)
        elif b=='keys': setm(o,keyc)
        elif b=='lid': setm(o,nick)
        elif b in('st','gp'): setm(o,MT['pcb'])
        elif b=='chipl': setm(o,alu)
        elif b=='cap' and o.parent and o.parent.name=='BOARD': setm(o,tin)
        elif b in('hdmi','cable','wall'): setm(o,wirem)
        elif b=='smd': bpy.data.objects.remove(o); continue
        if o.type=='MESH' and not o.modifiers and b in('gg','pins'): pass
def add(name,me,mat,parent=None,loc=(0,0,0)):
    o=O.new(name,me); coll.objects.link(o); o.location=loc; o.parent=parent; me.materials.append(mat); return o
def mesh(n,v,f): m=bpy.data.meshes.new(n); m.from_pydata(v,[],f); m.update(); return m
CF=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
def boxes(name,L,mat,parent,bev=0):
    v=[];f=[]
    for x,y,z,sx,sy,sz in L:
        n=len(v); v+=[(x+a*sx/2,y+b*sy/2,z+c*sz/2) for c in(-1,1) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))]; f+=[tuple(i+n for i in q) for q in CF]
    o=add(name,mesh(name,v,f),mat,parent)
    if bev: m=o.modifiers.new('b','BEVEL'); m.width=bev; m.segments=2
    return o
B=O['BOARD']
zones=[(-1,2,3.3,3.3),(2.4,1.6,2.1,5.6),(-2.3,-2.6,6.6,.8),(3.1,-1.9,4,1.1),(1.7,-3.9,1.2,.9),(4.75,3.9,2.4,1.2),(5.1,-3.9,1.1,1.1),(-5.5,2.2,1.5,4.4),(5.6,.4,1,3),(-3.6,2,1.2,3.8),(-1,4.45,4.1,.9),(-3.2,-4.1,2.3,1.2)]
used=[]
def free(x,y,w,h):
    if abs(x)+w/2>5.95 or abs(y)+h/2>4.75: return False
    return all(abs(x-a)>(w+c)/2 or abs(y-b)>(h+d)/2 for a,b,c,d in zones+used)
body=[];ends=[];res=[];ics=[];pins=[];pads=[];names=[]
def small(x,y,hor,kind,s):
    l,w,h=.105*s,.055*s,.05*s; a=(l,w) if hor else (w,l); (body if kind else res).append((x,y,h/2,a[0]*.62 if hor else a[0],a[1] if hor else a[1]*.62,h))
    for d in(-1,1): ends.append((x+d*l*.4*hor,y+d*l*.4*(not hor),h/2,l*.2 if hor else w*1.02,w*1.02 if hor else l*.2,h*1.04))
    pads.append((x,y,.002,a[0]*1.25,a[1]*1.25,.005))
for k in range(1500):
    if k<60:    # chips with real legs
        w=random.choice([.34,.46,.6,.26]);h=random.choice([.3,.42,.26]);x=random.uniform(-5.6,5.6);y=random.uniform(-4.5,4.5)
        if not free(x,y,w+.2,h+.2): continue
        used.append((x,y,w+.16,h+.16)); ics.append((x,y,.065,w,h,.1)); n=int(h/.065)
        for i in range(n):
            yy=y-h/2+(i+.5)*h/n
            for d in(-1,1): pins.append((x+d*(w/2+.035),yy,.018,.09,.026,.022)); pins.append((x+d*(w/2+.004),yy,.045,.02,.026,.05))
        names.append((x,y,.117,random.choice(['8125B','NX31','4C08','RT88','A63','25Q','1117','PD6']),min(w,h)*.3,False))
    else:       # small parts sit in neat rows, as on a real board
        n=random.choice([1,2,3,4,6]);hor=random.random()<.5;s=random.choice([.8,1,1,1.35]);p=.085*s*1.3;x=random.uniform(-5.7,5.7);y=random.uniform(-4.6,4.6);w=(.14*s if hor else n*p);h=(n*p if hor else .14*s)
        if not free(x,y,w+.05,h+.05): continue
        used.append((x,y,w+.04,h+.04)); kd=random.random()<.65
        for i in range(n): q=(i-(n-1)/2)*p; small(x+(0 if hor else q),y+(q if hor else 0),hor,kd,s)
        if random.random()<.45: names.append((x+w/2+.07 if hor else x,y if hor else y+h/2+.05,.006,random.choice('CRLUQ')+str(random.randint(10,899)),.065,True))
boxes('r_mlcc',body,tan,B); boxes('r_res',res,MT['black'],B); boxes('r_ends',ends,tin,B); boxes('r_ic',ics,MT['black'],B,.008); boxes('r_pin',pins,tin,B); boxes('r_pad',pads,tin,B)
# vias
v=[];f=[]
for k in range(2600):
    x=random.uniform(-5.95,5.95);y=random.uniform(-4.75,4.75);n=len(v);r=random.choice([.012,.016])
    v+=[(x+r*math.cos(i*math.pi/4),y+r*math.sin(i*math.pi/4),.0055) for i in range(8)]; f.append(tuple(range(n,n+8)))
add('r_via',mesh('via',v,f),MT['gold'],B)
F=[x for x in bpy.data.fonts if 'SemiBold' in x.filepath or 'Medium' in x.name]; F=F[0] if F else None
def tx(s,x,y,z,size,mat=silk,parent=B,rot=0,al='CENTER'):
    c=bpy.data.curves.new('s','FONT'); c.body=s; c.size=size; c.align_x=al; c.align_y='CENTER'; c.resolution_u=2; c.materials.append(mat)
    if F: c.font=F
    o=O.new('silk',c); coll.objects.link(o); o.location=(x,y,z); o.rotation_euler=(0,0,rot); o.parent=parent; return o
for x,y,z,s,sz,_ in names[:260]: tx(s,x,y,z,sz)
for s,x,y,sz,rt in(('DDR5_A1',1.6,-1.12,.1,0),('DDR5_B2',2.8,-1.12,.1,0),('PCIEX16_1',-4.6,-2.2,.13,0),('M2_1',1.2,-1.25,.12,0),('CPU_FAN1',.9,3.55,.11,0),('ATXPWR1',5.15,.4,.12,math.pi/2),('SPEAKER',5.1,-3.2,.1,0),('SPI_FLASH',1.7,-3.35,.09,0),('EDU-BOARD X1',-.2,-3.6,.26,0)): tx(s,x,y,.007,sz,rot=rt)
# mounting holes
for x,y in((-5.75,4.5),(5.75,4.55),(-5.75,-4.55),(5.75,-4.55),(.75,-4.6)):
    for r,z,m in((.17,.004,tin),(.085,.0065,MT['black'])): v=[(x+r*math.cos(i*math.pi/16),y+r*math.sin(i*math.pi/16),z) for i in range(32)]; add('r_hole',mesh('h',v,[tuple(range(32))]),m,B)
# capacitors: dark half-moon marking on the can
for o in [o for o in O if base(o)=='capt']:
    v=[(0,0,.012)]+[(.1*math.cos(i*math.pi/16),.1*math.sin(i*math.pi/16),.012) for i in range(17)]; add('r_moon',mesh('m',v,[tuple(range(18))]),MT['black'],o)
# CPU socket: metal frame, contacts edge and lever
fr=[(0,1.31,.15,2.8,.2,.07),(0,-1.31,.15,2.8,.2,.07),(1.31,0,.15,.2,2.5,.07),(-1.31,0,.15,.2,2.5,.07)]; o=boxes('r_ilm',[(x-1,y+2,z,a,b,c) for x,y,z,a,b,c in fr],nick,B,.02)
cu=bpy.data.curves.new('lev','CURVE'); cu.dimensions='3D'; cu.bevel_depth=.028; sp=cu.splines.new('POLY'); P=[(.5,3.35,.2),(.5,.62,.2),(.62,.5,.2),(.8,.5,.2)]; sp.points.add(3)
for a,b in zip(sp.points,P): a.co=(*b,1)
cu.materials.append(nick); o=O.new('r_lever',cu); coll.objects.link(o); o.parent=B
for o in O:     # engraved CPU text
    if o.type=='FONT' and o.parent and o.parent.name=='CPU': setm(o,engr)
g=O['CPU']; tx('EDU CORE 8',0,.48,.292,.11,engr,g); tx('MADE FOR LEARNING  2026',0,-.52,.292,.075,engr,g)
boxes('r_cpucap',[(x*.92,y*.16,.135,.09,.06,.04) for x in(-1,1) for y in range(-5,6)],tan,g)
# RAM: chips on the green side are covered by the spreader, so add its embossed ribs
for i in(0,1):
    boxes('r_rib',[(s*.088,y*.28,.98,.012,.11,.16) for s in(-1,1) for y in range(-8,9)],MT['ram'],O[f'RAM{i}'],.004)
# RAM slot clips, PCIe contacts
boxes('r_clip',[(1.6+i*.4,1.6+d*2.62,.2,.17,.12,.34) for i in range(4) for d in(-1,1)],pbr('clip',(.35,.36,.38),.5),B,.02)
boxes('r_pc',[(-5.1+i*.11,-2.6+d*.06,.245,.05,.03,.012) for i in range(52) for d in(-1,1)],MT['gold'],B)
# GPU shroud: panel lines, screws, accent
g=O['GPU']; boxes('r_line',[(0,-.555,2.28,6.2,.01,.02),(0,-.555,.36,6.2,.01,.02),(0,-.56,1.3,.5,.012,1.5)],alu,g,.003)
for x in(-3.15,3.15,-.35,.35):
    for z in(.4,2.2): v=[(x+.06*math.cos(i*math.pi/12),-.562,z+.06*math.sin(i*math.pi/12)) for i in range(24)]; add('r_scr',mesh('s',v,[tuple(range(24))]),tin,g)
# fan blades: swept, twisted and smooth
for o in [o for o in O if base(o)=='bl' and o.parent and o.parent.name.startswith('spin')]:
    R=max(q.co.xy.length for q in o.data.vertices)/.96; v=[];f=[];nb=11;nr=10;nc=6
    for b in range(nb):
        s0=len(v)
        for i in range(nr):
            u=i/(nr-1); rr=R*(.24+.72*u); sw=.42*u*u; wd=.40-.08*u; pt=.62-.30*u
            for j in range(nc): c=j/(nc-1)-.5; a=2*math.pi*b/nb+sw+c*wd; v.append((rr*math.cos(a),rr*math.sin(a),.09+c*pt*R*.26+.03*(1-4*c*c)))
        for i in range(nr-1):
            for j in range(nc-1): q=s0+i*nc+j; f.append((q,q+1,q+nc+1,q+nc))
    m=mesh('blade',v,f); o.data=m; m.materials.append(blade)
    for p in m.polygons: p.use_smooth=True
    for md in o.modifiers: md.thickness=.018
# desk: oiled walnut
m=MT['floor']; m.node_tree.nodes.clear(); nt=m.node_tree; N=nt.nodes.new; L=nt.links.new; p=N('ShaderNodeBsdfPrincipled'); p.name='P'; o=N('ShaderNodeOutputMaterial'); L(p.outputs[0],o.inputs[0]); tc=N('ShaderNodeTexCoord'); mp=N('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(.10,1.5,1); L(tc.outputs['Object'],mp.inputs[0])
n1=N('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value=1.3; n1.inputs['Detail'].default_value=9; n1.inputs['Distortion'].default_value=1.1; L(mp.outputs[0],n1.inputs['Vector']); mp2=N('ShaderNodeMapping'); mp2.inputs['Scale'].default_value=(.5,26,1); L(tc.outputs['Object'],mp2.inputs[0]); n2=N('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value=1.5; n2.inputs['Detail'].default_value=6; L(mp2.outputs[0],n2.inputs['Vector'])
mx=N('ShaderNodeMath'); mx.operation='MULTIPLY_ADD'; mx.inputs[1].default_value=.38; L(n2.outputs[0],mx.inputs[0]); md=N('ShaderNodeMath'); md.operation='MULTIPLY'; md.inputs[1].default_value=.62; L(n1.outputs[0],md.inputs[0]); L(md.outputs[0],mx.inputs[2])
cr=N('ShaderNodeValToRGB'); e=cr.color_ramp.elements; e[0].position=.36; e[0].color=(.022,.010,.005,1); e[1].position=.64; e[1].color=(.155,.075,.034,1); q=e.new(.5); q.color=(.075,.034,.015,1); L(mx.outputs[0],cr.inputs[0]); L(cr.outputs[0],p.inputs['Base Color'])
r=N('ShaderNodeMapRange'); r.inputs['To Min'].default_value=.36; r.inputs['To Max'].default_value=.56; L(n2.outputs[0],r.inputs[0]); L(r.outputs[0],p.inputs['Roughness']); b=N('ShaderNodeBump'); b.inputs['Strength'].default_value=.22; b.inputs['Distance'].default_value=.02; L(n2.outputs[0],b.inputs['Height']); L(b.outputs[0],p.inputs['Normal'])
# room: soft out-of-focus wall with warm lamps
wall=pbr('wall',(.050,.056,.066),.85,bump=(6,.15)); o=boxes('r_wall',[(0,34,14,140,.5,32)],wall,None)
for x,z,s,c in((-21,9,1.3,'FFB066'),(-16,5,.6,'FF9A4A'),(19,10,1.1,'FFC58A'),(25,5.5,.8,'8FD0FF'),(13.5,4,.45,'FFB066'),(-28,12,1,'8FD0FF')):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=s,location=(x,31,z)); o=bpy.context.object; o.name='r_lamp'; o.data.materials.append(emi('lamp',hexc(c),2.6))
for n,pw,c in(('key',3600,(1,.93,.84)),('fill',700,(.78,.88,1)),('rim',3300,(.86,.93,1)),('btnl',130,(1,.96,.9))): l=O[n].data; l.energy=pw; l.color=c
O['key'].location=(-13,-9,15)
w=sc.world; nt=w.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new; o=N('ShaderNodeOutputWorld'); bg=N('ShaderNodeBackground'); L(bg.outputs[0],o.inputs[0]); bg.inputs[1].default_value=.42
hp=os.path.join(bpy.utils.system_resource('DATAFILES') or '','studiolights','world','interior.exr')
if os.path.exists(hp): ev=N('ShaderNodeTexEnvironment'); ev.image=bpy.data.images.load(hp); L(ev.outputs[0],bg.inputs[0])
else: bg.inputs[0].default_value=(.3,.3,.32,1)
# labels, captions and HUD go to their own clean layer, so camera blur never touches the words
over=bpy.data.scenes.new('Overlay'); ids=set()
def grab(o):
    for c in [o]+list(o.children_recursive): ids.add(c)
grab(O['HUD'])
for o in O:
    if o.name.startswith('LBL_'): grab(o)
for n_ in('am','rd','gr','cy'):
    e=MT[n_].node_tree.nodes['E'].inputs[0]; v=list(e.default_value); g=sum(v[:3])/3; e.default_value=[max(0,g+(q-g)*1.35) for q in v[:3]]+[1]
CAM=O['Camera']; c2=CAM.copy(); c2.data=CAM.data.copy(); c2.name='CameraOverlay'; over.collection.objects.link(c2); over.camera=c2
for o in ids: coll.objects.unlink(o); over.collection.objects.link(o)
for s in(over,): s.frame_start,s.frame_end=sc.frame_start,sc.frame_end; s.render.engine='BLENDER_EEVEE'; s.render.film_transparent=True; s.eevee.taa_render_samples=8; s.eevee.use_raytracing=False; s.view_settings.view_transform='Standard'
over.render.resolution_x,over.render.resolution_y=3840,2160; over.render.fps=30; over.world=bpy.data.worlds.new('OW')
# graphics that stay in the 3D world must not light it
for o in sc.objects:
    if o.type in('MESH','FONT') and o.data.materials and o.data.materials[0] and o.data.materials[0].name.split('.')[0] in('plate','plate2','white','cardface','ink','dim','cy','gr','rd','am','grey'): o.visible_diffuse=False; o.visible_glossy=False; o.visible_shadow=False
rl_=bpy.data.lights.new('red_spill','POINT'); rl_.color=(1,.02,.01); rl_.shadow_soft_size=.12; rl_.energy=0; ro=O.new('red_spill',rl_); coll.objects.link(ro); ro.location=(4.49,4.02,.42)
for m in MT:   # real LEDs: purer colour, controlled brightness, and the red one lights the board around it
    if not m.name.startswith('led_') or m.name=='led_strip' or not m.node_tree.animation_data: continue
    for la in m.node_tree.animation_data.action.layers:
        for st in la.strips:
            for cb in st.channelbags:
                for fc in cb.fcurves:
                    P=fc.keyframe_points; col=max(k.co[1] for k in P)<=1.01
                    if not col and m.name=='led_DRAM':
                        for k in P: rl_.energy=22 if k.co[1]>13 else 0; rl_.keyframe_insert('energy',frame=k.co[0])
                    for k in P: k.co[1]=k.co[1]**2 if col else k.co[1]*.32; k.handle_left[1]=k.handle_right[1]=k.co[1]
if rl_.animation_data:
    for la in rl_.animation_data.action.layers:
        for st in la.strips:
            for cb in st.channelbags:
                for fc in cb.fcurves:
                    for k in fc.keyframe_points: k.interpolation='CONSTANT'
# camera: shallow focus on whatever the shot is about
d=CAM.data; d.dof.use_dof=True; d.dof.focus_object=O['CamTarget']; d.dof.aperture_fstop=float(os.environ.get('FSTOP','.3')); d.dof.aperture_blades=8
# engine and grade
sc.render.engine='CYCLES'; cy=sc.cycles; cy.samples=48; cy.use_adaptive_sampling=True; cy.adaptive_threshold=.04; cy.use_denoising=True; cy.max_bounces=6; cy.diffuse_bounces=2; cy.glossy_bounces=4; cy.transmission_bounces=2; cy.caustics_reflective=False; cy.caustics_refractive=False; cy.sample_clamp_indirect=4; sc.render.use_persistent_data=True; sc.render.use_motion_blur=False
sc.view_settings.view_transform='AgX'
for k in('AgX - Medium High Contrast','Medium High Contrast'):
    try: sc.view_settings.look=k; break
    except Exception: pass
sc.view_settings.exposure=.25
nt=sc.compositing_node_group; rl=[n for n in nt.nodes if n.type=='R_LAYERS'][0]; gl=[n for n in nt.nodes if n.type=='GLARE'][0]; go=[n for n in nt.nodes if n.type=='GROUP_OUTPUT'][0]
gl.inputs['Threshold'].default_value=2.2; gl.inputs['Strength'].default_value=.22; gl.inputs['Size'].default_value=.4
r2=nt.nodes.new('CompositorNodeRLayers'); r2.scene=over; ao=nt.nodes.new('CompositorNodeAlphaOver')
br=nt.nodes.new('CompositorNodeExposure'); br.inputs[1].default_value=.35
nt.links.new(r2.outputs['Image'],br.inputs[0])
I=ao.inputs; print('AO',[(i.name,i.type) for i in I])
im=[i for i in I if i.type=='RGBA']; nt.links.new(gl.outputs[0],im[0]); nt.links.new(br.outputs[0],im[1]); nt.links.new(ao.outputs[0],go.inputs[0])
if os.path.exists(hp): bpy.data.images[-1].pack() if False else None
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE,'POST_Real.blend')); print('REAL OK',len(O),len(ids))
