# LUDWIG - strato ritmico: partitura di prova, mapping minimo e particelle su GPU.
# Uso: incolla in un Text DAT dentro /project1 e fai Run Script, dopo ludwig_build_schema_a.py.
# Ricostruisce da zero analysis_fast, mapping e layer_rhythm: i parametri regolati a mano si perdono.
# ATTENZIONE: creare e distruggere un GLSL TOP nello stesso comando blocca TouchDesigner.
# Per questo, se layer_rhythm contiene gia' un GLSL TOP lo script non lo tocca: cancella a mano il
# contenitore layer_rhythm e poi rilancia lo script. In due passi separati non c'e' nessun blocco.
# Collaudato su TouchDesigner 2025.33230.

import json

ROOT = op('/project1')
REPORT = {'creati': [], 'saltati': [], 'parametri_mancanti': [], 'riferimenti': {}}
K = 24      # raffiche contemporanee (righe della texture di stato)
W = 96      # particelle per raffica (colonne)
F = 8       # righe di particelle del campo persistente

PARTICLES_GLSL = r'''// LUDWIG - stato delle particelle: un pixel per particella.
// Righe 0..23: raffiche nate dagli onset. Righe 24..31: campo persistente.
// Nessuno stato da un frame all'altro: la posizione e' funzione dell'eta' della raffica.
uniform float uTime;
uniform vec4 uP1;      // scala, densita, luminosita, turbolenza
uniform vec4 uP2;      // pulsazione, altezza, attacco in secondi, modo (0 posizione, 1 colore)
uniform vec3 uColA;
uniform vec3 uColB;
uniform vec4 uEvA[24]; // t0, forza, x, y
uniform vec4 uEvB[24]; // seme, durata, velocita, dimensione

out vec4 fragColor;

const int K = 24;

float hash(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 flow(vec2 p, float t)
{
    return vec2(sin(p.y * 7.0 + t * 0.7) + 0.5 * sin(p.y * 13.0 - t * 1.1),
                cos(p.x * 6.0 - t * 0.6) + 0.5 * cos(p.x * 11.0 + t * 0.9));
}

void main()
{
    ivec2 px = ivec2(gl_FragCoord.xy);
    float col = float(px.x);
    int row = px.y;
    vec2 pos = vec2(9.0);
    float size = 0.0;
    float alpha = 0.0;
    vec3 tint = uColA;
    if (row < K) {
        vec4 a = uEvA[row];
        vec4 b = uEvB[row];
        float age = uTime - a.x;
        if (a.y > 0.0 && age >= 0.0 && age < b.y) {
            float h1 = hash(vec2(col, b.x));
            float h2 = hash(vec2(col + 17.0, b.x * 1.7 + 3.0));
            float h3 = hash(vec2(col + 41.0, b.x * 0.3 + 7.0));
            float ang = 6.2831853 * h1;
            float spd = b.z * (0.35 + 0.65 * h2);
            float drag = 2.2;
            float r = spd / drag * (1.0 - exp(-drag * age));
            pos = a.zw + r * vec2(cos(ang), sin(ang));
            pos += uP1.w * 0.05 * age * flow(pos * 1.3 + h3 * 10.0, uTime);
            float att = smoothstep(0.0, max(uP2.z, 0.001), age);
            float dec = exp(-age / (b.y * 0.35));
            float fin = 1.0 - smoothstep(b.y * 0.8, b.y, age);
            alpha = a.y * att * dec * fin;
            size = b.w * (0.5 + 0.8 * h3) * (0.6 + 0.4 * dec);
            tint = mix(uColA, uColB, h2 * 0.25);
        }
    } else {
        float fi = float(row - K);
        float h1 = hash(vec2(col, fi + 1.0));
        float h2 = hash(vec2(col + 9.0, fi * 3.1 + 2.0));
        float h3 = hash(vec2(col + 23.0, fi * 5.3 + 4.0));
        float h4 = hash(vec2(col + 57.0, fi * 7.7 + 6.0));
        vec2 base = (vec2(h1, h2) * 2.0 - 1.0) * vec2(0.86, 0.47);
        base.y += (uP2.y - 0.5) * 0.25;
        pos = base + 0.03 * (0.4 + 2.0 * uP1.w) * flow(base * 1.5 + h3 * 6.0, uTime * 0.4);
        float vis = smoothstep(h4 - 0.04, h4 + 0.04, uP1.y);
        size = (0.007 + 0.018 * uP1.x * (0.5 + h3)) * (1.0 + 0.3 * uP2.x);
        alpha = vis * (0.22 + 0.40 * uP1.z);
        tint = mix(uColB, uColA, h3 * 0.15);
    }
    if (uP2.w < 0.5) {
        fragColor = vec4(pos, size, alpha);
    } else {
        fragColor = vec4(tint * alpha, alpha);
    }
}
'''

