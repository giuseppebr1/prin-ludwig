# LUDWIG - ricevitore del motore audio PRIN (github.com/mattiaamato-hub/ludwig) in TouchDesigner.
# Motore audio: Amato, M. (2026). LUDWIG Music Features Extraction (Live) (Version v1.1.0)
# [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25759468
# Uso: incolla in un Text DAT dentro /project1 e fai Run Script, dopo ludwig_build_schema_a.py
# e ludwig_build_rhythm.py. Si puo' rilanciare: sostituisce solo i propri nodi.
#
# Che cosa crea:
#   analysis_fast/prin      ascolta OSC sulla porta 9000 e prepara i canali per fast_bus
#   analysis_fast/prin_in   porta quei canali all'ingresso 0 di 'sorgente'
#   mapping/eventi          trasforma un attacco in una raffica (forza dalla loudness)
#   log/attack_log          registro degli attacchi ricevuti
#
# Con 'Usa la partitura di prova' spento su analysis_fast, fast_bus segue il motore PRIN.
# Senza pacchetti dal motore il bus va in silenzio (loudness -120 dBFS).
# Strengthmin 55 e Rmsmin -55 tarati sui due brani dello studio.
# Non crea e non distrugge GLSL TOP. Collaudato su TouchDesigner 2025.33230, motore audio
# al commit 27e510f, con lo stesso codice della v1.1.0.

ROOT = op('/project1')
REPORT = {'creati': [], 'rimossi': [], 'parametri_mancanti': [], 'riferimenti': {}}

