"""3D-Crashstrecke: Physik mit Blender, gerendert auf mehreren Rechnern gleichzeitig."""
import bpy, math, random, sys, time
from mathutils import Vector
random.seed(4)
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene; FPS=30; V=13.0; DAUER=8
S.render.fps=FPS; S.frame_start=1; S.frame_end=DAUER*FPS

def mat(name,farbe,rau=.6,metall=0.0,koernung=0,skala=8,glas=False,lack=0.0,licht=0):
    m=bpy.data.materials.new(name); m.use_nodes=True; n=m.node_tree.nodes; l=m.node_tree.links; p=n['Principled BSDF']
    p.inputs['Base Color'].default_value=(*farbe,1); p.inputs['Roughness'].default_value=rau; p.inputs['Metallic'].default_value=metall
    if lack: p.inputs['Coat Weight'].default_value=lack
    if glas: p.inputs['Transmission Weight'].default_value=1; p.inputs['IOR'].default_value=1.45
    if licht: p.inputs['Emission Color'].default_value=(*farbe,1); p.inputs['Emission Strength'].default_value=licht
    if koernung:
        tc=n.new('ShaderNodeNewGeometry'); no=n.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value=skala; no.inputs['Detail'].default_value=6
        l.new(tc.outputs['Position'],no.inputs['Vector'])
        r=n.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.35; r.color_ramp.elements[0].color=(*[c*(1-koernung) for c in farbe],1); r.color_ramp.elements[1].position=.7; r.color_ramp.elements[1].color=(*[min(1,c*(1+koernung)) for c in farbe],1)
        l.new(no.outputs['Fac'],r.inputs['Fac']); l.new(r.outputs['Color'],p.inputs['Base Color'])
        b=n.new('ShaderNodeBump'); b.inputs['Strength'].default_value=.35; b.inputs['Distance'].default_value=.03; l.new(no.outputs['Fac'],b.inputs['Height']); l.new(b.outputs['Normal'],p.inputs['Normal'])
    return m
asphalt=mat('asphalt',(.045,.045,.05),.85,koernung=.5,skala=14); beton=mat('beton',(.35,.33,.3),.8,koernung=.25,skala=3)
sand=mat('sand',(.42,.3,.17),.95,koernung=.3,skala=1.2); weiss=mat('weiss',(.75,.75,.72),.5,koernung=.1); gelb=mat('gelb',(.8,.5,.02),.45)
ziegel=[mat(f'z{i}',c,.85,koernung=.35,skala=11) for i,c in enumerate([(.36,.08,.04),(.45,.13,.06),(.28,.06,.035)])]
holz=mat('holz',(.35,.19,.07),.6,koernung=.4,skala=6); fass=[mat(f'f{i}',c,.35,.6,koernung=.15) for i,c in enumerate([(.02,.12,.4),(.5,.02,.01),(.75,.45,.01)])]
glas=mat('glas',(.75,.9,.95),.02,glas=True)
lack=mat('lack',(.55,.015,.01),.22,.35,lack=1); gummi=mat('gummi',(.012,.012,.012),.75); chrom=mat('chrom',(.7,.72,.75),.12,1); scheibe=mat('scheibe',(.02,.03,.045),.03,.6,lack=1)
lampe=mat('lampe',(1,.93,.8),.2,licht=6); rueck=mat('rueck',(1,.02,.0),.2,licht=4)

def neu(obj,m,bevel=0):
    obj.data.materials.append(m)
    if bevel:
        mod=obj.modifiers.new('b','BEVEL'); mod.width=bevel; mod.segments=2
    return obj
def box(name,size,pos,m,bevel=0,me=None):
    sx,sy,sz=[s/2 for s in size]
    me=bpy.data.meshes.new(name)
    v=[(-sx,-sy,-sz),(sx,-sy,-sz),(sx,sy,-sz),(-sx,sy,-sz),(-sx,-sy,sz),(sx,-sy,sz),(sx,sy,sz),(-sx,sy,sz)]
    f=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    me.from_pydata(v,[],f); o=bpy.data.objects.new(name,me); S.collection.objects.link(o); o.location=pos
    return neu(o,m,bevel)
def zyl(name,r,h,pos,m,rot=(0,0,0),seg=32,bevel=0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg,radius=r,depth=h,location=pos,rotation=rot)
    o=bpy.context.object; o.name=name
    for p in o.data.polygons: p.use_smooth=len(p.vertices)==4
    return neu(o,m,bevel)

# Welt
boden=box('boden',(400,400,1),(0,100,-.5),sand)
box('strasse',(9,400,.04),(0,100,.0),asphalt)
for y in range(-20,140,4):
    box('strich',(.14,2,.01),(0,y,.026),weiss)