SPRITE_GLSL = r'''// LUDWIG - disco morbido usato come particella. uSharp: 0 morbido, 1 netto.
uniform float uSharp;

out vec4 fragColor;

void main()
{
    float d = length(vUV.st - 0.5) * 2.0;
    float edge = mix(0.15, 0.85, clamp(uSharp, 0.0, 1.0));
    float a = 1.0 - smoothstep(edge, 1.0, d);
    fragColor = vec4(a, a, a, a);
}
'''

EVENTS_WRITER = r'''"""LUDWIG - strato ritmico: scrive una raffica nella tabella 'events' a ogni onset.

Gira solo quando arriva un onset, non a ogni frame.
Dal Textport:  op('/project1/layer_rhythm/events_writer').module.emit(0.8)
"""
import random

K = 24
STATE = {'i': 0, 'rng': random.Random(1207)}


def emit(strength):
    """Raffica che nasce adesso."""
    emit_at(absTime.seconds, strength)


def emit_at(t0, strength):
    """Raffica che nasce all'istante t0, in secondi assoluti di TD. Nel futuro: resta invisibile fino a t0."""
    c = parent()
    s = max(0.0, min(1.0, float(strength)))
    if s <= 0.0:
        return
    rng = STATE['rng']
    row = STATE['i'] % K + 1
    STATE['i'] += 1
    y = (float(op('params')['altezza']) - 0.5) * 0.7
    x = rng.uniform(-0.62, 0.62)
    op('events').replaceRow(row, [
        round(float(t0), 4), round(s, 3), round(x, 4), round(y, 4), round(rng.random() * 100.0, 3),
        round(float(c.par.Durata.eval()), 3),
        round(float(c.par.Velocita.eval()) * (0.6 + 0.8 * s), 4),
        round(float(c.par.Dimensione.eval()) * (0.7 + 0.6 * s), 5)])


def reset():
    STATE['i'] = 0
    STATE['rng'] = random.Random(1207)
    t = op('events')
    for r in range(1, K + 1):
        t.replaceRow(r, [-1000, 0, 0, 0, 0, 1, 0, 0])
'''

ONSET_EXEC = r'''"""Un onset in arrivo da mapping/viz_params fa nascere una raffica."""

def onOffToOn(channel, sampleIndex, val, prev):
    op('events_writer').module.emit(val)
    return
'''


# ---------------------------------------------------------------- utilita'

def setp(o, **kw):
    for k, v in kw.items():
        par = getattr(o.par, k, None)
        if par is None:
            REPORT['parametri_mancanti'].append('%s.%s' % (o.path, k))
            continue
        par.val = v


def expr(o, name, e):
    par = getattr(o.par, name, None)
    if par is None:
        REPORT['parametri_mancanti'].append('%s.%s' % (o.path, name))
        return
    par.expr = e
    par.mode = ParMode.EXPRESSION


def make(parent_comp, cls, name, x=0, y=0):
    o = parent_comp.create(cls, name)
    o.nodeX, o.nodeY = x, y
    return o


def wire(dst, *srcs):
    for i, s in enumerate(srcs):
        dst.inputConnectors[i].connect(s)
    return dst


def ref(o, parname, target):
    """Imposta un parametro di tipo operatore con il percorso relativo che si risolve davvero."""
    par = getattr(o.par, parname, None)
    if par is None:
        REPORT['parametri_mancanti'].append('%s.%s' % (o.path, parname))
        return
    for cand in (target.name, '../' + target.name, target.path):
        par.val = cand
        if par.eval() == target:
            break
    REPORT['riferimenti']['%s.%s' % (o.name, parname)] = str(par.eval())


