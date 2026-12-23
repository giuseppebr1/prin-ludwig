# LUDWIG - costruzione della rete in TouchDesigner (Guida 2) e del client keyframe (Guida 3, Schema A).
# Uso: incolla in un Text DAT dentro /project1 e fai Run Script.
# - Crea i nove contenitori della Guida 2 solo se mancano: non tocca quelli che hai gia' riempito.
# - Ricostruisce da zero i contenitori elencati in REBUILD (i parametri regolati a mano si perdono).
# Collaudato su TouchDesigner 2025.33230, ComfyUI 0.46.3, ComfyUI-TD, SD-Turbo.

import json

REBUILD = {'layer_semantic'}
ROOT = op('/project1')
REPORT = {'creati': [], 'riusati': [], 'parametri_mancanti': []}

PROMPT = ('abstract field of thin suspended filaments intertwining in a dark space, '
          'warm low raking light, tactile material texture, non-figurative, amber and ivory on deep indigo')

# Workflow Schema A in formato API (lo stesso salvato in ComfyUI come LUDWIG_SchemaA_keyframe_SDTurbo).
# Il client sostituisce a ogni richiesta: 10.image, 6.text, 18.sigma, 3.noise_seed, 16.text.
WORKFLOW = {
    "4": {"class_type": "CheckpointLoaderSimple", "_meta": {"title": "Modello"},
          "inputs": {"ckpt_name": "sd_turbo.safetensors"}},
    "10": {"class_type": "LoadTDImage", "_meta": {"title": "TD IN - immagine di controllo (control_out)"},
           "inputs": {"image": ""}},
    "11": {"class_type": "ImageScale", "_meta": {"title": "Guardia - forza 512x512"},
           "inputs": {"image": ["10", 0], "upscale_method": "bilinear", "width": 512, "height": 512, "crop": "center"}},
    "12": {"class_type": "VAEEncode", "_meta": {"title": "VAE Encode"},
           "inputs": {"pixels": ["11", 0], "vae": ["4", 2]}},
    "6": {"class_type": "CLIPTextEncode", "_meta": {"title": "TD IN - prompt"},
          "inputs": {"clip": ["4", 1], "text": PROMPT}},
    "7": {"class_type": "CLIPTextEncode", "_meta": {"title": "Negativo (inattivo con CFG 1)"},
          "inputs": {"clip": ["4", 1], "text": ""}},
    "13": {"class_type": "SDTurboScheduler", "_meta": {"title": "Scheduler base (fisso: 1 step, denoise 1.0)"},
           "inputs": {"model": ["4", 0], "steps": 1, "denoise": 1.0}},
    "18": {"class_type": "SetFirstSigma", "_meta": {"title": "TD IN - sigma (forza dell'IA)"},
           "inputs": {"sigmas": ["13", 0], "sigma": 4.4}},
    "14": {"class_type": "KSamplerSelect", "_meta": {"title": "Sampler"},
           "inputs": {"sampler_name": "euler_ancestral"}},
    "3": {"class_type": "SamplerCustom", "_meta": {"title": "TD IN - seed (1 step, CFG 1)"},
          "inputs": {"model": ["4", 0], "add_noise": True, "noise_seed": 1207, "cfg": 1.0,
                     "positive": ["6", 0], "negative": ["7", 0], "sampler": ["14", 0],
                     "sigmas": ["18", 0], "latent_image": ["12", 0]}},
    "8": {"class_type": "VAEDecode", "_meta": {"title": "VAE Decode"},
          "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
    "15": {"class_type": "ImagetoTD(JPEG)", "_meta": {"title": "TD OUT - keyframe JPEG q85"},
           "inputs": {"images": ["8", 0], "quality": 85, "broadcast": False}},
    "16": {"class_type": "StringtoTD", "_meta": {"title": "TD OUT - eco ID keyframe"},
           "inputs": {"text": "KF-00000", "prefix": "kf_id=", "broadcast": False}},
}

COMFY_CLIENT = r'''"""LUDWIG - Schema A: client dei keyframe verso ComfyUI.

Una richiesta alla volta: se un lavoro e' in corso la nuova richiesta si scarta.
Dal Textport:  op('/project1/layer_semantic/comfy_client').module.send()
"""
import json, base64, uuid, struct, time
import numpy as np
import cv2

OUT_NODE = '15'   # nodo ImagetoTD(JPEG) del workflow
S = {'busy': False, 't0': 0.0, 'sent_at': 0.0, 'frame': 0, 'prompt_id': None, 'kf_id': None,
     'counter': 0, 'frames': {}, 'front': 'kf_a', 'echo': None, 'node': None, 'ws_pid': None,
     'sigma': '', 'seed': '', 'send_ms': ''}


def _state(msg=None, busy=None):
    c = parent()
    if msg is not None:
        c.par.Status = msg
    if busy is not None:
        S['busy'] = busy
        c.par.Busy = busy


def _log(stato, ms='', recv=''):
    t = parent().par.Logtable.eval()
    if t is None:
        return
    t.appendRow([S['kf_id'] or '', S['frame'], round(S['sent_at'], 3), ms, S['send_ms'], recv,
                 S['sigma'], S['seed'], stato, S['prompt_id'] or ''])


def _last_id():
    """Numero piu' alto tra gli identificativi KF-nnnnn gia' scritti nel registro."""
    t = parent().par.Logtable.eval()
    n = 0
    if t is not None:
        for cell in (t.col(0) or [])[1:]:
            v = cell.val
            if v.startswith('KF-') and v[3:].isdigit():
                n = max(n, int(v[3:]))
    return n


def send(kf_id=None):
    """Mette in coda un keyframe. Restituisce False se la richiesta viene scartata."""
    c = parent()
    now = absTime.seconds
    if S['busy']:
        if now - S['sent_at'] < float(c.par.Timeout.eval()):
            return False
        _log('timeout')
        _state('timeout: richiesta precedente abbandonata', False)
    t_a = time.perf_counter()
    try:
        wf = json.loads(op('workflow_api').text)
        img = op('control_512').saveByteArray('.jpg', quality=0.85)
        if S['counter'] == 0:          # modulo appena caricato: si riparte dal registro
            S['counter'] = _last_id()
        S['counter'] += 1
        kf = kf_id or 'KF-%05d' % S['counter']
        pid = str(uuid.uuid4())
        sigma = round(float(c.par.Sigma.eval()), 3)
        seed = int(c.par.Seed.eval())
        wf['10']['inputs']['image'] = base64.b64encode(bytes(img)).decode('ascii')
        wf['6']['inputs']['text'] = str(c.par.Prompt.eval())
        wf['18']['inputs']['sigma'] = sigma
        wf['3']['inputs']['noise_seed'] = seed
        wf['16']['inputs']['text'] = kf
        body = json.dumps({'prompt': wf, 'client_id': str(c.par.Clientid.eval()), 'prompt_id': pid})
        url = 'http://%s:%d/prompt' % (c.par.Host.eval(), int(c.par.Port.eval()))
        S.update(t0=time.perf_counter(), sent_at=now, frame=absTime.frame, prompt_id=pid, kf_id=kf,
                 echo=None, node=None, sigma=sigma, seed=seed, send_ms='')
        _state('inviato ' + kf, True)
        op('webclient1').request(url, 'POST', header={'Content-Type': 'application/json'}, data=body)
        S['send_ms'] = round((time.perf_counter() - t_a) * 1000.0, 1)
        return True
    except Exception as e:
        _log('errore invio: ' + str(e)[:120])
        _state('errore invio: ' + str(e)[:120], False)
        return False


def reset():
    _state('pronto', False)
    S.update(prompt_id=None, kf_id=None, echo=None, node=None, ws_pid=None)


def on_http(statusCode, data):
    code = statusCode.get('code') if isinstance(statusCode, dict) else statusCode
    try:
        txt = data if isinstance(data, str) else bytes(data).decode('utf-8', 'replace')
    except Exception:
        txt = ''
    if code != 200:
        _log('http %s: %s' % (code, txt[:160]))
        _state('ComfyUI ha rifiutato la richiesta (http %s)' % code, False)
        return
    try:
        j = json.loads(txt)
        if j.get('prompt_id'):
            S['prompt_id'] = j['prompt_id']
        if j.get('node_errors'):
            _log('node_errors: ' + json.dumps(j['node_errors'])[:160])
    except Exception:
        pass


def on_http_error(msg):
    if S['busy']:
        _log('errore http: ' + str(msg)[:140])
        _state('ComfyUI non raggiungibile', False)


def on_text(message):
    try:
        m = json.loads(message)
    except Exception:
        return
    t = m.get('type')
    d = m.get('data')
    if not isinstance(d, dict):
        return
    pid = d.get('prompt_id')
    if t == 'executing':
        S['node'] = d.get('node')
        S['ws_pid'] = pid
        return
    if not S['busy'] or pid != S['prompt_id']:
        return
    if t == 'execution_error':
        _log('errore ComfyUI: ' + str(d.get('exception_message'))[:140])
        _state('errore di esecuzione in ComfyUI', False)
    elif t == 'execution_interrupted':
        _log('interrotto')
        _state('interrotto', False)
    elif t == 'execution_success':
        _log('nessuna immagine')
        _state('nessuna immagine ricevuta', False)


def on_binary(contents):
    b = bytes(contents)
    if len(b) < 8:
        return
    kind = struct.unpack('>I', b[:4])[0]
    if kind == 1004:                      # StringtoTD: eco dell'ID del keyframe
        S['echo'] = b[4:].decode('utf-8', 'replace')
        return
    if kind != 1 or S['node'] != OUT_NODE:   # anteprime del sampler e altri eventi
        return
    if not S['busy']:
        return
    if not (S['ws_pid'] == S['prompt_id'] or S['echo'] == 'kf_id=' + str(S['kf_id'])):
        _log('scartato: keyframe di una richiesta precedente')
        return
    t_b = time.perf_counter()
    ms = round((t_b - S['t0']) * 1000.0, 1)
    arr = cv2.imdecode(np.frombuffer(b[8:], dtype=np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        _log('errore: immagine non leggibile', ms)
        _state('immagine non leggibile', False)
        return
    rgba = np.ascontiguousarray(np.flipud(cv2.cvtColor(arr, cv2.COLOR_BGR2RGBA)))
    back = 'kf_b' if S['front'] == 'kf_a' else 'kf_a'
    S['frames'][back] = rgba
    op(back).cook(force=True)
    S['front'] = back
    op('target').par.const0value = 1.0 if back == 'kf_b' else 0.0
    c = parent()
    c.par.Lastms = ms
    c.par.Count = int(c.par.Count.eval()) + 1
    _log('ok', ms, round((time.perf_counter() - t_b) * 1000.0, 1))
    _state('keyframe %s in %d ms' % (S['kf_id'], ms), False)
'''

WEBCLIENT_CB = r'''"""Web Client DAT: risposta di ComfyUI alla richiesta /prompt."""

def onConnect(dat, id):
    return

def onDisconnect(dat, id):
    return

def onResponse(dat, statusCode, headerDict, data, id):
    op('comfy_client').module.on_http(statusCode, data)
    return

def onError(dat, id, url, error):
    op('comfy_client').module.on_http_error(str(error))
    return
'''

WEBSOCKET_CB = r'''"""WebSocket DAT: messaggi di ComfyUI (stato dell'esecuzione e frame binari)."""

def onConnect(dat):
    parent().par.Status = 'websocket connesso'
    return

def onDisconnect(dat):
    parent().par.Status = 'websocket non connesso'
    return

def onReceiveText(dat, rowIndex, message):
    op('comfy_client').module.on_text(message)
    return

def onReceiveBinary(dat, contents):
    op('comfy_client').module.on_binary(contents)
    return

def onReceivePing(dat, contents):
    dat.sendPong(contents)
    return

def onReceivePong(dat, contents):
    return

def onMonitorMessage(dat, message):
    return
'''

SCRIPT_TOP_CB = r'''"""Script TOP: mostra l'ultimo keyframe ricevuto per questo buffer."""
import numpy

def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    a = op('comfy_client').module.S['frames'].get(scriptOp.name)
    if a is None:
        a = numpy.zeros((512, 512, 4), dtype='uint8')
        a[:, :, 3] = 255
    scriptOp.copyNumpyArray(a)
    return

def onGetCookLevel(scriptOp):
    return CookLevel.AUTOMATIC
'''

PAREXEC = r'''"""Pulsante 'Invia ora' del componente."""

def onPulse(par):
    if par.name == 'Send':
        op('comfy_client').module.send()
    elif par.name == 'Reset':
        op('comfy_client').module.reset()
    return
'''

CLOCK_EXEC = r'''"""Invio automatico a intervallo fisso. Da sostituire con il trigger di confine di frase."""

def onOffToOn(channel, sampleIndex, val, prev):
    if parent().par.Active.eval():
        op('comfy_client').module.send()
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


def container(name, comment, x, y):
    """Restituisce (comp, nuovo). Ricrea solo i contenitori in REBUILD."""
    c = ROOT.op(name)
    if c is not None and name not in REBUILD:
        REPORT['riusati'].append(name)
        return c, False
    if c is not None:
        c.destroy()
    c = make(ROOT, baseCOMP, name, x, y)
    c.comment = comment
    REPORT['creati'].append(name)
    return c, True


def callbacks_of(o, text):
    d = o.par.callbacks.eval()
    if d is None:
        d = o.parent().create(textDAT, o.name + '_callbacks')
        d.dock = o
        o.par.callbacks = d.name
    d.text = text
    return d


def table(parent_comp, name, rows, x=0, y=0):
    t = make(parent_comp, tableDAT, name, x, y)
    t.clear()
    for r in rows:
        t.appendRow(r)
    return t


def const_chop(parent_comp, name, channels, x=0, y=0):
    k = make(parent_comp, constantCHOP, name, x, y)
    try:
        k.seq.const.numBlocks = len(channels)
    except Exception:
        pass
    for i, ch in enumerate(channels):
        setp(k, **{'const%dname' % i: ch, 'const%dvalue' % i: 0})
    return k


# ---------------------------------------------------------------- contenitori

def build():
    others = [n for n in ROOT.children if n.name not in NAMES]
    y0 = (min([n.nodeY for n in others]) if others else 0) - 450
    x0 = min([n.nodeX for n in others]) if others else 0
    pos = {n: (x0 + i * 220, y0) for i, n in enumerate(NAMES)}

    c, new = container('audio_in', 'Audio Device In, somma in mono. Uscita: Null CHOP audio. DA FARE: segnaposto.', *pos['audio_in'])
    if new:
        k = const_chop(c, 'segnaposto', ['chan1'])
        make(c, nullCHOP, 'audio', 200, 0).inputConnectors[0].connect(k)

    c, new = container('analysis_fast', 'EssentiaTD e OSC In (/ludwig/...). Uscita: Null CHOP fast_bus. DA FARE: segnaposto.', *pos['analysis_fast'])
    if new:
        k = const_chop(c, 'segnaposto', ['onset', 'loudness', 'centroid', 'beat_phase', 'beat_confidence'])
        make(c, nullCHOP, 'fast_bus', 200, 0).inputConnectors[0].connect(k)

    c, new = container('analysis_slow', 'Aggregazione per frase. Uscita: Table DAT phrase_summary. DA FARE.', *pos['analysis_slow'])
    if new:
        table(c, 'phrase_summary', [['frase', 'inizio_s', 'fine_s', 'loudness_media', 'loudness_pendenza',
                                     'centroide_medio', 'densita_onset', 'tonalita', 'stabilita_tempo']])

    c, new = container('mapping', 'Tabella di mapping e profilo utente. Uscita: Null CHOP viz_params. DA FARE: valori da definire con i partecipanti.', *pos['mapping'])
    if new:
        table(c, 'mapping_table', [
            ['descrittore', 'parametro', 'strato', 'minimo', 'massimo', 'curva', 'lisciatura'],
            ['onset', 'emissione di particelle', 'ritmico', '', '', '', ''],
            ['loudness', 'dimensione e densita', 'ritmico', '', '', '', ''],
            ['centroide', 'luminosita e nitidezza dei bordi', 'ritmico, ai_live', '', '', '', ''],
            ['altezza', 'posizione verticale', 'ritmico', '', '', '', ''],
            ['dissonanza', 'turbolenza', 'ritmico, ai_live', '', '', '', ''],
            ['fase_beat', 'pulsazione lenta della scala (sopra soglia di confidenza)', 'ritmico', '', '', '', ''],
            ['pendenza_loudness', 'espansione graduale', 'ai_live', '', '', '', ''],
            ['croma_tonalita', 'palette', 'semantico', '', '', '', ''],
            ['cambio_sezione', 'nuovo keyframe e nuovo prompt', 'semantico', '', '', '', ''],
        ])
        k = const_chop(c, 'segnaposto', ['emissione', 'scala', 'turbolenza'], 0, -150)
        make(c, nullCHOP, 'viz_params', 200, -150).inputConnectors[0].connect(k)

    c, new = container('layer_rhythm', 'Particelle e shader. Uscite: rhythm_out (1080p), control_out (512x512). SEGNAPOSTO: rumore animato, da sostituire.', *pos['layer_rhythm'])
    if new:
        # Rumore calcolato sulla GPU (simplex). I tipi sparse, hermite, harmonic, random e alligator
        # girano sulla CPU: a 1080p il tipo sparse costa circa 200 ms per frame.
        n = make(c, noiseTOP, 'segnaposto_rumore', 0, 0)
        setp(n, type='simplex3d', period=0.18, harmon=0, amp=0.5, offset=0.5, mono=True,
             outputresolution='custom', resolutionw=1920, resolutionh=1080)
        expr(n, 'tz', 'absTime.seconds * 0.08')
        lv = make(c, levelTOP, 'punti', 200, 0)
        lv.inputConnectors[0].connect(n)
        setp(lv, inlow=0.80, inhigh=0.86)
        col = make(c, constantTOP, 'colore', 200, -150)
        setp(col, colorr=1.0, colorg=0.72, colorb=0.36, outputresolution='custom', resolutionw=16, resolutionh=16)
        tint = make(c, compositeTOP, 'tinta', 400, 0)
        tint.inputConnectors[0].connect(lv)
        tint.inputConnectors[1].connect(col)
        setp(tint, operand='multiply', size='input1')
        make(c, nullTOP, 'rhythm_out', 600, 0).inputConnectors[0].connect(tint)
        fit = make(c, fitTOP, 'control_fit', 600, -150)
        fit.inputConnectors[0].connect(tint)
        setp(fit, fit='fitoutside', outputresolution='custom', resolutionw=512, resolutionh=512)
        make(c, nullTOP, 'control_out', 800, -150).inputConnectors[0].connect(fit)

    c, new = container('layer_ai_live', 'StreamDiffusion (Schema C, variante B). Uscita: Null TOP ai_live_out. Fase successiva: segnaposto nero.', *pos['layer_ai_live'])
    if new:
        k = make(c, constantTOP, 'segnaposto', 0, 0)
        setp(k, colorr=0, colorg=0, colorb=0, outputresolution='custom', resolutionw=512, resolutionh=512)
        make(c, nullTOP, 'ai_live_out', 200, 0).inputConnectors[0].connect(k)

    c, new = container('log', 'Registrazione video e CSV. Per ora: tabella kf_log dei keyframe.', *pos['log'])
    if new:
        table(c, 'kf_log', [['kf_id', 'frame', 't_s', 'latenza_ms', 'invio_ms', 'ricezione_ms', 'sigma', 'seed', 'stato', 'prompt_id']])

    c, new = container('layer_semantic', 'Schema A: keyframe da ComfyUI via API, dissolvenza tra keyframe. Uscita: Null TOP semantic_out.', *pos['layer_semantic'])
    if new:
        build_semantic(c)

    c, new = container('comp', 'Compositing e uscita. Per ora: somma a schermo dei tre strati a 1080p. DA FARE: limitatore di luminanza, finestra di uscita.', *pos['comp'])
    if new:
        ins = []
        for i, (nm, src) in enumerate([('in_semantic', '../layer_semantic/semantic_out'),
                                       ('in_ai_live', '../layer_ai_live/ai_live_out'),
                                       ('in_rhythm', '../layer_rhythm/rhythm_out')]):
            s = make(c, selectTOP, nm, 0, -i * 150)
            setp(s, top=src)
            ins.append(s)
        cp = make(c, compositeTOP, 'strati', 250, -150)
        for i, s in enumerate(ins):
            cp.inputConnectors[i].connect(s)
        setp(cp, operand='screen', prefit='fitoutside', outputresolution='custom', resolutionw=1920, resolutionh=1080)
        make(c, nullTOP, 'out', 450, -150).inputConnectors[0].connect(cp)


def build_semantic(c):
    # --- parametri del componente
    page = c.appendCustomPage('Keyframe')
    p = page.appendToggle('Active', label='Invio automatico')[0]
    p.default = False
    p.val = False
    page.appendPulse('Send', label='Invia ora')
    p = page.appendStr('Prompt', label='Prompt')[0]
    p.default = PROMPT
    p.val = PROMPT
    p = page.appendFloat('Sigma', label='Sigma (forza IA)')[0]
    p.default = 4.4
    p.val = 4.4
    p.min, p.clampMin, p.max, p.clampMax = 0.03, True, 14.6, True
    p.normMin, p.normMax = 1.5, 8.0
    p = page.appendInt('Seed', label='Seed')[0]
    p.default = 1207
    p.val = 1207
    p.min, p.clampMin = 0, True
    p.normMin, p.normMax = 0, 9999
    p = page.appendFloat('Interval', label='Intervallo (s)')[0]
    p.default = 3.0
    p.val = 3.0
    p.min, p.clampMin = 0.5, True
    p.normMin, p.normMax = 1.0, 10.0
    p = page.appendFloat('Fade', label='Dissolvenza (s)')[0]
    p.default = 1.0
    p.val = 1.0
    p.min, p.clampMin = 0.05, True
    p.normMin, p.normMax = 0.1, 3.0
    p = page.appendFloat('Timeout', label='Timeout (s)')[0]
    p.default = 10.0
    p.val = 10.0
    p.min, p.clampMin = 1.0, True
    p.normMin, p.normMax = 2.0, 30.0
    page.appendPulse('Reset', label='Azzera stato')

    page = c.appendCustomPage('ComfyUI')
    p = page.appendStr('Host', label='Host')[0]
    p.default = '127.0.0.1'
    p.val = '127.0.0.1'
    p = page.appendInt('Port', label='Porta')[0]
    p.default = 8188
    p.val = 8188
    p.normMin, p.normMax = 1, 65535
    p = page.appendStr('Clientid', label='Client ID')[0]
    p.default = 'ludwig-td'
    p.val = 'ludwig-td'
    p = page.appendOP('Logtable', label='Tabella di log')[0]
    p.default = 'log/kf_log'      # relativo al contenitore che ospita layer_semantic
    p.val = 'log/kf_log'

    page = c.appendCustomPage('Stato')
    for name, label, kind in [('Busy', 'Richiesta in corso', 'toggle'), ('Status', 'Stato', 'str'),
                              ('Lastms', 'Ultima latenza (ms)', 'float'), ('Count', 'Keyframe ricevuti', 'int')]:
        if kind == 'toggle':
            p = page.appendToggle(name, label=label)[0]
        elif kind == 'str':
            p = page.appendStr(name, label=label)[0]
        elif kind == 'float':
            p = page.appendFloat(name, label=label)[0]
            p.normMax = 3000
        else:
            p = page.appendInt(name, label=label)[0]
            p.normMax = 1000
        p.readOnly = True
    c.par.Status = 'pronto'

    # --- ingresso: immagine di controllo
    sel = make(c, selectTOP, 'control_in', 0, 300)
    setp(sel, top='../layer_rhythm/control_out')
    fit = make(c, fitTOP, 'control_512', 200, 300)
    fit.inputConnectors[0].connect(sel)
    setp(fit, fit='fitoutside', outputresolution='custom', resolutionw=512, resolutionh=512)

    # --- scambio con ComfyUI
    wf = make(c, textDAT, 'workflow_api', 0, 100)
    wf.text = json.dumps(WORKFLOW, indent=2, ensure_ascii=False)
    cl = make(c, textDAT, 'comfy_client', 200, 100)
    cl.text = COMFY_CLIENT
    wc = make(c, webclientDAT, 'webclient1', 400, 100)
    setp(wc, timeout=15000)
    callbacks_of(wc, WEBCLIENT_CB)
    ws = make(c, websocketDAT, 'websocket1', 600, 100)
    setp(ws, active=False)
    callbacks_of(ws, WEBSOCKET_CB)
    expr(ws, 'netaddress', "parent().par.Host.eval() + '/ws?clientId=' + parent().par.Clientid.eval()")
    expr(ws, 'port', 'parent().par.Port')
    setp(ws, active=True)

    # --- comandi
    pe = make(c, parameterexecuteDAT, 'parexec1', 800, 100)
    pe.text = PAREXEC
    expr(pe, 'op', 'parent()')
    setp(pe, pars='Send Reset', custom=True, builtin=False, valuechange=False, onpulse=True)
    lfo = make(c, lfoCHOP, 'clock', 800, -50)
    setp(lfo, wavetype='square', amp=0.5, offset=0.5)
    expr(lfo, 'frequency', '1.0 / max(0.5, parent().par.Interval.eval())')
    ce = make(c, chopexecuteDAT, 'clock_exec', 1000, -50)
    ce.text = CLOCK_EXEC
    setp(ce, chop='clock', offtoon=True, valuechange=False)

    # --- uscita: due buffer e dissolvenza
    a = make(c, scriptTOP, 'kf_a', 0, -200)
    callbacks_of(a, SCRIPT_TOP_CB)
    b = make(c, scriptTOP, 'kf_b', 0, -400)
    callbacks_of(b, SCRIPT_TOP_CB)
    tg = const_chop(c, 'target', ['cross'], 200, -550)
    fd = make(c, filterCHOP, 'fade', 400, -550)
    fd.inputConnectors[0].connect(tg)
    setp(fd, type='box', widthunit='seconds')
    expr(fd, 'width', 'parent().par.Fade')
    cr = make(c, crossTOP, 'cross1', 300, -300)
    cr.inputConnectors[0].connect(a)
    cr.inputConnectors[1].connect(b)
    expr(cr, 'cross', "op('fade')['cross']")
    make(c, nullTOP, 'semantic_out', 500, -300).inputConnectors[0].connect(cr)


NAMES = ['audio_in', 'analysis_fast', 'analysis_slow', 'mapping', 'layer_rhythm',
         'layer_ai_live', 'layer_semantic', 'comp', 'log']

build()

# controllo finale: errori dei nodi e riferimenti tra contenitori
REPORT['errori'] = {n: ROOT.op(n).errors(recurse=True) for n in NAMES if ROOT.op(n) is not None and ROOT.op(n).errors(recurse=True)}
_sem = ROOT.op('layer_semantic')
REPORT['riferimenti'] = {
    'controllo': str(_sem.op('control_in').par.top.eval()),
    'log': str(_sem.par.Logtable.eval()),
    'comandi': str(_sem.op('parexec1').par.op.eval()),
}
print('LUDWIG build:', json.dumps(REPORT, ensure_ascii=False))