PRIN_CLIENT = r'''"""LUDWIG - ricevitore del motore audio PRIN.

Tiene lo stato della sessione OSC (sequenza, tempo audio, stato del motore), filtra gli attacchi
e calcola i canali di fast_bus. Le funzioni girano solo all'arrivo dei messaggi, tranne compute(),
chiamata dallo Script CHOP 'stato' a ogni frame in cui serve.
Dal Textport:  op('/project1/analysis_fast/prin/prin_client').module.reset()
"""
import math
from collections import deque

FAST = ['onset', 'loudness', 'centroid', 'pitch', 'beat_confidence', 'beat_phase',
        'attack_rate', 'onset_strength', 'spread', 'loud_peak']
DREX = ('rms', 'centroid', 'onset_strength')
SLOW = ['majorness', 'majorness_valid', 'key_clarity', 'key_valid', 'tonal_center_pc', 'mode_code']
for _f in DREX:
    SLOW += ['drex_%s_surprisal' % _f, 'drex_%s_belief' % _f, 'drex_%s_iqr' % _f, 'drex_%s_valid' % _f]
SILENCE_DB = -120.0      # livello con cui il bus va in silenzio
PEAK_DECAY = 40.0        # discesa del picco di livello, in dB al secondo
PITCH_REST = 66.0        # il motore non da' l'altezza: valore centrale dell'intervallo MIDI 48-84
LOG_MAX = 2000
EVENTI = '../../mapping/eventi'

S = {'time': None, 'seq': None, 'last_rx': None, 'status': '', 'lost': 0, 'events': 0,
     'rejected': 0, 'last_id': None, 'ev_lost': 0, 'ages': deque(maxlen=200)}
H = {}                   # valori tenuti da compute() tra un frame e l'altro


def reset():
    """Azzera sessione, contatori e valori tenuti."""
    S.update(time=None, seq=None, last_rx=None, status='', lost=0, events=0, rejected=0,
             last_id=None, ev_lost=0)
    S['ages'] = deque(maxlen=200)
    H.clear()
    c = parent()
    c.par.Vivo = False
    c.par.Stato = 'in attesa del motore'
    c.par.Seq = 0
    c.par.Persi = 0
    c.par.Eventi = 0
    c.par.Scartati = 0
    c.par.Etamed = 0.0
    c.par.Etap95 = 0.0


def on_osc(address, args):
    """Un messaggio OSC del pacchetto. L'ordine nel pacchetto e': seq, time, status, ..., attacchi."""
    if address == '/prin/seq':
        _seq(int(args[0]))
    elif address == '/prin/time':
        S['time'] = float(args[0])
    elif address == '/prin/status':
        _status(str(args[0]))
    elif address == '/prin/event/attack' and len(args) >= 4:
        _attack(int(args[0]), float(args[1]), float(args[3]))


def _seq(seq):
    c = parent()
    prev = S['seq']
    if prev is not None:
        if seq > prev + 1:
            S['lost'] += seq - prev - 1
            c.par.Persi = S['lost']
        elif seq <= prev:                      # il motore e' ripartito: sequenza e ID ricominciano
            S['time'] = None
            S['last_id'] = None
            S['status'] = ''
    S['seq'] = seq
    S['last_rx'] = absTime.seconds
    c.par.Seq = seq
    if not c.par.Vivo.eval() and S['status'] in ('', 'running'):
        c.par.Vivo = True
        c.par.Stato = 'in ricezione'


def _status(st):
    if st == S['status']:
        return
    S['status'] = st
    c = parent()
    if st == 'running':
        c.par.Vivo = True
        c.par.Stato = 'in ricezione'
    else:
        c.par.Vivo = False
        c.par.Stato = 'motore fermo: ' + st


def _attack(eid, attack_t, strength):
    c = parent()
    now = absTime.seconds
    if S['last_id'] is not None and eid > S['last_id'] + 1:
        S['ev_lost'] += eid - S['last_id'] - 1
    S['last_id'] = eid
    age = max(0.0, S['time'] - attack_t) if S['time'] is not None else 0.0
    S['ages'].append(age * 1000.0)
    loud = float(H.get('loud_peak', SILENCE_DB))
    if parent(2).par.Simula.eval():
        esito = 'prova attiva'
    elif strength < c.par.Strengthmin.eval():
        esito = 'debole'
    elif loud < c.par.Rmsmin.eval():
        esito = 'piano'
    else:
        esito = 'ok'
    wait = forza = 0.0
    if esito == 'ok':
        # Ritardo fisso: la raffica nasce 'Ritardo' ms dopo l'attacco nell'audio, cosi' le distanze
        # tra attacchi restano quelle della musica anche se i pacchetti arrivano a raffiche.
        wait = max(0.0, c.par.Ritardo.eval() / 1000.0 - age)
        forza = op(EVENTI).module.attacco(now + wait, strength, loud)
        S['events'] += 1
        c.par.Eventi = S['events']
    else:
        S['rejected'] += 1
        c.par.Scartati = S['rejected']
    n = S['events'] + S['rejected']
    if n == 1 or n % 5 == 0:
        _stats()
    if c.par.Registra.eval():
        _log([eid, absTime.frame, round(now, 3), round(attack_t, 3), round(age * 1000.0, 1),
              round(strength, 1), round(loud, 1), esito, round(wait * 1000.0, 1), round(forza, 3)])


def _stats():
    a = sorted(S['ages'])
    if not a:
        return
    c = parent()
    c.par.Etamed = round(a[len(a) // 2], 1)
    c.par.Etap95 = round(a[min(int(len(a) * 0.95), len(a) - 1)], 1)


def _log(row):
    t = parent().par.Logtable.eval()
    if t is None:
        return
    t.appendRow(row)
    if t.numRows > LOG_MAX + 1:
        t.deleteRow(1)


def check():
    """Guardia: se i pacchetti smettono di arrivare il bus va in silenzio."""
    c = parent()
    if S['last_rx'] is None or not c.par.Vivo.eval():
        return
    gap = absTime.seconds - S['last_rx']
    if gap > c.par.Timeout.eval():
        c.par.Vivo = False
        c.par.Stato = 'motore fermo: nessun pacchetto da %.1f s' % gap


def compute(raw, vivo, rmsmin, now):
    """Dai canali OSC grezzi ai canali di fast_bus e ai canali lenti. raw: nome del canale -> valore."""
    def g(k, d=0.0):
        return float(raw.get(k, d))
    out = dict.fromkeys(FAST + SLOW, 0.0)
    out['pitch'] = PITCH_REST
    out['tonal_center_pc'] = -1.0
    dt = min(1.0, max(0.0, now - H.get('t', now)))
    H['t'] = now
    if not vivo:
        H['loud_peak'] = SILENCE_DB
        out['loudness'] = out['loud_peak'] = SILENCE_DB
        return out
    # RMS lineare -> dBFS. Non e' loudness percepita (nessuna pesatura).
    rms = g('prin/rms/rms') if g('prin/rms/rms_valid') else 0.0
    loud = max(SILENCE_DB, 20.0 * math.log10(max(rms, 1e-6)))
    peak = max(loud, H.get('loud_peak', SILENCE_DB) - PEAK_DECAY * dt)
    H['loud_peak'] = peak
    out['loudness'], out['loud_peak'] = loud, peak
    # Centroide e spread valgono solo sopra la soglia di livello: nel quasi silenzio descrivono il rumore.
    audible = loud >= rmsmin
    for name, key in (('centroid', 'prin/centroid/spectral_centroid_hz'), ('spread', 'prin/spread/spectral_spread_hz')):
        if audible and g(key + '_valid'):
            H[name] = g(key)
        out[name] = H.get(name, 0.0)
    k = 'prin/onset_strength/onset_strength_raw'
    out['onset_strength'] = g(k) if g(k + '_valid') else 0.0
    k = 'prin/attack_rate/detected_attack_rate_per_second'
    out['attack_rate'] = g(k) if g(k + '_valid') else 0.0
    # Canali lenti: l'ultimo valore valido resta, il flag dice se e' attuale.
    v = bool(g('prin/majorness/majorness_valid'))
    if v:
        H['majorness'] = g('prin/majorness/majorness')
    out['majorness'], out['majorness_valid'] = H.get('majorness', 0.0), float(v)
    v = bool(g('prin/key_clarity/key_clarity_valid'))
    if v:
        H['key_clarity'] = g('prin/key_clarity/key_clarity')
        H['pc'] = g('prin/key_clarity/tonal_center_pc', -1.0)
        H['mode'] = g('prin/key_clarity/mode_code')
    out['key_clarity'], out['key_valid'] = H.get('key_clarity', 0.0), float(v)
    out['tonal_center_pc'], out['mode_code'] = H.get('pc', -1.0), H.get('mode', 0.0)
    for f in DREX:
        p = 'prin/drex/%s/' % f
        v = bool(g(p + 'valid'))
        out['drex_%s_valid' % f] = float(v)
        out['drex_%s_surprisal' % f] = g(p + 'surprisal_bits') if v else 0.0
        out['drex_%s_belief' % f] = g(p + 'belief_dynamics_js_bits') if v else 0.0
        out['drex_%s_iqr' % f] = g(p + 'uncertainty_iqr') if v else 0.0
    return out
'''