def blocks(o, seqname, n):
    try:
        getattr(o.seq, seqname).numBlocks = n
    except Exception as e:
        REPORT['parametri_mancanti'].append('%s.seq.%s (%s)' % (o.path, seqname, e))


def const_chop(parent_comp, name, channels, x=0, y=0):
    """channels: lista di (nome, valore) oppure (nome, espressione come stringa)."""
    k = make(parent_comp, constantCHOP, name, x, y)
    blocks(k, 'const', len(channels))
    for i, (ch, v) in enumerate(channels):
        setp(k, **{'const%dname' % i: ch})
        if isinstance(v, str):
            expr(k, 'const%dvalue' % i, v)
        else:
            setp(k, **{'const%dvalue' % i: v})
    return k


def table(parent_comp, name, rows, x=0, y=0):
    t = make(parent_comp, tableDAT, name, x, y)
    t.clear()
    for r in rows:
        t.appendRow(r)
    return t


ROW = ['audio_in', 'analysis_fast', 'analysis_slow', 'mapping', 'layer_rhythm',
       'layer_ai_live', 'layer_semantic', 'comp', 'log']


def slot(name):
    """Posto nella fila dei contenitori della Guida 2, dedotto dal vicino piu' prossimo."""
    i = ROW.index(name)
    for j in sorted(range(len(ROW)), key=lambda k: abs(k - i)):
        o = ROOT.op(ROW[j])
        if j != i and o is not None:
            return o.nodeX + 220 * (i - j), o.nodeY
    return 0, -900


def fresh(name, comment):
    """Ricrea un contenitore mantenendone la posizione. None se contiene gia' un GLSL TOP."""
    old = ROOT.op(name)
    x, y = (old.nodeX, old.nodeY) if old is not None else slot(name)
    if old is not None:
        if old.findChildren(type=glslTOP):
            REPORT['saltati'].append(name)
            return None
        old.destroy()
    c = make(ROOT, baseCOMP, name, x, y)
    c.comment = comment
    REPORT['creati'].append(name)
    return c


# ---------------------------------------------------------------- partitura di prova

def score_rows():
    """Frase di prova di 16 s a 8 passi al secondo: quattro sezioni di 4 s."""
    rows = [['onset', 'loudness', 'centroid', 'pitch', 'beat_confidence']]
    hits = {}
    for i, st in enumerate(range(0, 32, 8)):                      # A: rado e piano
        hits[st] = (0.35 + 0.05 * i, 55 + 2 * i)
    for i, st in enumerate(range(32, 64, 4)):                     # B: crescendo
        hits[st] = (0.5 + 0.05 * i, 60 + 2 * i)
    for i, st in enumerate([64, 67, 70, 74, 77, 82, 88]):         # C: culmine, tempo libero
        hits[st] = (0.9, 76 + (i % 3) * 2)
    hits[96] = (0.5, 67)                                          # D: chiusura
    hits[108] = (0.3, 60)
    for st in range(128):
        t = st / 128.0
        if st < 32:
            loud, cen, conf = -34 + 4 * (st / 32.0), 900, 0.8
        elif st < 64:
            u = (st - 32) / 32.0
            loud, cen, conf = -30 + 12 * u, 1400 + 1200 * u, 0.8
        elif st < 96:
            u = (st - 64) / 32.0
            loud, cen, conf = -16 + 2 * u, 3000, 0.3
        else:
            u = (st - 96) / 32.0
            loud, cen, conf = -22 - 16 * u, 1200 - 500 * u, 0.3 + 0.3 * u
        onset, pitch = hits.get(st, (0.0, None))
        if pitch is None:
            prev = [hits[k][1] for k in sorted(hits) if k <= st]
            pitch = prev[-1] if prev else 55
        rows.append([round(onset, 3), round(loud, 2), round(cen, 1), pitch, round(conf, 2)])
    return rows