for x in (-4.3,4.3): box('rand',(.16,400,.01),(x,100,.027),gelb)
for y in range(-20,140,3):
    for x in (-5.4,5.4): box('leit',(.5,2.8,.7),(x,y,.35),beton if (y//3)%2 else weiss,.08)
def fels(pos,r):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=r,location=pos)
    o=bpy.context.object
    for v in o.data.vertices: v.co*=1+random.uniform(-.25,.25)
    o.scale=(1,1,random.uniform(.5,.9)); neu(o,sand)
for i in range(40):
    s=random.choice((-1,1)); fels((s*random.uniform(9,45),random.uniform(-10,150),0),random.uniform(.6,4))
for y in range(0,140,18):
    for x in (-6.6,6.6):
        zyl('mast',.09,6,(x,y,3),chrom,seg=12); box('kopf',(1,.3,.15),(x*.9,y,6),chrom,.04)

# Rigid Body
bpy.ops.rigidbody.world_add(); W=S.rigidbody_world
W.substeps_per_frame=10; W.solver_iterations=12; W.point_cache.frame_end=S.frame_end
def koerper(o,typ='ACTIVE',masse=1,form='BOX',schlaf=True,kin=False):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active=o
    bpy.ops.rigidbody.object_add(type=typ); r=o.rigid_body
    r.mass=masse; r.collision_shape=form; r.friction=.7; r.restitution=.1; r.use_margin=True; r.collision_margin=.004
    r.kinematic=kin
    if typ=='ACTIVE' and schlaf: r.use_deactivation=True; r.use_start_deactivated=True
    return o
koerper(boden,'PASSIVE'); boden.rigid_body.friction=.9

def mauer(y,reihen,breite=14):
    b,t,h=.5,.25,.22
    for r in range(reihen):
        for i in range(breite):
            x=(i-breite/2+.5)*b+(b/4 if r%2 else -b/4)
            koerper(box('z',(b-.008,t,h-.004),(x,y,h/2+r*h),random.choice(ziegel),.012),masse=2)
def kisten(y,stufen):
    g=.62
    for r in range(stufen):
        for i in range(stufen-r):
            x=(i-(stufen-r)/2+.5)*g
            k=koerper(box('k',(g-.01,)*3,(x,y,g/2+r*g),holz,.03),masse=4)
def faesser(y):
    for j,z in enumerate((.5,1.5)):
        for i in range(5-j):
            koerper(zyl('f',.38,.96,((i-(4-j)/2)*.8,y,z-.02),fass[(i+j)%3],bevel=.04,seg=24),masse=6,form='CYLINDER')
def scheiben(y):
    nx,nz=12,7; w,h=5.0/nx,2.6/nz
    for i in range(nx):
        for j in range(nz):
            koerper(box('g',(w,.05,h),(-2.5+w*(i+.5),y,h*(j+.5)),glas),masse=.4)
    for x in (-2.7,2.7): box('pf',(.18,.3,2.9),(x,y,1.45),gelb,.03)

# Fahrzeug: sichtbar aus Teilen, Kollision als eine unsichtbare Form
auto=bpy.data.objects.new('auto',None); S.collection.objects.link(auto)
def teil(o): o.parent=auto; return o
teil(box('rumpf',(2.1,4.3,.55),(0,0,.75),lack,.18))
teil(box('haube',(1.95,1.4,.18),(0,1.3,1.07),lack,.07))
def keil(name,pkt,m,bevel):
    me=bpy.data.meshes.new(name)
    (b0,y0a,y0b,z0),(b1,y1a,y1b,z1)=pkt
    v=[(-b0,y0a,z0),(b0,y0a,z0),(b0,y0b,z0),(-b0,y0b,z0),(-b1,y1a,z1),(b1,y1a,z1),(b1,y1b,z1),(-b1,y1b,z1)]
    me.from_pydata(v,[],[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    o=bpy.data.objects.new(name,me); S.collection.objects.link(o); return neu(o,m,bevel)
teil(keil('kabine',((.98,-1.45,.75,1.0),(.78,-1.05,.05,1.68)),scheibe,.09))
teil(box('dach',(1.6,1.14,.1),(0,-.5,1.7),lack,.045))
for x in (-.93,.93): teil(box('spiegel',(.28,.16,.16),(x*1.2,.62,1.18),lack,.05))
teil(box('grill',(1.2,.06,.26),(0,2.17,.72),gummi,.02))
for z in (.66,.72,.78): teil(box('steg',(1.14,.03,.02),(0,2.2,z),chrom))
for x in (-.76,.76):
    teil(box('licht',(.42,.06,.16),(x,2.17,.86),lampe,.02)); teil(box('rl',(.45,.06,.14),(x,-2.17,.86),rueck,.02))
teil(box('spoiler',(2,.4,.07),(0,-2.05,1.3),gummi,.03))
for x in (-.8,.8): teil(box('st',(.08,.12,.28),(x,-2.05,1.14),gummi))
teil(box('bumper',(2.15,.25,.22),(0,2.14,.45),gummi,.07))
raeder=[]
for x in (-1.03,1.03):
    for y in (-1.38,1.38):
        rad=bpy.data.objects.new('rad',None); S.collection.objects.link(rad); rad.parent=auto; rad.location=(x,y,.44); raeder.append(rad)
        reifen=zyl('reifen',.44,.34,(0,0,0),gummi,(0,math.pi/2,0),bevel=.1); reifen.parent=rad
        felge=zyl('felge',.26,.36,(0,0,0),chrom,(0,math.pi/2,0),bevel=.02); felge.parent=rad
        for k in range(5):
            sp=box('sp',(.37,.07,.46),(0,0,0),gummi); sp.parent=rad; sp.rotation_euler.x=k*math.pi/5
start=-8.0
for f in range(1,S.frame_end+1):
    t=(f-1)/FPS; y=start+V*t
    auto.location=(0,y,0); auto.keyframe_insert('location',frame=f)
    for r in raeder: r.rotation_euler.x=-(y/.44); r.keyframe_insert('rotation_euler',frame=f)
ramme=keil('ramme',((1.1,-2.2,3.0,.1),(1.0,-2.2,1.0,1.5)),lack,0); ramme.location=(0,start,0); ramme.hide_render=True
koerper(ramme,'PASSIVE',form='CONVEX_HULL',kin=True)
for f in range(1,S.frame_end+1):
    ramme.location=(0,start+V*(f-1)/FPS,0); ramme.keyframe_insert('location',frame=f)

def turm(y):
    for x in (-1.6,0,1.6):
        for r in range(7):
            koerper(box('t',(.5,.5,.42),(x,y,.21+r*.42),[weiss,gelb,lack][r%3],.04),masse=2)
# Hindernisse alle ~9 m: ungefähr alle 0,7 s kracht es
ART=[lambda y:kisten(y,4),lambda y:mauer(y,8),faesser,scheiben,turm,lambda y:mauer(y,11),lambda y:kisten(y,5),faesser,scheiben,lambda y:mauer(y,13),turm,lambda y:kisten(y,6)]
ORTE=[-1+9*i for i in range(12)]
for y,art in zip(ORTE,ART): art(y)

# Licht, Himmel, Kamera
welt=bpy.data.worlds.new('w'); S.world=welt; welt.use_nodes=True; n=welt.node_tree.nodes; l=welt.node_tree.links
sky=n.new('ShaderNodeTexSky'); sky.sky_type='PREETHAM'; sky.turbidity=3; sky.sun_direction=Vector((.5,-.3,.55)).normalized()
l.new(sky.outputs[0],n['Background'].inputs[0]); n['Background'].inputs[1].default_value=.75
sonne=bpy.data.lights.new('s','SUN'); sonne.energy=3.2; sonne.angle=math.radians(.8); sonne.color=(1,.9,.76)
so=bpy.data.objects.new('s',sonne); S.collection.objects.link(so); so.rotation_euler=Vector((-.5,.3,-.55)).to_track_quat('-Z','Y').to_euler()
cam=bpy.data.cameras.new('c'); cam.lens=30; cam.sensor_fit='VERTICAL'; cam.sensor_height=36; c=bpy.data.objects.new('c',cam); S.collection.objects.link(c); S.camera=c
for f in range(1,S.frame_end+1):
    t=(f-1)/FPS; y=start+V*t; w=t*.55
    pos=Vector((5.2*math.sin(w*.8+.6),y-7.5-1.5*math.sin(w),3.1+.8*math.sin(w*1.3)))
    ziel=Vector((0,y+3.0,.9))
    ruck=Vector((random.uniform(-1,1),0,random.uniform(-1,1)))*.035
    c.location=pos+ruck; c.rotation_euler=(ziel-pos).to_track_quat('-Z','Y').to_euler()
    c.keyframe_insert('location',frame=f); c.keyframe_insert('rotation_euler',frame=f)

t0=time.time()
with bpy.context.temp_override(point_cache=W.point_cache): bpy.ops.ptcache.bake(bake=True)
print('SIM',round(time.time()-t0,1),'s',len(W.collection.objects),'Körper',flush=True)

R=S.render; R.engine='CYCLES'; cy=S.cycles; cy.device='CPU'; cy.samples=20; cy.use_adaptive_sampling=True; cy.adaptive_threshold=.05; cy.use_denoising=True
cy.max_bounces=6; R.resolution_x=720; R.resolution_y=1280; R.use_persistent_data=False
R.use_motion_blur=True; R.motion_blur_shutter=.4
S.view_settings.view_transform='AgX'; S.view_settings.look='AgX - Medium High Contrast'
R.image_settings.file_format='JPEG'; R.image_settings.quality=94
teil_nr,teile,ziel=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
# reihum, damit jeder Rechner gleich viel Arbeit hat
for f in range(1+teil_nr,S.frame_end+1,teile):
    t0=time.time(); S.frame_set(f); R.filepath=f'{ziel}/{f:05d}.jpg'; bpy.ops.render.render(write_still=True)
    print('BILD',f,round(time.time()-t0,1),'s',flush=True)