STATO_CALLBACKS = r'''"""Script CHOP 'stato': canali di fast_bus e canali lenti dai valori OSC grezzi.

I canali escono senza nome (c1, c2, ...) e li rinomina il Rename CHOP 'nomi'. Scrivere con
copyNumpyArray costa circa 0,1 ms per frame; ricreare i canali per nome ne costa 0,7.
I canali gia' creati non si possono riscrivere: l'assegnazione fallisce senza segnalarlo sul nodo.
"""
import numpy as np

def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    c = parent()
    try:
        m = op('prin_client').module
        raw = {}
        if scriptOp.inputs:
            for ch in scriptOp.inputs[0].chans():
                raw[ch.name] = ch[0]
        out = m.compute(raw, bool(c.par.Vivo.eval()), float(c.par.Rmsmin.eval()), absTime.seconds)
        scriptOp.clear()
        scriptOp.copyNumpyArray(np.array([[out[n]] for n in m.FAST + m.SLOW], dtype=np.float32), baseName='c')
    except Exception as e:
        # Un errore qui non compare sul nodo: lo si rende visibile nello stato del ricevitore.
        msg = 'errore nei canali: %r' % (e,)
        if c.par.Stato.eval() != msg:
            c.par.Stato = msg
    return
'''

OSC_CALLBACKS = r'''"""OSC In DAT: sequenza, tempo audio, stato e attacchi del motore PRIN."""

def onReceiveOSC(dat, rowIndex, message, byteData, timeStamp, address, args, peer):
    op('prin_client').module.on_osc(address, args)
    return
'''