def build_analysis_fast():
    c = fresh('analysis_fast', 'Descrittori rapidi. Uscita: Null CHOP fast_bus. Per ora PARTITURA DI PROVA al posto di EssentiaTD e OSC.')
    if c is None:
        return
    page = c.appendCustomPage('Prova')
    p = page.appendToggle('Simula', label='Usa la partitura di prova')[0]
    p.default = True
    p.val = True
    p = page.appendFloat('Durataloop', label='Durata della frase (s)')[0]
    p.default = 16.0
    p.val = 16.0
    p.min, p.clampMin = 2.0, True
    p.normMin, p.normMax = 4.0, 32.0

    table(c, 'partitura_prova', score_rows(), 0, 200)
    sc = make(c, dattoCHOP, 'partitura_chop', 200, 200)
    setp(sc, dat='partitura_prova', output='chanpercol', firstrow='names', firstcolumn='values')
    loop = make(c, lfoCHOP, 'loop', 0, 50)
    setp(loop, wavetype='ramp', amp=1.0, offset=0.0)
    expr(loop, 'frequency', '1.0 / parent().par.Durataloop')
    seq = make(c, lookupCHOP, 'sequenza', 400, 150)
    wire(seq, loop, sc)
    setp(seq, interp=False, chanmatch='onetomany', index1=0, index2=1)
    # il Lookup CHOP antepone il nome del canale indice: ripristino i nomi del contratto
    sn = make(c, renameCHOP, 'sequenza_nomi', 600, 150)
    wire(sn, seq)
    setp(sn, renamefrom='*', renameto='onset loudness centroid pitch beat_confidence')
    b16 = make(c, mathCHOP, 'beat16', 200, 0)
    wire(b16, loop)
    setp(b16, gain=16)
    bw = make(c, limitCHOP, 'beat_wrap', 400, 0)
    wire(bw, b16)
    setp(bw, type='loop', min=0, max=1)
    bn = make(c, renameCHOP, 'beat_nome', 600, 0)
    wire(bn, bw)
    setp(bn, renamefrom='*', renameto='beat_phase')
    sim = make(c, mergeCHOP, 'simulata', 800, 100)
    wire(sim, sn, bn)
    zero = const_chop(c, 'segnaposto', [(n, 0) for n in ('onset', 'loudness', 'centroid', 'pitch', 'beat_confidence', 'beat_phase')], 800, -100)
    sw = make(c, switchCHOP, 'sorgente', 1000, 0)
    wire(sw, zero, sim)
    expr(sw, 'index', 'int(parent().par.Simula)')
    wire(make(c, nullCHOP, 'fast_bus', 1200, 0), sw)


# ---------------------------------------------------------------- mapping

MAPPING_ROWS = [
    ['descrittore', 'parametro', 'strato', 'in_min', 'in_max', 'attacco_s', 'rilascio_s', 'stato'],
    ['onset', 'raffica di particelle', 'ritmico', 0, 1, 0, 0, 'attivo'],
    ['loudness', 'scala e densita', 'ritmico', -45, -12, 0.05, 0.6, 'attivo'],
    ['centroid', 'luminosita e nitidezza dei bordi', 'ritmico', 400, 4000, 0.1, 0.8, 'attivo'],
    ['pitch', 'posizione verticale', 'ritmico', 48, 84, 0.05, 0.3, 'attivo'],
    ['beat_phase', 'pulsazione della scala, sopra soglia di confidenza', 'ritmico', 0, 1, 0.03, 0.15, 'attivo'],
    ['dissonanza', 'turbolenza', 'ritmico, ai_live', '', '', '', '', 'da collegare: per ora valore fisso'],
    ['pendenza_loudness', 'espansione graduale', 'ai_live', '', '', '', '', 'da fare'],
    ['croma_tonalita', 'palette', 'semantico', '', '', '', '', 'da fare'],
    ['cambio_sezione', 'nuovo keyframe e nuovo prompt', 'semantico', '', '', '', '', 'da fare'],
]


def cell(row, colname):
    return "float(op('mapping_table')['%s','%s'])" % (row, colname)


