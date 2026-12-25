"""Tornado zieht durch eine Vorstadt: ein durchgehender Kameraflug, 65 Sekunden, 60 Bilder pro Sekunde.

Die Zerstörung wird selbst gerechnet (kein Physik-Cache), damit jeder Rechner exakt dasselbe Ergebnis hat.
Aufruf: tornado.py <teil> <teile> <zielordner> [bilder,…]
"""
import json
import math
import random
import sys
import time

import bpy
import numpy as np
from mathutils import Vector, noise

FPS, DAUER = 60, 65
BILDER = FPS * DAUER
random.seed(11)
rng = np.random.default_rng(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.fps = FPS
S.frame_start, S.frame_end = 1, BILDER


def mitte(t):
    """Fußpunkt des Tornados zur Zeit t."""
    return np.array([8.5 * math.sin(t * .21 + .5) + 3 * math.sin(t * .53), 6.0 * t])


# ---------- Materialien ----------
def mat(name, farbe, rau=.7, metall=0.0, korn=0.0, skala=6.0, glas=False, licht=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    p = n["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*farbe, 1)
    p.inputs["Roughness"].default_value = rau
    p.inputs["Metallic"].default_value = metall
    if licht:
        p.inputs["Emission Color"].default_value = (*farbe, 1)
        p.inputs["Emission Strength"].default_value = licht
    if korn:
        ko = n.new("ShaderNodeTexCoord")
        no = n.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = skala
        no.inputs["Detail"].default_value = 5
        l.new(ko.outputs["Object"], no.inputs["Vector"])
        r = n.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = .35
        r.color_ramp.elements[0].color = (*[c * (1 - korn) for c in farbe], 1)
        r.color_ramp.elements[1].position = .68
        r.color_ramp.elements[1].color = (*[min(1, c * (1 + korn)) for c in farbe], 1)
        l.new(no.outputs["Fac"], r.inputs["Fac"])
        l.new(r.outputs["Color"], p.inputs["Base Color"])
        b = n.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = .4
        b.inputs["Distance"].default_value = .05
        l.new(no.outputs["Fac"], b.inputs["Height"])
        l.new(b.outputs["Normal"], p.inputs["Normal"])
    return m


gras = mat("gras", (.055, .095, .025), .95, korn=.6, skala=.35)
erde = mat("erde", (.12, .08, .045), .95, korn=.5, skala=.9)
asphalt = mat("asphalt", (.028, .029, .033), .55, korn=.45, skala=3)
gehweg = mat("gehweg", (.27, .26, .24), .85, korn=.25, skala=2)
strich = mat("strich", (.7, .55, .08), .6)
weiss = mat("weiss", (.72, .72, .69), .55, korn=.08, skala=3)
glas = mat("glas", (.015, .025, .035), .06, .6)
holz = mat("holz", (.24, .13, .055), .75, korn=.45, skala=4)
stamm = mat("stamm", (.09, .055, .03), .9, korn=.4, skala=5)
laub = [mat(f"laub{i}", c, .8, korn=.55, skala=3) for i, c in enumerate([(.035, .1, .02), (.07, .14, .025), (.02, .065, .03)])]
wandfarben = [(.62, .55, .42), (.22, .34, .45), (.55, .16, .1), (.68, .68, .64), (.3, .42, .27), (.7, .48, .2)]
waende = [mat(f"wand{i}", c, .75, korn=.12, skala=7) for i, c in enumerate(wandfarben)]
daecher = [mat(f"dach{i}", c, .7, korn=.35, skala=5) for i, c in enumerate([(.16, .045, .03), (.05, .055, .07), (.12, .08, .06)])]
lacke = [mat(f"lack{i}", c, .2, .45) for i, c in enumerate([(.45, .012, .01), (.015, .09, .35), (.7, .7, .72), (.75, .42, .01), (.02, .02, .022)])]
gummi = mat("gummi", (.01, .01, .01), .75)
chrom = mat("chrom", (.55, .57, .6), .2, 1)
lampe = mat("lampe", (1, .85, .55), .3, licht=8)
rueck = mat("rueck", (1, .02, 0), .3, licht=4)


# ---------- Bausteine: Netze aus Quadern, die sich viele Objekte teilen ----------
def netz(name, quader, mats):
    """quader: Liste (mitte, größe, materialnummer)."""
    v, f, mi = [], [], []
    for (cx, cy, cz), (sx, sy, sz), m in quader:
        o = len(v)
        for dz in (-.5, .5):
            for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
                v.append((cx + dx * sx, cy + dy * sy, cz + dz * sz))
        for seite in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f.append(tuple(o + i for i in seite))
            mi.append(m)
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", mi)
    return me


def objekt(me, ort, dreh=(0, 0, 0)):
    o = bpy.data.objects.new(me.name, me)
    S.collection.objects.link(o)
    o.location = ort
    o.rotation_euler = dreh
    return o


# Teile, die der Tornado mitreißen kann
TEILE, START, DREH, REICHWEITE, SCHWERE, TIEFE = [], [], [], [], [], []


def teil(me, ort, dreh=(0, 0, 0), reichweite=11.0, schwere=1.0, tiefe=.1):
    TEILE.append(objekt(me, ort, dreh))
    START.append(ort)
    DREH.append(dreh)
    REICHWEITE.append(reichweite * random.uniform(.8, 1.2))
    SCHWERE.append(schwere)
    TIEFE.append(tiefe)


wandteil = [netz(f"wt{i}", [((0, 0, 0), (.16, 1.18, .86), 0), ((0, 0, -.2), (.18, 1.18, .03), 0),
                            ((0, 0, .2), (.18, 1.18, .03), 0)], [m]) for i, m in enumerate(waende)]
fenster = [netz(f"fe{i}", [((0, 0, 0), (.14, 1.18, .86), 0), ((0, 0, 0), (.2, .82, .66), 1), ((0, 0, 0), (.22, .05, .66), 2),
                           ((0, 0, 0), (.22, .82, .05), 2), ((0, 0, -.38), (.26, .96, .07), 2)], [m, glas, weiss])
           for i, m in enumerate(waende)]
tuer = netz("tuer", [((0, 0, 0), (.18, 1.0, 2.1), 0), ((.11, .3, 0), (.05, .09, .09), 1)], [holz, chrom])
dachteil = [netz(f"dt{i}", [((0, 0, 0), (1.12, 1.18, .09), 0), ((-.28, 0, .06), (.5, 1.16, .05), 0),
                            ((.28, 0, .06), (.5, 1.16, .05), 0)], [m]) for i, m in enumerate(daecher)]
balken = netz("balken", [((0, 0, 0), (.14, .14, 2.6), 0)], [holz])
latte = netz("latte", [((0, 0, 0), (3.2, .09, .16), 0)], [holz])
kamin = netz("kamin", [((0, 0, 0), (.34, .34, .24), 0)], [daecher[0]])
moebel = [netz(f"mo{i}", [((0, 0, 0), g, 0)], [m]) for i, (g, m) in enumerate(
    [((1.8, .8, .5), lacke[1]), ((.9, .9, .1), holz), ((.6, .6, 1.3), weiss), ((1.4, 1.9, .4), lacke[2])])]
platte = netz("platte", [((0, 0, 0), (1, 1, 1), 0)], [gehweg])


def haus(x, y):
    seite = 1 if x > 0 else -1
    farbe = random.randrange(6)
    dach = random.randrange(3)
    tief, breit, hoch = 6.0, random.choice((7.2, 8.4, 9.6)), random.choice((3, 3, 4))
    o = objekt(platte, (x, y, .09))
    o.scale = (tief + .5, breit + .5, .18)
    ny, nx = round(breit / 1.2), round(tief / 1.2)
    h = hoch * .88
    for r in range(hoch):
        z = .62 + r * .88
        fern = 8.0 + r * 1.3
        for i in range(ny):
            yy = y - breit / 2 + (i + .5) * breit / ny
            for xx, vorn in ((x - seite * tief / 2, True), (x + seite * tief / 2, False)):
                if vorn and i == ny // 2 and r < 2:
                    continue
                me = fenster[farbe] if i % 2 == 0 and r % 2 == 1 else wandteil[farbe]
                teil(me, (xx, yy, z), (0, 0, 0 if seite < 0 else math.pi), fern, tiefe=.09)
        for i in range(nx):
            xx = x - tief / 2 + (i + .5) * tief / nx
            for yy, w in ((y - breit / 2, -math.pi / 2), (y + breit / 2, math.pi / 2)):
                me = fenster[farbe] if i % 2 == 1 and r % 2 == 1 else wandteil[farbe]
                teil(me, (xx, yy, z), (0, 0, w), fern, tiefe=.09)
    teil(tuer, (x - seite * tief / 2, y, 1.24), (0, 0, 0 if seite < 0 else math.pi), 8.5, 1.1)
    neig = math.radians(32)
    lauf = (tief / 2 + .45) / math.cos(neig)
    nd = math.ceil(lauf / 1.05)
    for s in (-1, 1):
        for i in range(nd):
            a = (i + .5) * lauf / nd
            xx = x + s * (tief / 2 + .45 - a * math.cos(neig))
            zz = h + .2 + a * math.sin(neig)
            for j in range(ny + 1):
                yy = y - breit / 2 + j * breit / ny
                teil(dachteil[dach], (xx, yy, zz), (0, s * neig, 0), 16.0, .7, .08)
    first = (tief / 2 + .45) * math.tan(neig)
    for yy in (y - breit / 2, y + breit / 2):
        for i in range(-2, 3):
            hh = first * (1 - abs(i) / 2.6)
            o2 = netz("giebel", [((0, 0, 0), (1.18, .15, hh), 0)], [waende[farbe]])
            teil(o2, (x + i * 1.2, yy, h + .1 + hh / 2), (0, 0, 0), 12.0, tiefe=.08)
    for _ in range(14):
        teil(random.choice((balken, latte)), (x + random.uniform(-2.5, 2.5), y + random.uniform(-3, 3), random.uniform(.8, h)),
             (random.choice((0, math.pi / 2)), 0, random.uniform(0, 3)), 8.0, .8, .08)
    for k in range(5):
        for dx, dy in ((0, 0), (.36, 0), (0, .36), (.36, .36)):
            teil(kamin, (x + 1.2 + dx, y + breit / 4 + dy, h + 1.2 + k * .26), (0, 0, 0), 9.0, 1.4, .12)
    for i, me in enumerate(moebel):
        teil(me, (x + random.uniform(-1.8, 1.8), y - breit / 3 + i * breit / 4.5, .5), (0, 0, random.uniform(0, 6)), 7.5, 1.0, .25)


def baum_netz(i):
    teile = [((0, 0, 1.3), (.34, .34, 2.6), 0)]
    me = netz(f"baum{i}", teile, [stamm, laub[i]])
    # Laub aus vielen einzelnen Blättern in Büscheln
    bueschel = [Vector((random.gauss(0, .8), random.gauss(0, .8), 3.3 + random.gauss(0, .6))) for _ in range(34)]
    ecken = np.array([v.co[:] for v in me.vertices]).tolist()
    flaechen = [list(p.vertices) for p in me.polygons]
    mi = [p.material_index for p in me.polygons]
    for c in bueschel + [bueschel[0]]:
        for _ in range(75):
            d = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized()
            m = c + d * (.55 * random.random() ** .35)
            a1 = d.orthogonal().normalized() * random.uniform(.11, .17)
            a2 = d.cross(a1).normalized() * random.uniform(.06, .09)
            o = len(ecken)
            ecken += [(m + a1)[:], (m + a2)[:], (m - a1)[:], (m - a2)[:]]
            flaechen.append([o, o + 1, o + 2, o + 3])
            mi.append(1)
    me = bpy.data.meshes.new(f"krone{i}")
    me.from_pydata(ecken, [], flaechen)
    me.materials.append(stamm)
    me.materials.append(laub[i])
    me.polygons.foreach_set("material_index", mi)
    return me


baeume = [baum_netz(i) for i in range(3)]


def auto_netz(i):
    q = [((0, 0, .62), (1.9, 4.2, .5), 0), ((0, -.25, 1.1), (1.75, 2.1, .46), 1), ((0, -.3, 1.37), (1.62, 1.6, .1), 0),
         ((0, 1.45, .92), (1.8, 1.2, .14), 0), ((0, 2.11, .66), (1.3, .05, .22), 2)]
    for x in (-.93, .93):
        for y in (-1.35, 1.35):
            q += [((x, y, .42), (.3, .84, .6), 2), ((x, y, .42), (.3, .6, .84), 2), ((x * 1.17, y, .42), (.04, .4, .4), 3)]
    for x in (-.65, .65):
        q += [((x, 2.11, .78), (.38, .05, .14), 4), ((x, -2.11, .78), (.42, .05, .12), 5)]
    return netz(f"auto{i}", q, [lacke[i], glas, gummi, chrom, lampe, rueck])


autos = [auto_netz(i) for i in range(5)]
zaun = netz("zaun", [((0, i * .24 - .84, .5), (.06, .13, 1.0), 0) for i in range(8)]
            + [((0, 0, .34), (.05, 1.9, .09), 0), ((0, 0, .72), (.05, 1.9, .09), 0)], [weiss])
mast = netz("mast", [((0, 0, 0), (.26, .26, 7.6), 0), ((0, 0, 3.4), (2.2, .14, .14), 0), ((0, 0, 2.8), (1.6, .12, .12), 0)], [stamm])
kasten = netz("kasten", [((0, 0, 0), (.45, .6, .8), 0), ((0, 0, -.65), (.1, .1, .5), 1)], [lacke[1], stamm])
tonne = netz("tonne", [((0, 0, 0), (.7, .7, 1.1), 0), ((0, 0, .6), (.76, .76, .1), 1)], [lacke[4], gummi])

# ---------- Boden und Stadt ----------
o = objekt(netz("boden", [((0, 0, -.5), (700, 900, 1), 0)], [gras]), (0, 250, 0))
objekt(netz("strasse", [((0, 0, .02), (9, 900, .04), 0)], [asphalt]), (0, 250, 0))
for x in (-6, 6):
    objekt(netz("weg", [((0, 0, .04), (2.2, 900, .08), 0)], [gehweg]), (x, 250, 0))
for yy in range(-60, 480, 5):
    objekt(netz("m", [((0, 0, .046), (.18, 2.6, .01), 0)], [strich]), (0, yy, 0))

y = -30.0
while y < 455:
    for seite in (-1, 1):
        x = seite * (14.5 + random.uniform(-.8, 1.2))
        yy = y + random.uniform(-1, 1) + (7 if seite > 0 else 0)
        haus(x, yy)
        objekt(netz("einfahrt", [((0, 0, .035), (5.0, 2.8, .07), 0)], [gehweg]), (seite * 9.2, yy + 6.6, 0))
        if random.random() < .75:
            teil(random.choice(autos), (seite * 9.4, yy + 6.6, 0), (0, 0, seite * math.pi / 2), 9.5, 2.0, .05)
        for i in range(4):
            teil(zaun, (seite * 7.7, yy - 4.6 + i * 1.95, 0), (0, 0, 0), 10.5, .8, .08)
        teil(kasten, (seite * 7.4, yy + 4.4, .9), (0, 0, 0), 10, .9, .25)
        teil(tonne, (seite * 8.1, yy + 3.4, .55), (0, 0, random.random()), 11, .7, .4)
        teil(random.choice(baeume), (seite * 8.4, yy - 6.4, 0), (0, 0, random.uniform(0, 6)), 7.0, 2.2, .3)
    y += 15.5
for yy in range(-40, 470, 19):
    teil(mast, (-5.2, yy, 3.8), (0, 0, 0), 7.0, 1.8, .2)
for i in range(46):  # parkende und flüchtende Autos auf der Straße
    teil(random.choice(autos), (random.choice((-2.2, 2.2)), -20 + i * 10.3 + random.uniform(-3, 3), 0),
         (0, 0, random.choice((0, math.pi)) + random.uniform(-.1, .1)), 8.5, 1.9, .05)
# hinterste Reihen: Bäume und einfache Häuser als Kulisse
fern_haus = [netz(f"fern{i}", [((0, 0, 1.6), (6, 8, 3.2), 0), ((0, 0, 3.5), (6.6, 8.6, .6), 1), ((0, 0, 4.1), (4.2, 8.6, .6), 1),
                              ((0, 0, 4.7), (1.8, 8.6, .6), 1)] + [((sx * 3.02, dy, 1.7), (.05, 1.1, 1.0), 2) for sx in (-1, 1) for dy in (-2.4, 0, 2.4)],
                  [waende[i], daecher[i % 3], glas]) for i in range(6)]
for i in range(520):
    s = random.choice((-1, 1))
    pos = (s * random.uniform(27, 120), random.uniform(-70, 520), 0)
    if i % 3 == 0:
        objekt(random.choice(fern_haus), pos)
    else:
        objekt(random.choice(baeume), pos, (0, 0, random.uniform(0, 6)))

n = len(TEILE)
P = np.array(START, dtype=np.float64)
W = np.array(DREH, dtype=np.float64)
V = np.zeros((n, 3))
OM = rng.uniform(-6, 6, (n, 3))
zustand = np.zeros(n, dtype=np.int8)  # 0 steht, 1 im Wirbel, 2 fliegt aus, 3 liegt
alter = np.zeros(n)
dauer = rng.uniform(1.2, 6.5, n)
bahn = rng.uniform(0, 1, n)
reich = np.array(REICHWEITE)
schwer = np.array(SCHWERE)
tiefe = np.array(TIEFE)

# Trümmer, die immer um den Fuß kreisen
TR = 700
brocken = [netz(f"br{i}", [((0, 0, 0), g, 0)], [m]) for i, (g, m) in enumerate(
    [((.5, .12, .08), holz), ((.22, .2, .16), erde), ((.4, .3, .04), daecher[1]), ((.9, .09, .09), holz), ((.3, .25, .03), weiss)])]
schutt = [objekt(random.choice(brocken), (0, 0, -5)) for _ in range(TR)]
tr_w = rng.uniform(0, 6.283, TR)
tr_h = rng.uniform(0, 1, TR) ** 1.7 * 26
tr_r = 2.2 + tr_h * .34 + rng.uniform(0, 5.5, TR) ** 1.25
tr_s = rng.uniform(.6, 2.6, TR)


def schritt(t, dt, ereignisse):
    c = mitte(t)
    d = P[:, :2] - c
    r = np.hypot(d[:, 0], d[:, 1]) + 1e-6
    neu = (zustand == 0) & (r < reich)
    if neu.any():
        zustand[neu] = 1
        V[neu] = rng.uniform(-1.5, 1.5, (neu.sum(), 3))
        V[neu, 2] = rng.uniform(1.0, 5.0, neu.sum()) / schwer[neu]
        if t >= 0:
            ereignisse.append((round(t, 3), int(neu.sum())))
    im = zustand == 1
    if im.any():
        rr = r[im][:, None]
        radial = d[im] / rr
        tang = np.stack([-radial[:, 1], radial[:, 0]], 1)
        hoehe = P[im, 2]
        ziel_r = 2.5 + hoehe * .3 + bahn[im] * 6
        v_tang = (15 + 9 * (1 - bahn[im])) / np.sqrt(schwer[im])
        v_rad = (ziel_r - r[im]) * 1.5
        soll = tang * v_tang[:, None] + radial * v_rad[:, None] + np.array([0, 6.0])
        k = min(1, dt * 2.4)
        V[im, :2] += (soll - V[im, :2]) * k
        V[im, 2] += ((10.5 / schwer[im]) * (1 - hoehe / 46) - 1.5 - V[im, 2]) * min(1, dt * 1.6)
        alter[im] += dt
        raus = im & ((alter > dauer) | (r > 30))
        zustand[raus] = 2
        V[raus] *= rng.uniform(.8, 1.35, (raus.sum(), 1))
    flug = zustand == 2
    if flug.any():
        V[flug, 2] -= 9.81 * dt
        V[flug] *= 1 - .12 * dt
    bew = (zustand == 1) | (zustand == 2)
    P[bew] += V[bew] * dt
    W[bew] += OM[bew] * dt / schwer[bew][:, None] ** .5
    unten = bew & (P[:, 2] < tiefe)
    P[unten, 2] = tiefe[unten]
    liegt = unten & (zustand == 2)
    zustand[liegt] = 3
    # liegende Teile flach ablegen
    W[liegt, 0] = np.round(W[liegt, 0] / math.pi) * math.pi + rng.uniform(-.12, .12, liegt.sum())
    W[liegt, 1] = np.round(W[liegt, 1] / math.pi) * math.pi + math.pi / 2 * (tiefe[liegt] < .1)
    V[unten & (zustand == 1), 2] = np.abs(V[unten & (zustand == 1), 2]) * .3


# ---------- Trichter und Staub ----------
def rauch(name, dichte, farbe, skala, schwelle):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nd, l = m.node_tree.nodes, m.node_tree.links
    nd.remove(nd["Principled BSDF"])
    v = nd.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*farbe, 1)
    v.inputs["Anisotropy"].default_value = .25
    l.new(v.outputs["Volume"], nd["Material Output"].inputs["Volume"])
    ko = nd.new("ShaderNodeTexCoord")
    mapp = nd.new("ShaderNodeMapping")
    mapp.inputs["Scale"].default_value = (1, 1, .55)
    l.new(ko.outputs["Object"], mapp.inputs["Vector"])
    no = nd.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = skala
    no.inputs["Detail"].default_value = 4
    no.inputs["Roughness"].default_value = .62
    l.new(mapp.outputs["Vector"], no.inputs["Vector"])
    r = nd.new("ShaderNodeMapRange")
    r.inputs["From Min"].default_value = schwelle
    r.inputs["From Max"].default_value = schwelle + .14
    r.inputs["To Max"].default_value = dichte
    l.new(no.outputs["Fac"], r.inputs["Value"])
    l.new(r.outputs["Result"], v.inputs["Density"])
    return m, mapp


def mantel(name, m, ringe=40, ecken=48):
    me = bpy.data.meshes.new(name)
    v = [(0, 0, 0)] * ((ringe + 1) * ecken)
    f = []
    for j in range(ringe):
        for i in range(ecken):
            a, b = j * ecken + i, j * ecken + (i + 1) % ecken
            f.append((a, b, b + ecken, a + ecken))
    f.append(tuple(range(ecken))[::-1])
    f.append(tuple(ringe * ecken + i for i in range(ecken)))
    me.from_pydata(v, [], f)
    me.materials.append(m)
    return objekt(me, (0, 0, 0))


def forme(o, t, radius, hoehe, biegung, ringe=40, ecken=48):
    co = np.empty(((ringe + 1) * ecken, 3), dtype=np.float32)
    w = np.arange(ecken) / ecken * 6.283185
    for j in range(ringe + 1):
        a = j / ringe
        r = radius(a)
        wob = 1 + .14 * np.sin(3 * w + a * 17 - t * 9) + .08 * np.sin(5 * w - a * 31 + t * 13)
        bx = math.sin(a * 4.2 - t * 1.6) * biegung * a
        by = math.cos(a * 3.1 - t * 1.2) * biegung * a
        co[j * ecken:(j + 1) * ecken] = np.stack([np.cos(w) * r * wob + bx, np.sin(w) * r * wob + by, np.full(ecken, a * hoehe)], 1)
    o.data.vertices.foreach_set("co", co.ravel())
    o.data.update()


m_kern, map_kern = rauch("kern", 1.5, (.33, .28, .23), .34, .43)
m_huelle, map_huelle = rauch("huelle", .36, (.5, .44, .36), .2, .5)
m_staub, map_staub = rauch("staub", .8, (.42, .31, .2), .2, .52)
m_wolke, map_wolke = rauch("wolke", .22, (.16, .17, .2), .045, .46)
kern = mantel("kern", m_kern)
huelle = mantel("huelle", m_huelle)
staub = mantel("staub", m_staub)
wolke = mantel("wolke", m_wolke)

# ---------- Himmel, Sonne, Blitze ----------
welt = bpy.data.worlds.new("w")
S.world = welt
welt.use_nodes = True
nd, l = welt.node_tree.nodes, welt.node_tree.links
ko = nd.new("ShaderNodeTexCoord")
sep = nd.new("ShaderNodeSeparateXYZ")
l.new(ko.outputs["Generated"], sep.inputs[0])
verlauf = nd.new("ShaderNodeValToRGB")
el = verlauf.color_ramp.elements
el[0].position, el[0].color = .0, (.55, .42, .25, 1)
el[1].position, el[1].color = .08, (.62, .52, .36, 1)
for pos, farbe in ((.2, (.16, .2, .23, 1)), (.45, (.045, .058, .08, 1)), (1.0, (.02, .025, .04, 1))):
    e = el.new(pos)
    e.color = farbe
l.new(sep.outputs["Z"], verlauf.inputs["Fac"])
mapp = nd.new("ShaderNodeMapping")
mapp.inputs["Scale"].default_value = (1, 1, 4.5)
l.new(ko.outputs["Generated"], mapp.inputs["Vector"])
no = nd.new("ShaderNodeTexNoise")
no.inputs["Scale"].default_value = 2.3
no.inputs["Detail"].default_value = 9
no.inputs["Roughness"].default_value = .62
l.new(mapp.outputs["Vector"], no.inputs["Vector"])
hell = nd.new("ShaderNodeMapRange")
hell.inputs["From Min"].default_value = .38
hell.inputs["From Max"].default_value = .68
hell.inputs["To Min"].default_value = .45
hell.inputs["To Max"].default_value = 1.9
l.new(no.outputs["Fac"], hell.inputs["Value"])
mix = nd.new("ShaderNodeVectorMath")
mix.operation = "SCALE"
l.new(verlauf.outputs["Color"], mix.inputs[0])
l.new(hell.outputs["Result"], mix.inputs["Scale"])
l.new(mix.outputs[0], nd["Background"].inputs[0])

sonne = bpy.data.lights.new("s", "SUN")
sonne.energy, sonne.angle, sonne.color = 4.2, math.radians(1.2), (1, .78, .52)
so = objekt_s = bpy.data.objects.new("s", sonne)
S.collection.objects.link(so)
so.rotation_euler = Vector((-.75, -.35, -.36)).to_track_quat("-Z", "Y").to_euler()
fuell = bpy.data.lights.new("f", "SUN")
fuell.energy, fuell.angle, fuell.color = .9, math.radians(30), (.55, .68, 1)
fo = bpy.data.objects.new("f", fuell)
S.collection.objects.link(fo)
fo.rotation_euler = Vector((.35, .75, -.55)).to_track_quat("-Z", "Y").to_euler()
BLITZE = [4.2, 11.7, 19.9, 27.3, 33.8, 41.5, 49.1, 55.6, 61.2]
blitz = bpy.data.lights.new("b", "SUN")
blitz.energy, blitz.color = 0, (.72, .8, 1)
bo = bpy.data.objects.new("b", blitz)
S.collection.objects.link(bo)
bo.rotation_euler = (math.radians(35), math.radians(-30), 0)
m_blitz = mat("zack", (.75, .82, 1), .5, licht=60)
zacken = []
for bi in range(len(BLITZE)):
    q, p = [], Vector((0, 0, 70))
    while p.z > 0:
        z = p + Vector((random.uniform(-4, 4), random.uniform(-3, 3), -random.uniform(3, 7)))
        q.append((p.copy(), z.copy()))
        p = z
    cu = bpy.data.curves.new(f"z{bi}", "CURVE")
    cu.dimensions, cu.bevel_depth = "3D", .16
    for a, b in q:
        sp = cu.splines.new("POLY")
        sp.points.add(1)
        sp.points[0].co, sp.points[1].co = (*a, 1), (*b, 1)
    cu.materials.append(m_blitz)
    z = bpy.data.objects.new(f"zack{bi}", cu)
    S.collection.objects.link(z)
    z.hide_render = True
    zacken.append(z)

# ---------- Kamera: ein einziger Flug ----------
# Zeit, Versatz zum Tornado x/y, Höhe, Blickhöhe, Blick-Versatz y, Brennweite
FLUG = [
    (0, 3, 40, 5.5, 13, 2, 24), (6, -3, 33, 3.2, 12, 0, 22), (12, -13, 30, 13, 10, -2, 26), (18, -34, 10, 22, 9, 0, 28),
    (24, -3, 34, 4.0, 11, 2, 23), (30, 4, 28, 2.6, 12, 0, 21), (36, 14, 27, 14, 10, 0, 26), (42, 40, -2, 16, 12, 2, 30),
    (48, 14, 36, 30, 8, -4, 26), (54, -4, 37, 6, 14, 0, 23), (60, 2, 27, 2.8, 15, 0, 20), (65, 0, 58, 26, 20, 0, 24),
]
cam = bpy.data.cameras.new("c")
cam.sensor_fit, cam.sensor_height = "VERTICAL", 36
C = bpy.data.objects.new("c", cam)
S.collection.objects.link(C)
S.camera = C


def spline(t):
    i = max(0, min(len(FLUG) - 2, next((k for k in range(len(FLUG) - 1) if t < FLUG[k + 1][0]), len(FLUG) - 2)))
    p = [np.array(FLUG[max(0, min(len(FLUG) - 1, i + k))][1:], float) for k in (-1, 0, 1, 2)]
    a = (t - FLUG[i][0]) / (FLUG[i + 1][0] - FLUG[i][0])
    return .5 * ((2 * p[1]) + (-p[0] + p[2]) * a + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * a * a
                 + (-p[0] + 3 * p[1] - 3 * p[2] + p[3]) * a ** 3)


def kamera(t):
    dx, dy, h, bh, by, mm = spline(t)
    c = mitte(t)
    ruck = Vector((noise.noise((t * 5.5, 0, 0)), noise.noise((0, t * 5.5, 0)), noise.noise((0, 0, t * 5.5)))) * .16
    frei = 5.6 + max(0.0, h - 8.0) * 3.5  # unter Dachhöhe über der Straße bleiben
    x = c[0] * .45 + dx
    x = frei * math.tanh(x / frei) if frei < 12 else x
    pos = Vector((x, c[1] + dy, h)) + ruck
    ziel = Vector((c[0] * .9, c[1] + by, bh)) + ruck * .4
    return pos, (ziel - pos).to_track_quat("-Z", "Y").to_euler(), mm


def bildzustand():
    return P.copy(), W.copy()


def rechne(bilder):
    """Simuliert alle Bilder der Reihe nach und merkt sich die gewünschten."""
    gemerkt, ereignisse, letzte = {}, [], max(bilder)
    for k in range(-120, 0):  # der Tornado ist beim Start schon mitten im Geschehen
        schritt(k / FPS, 1 / FPS, ereignisse)
    for f in range(1, letzte + 1):
        if f > 1:
            schritt((f - 1) / FPS, 1 / FPS, ereignisse)
        if f in bilder:
            gemerkt[f] = bildzustand()
    return gemerkt, ereignisse


def stelle(f, gemerkt):
    nachbarn = [g for g in (f - 1, f, f + 1) if g in gemerkt]
    bewegt = np.zeros(n, bool)
    for g in nachbarn:
        bewegt |= np.abs(gemerkt[g][0] - np.array(START)).sum(1) > 1e-4
    # nichts darf direkt vor der Linse kleben
    abstand = np.where(schwer >= 1.9, 9.0, 4.0)
    weg = {}
    for g in nachbarn:
        k = np.array(kamera((g - 1) / FPS)[0])
        d = gemerkt[g][0] - k
        l = np.linalg.norm(d, axis=1) + 1e-6
        nah = (l < abstand) & bewegt
        q = gemerkt[g][0].copy()
        q[nah] = k + d[nah] / l[nah][:, None] * (abstand[nah] + (abstand[nah] - l[nah]) * .5)[:, None]
        weg[g] = q
    for i in np.nonzero(bewegt)[0]:
        o = TEILE[i]
        o.animation_data_clear()
        for g in nachbarn:
            o.location = weg[g][i]
            o.rotation_euler = gemerkt[g][1][i]
            o.keyframe_insert("location", frame=g)
            o.keyframe_insert("rotation_euler", frame=g)
    t = (f - 1) / FPS
    for o in [C, *schutt]:
        o.animation_data_clear()
    vorher = None
    for g in (f - 1, f, f + 1):
        tg = (g - 1) / FPS
        pos, rot, mm = kamera(tg)
        if vorher:  # keine 360°-Sprünge zwischen zwei Bildern (sonst Schlieren)
            rot.make_compatible(vorher)
        vorher = rot.copy()
        C.location, C.rotation_euler = pos, rot
        C.keyframe_insert("location", frame=g)
        C.keyframe_insert("rotation_euler", frame=g)
        c = mitte(tg)
        w = tr_w + tg * tr_s * (22 / tr_r)
        sx, sy = c[0] + np.cos(w) * tr_r, c[1] + np.sin(w) * tr_r
        sz = tr_h + .3 + np.sin(tg * 2.3 + tr_w * 3) * .8
        for i, o in enumerate(schutt):
            o.location = (sx[i], sy[i], max(.15, sz[i]))
            o.rotation_euler = (tg * tr_s[i] * 3 + tr_w[i], tg * 2 + i, w[i])
            o.keyframe_insert("location", frame=g)
            o.keyframe_insert("rotation_euler", frame=g)
    cam.lens = kamera(t)[2]
    c = mitte(t)
    for o in (kern, huelle, staub):
        o.location = (c[0], c[1], 0)
    wolke.location = (c[0], c[1], 46)
    forme(kern, t, lambda a: 1.1 + 1.6 * a + 9 * a ** 3, 50, 4.5)
    forme(huelle, t + .6, lambda a: 2.6 + 2.6 * a + 12 * a ** 3 + 2.4 * math.exp(-a * 9), 50, 4.5)
    forme(staub, t * 1.3, lambda a: (13 - 7 * a) * (1 - .4 * a * a), 7.5, .8)
    forme(wolke, t * .25, lambda a: 26 + 34 * math.sin(a * 3.14) + 3, 16, 2)
    map_kern.inputs["Rotation"].default_value = (0, 0, -t * 2.6)
    map_kern.inputs["Location"].default_value = (0, 0, -t * 3.4)
    map_huelle.inputs["Rotation"].default_value = (0, 0, -t * 1.7)
    map_huelle.inputs["Location"].default_value = (0, 0, -t * 2.2)
    map_staub.inputs["Rotation"].default_value = (0, 0, -t * 2.0)
    map_wolke.inputs["Rotation"].default_value = (0, 0, -t * .12)
    staerke = 0.0
    for bi, bt in enumerate(BLITZE):
        an = 0 <= t - bt < .09 or .15 <= t - bt < .2
        zacken[bi].hide_render = not an
        zacken[bi].location = (c[0] + (-1) ** bi * 26, c[1] + 12, 0)
        if 0 <= t - bt < .3:
            staerke = 5 * (1 - (t - bt) / .3) * (1 if an else .35)
    blitz.energy = staerke
    S.frame_set(f)


R = S.render
R.engine = "CYCLES"
cy = S.cycles
cy.device = "CPU"
cy.samples, cy.use_adaptive_sampling, cy.adaptive_threshold, cy.use_denoising = 14, True, .07, True
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.volume_bounces = 4, 2, 2, 0
cy.volume_biased = True
cy.volume_step_rate, cy.volume_max_steps = 3.5, 96
cy.transparent_max_bounces = 8
R.resolution_x, R.resolution_y = 720, 1280
R.use_persistent_data = False
R.use_motion_blur, R.motion_blur_shutter = True, .4
S.view_settings.view_transform = "AgX"
S.view_settings.look = "AgX - Medium High Contrast"
S.view_settings.exposure = .6
R.image_settings.file_format, R.image_settings.quality = "JPEG", 94

if __name__ == "__main__":
    teil_nr, teile, ziel = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    liste = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else list(range(1 + teil_nr, BILDER + 1, teile))
    if len(sys.argv) > 5:
        R.resolution_percentage = int(sys.argv[5])
    t0 = time.time()
    gemerkt, ereignisse = rechne({g for f in liste for g in (f - 1, f, f + 1) if 1 <= g <= BILDER} | {1, BILDER})
    print("SIM", round(time.time() - t0, 1), "s", n, "Teile", flush=True)
    if teil_nr == 0:
        rechne_rest = ereignisse
        json.dump({"treffer": rechne_rest, "blitze": BLITZE, "dauer": DAUER, "fps": FPS}, open(f"{ziel}/ereignisse.json", "w"))
    for f in liste:
        t0 = time.time()
        stelle(f, gemerkt)
        R.filepath = f"{ziel}/{f:05d}.jpg"
        bpy.ops.render.render(write_still=True)
        print("BILD", f, round(time.time() - t0, 1), "s", flush=True)