GUARDIA_EXEC = r'''"""Due volte al secondo controlla che il motore PRIN stia ancora inviando."""

def onOffToOn(channel, sampleIndex, val, prev):
    op('prin_client').module.check()
    return
'''

PAREXEC = r'''"""Pulsante 'Azzera' del ricevitore."""

def onPulse(par):
    if par.name == 'Reset':
        op('prin_client').module.reset()
    return
'''

MAPPING_EVENTI = r'''"""LUDWIG - mapping degli attacchi: un attacco accettato dal ricevitore diventa una raffica.

La forza viene dalla loudness al momento dell'attacco, sugli stessi estremi della riga 'loudness'
di mapping_table. La 'strength' del motore non misura l'intensita': dipende dal rumore di fondo.
"""
FLOOR = 0.25      # un attacco piano resta visibile


def attacco(t0, strength, loud_db):
    t = op('mapping_table')
    lo, hi = float(t['loudness', 'in_min']), float(t['loudness', 'in_max'])
    n = 0.0 if hi <= lo else max(0.0, min(1.0, (float(loud_db) - lo) / (hi - lo)))
    forza = (FLOOR + (1.0 - FLOOR) * n) * float(parent().par.Intensita.eval())
    ritmico = op('../layer_rhythm/events_writer')
    if ritmico is not None:
        ritmico.module.emit_at(t0, forza)
    # Modello emotivo della Tabella_LUDWIG_v2: conta l'attacco per l'Energia e decide se e' un evento del segno.
    modello = op('../emotion_model/motore')
    if modello is not None:
        modello.module.attacco(t0, strength, loud_db)
    return forza
'''

SCOPE_CHOP = ' '.join([
    '/prin/rms/rms', '/prin/rms/rms_valid',
    '/prin/centroid/spectral_centroid_hz', '/prin/centroid/spectral_centroid_hz_valid',
    '/prin/spread/spectral_spread_hz', '/prin/spread/spectral_spread_hz_valid',
    '/prin/onset_strength/onset_strength_raw', '/prin/onset_strength/onset_strength_raw_valid',
    '/prin/attack_rate/detected_attack_rate_per_second', '/prin/attack_rate/detected_attack_rate_per_second_valid',
    '/prin/majorness/majorness', '/prin/majorness/majorness_valid',
    '/prin/key_clarity/key_clarity', '/prin/key_clarity/key_clarity_valid',
    '/prin/key_clarity/tonal_center_pc', '/prin/key_clarity/mode_code',
    '/prin/drex/*/valid', '/prin/drex/*/surprisal_bits', '/prin/drex/*/belief_dynamics_js_bits',
    '/prin/drex/*/uncertainty_iqr'])
SCOPE_DAT = '/prin/seq /prin/time /prin/status /prin/event/attack'
LOG_HEADER = ['id', 'frame', 't_s', 'attacco_s', 'eta_ms', 'strength', 'loud_db', 'esito', 'attesa_ms', 'forza']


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
    old = parent_comp.op(name)
    if old is not None:
        old.destroy()
        REPORT['rimossi'].append(old.path if old.valid else parent_comp.path + '/' + name)
    o = parent_comp.create(cls, name)
    o.nodeX, o.nodeY = x, y
    REPORT['creati'].append(o.path)
    return o