def norm_chain(c, row, target, y):
    """canale del bus -> intervallo 0..1 -> limite -> lisciatura -> nome del parametro visivo."""
    s = make(c, selectCHOP, 'sel_' + row, 0, y)
    setp(s, chops='in_bus', channames=row)
    m = make(c, mathCHOP, 'norm_' + row, 180, y)
    wire(m, s)
    expr(m, 'fromrange1', cell(row, 'in_min'))
    expr(m, 'fromrange2', cell(row, 'in_max'))
    setp(m, torange1=0, torange2=1)
    lim = make(c, limitCHOP, 'lim_' + row, 360, y)
    wire(lim, m)
    setp(lim, type='clamp', min=0, max=1)
    lag = make(c, lagCHOP, 'lag_' + row, 540, y)
    wire(lag, lim)
    expr(lag, 'lag1', cell(row, 'attacco_s'))
    expr(lag, 'lag2', cell(row, 'rilascio_s'))
    r = make(c, renameCHOP, 'out_' + target, 720, y)
    wire(r, lag)
    setp(r, renamefrom='*', renameto=target)
    return r, lag


def build_mapping():
    c = fresh('mapping', 'Dal bus dei descrittori ai parametri visivi. Intervalli e lisciature in mapping_table. Uscita: Null CHOP viz_params.')
    if c is None:
        return
    page = c.appendCustomPage('Profilo')
    for name, label, default in [('Intensita', 'Intensita dello strato ritmico', 1.0),
                                 ('Luminositamax', 'Luminosita massima', 1.0),
                                 ('Soglia', 'Soglia di confidenza del beat', 0.5),
                                 ('Turbolenza', 'Turbolenza (fissa, in attesa della dissonanza)', 0.25)]:
        p = page.appendFloat(name, label=label)[0]
        p.default = default
        p.val = default
        p.min, p.clampMin, p.max, p.clampMax = 0.0, True, 1.0, True
        p.normMin, p.normMax = 0.0, 1.0

    table(c, 'mapping_table', MAPPING_ROWS, 0, 400)
    bus = make(c, selectCHOP, 'in_bus', -220, 0)
    setp(bus, chops='../analysis_fast/fast_bus')

    outs = []
    so = make(c, selectCHOP, 'sel_onset', 0, 250)
    setp(so, chops='in_bus', channames='onset')
    go = make(c, mathCHOP, 'out_onset', 180, 250)
    wire(go, so)
    expr(go, 'gain', 'parent().par.Intensita')
    outs.append(go)

    r, lag = norm_chain(c, 'loudness', 'scala', 150)
    outs.append(r)
    d = make(c, renameCHOP, 'out_densita', 720, 100)
    wire(d, lag)
    setp(d, renamefrom='*', renameto='densita')
    outs.append(d)

    r, lag = norm_chain(c, 'centroid', 'luminosita_piena', 0)
    cap = make(c, mathCHOP, 'out_luminosita', 900, 0)
    wire(cap, r)
    expr(cap, 'gain', 'parent().par.Luminositamax')
    cn = make(c, renameCHOP, 'nome_luminosita', 1080, 0)
    wire(cn, cap)
    setp(cn, renamefrom='*', renameto='luminosita')
    outs.append(cn)

    r, lag = norm_chain(c, 'pitch', 'altezza', -150)
    outs.append(r)

    # pulsazione: 1 sul battito, 0 a meta', spenta sotto la soglia di confidenza
    sp = make(c, selectCHOP, 'sel_beat_phase', 0, -300)
    setp(sp, chops='in_bus', channames='beat_phase')
    v1 = make(c, mathCHOP, 'fase_centrata', 180, -300)
    wire(v1, sp)
    setp(v1, gain=2, postoff=-1)
    v2 = make(c, functionCHOP, 'fase_v', 360, -300)
    wire(v2, v1)
    setp(v2, func='abs')
    sc = make(c, selectCHOP, 'sel_beat_confidence', 0, -420)
    setp(sc, chops='in_bus', channames='beat_confidence')
    gate = make(c, logicCHOP, 'cancello', 180, -420)
    wire(gate, sc)
    setp(gate, preop='off', convert='bound', boundmax=1.01)
    expr(gate, 'boundmin', 'parent().par.Soglia')
    gl = make(c, lagCHOP, 'cancello_morbido', 360, -420)
    wire(gl, gate)
    setp(gl, lag1=0.4, lag2=0.4)
    mul = make(c, mathCHOP, 'pulsazione_grezza', 540, -360)
    wire(mul, v2, gl)
    setp(mul, chopop='mul')
    pl = make(c, lagCHOP, 'lag_beat_phase', 720, -360)
    wire(pl, mul)
    expr(pl, 'lag1', cell('beat_phase', 'attacco_s'))
    expr(pl, 'lag2', cell('beat_phase', 'rilascio_s'))
    pn = make(c, renameCHOP, 'out_pulsazione', 900, -360)
    wire(pn, pl)
    setp(pn, renamefrom='*', renameto='pulsazione')
    outs.append(pn)

    outs.append(const_chop(c, 'out_profilo', [('turbolenza', 'parent().par.Turbolenza'),
                                              ('intensita', 'parent().par.Intensita')], 900, -520))
    mg = make(c, mergeCHOP, 'unione', 1260, -100)
    wire(mg, *outs)
    wire(make(c, nullCHOP, 'viz_params', 1440, -100), mg)