def callbacks_of(o, text):
    d = o.par.callbacks.eval()
    if d is None:
        d = o.parent().create(textDAT, o.name + '_callbacks')
        d.dock = o
        o.par.callbacks = d.name
    d.text = text
    return d


def ref(o, parname, target):
    """Imposta un parametro di tipo operatore con il percorso relativo che si risolve davvero."""
    par = getattr(o.par, parname)
    for cand in ('../' + target.parent().name + '/' + target.name, target.parent().name + '/' + target.name, target.path):
        par.val = cand
        if par.eval() == target:
            break
    REPORT['riferimenti']['%s.%s' % (o.name, parname)] = str(par.eval())


def pars(c):
    page = c.appendCustomPage('PRIN')
    p = page.appendInt('Porta', label='Porta OSC')[0]
    p.default = p.val = 9000
    p.min, p.clampMin, p.max, p.clampMax = 1, True, 65535, True
    p.normMin, p.normMax = 1, 65535
    p = page.appendFloat('Strengthmin', label='Strength minima degli attacchi')[0]
    p.default = p.val = 55.0
    p.min, p.clampMin = 0.0, True
    p.normMin, p.normMax = 0.0, 200.0
    p = page.appendFloat('Rmsmin', label='Livello minimo (dBFS)')[0]
    p.default = p.val = -55.0
    p.normMin, p.normMax = -90.0, -20.0
    p = page.appendFloat('Ritardo', label='Ritardo fisso degli attacchi (ms)')[0]
    p.default = p.val = 0.0
    p.min, p.clampMin = 0.0, True
    p.normMin, p.normMax = 0.0, 500.0
    p = page.appendFloat('Timeout', label='Silenzio dopo (s) senza pacchetti')[0]
    p.default = p.val = 1.0
    p.min, p.clampMin = 0.1, True
    p.normMin, p.normMax = 0.2, 5.0
    p = page.appendToggle('Registra', label='Registra gli attacchi')[0]
    p.default = p.val = True
    page.appendOP('Logtable', label='Tabella degli attacchi')
    page.appendPulse('Reset', label='Azzera')
    page = c.appendCustomPage('Stato')
    for name, label, kind in (('Stato', 'Stato', 'str'), ('Vivo', 'Motore in ricezione', 'toggle'),
                              ('Seq', 'Ultimo pacchetto', 'int'), ('Persi', 'Pacchetti persi', 'int'),
                              ('Eventi', 'Attacchi accettati', 'int'), ('Scartati', 'Attacchi scartati', 'int'),
                              ('Etamed', 'Eta attacchi, mediana (ms)', 'float'),
                              ('Etap95', 'Eta attacchi, 95 percentile (ms)', 'float')):
        if kind == 'toggle':
            p = page.appendToggle(name, label=label)[0]
        elif kind == 'str':
            p = page.appendStr(name, label=label)[0]
        elif kind == 'float':
            p = page.appendFloat(name, label=label)[0]
            p.normMax = 500
        else:
            p = page.appendInt(name, label=label)[0]
            p.normMax = 100000
        p.readOnly = True