# ---------------------------------------------------------------- particelle

def glsl(c, name, text, w, h, fmt, x, y, vectors=(), arrays=()):
    g = make(c, glslTOP, name, x, y)
    px = g.par.pixeldat.eval()
    if px is None:
        px = c.create(textDAT, name + '_pixel')
        g.par.pixeldat = px.name
    px.text = text
    setp(g, outputresolution='custom', resolutionw=w, resolutionh=h, format=fmt, inputfiltertype='nearest')
    if vectors:
        blocks(g, 'vec', len(vectors))
        for i, (uname, vals) in enumerate(vectors):
            setp(g, **{'vec%dname' % i: uname})
            for comp, v in zip('xyzw', vals):
                if isinstance(v, str):
                    expr(g, 'vec%dvalue%s' % (i, comp), v)
                else:
                    setp(g, **{'vec%dvalue%s' % (i, comp): v})
    if arrays:
        blocks(g, 'array', len(arrays))
        for i, (uname, chop) in enumerate(arrays):
            setp(g, **{'array%dname' % i: uname, 'array%dchop' % i: chop, 'array%dtype' % i: 'vec4',
                       'array%darraytype' % i: 'uniformarray'})
    return g


def build_rhythm():
    c = fresh('layer_rhythm', 'Strato ritmico: raffiche agli onset e campo persistente. Uscite: rhythm_out 1080p, control_out 512x512.')
    if c is None:
        return
    page = c.appendCustomPage('Ritmico')
    for name, label, default, lo, hi in [('Durata', 'Durata della raffica (s)', 1.6, 0.3, 4.0),
                                         ('Velocita', 'Velocita iniziale', 0.35, 0.05, 1.0),
                                         ('Dimensione', 'Dimensione delle particelle', 0.022, 0.004, 0.06),
                                         ('Attacco', 'Attacco della raffica (s)', 0.05, 0.0, 0.3)]:
        p = page.appendFloat(name, label=label)[0]
        p.default = default
        p.val = default
        p.min, p.clampMin = 0.0, True
        p.normMin, p.normMax = lo, hi
    for name, label, rgb in [('Colorea', 'Colore A (raffiche)', (1.0, 0.72, 0.36)), ('Coloreb', 'Colore B (campo)', (0.62, 0.55, 0.48))]:
        pg = page.appendRGB(name, label=label)
        for p, v in zip(pg, rgb):
            p.default = v
            p.val = v

    # --- ingresso: solo viz_params
    pin = make(c, selectCHOP, 'params_in', 0, 300)
    setp(pin, chops='../mapping/viz_params')
    wire(make(c, nullCHOP, 'params', 200, 300), pin)

    # --- raffiche: tabella degli eventi, scritta solo agli onset
    table(c, 'events', [['t0', 's', 'x', 'y', 'seed', 'life', 'speed', 'size']] + [[-1000, 0, 0, 0, 0, 1, 0, 0] for _ in range(K)], 0, 100)
    ew = make(c, textDAT, 'events_writer', 0, -50)
    ew.text = EVENTS_WRITER
    ce = make(c, chopexecuteDAT, 'onset_exec', 200, -50)
    ce.text = ONSET_EXEC
    setp(ce, chop='params', channel='onset', offtoon=True, valuechange=False)
    ec = make(c, dattoCHOP, 'events_chop', 200, 100)
    setp(ec, dat='events', output='chanpercol', firstrow='names', firstcolumn='values')
    ea = make(c, selectCHOP, 'evA', 400, 150)
    setp(ea, chops='events_chop', channames='t0 s x y')
    eb = make(c, selectCHOP, 'evB', 400, 50)
    setp(eb, chops='events_chop', channames='seed life speed size')

    # --- stato delle particelle su texture
    P = "op('params')['%s']"
    common = [('uTime', ['absTime.seconds', 0, 0, 0]),
              ('uP1', [P % 'scala', P % 'densita', P % 'luminosita', P % 'turbolenza']),
              ('uColA', ['parent().par.Colorear', 'parent().par.Coloreag', 'parent().par.Coloreab', 0]),
              ('uColB', ['parent().par.Colorebr', 'parent().par.Colorebg', 'parent().par.Colorebb', 0])]
    arrays = [('uEvA', 'evA'), ('uEvB', 'evB')]
    glsl(c, 'state_pos', PARTICLES_GLSL, W, K + F, 'rgba32float', 650, 150,
         common + [('uP2', [P % 'pulsazione', P % 'altezza', 'parent().par.Attacco', 0])], arrays)
    glsl(c, 'state_col', PARTICLES_GLSL, W, K + F, 'rgba32float', 650, 0,
         common + [('uP2', [P % 'pulsazione', P % 'altezza', 'parent().par.Attacco', 1])], arrays)
    glsl(c, 'sprite', SPRITE_GLSL, 128, 128, 'rgba8fixed', 650, -150, [('uSharp', [P % 'luminosita', 0, 0, 0])])
    setp(c.op('sprite'), inputfiltertype='linear')

    # --- disegno: un quadrato per particella, somma additiva
    mat = make(c, constantMAT, 'mat', 900, -150)
    setp(mat, colorr=1, colorg=1, colorb=1, alpha=1, blending=True, srcblend='one', destblend='one',
         depthtest=False, depthwriting=False)
    ref(mat, 'colormap', c.op('sprite'))
    geo = make(c, geometryCOMP, 'geo', 900, 100)
    for ch in list(geo.children):
        ch.destroy()
    rect = geo.create(rectangleSOP, 'quadrato')
    setp(rect, sizex=1, sizey=1, texture='face')
    rect.render = True
    rect.display = True
    setp(geo, instancing=True, instancetx='r', instancety='g', instancesx='b', instancesy='b',
         instancer='r', instanceg='g', instanceb='b', instancea='a',
         instancecolormode='replace', instancecolorpremult='alreadypremult')
    ref(geo, 'instanceop', c.op('state_pos'))
    ref(geo, 'instancecolorop', c.op('state_col'))
    ref(geo, 'material', mat)
    cam = make(c, cameraCOMP, 'cam', 900, 280)
    setp(cam, projection='ortho', orthowidth=16.0 / 9.0, tz=5)
    rn = make(c, renderTOP, 'render', 1150, 100)
    setp(rn, camera='cam', geometry='geo', lights='', outputresolution='custom', resolutionw=1920, resolutionh=1080,
         bgcolorr=0, bgcolorg=0, bgcolorb=0, bgcolora=1)

    # --- uscite
    lv = make(c, levelTOP, 'livello', 1350, 100)
    wire(lv, rn)
    expr(lv, 'opacity', P % 'intensita')
    wire(make(c, nullTOP, 'rhythm_out', 1550, 100), lv)
    fit = make(c, fitTOP, 'control_fit', 1350, -80)
    wire(fit, rn)
    setp(fit, fit='fitoutside', outputresolution='custom', resolutionw=512, resolutionh=512)
    wire(make(c, nullTOP, 'control_out', 1550, -80), fit)


build_analysis_fast()
build_mapping()
build_rhythm()
REPORT['errori'] = {n: ROOT.op(n).errors(recurse=True) for n in ('analysis_fast', 'mapping', 'layer_rhythm')
                    if ROOT.op(n) is not None and ROOT.op(n).errors(recurse=True)}
print('LUDWIG ritmico:', json.dumps(REPORT, ensure_ascii=False))