def build():
    A, M, L, R = (ROOT.op(n) for n in ('analysis_fast', 'mapping', 'log', 'layer_rhythm'))
    if None in (A, M, L, R) or None in (A.op('sorgente'), A.op('simulata'), M.op('mapping_table')):
        raise RuntimeError('Rete incompleta: lancia prima ludwig_build_schema_a.py e ludwig_build_rhythm.py')
    ew = R.op('events_writer')
    if ew is None or not hasattr(ew.module, 'emit_at'):
        raise RuntimeError('layer_rhythm/events_writer non ha emit_at: serve ludwig_build_rhythm.py aggiornato')

    # --- registro degli attacchi (si conserva se c'e' gia')
    log = L.op('attack_log')
    if log is None or [log[0, i].val for i in range(log.numCols)] != LOG_HEADER:
        log = make(L, tableDAT, 'attack_log', 200, 0)
        log.clear()
        log.appendRow(LOG_HEADER)

    # --- mapping: dall'attacco alla raffica
    make(M, textDAT, 'eventi', 0, 250).text = MAPPING_EVENTI

    # --- ricevitore
    c = make(A, baseCOMP, 'prin', 800, -300)
    c.comment = 'Ricevitore del motore audio PRIN via OSC. Uscite: Null CHOP fast (per fast_bus) e slow (tonalita, D-REX).'
    pars(c)
    ref(c, 'Logtable', log)
    make(c, textDAT, 'prin_client', 0, 200).text = PRIN_CLIENT

    oi = make(c, oscinCHOP, 'oscin', 0, 0)
    expr(oi, 'port', 'parent().par.Porta')
    setp(oi, oscaddressscope=SCOPE_CHOP)
    st = make(c, scriptCHOP, 'stato', 200, 0)
    callbacks_of(st, STATO_CALLBACKS)
    st.inputConnectors[0].connect(oi)
    m = c.op('prin_client').module
    rn = make(c, renameCHOP, 'nomi', 400, 0)
    rn.inputConnectors[0].connect(st)
    setp(rn, renamefrom='*', renameto=' '.join(m.FAST + m.SLOW))
    for name, names, y in (('fast', m.FAST, 50), ('slow', m.SLOW, -50)):
        sel = make(c, selectCHOP, 'sel_' + name, 600, y)
        setp(sel, chops='nomi', channames=' '.join(names))
        make(c, nullCHOP, name, 800, y).inputConnectors[0].connect(sel)

    od = make(c, oscinDAT, 'oscin_ev', 0, -200)
    expr(od, 'port', 'parent().par.Porta')
    setp(od, addscope=SCOPE_DAT, splitbundle=True, maxlines=20)
    callbacks_of(od, OSC_CALLBACKS)

    lfo = make(c, lfoCHOP, 'guardia', 400, -200)
    setp(lfo, wavetype='square', amp=0.5, offset=0.5, frequency=2.0)
    ge = make(c, chopexecuteDAT, 'guardia_exec', 600, -200)
    ge.text = GUARDIA_EXEC
    setp(ge, chop='guardia', offtoon=True, valuechange=False)
    pe = make(c, parameterexecuteDAT, 'parexec1', 800, -300)
    pe.text = PAREXEC
    expr(pe, 'op', 'parent()')
    setp(pe, pars='Reset', custom=True, builtin=False, valuechange=False, onpulse=True)

    # --- innesto in analysis_fast: ingresso 0 di 'sorgente' (Simula spento)
    pin = make(A, selectCHOP, 'prin_in', 800, -100)
    setp(pin, chops='prin/fast')
    # Si ricollegano entrambi gli ingressi: distruggere un nodo collegato fa scalare gli altri.
    sw = A.op('sorgente')
    for conn in sw.inputConnectors:
        conn.disconnect()
    sw.inputConnectors[0].connect(pin)
    sw.inputConnectors[1].connect(A.op('simulata'))
    old = A.op('segnaposto')
    if old is not None:
        old.destroy()
        REPORT['rimossi'].append(A.path + '/segnaposto')
    A.comment = ('Descrittori rapidi. Uscita: Null CHOP fast_bus. Partitura di prova accesa: ciclo di 16 s. '
                 'Spenta: motore PRIN via OSC (contenitore prin).')
    m.reset()


build()

REPORT['errori'] = {n: ROOT.op(n).errors(recurse=True) for n in ('analysis_fast', 'mapping', 'layer_rhythm', 'log')
                    if ROOT.op(n).errors(recurse=True)}
REPORT['avvisi'] = {n: ROOT.op(n).warnings(recurse=True) for n in ('analysis_fast', 'mapping', 'log')
                    if ROOT.op(n).warnings(recurse=True)}
print('LUDWIG ricevitore PRIN:', REPORT)
