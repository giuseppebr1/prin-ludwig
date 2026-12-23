"""LUDWIG - montaggio del segno della Tabella_LUDWIG_v2 in TouchDesigner (generato da make_build.py: non modificare a mano).

Come si lancia, dal Textport di TouchDesigner con il progetto LUDWIG_PRIN aperto:
    exec(open(r'<cartella>/ludwig_build_segno.py', encoding='utf-8').read())

Che cosa fa (aggiunge e aggiorna, non distrugge nulla; si puo' rilanciare):
- emotion_model : dai canali del ricevitore PRIN a Energia, Piacevolezza, Tensione, direzione, eventi e parametri
                  grafici. I numeri stanno nella tabella 'mappa'.
- layer_sign    : la scena: una palla di particelle, eventi che se ne staccano, bordo nel colore medio. Dalla versione 0.5 la palla
                  puo' essere 'la figura': la sua materia si raccoglie sulle linee nodali di una figura di vibrazione decisa
                  dalla musica (interruttore 'Figura' in emotion_model; spento, torna la palla di prima con la sua generazione).
- prin_replay   : riproduzione dei descrittori registrati dal motore PRIN sui due brani dello studio (strumento di prova).
                  Con 'Audio' acceso fa anche sentire il brano, agganciato ai dati.
- comp          : selettore 'Segno' tra il segno nuovo e gli strati della prima versione, che restano intatti.
- layer_semantic_b: lo strato generato con ComfyUI, Schema B. Manda a ComfyUI una guida a colori, una maschera del
                  nucleo e cio' che la regia ricava dallo stato emotivo (pesi di sei testi, sigma, seme); riceve
                  un'immagine 1024x576 che entra nella scena a colori e torna a ComfyUI come punto di partenza
                  della successiva. Testi e numeri nella tabella 'generazione'. Interruttore: 'Atmosfera' in layer_sign.
- layer_semantic: lo strato della prima versione torna com'era (controllo dello strato ritmico, suo prompt, spento).
- mapping/eventi: passa gli attacchi accettati anche al modello. analysis_fast/prin: Strengthmin da 200 a 55.
"""
import json, hashlib, os, unicodedata

CARTELLA = project.folder
ROOT = op('/project1')
REPORT = {'creati': [], 'parametri_mancanti': [], 'riferimenti': {}, 'note': [], 'sha': {}}

MODELLO = r'''"""LUDWIG - modello emotivo della Tabella_LUDWIG_v2.

Dai canali del ricevitore PRIN a tre dimensioni (Energia, Piacevolezza, Tensione, tutte 0-1), alla direzione,
agli eventi e ai parametri grafici della sezione 3b della tabella. Python puro: lo stesso file gira dentro
TouchDesigner e nelle prove fuori linea.

Scostamenti dalla tabella, decisi nel collaudo:
- attack rate: non quello del motore (conta il rumore di fondo) ma gli attacchi accettati dal ricevitore
  negli ultimi 2 s; onset strength al netto della sua mediana sugli ultimi 2 s;
- flatness: il motore non la calcola, i pesi restanti sono riscalati;
- lisciatura esponenziale (costante di tempo = meta' della finestra della tabella), indipendente dai frame.
Tutti i numeri stanno in MAPPA: in TouchDesigner sono la tabella 'mappa', modificabile.
"""
import math
from collections import deque

MAPPA = [
    ('map_version', 'mappa-0.2 / tabella-v2 / PRIN 27e510f / soglie su 2 brani', 'versione della mappa: cambiarla a ogni modifica'),
    # soglie fisse p2-p98 (sezione 1b): due brani dello studio, flusso del motore a 20 ms visto dal ricevitore a 60 fps
    ('volume_p2', -66.9, 'dBFS'), ('volume_p98', -13.5, 'dBFS'),
    ('centroid_p2', 334.2, 'Hz'), ('centroid_p98', 2730.2, 'Hz'),
    ('attacchi_p2', 0.0, 'attacchi accettati al secondo'), ('attacchi_p98', 3.5, ''),
    ('onset_p2', 0.0, 'onset strength al netto della mediana'), ('onset_p98', 20.6, ''),
    ('majorness_p2', -0.305, ''), ('majorness_p98', 0.276, ''),
    ('key_p2', 0.330, 'key clarity'), ('key_p98', 0.845, ''),
    ('sorpresa_p2', 8.91, 'bit, media delle serie D-REX valide'), ('sorpresa_p98', 11.30, ''),
    ('crescendo_p2', 0.0, 'dB al secondo'), ('crescendo_p98', 11.7, ''),
    ('direzione_ref', 0.09, 'pendenza della Piacevolezza che vale direzione = 1 (al secondo)'),
    # pesi (sezione 1c); la somma di ogni gruppo viene riportata a 1
    ('wE_volume', 0.35, 'Energia'), ('wE_attacchi', 0.25, ''), ('wE_onset', 0.20, ''), ('wE_centroid', 0.20, ''),
    ('wP_majorness', 0.45, 'Piacevolezza (flatness 0.25 non disponibile)'), ('wP_key', 0.30, ''),
    ('wT_key', 0.35, 'Tensione: 1 - key clarity (flatness 0.20 non disponibile)'), ('wT_sorpresa', 0.0, 'tabella: 0.30. Azzerato dopo il collaudo: sui due brani va contro il dato degli ascoltatori; la sorpresa resta per gli eventi'), ('wT_crescendo', 0.15, ''),
    # tempi
    ('tau_lento', 1.5, 's: strato lento (media di circa 3 s)'), ('tau_direzione', 2.0, 's: Piacevolezza per la direzione (circa 4 s)'),
    ('finestra', 2.0, 's: finestra di attacchi, mediana onset, crescendo, direzione'),
    ('tau_volume', 0.3, 's: volume per crescendo'), ('tau_scala', 0.25, 's: volume per la scala della palla'),
    ('tau_colore', 2.0, 's: colore (circa 4 s)'), ('tau_bordo', 18.0, 's: colore medio del bordo'), ('dt_max', 0.1, 's: passo massimo dopo una pausa'),
    # eventi (sezione 1d)
    ('livello_min', -55.0, 'dBFS: sotto questo livello di picco non ci sono eventi ne centroide'),
    ('evento_strength', 58.0, 'strength minima di un attacco che diventa evento'),
    ('evento_sorpresa', 10.5, 'bit: soglia del picco di sorpresa'), ('eventi_max', 3.0, 'eventi al secondo, limite di accessibilita'),
    ('forza_min', 0.25, 'forza di un evento al livello piu basso'),
    # resa: grandezze fisiche della scena
    ('raggio_min', 0.10, 'raggio della palla, frazione dell altezza'), ('raggio_max', 0.30, ''), ('raggio_crescendo', 0.04, ''),
    ('quota_max', 0.16, 'spostamento verticale massimo, frazione dell altezza'),
    ('vel_min', 0.05, 'cicli al secondo del moto delle particelle'), ('vel_max', 0.50, ''),
    ('rot_min', 0.01, 'giri al secondo della palla'), ('rot_max', 0.10, ''), ('salita_velocita', 0.2, 'velocita in piu quando la direzione sale'),
    # colore: catena dell allegato al report, con scale fisse
    # neutro e scala ancorati alle medie VAS dei 24 ascoltatori (valenza 57,1 / 71,3; attivazione 62,6 / 73,1): se cambiano pesi o soglie vanno ricalcolati
    ('col_P0', 0.316, 'Piacevolezza che vale valenza 50'), ('col_Pscala', 0.311, '25 punti di valenza'),
    ('col_E0', 0.233, 'Energia che vale attivazione 50'), ('col_Escala', 0.265, '25 punti di attivazione'),
    ('col_Bref', 1.74, 'luminosita: valore che satura (p98 sui due brani)'), ('col_Sref', 3.1, 'croma: valore che satura (p98 sui due brani)'),
    ('L_mid', 50.0, 'CIELAB'), ('L_half', 34.0, ''), ('C_mid', 46.0, ''), ('C_half', 24.0, ''),
    ('warm_scala', 0.373, 'giallo-blu pieno a questa distanza dal neutro (30 punti di valenza)'),
    ('col_T0', 0.43, 'Tensione neutra (mediana sui due brani)'), ('col_Tref', 0.24, ''), ('a_pos', 1.0, 'lato rosso'), ('a_neg', 0.0, 'lato verde: allegato 0.30; azzerato, con questa Tensione dava un giallo oliva'), ('a_gain', 0.8, ''),
    ('L_segno_min', 55.0, 'luminosita minima del segno: garantisce il contrasto 4,5:1'), ('L_segno_max', 88.0, ''),
    ('fondo_L_max', 6.0, 'luminosita del fondo a tensione nulla'), ('fondo_L_min', 2.0, 'a tensione piena'), ('bordo_L', 26.0, ''),
]
OUT = ['energia', 'piacevolezza', 'tensione', 'direzione', 'evento', 'eventi', 'volume', 'crescendo', 'sorpresa', 'attacchi', 'udibile',
       'curvature', 'brightness', 'saturation', 'glow', 'density', 'speed', 'motion_amount', 'rotation_speed', 'turbulence',
       'turbulence_scale', 'background_tint', 'vertical_drift', 'shape_scale', 'lifetime',
       'raggio', 'quota', 'fase', 'rotazione',
       'color_ar', 'color_ag', 'color_ab', 'color_br', 'color_bg', 'color_bb',
       'bordo_r', 'bordo_g', 'bordo_b', 'fondo_r', 'fondo_g', 'fondo_b']
DREX = ('rms', 'centroid', 'onset_strength')


def config(over=None):
    """Valori di serie, con sopra quelli della tabella (anche come testo). Celle vuote e voci ignote non contano."""
    cfg = {k: v for k, v, _ in MAPPA}
    for k, v in (over or {}).items():
        if k not in cfg or v is None or str(v).strip() == '':
            continue
        if isinstance(cfg[k], str):
            cfg[k] = str(v)
        else:
            try:
                cfg[k] = float(v)
            except ValueError:
                pass
    return cfg


def clip(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def _finv(t):
    return t ** 3 if t > 6 / 29 else 3 * (6 / 29) ** 2 * (t - 4 / 29)


def _lin(L, a, b):
    fy = (L + 16) / 116
    X, Y, Z = 0.95047 * _finv(fy + a / 500), _finv(fy), 1.08883 * _finv(fy - b / 200)
    return (3.2406 * X - 1.5372 * Y - 0.4986 * Z, -0.9689 * X + 1.8758 * Y + 0.0415 * Z, 0.0557 * X - 0.2040 * Y + 1.0570 * Z)


def lab_to_srgb(L, a, b):
    """CIELAB (D65) -> sRGB 0-1. Fuori gamma si riduce il croma e si tiene la luminosita', da cui dipende il contrasto."""
    for _ in range(24):
        lin = _lin(L, a, b)
        if min(lin) >= -1e-4 and max(lin) <= 1.0001:
            break
        a, b = a * 0.9, b * 0.9
    return tuple(12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in (clip(v) for v in lin))


def lab(P, E, T, c):
    """Colore del segno in CIELAB: Piacevolezza -> giallo/blu e luminosita', Energia -> croma, Tensione -> rosso."""
    Pv, Av = (P - c['col_P0']) / c['col_Pscala'], (E - c['col_E0']) / c['col_Escala']
    det = 0.69 * 0.60 - 0.22 * (-0.31)
    Bz, Sz = (0.60 * Pv - 0.22 * Av) / det, (0.31 * Pv + 0.69 * Av) / det          # Valdez e Mehrabian
    L = c['L_mid'] + c['L_half'] * clip(Bz / c['col_Bref'], -1, 1)
    C = c['C_mid'] + c['C_half'] * clip(Sz / c['col_Sref'], -1, 1)
    warm = clip((P - c['col_P0']) / c['warm_scala'], -1, 1)
    rough = clip((T - c['col_T0']) / c['col_Tref'], -1, 1)
    ua = c['a_pos'] * rough if rough >= 0 else c['a_neg'] * rough
    lo, hi = c['L_mid'] - c['L_half'], c['L_mid'] + c['L_half']
    Ls = c['L_segno_min'] + (L - lo) / (hi - lo) * (c['L_segno_max'] - c['L_segno_min'])
    return Ls, C * ua * c['a_gain'], C * warm


def _resa(L, a, b, T, c, a_bordo=None, b_bordo=None):
    Lf = c['fondo_L_max'] - (c['fondo_L_max'] - c['fondo_L_min']) * clip(T)
    ab, bb = (a, b) if a_bordo is None else (a_bordo, b_bordo)
    return {'color_a': lab_to_srgb(L, a, b), 'color_b': lab_to_srgb(min(94.0, L + 15.0), 0.55 * a, 0.55 * b),
            'fondo': lab_to_srgb(Lf, 0.12 * a, 0.12 * b), 'bordo': lab_to_srgb(c['bordo_L'], 0.8 * ab, 0.8 * bb)}


def colori(P, E, T, cfg):
    """Colori per una terna ferma di valori (senza lisciatura nel tempo)."""
    L, a, b = lab(P, E, T, cfg)
    return _resa(L, a, b, T, cfg)


class Modello:
    def __init__(self, cfg=None):
        self.cfg = config(cfg)
        self.reset()

    def reset(self):
        self.s = {'t': None, 'E': 0.0, 'P': 0.5, 'T': 0.25, 'P4': None, 'maj': 0.5, 'key': 0.5, 'loud_s': None, 'vol_s': 0.0,
                  'cres_s': 0.0, 'sopra': False, 'n': 0, 'fase': 0.0, 'rot': 0.0, 'lab': None, 'bordo': None, 'aud': False}
        self.att, self.ons, self.loud, self.p4, self.ev = deque(), deque(), deque(), deque(), deque()

    def norm(self, x, nome):
        lo, hi = self.cfg[nome + '_p2'], self.cfg[nome + '_p98']
        return 0.0 if hi <= lo else clip((x - lo) / (hi - lo))

    def _evento(self, t, loud_db):
        """Un evento passa solo se nell'ultimo secondo ce ne sono stati meno di eventi_max. Restituisce la forza o None."""
        while self.ev and self.ev[0] <= t - 1.0:
            self.ev.popleft()
        if len(self.ev) >= int(self.cfg['eventi_max']):
            return None
        self.ev.append(t)
        self.s['n'] += 1
        f0 = self.cfg['forza_min']
        return f0 + (1.0 - f0) * self.norm(loud_db, 'volume')

    def attacco(self, now, strength, loud_db):
        """Un attacco accettato dal ricevitore: conta per l'Energia; se abbastanza forte diventa un evento."""
        self.att.append(now)
        if strength < self.cfg['evento_strength']:
            return None
        return self._evento(now, loud_db)

    def step(self, now, ch):
        c, s = self.cfg, self.s
        g = lambda k: float(ch.get(k, 0.0))
        dt = 0.0 if s['t'] is None else clip(now - s['t'], 0.0, c['dt_max'])
        s['t'] = now
        k = lambda tau: 1.0 - math.exp(-dt / tau) if tau > 0 else 1.0
        win = c['finestra']
        loud = max(float(ch.get('loudness', -120.0)), -120.0)          # canale assente = silenzio
        aud = max(loud, float(ch.get('loud_peak', loud))) >= c['livello_min']
        s['aud'] = aud

        # --- Energia
        vol = self.norm(loud, 'volume')
        while self.att and self.att[0] < now - win:
            self.att.popleft()
        rate = len(self.att) / win
        self.ons.append((now, g('onset_strength')))
        while self.ons[0][0] < now - win:
            self.ons.popleft()
        vals = sorted(v for _, v in self.ons)
        netto = max(0.0, g('onset_strength') - vals[len(vals) // 2]) if aud else 0.0
        wE = c['wE_volume'] + c['wE_attacchi'] + c['wE_onset'] + c['wE_centroid']
        E = (c['wE_volume'] * vol + c['wE_attacchi'] * self.norm(rate, 'attacchi') + c['wE_onset'] * self.norm(netto, 'onset')
             + c['wE_centroid'] * (self.norm(g('centroid'), 'centroid') if aud else 0.0)) / (wE or 1.0)

        # --- Piacevolezza: l'ultimo valore valido resta
        if g('majorness_valid'):
            s['maj'] = self.norm(g('majorness'), 'majorness')
        if g('key_valid'):
            s['key'] = self.norm(g('key_clarity'), 'key')
        P = (c['wP_majorness'] * s['maj'] + c['wP_key'] * s['key']) / ((c['wP_majorness'] + c['wP_key']) or 1.0)

        # --- Tensione
        bits = [g('drex_%s_surprisal' % f) for f in DREX if g('drex_%s_valid' % f)]
        bit = sum(bits) / len(bits) if bits else None
        sor = self.norm(bit, 'sorpresa') if (bit is not None and aud) else 0.0
        lc = max(loud, c['volume_p2'])
        s['loud_s'] = lc if s['loud_s'] is None else s['loud_s'] + (lc - s['loud_s']) * k(c['tau_volume'])
        self.loud.append((now, s['loud_s']))
        while self.loud[0][0] < now - win:
            self.loud.popleft()
        cres = self.norm(max(0.0, (s['loud_s'] - self.loud[0][1]) / win), 'crescendo')
        T = (c['wT_key'] * (1.0 - s['key']) + c['wT_sorpresa'] * sor + c['wT_crescendo'] * cres) / ((c['wT_key'] + c['wT_sorpresa'] + c['wT_crescendo']) or 1.0)

        # --- strato lento
        a = k(c['tau_lento'])
        s['E'] += (E - s['E']) * a
        s['P'] += (P - s['P']) * a
        s['T'] += (T - s['T']) * a
        s['P4'] = P if s['P4'] is None else s['P4'] + (P - s['P4']) * k(c['tau_direzione'])
        self.p4.append((now, s['P4']))
        while self.p4[0][0] < now - win:
            self.p4.popleft()
        d = clip((s['P4'] - self.p4[0][1]) / win / c['direzione_ref'], -1.0, 1.0) if c['direzione_ref'] > 0 else 0.0
        s['vol_s'] += (vol - s['vol_s']) * k(c['tau_scala'])
        s['cres_s'] += (cres - s['cres_s']) * k(c['tau_scala'])

        # --- evento da picco di sorpresa (fronte di salita)
        sopra = bit is not None and aud and bit >= c['evento_sorpresa']
        evento = (self._evento(now, loud) or 0.0) if (sopra and not s['sopra']) else 0.0
        s['sopra'] = sopra
        s['dbg'] = {'netto': netto, 'rate': rate, 'bit': bit, 'cres': max(0.0, (s['loud_s'] - self.loud[0][1]) / win),
                    'pend': (s['P4'] - self.p4[0][1]) / win}

        # --- parametri grafici (sezione 3b)
        En, Pn, Tn = s['E'], s['P'], s['T']
        drift = d if d < 0 else 0.5 * d
        speed = clip(En + c['salita_velocita'] * max(d, 0.0))
        s['fase'] += dt * (c['vel_min'] + (c['vel_max'] - c['vel_min']) * speed)
        s['rot'] += dt * (c['rot_min'] + (c['rot_max'] - c['rot_min']) * En)
        L, la, lb = lab(Pn, En, Tn, c)
        kc = k(c['tau_colore'])
        s['lab'] = (L, la, lb) if s['lab'] is None else tuple(o + (n - o) * kc for o, n in zip(s['lab'], (L, la, lb)))
        kb = k(c['tau_bordo'])
        s['bordo'] = s['lab'][1:] if s['bordo'] is None else tuple(o + (n - o) * kb for o, n in zip(s['bordo'], s['lab'][1:]))
        col = _resa(s['lab'][0], s['lab'][1], s['lab'][2], Tn, c, s['bordo'][0], s['bordo'][1])
        out = {'energia': En, 'piacevolezza': Pn, 'tensione': Tn, 'direzione': d, 'evento': evento, 'eventi': float(s['n']),
               'volume': s['vol_s'], 'crescendo': cres, 'sorpresa': sor, 'attacchi': rate, 'udibile': float(aud),
               'curvature': 0.6 * Pn + 0.4 * (1.0 - Tn), 'brightness': Pn, 'saturation': En, 'glow': En, 'density': En, 'speed': speed,
               'motion_amount': En, 'rotation_speed': En, 'turbulence': Tn, 'turbulence_scale': Tn, 'background_tint': 1.0 - Tn,
               'vertical_drift': drift, 'shape_scale': clip(0.8 * s['vol_s'] + 0.2 * s['cres_s']), 'lifetime': 1.0 - En,
               'raggio': c['raggio_min'] + (c['raggio_max'] - c['raggio_min']) * s['vol_s'] + c['raggio_crescendo'] * s['cres_s'],
               'quota': c['quota_max'] * drift, 'fase': s['fase'], 'rotazione': s['rot']}
        for nome, chiave in (('color_a', 'color_a'), ('color_b', 'color_b'), ('bordo_', 'bordo'), ('fondo_', 'fondo')):
            for comp, v in zip('rgb', col[chiave]):
                out[nome + comp] = float(v)
        return {n: float(out[n]) for n in OUT}
'''
MOTORE = r'''"""LUDWIG - modello emotivo in TouchDesigner: tiene l'istanza del modello, le passa canali e attacchi e fa
nascere gli eventi del segno. Il calcolo sta nel DAT 'modello', i numeri nella tabella 'mappa'.
Dalla versione 0.5 tiene anche la figura (DAT 'figura_mod', tabella 'figura'): la fa avanzare a ogni frame e, se il
parametro Figura e' acceso, le lascia i colori (le nove schede della tabella) e la misura della palla."""
SEGNO = '../layer_sign/events_writer'
M = {'m': None}
F = {'f': None}
COLORI = (('color_a', 'pal_a'), ('color_b', 'pal_b'), ('bordo_', 'pal_e'), ('fondo_', 'pal_f'))
A = {'segno': None, 'n': 0, 'n0': 0, 't0': None, 'pausa': False}
V = {'vita': 0.5}    # durata degli eventi: il 'lifetime' del modello all'ultimo passo (prima del primo passo, quella di mezzo)
FINESTRA = 2.0       # secondi tra un controllo e l'altro della guardia
MINIMO = 10          # passi del modello nella finestra sotto i quali l'uscita si considera non visualizzata


def modello():
    if M['m'] is None:
        ricarica()
    return M['m']


def ricarica():
    """Ricrea il modello con i valori della tabella 'mappa'. Le lisciature ripartono; fase e rotazione no."""
    t = op('mappa')
    cfg = {t[r, 0].val: t[r, 1].val for r in range(1, t.numRows)}
    nuovo = op('modello').module.Modello(cfg)
    if M['m'] is not None:
        nuovo.s['fase'], nuovo.s['rot'] = M['m'].s['fase'], M['m'].s['rot']
    M['m'] = nuovo
    parent().par.Versione = nuovo.cfg['map_version']
    return nuovo


def figura():
    """L'istanza della figura, o None se il modulo non c'e'."""
    if F['f'] is None:
        ricarica_figura()
    return F['f']


def ricarica_figura(azzera=False):
    """Ricrea la figura con i valori della tabella 'figura'. Giro, caduta e colori non ripartono, a meno che non lo si chieda."""
    mod, t = op('figura_mod'), op('figura')
    if mod is None:
        return None
    cfg = {t[r, 0].val: t[r, 1].val for r in range(1, t.numRows)} if t is not None else {}
    nuova = mod.module.Figura(cfg)
    if F['f'] is not None and not azzera:
        nuova.s.update(F['f'].s)
        nuova.attesi = list(F['f'].attesi)
    F['f'] = nuova
    return nuova


def accesa():
    p = getattr(parent().par, 'Figura', None)
    return p is not None and bool(p.eval()) and op('figura_mod') is not None


def nomi():
    """I canali che escono dal modello, nell'ordine: quelli del modello, poi quelli della figura."""
    mod = op('figura_mod')
    return list(op('modello').module.OUT) + (list(mod.module.FIG_OUT) if mod is not None else [])


def _figura(out, ch):
    """Aggiunge alle uscite quelle della figura. Con la figura accesa i colori sono quelli delle schede e la palla e' piu' grande."""
    c = parent()
    mod = op('figura_mod')
    if mod is None:
        return out, None
    try:
        f = figura()
        fig = f.step(absTime.seconds, ch, out)
        scheda = f.scheda()
    except Exception as e:                # la figura non deve mai fermare il modello
        fig, scheda = {n: 0.0 for n in mod.module.FIG_OUT}, 'errore nella figura: %r' % (e,)
        out = dict(out)
        out.update(fig)
        if getattr(c.par, 'Scheda', None) is not None and c.par.Scheda.eval() != scheda:
            c.par.Scheda = scheda
        return out, None
    out = dict(out)
    out.update(fig)
    if getattr(c.par, 'Scheda', None) is not None and c.par.Scheda.eval() != scheda:
        c.par.Scheda = scheda
    if not accesa():
        return out, None
    for a, b in COLORI:
        for k in 'rgb':
            out[a + k] = fig[b + k]
    out['raggio'] = out['raggio'] * f.cfg['raggio_scala']
    out['quota'] = out['quota'] * f.cfg['quota_scala']
    return out, f.s['w']


def _atmosfera(out, schede=None):
    """Con il segno acceso guida lo strato generato (layer_semantic_b): interruttore e stato emotivo per la regia.
    Con il segno spento la generazione si ferma: nessuno la guarderebbe."""
    L, S = op('../layer_semantic_b'), op('../layer_sign')
    R = op('../layer_semantic_b/regia')
    if L is None or S is None or R is None:
        return
    C, c = op('../comp'), parent()
    segno = True if C is None or getattr(C.par, 'Segno', None) is None else bool(C.par.Segno.eval())
    A['segno'] = segno
    A['n'] += 1
    attiva = segno and bool(S.par.Atmosfera.eval()) and not A['pausa']
    if bool(L.par.Active.eval()) != attiva:
        L.par.Active = attiva
    if not attiva:
        return
    zona = R.module.passo(absTime.seconds, out, schede) if schede else R.module.passo(absTime.seconds, out)
    if c.par.Zona.eval() != zona:
        c.par.Zona = zona


def _emetti(t0, forza):
    """La durata viaggia con l'evento: chi lo scrive non deve leggere i parametri del segno, che dipendono dal modello
    (un evento nasce anche dentro il passo del modello: sarebbe un anello di dipendenze)."""
    w = op(SEGNO)
    if w is not None:
        w.module.emit_at(t0, forza, V['vita'])


def attacco(t0, strength, loud_db):
    """Da mapping/eventi, per ogni attacco accettato dal ricevitore. t0: istante in cui l'evento deve nascere."""
    forza = modello().attacco(absTime.seconds, strength, loud_db)
    if forza is not None:
        _emetti(t0, forza)
    try:
        f = figura()
        if f is not None:
            f.attacco(absTime.seconds, strength, loud_db, t0=t0)       # ogni attacco accettato scuote la figura, anche se non fa nascere eventi
    except Exception:
        pass
    return forza


def guardia():
    """A ogni frame, anche quando nessuno disegna l'uscita. Il modello avanza a ogni frame solo se l'uscita e' visualizzata
    (ogni invio a ComfyUI lo fa avanzare di un solo passo): se in FINESTRA secondi i passi sono meno di MINIMO,
    la generazione si ferma; riparte quando i passi tornano."""
    if not A['segno']:
        return
    now = absTime.seconds
    if A['t0'] is None:
        A['t0'], A['n0'] = now, A['n']
        return
    if now - A['t0'] < FINESTRA:
        return
    visto = A['n'] - A['n0'] >= MINIMO
    A['t0'], A['n0'] = now, A['n']
    if visto:
        A['pausa'] = False
    elif not A['pausa']:
        A['pausa'] = True
        L = op('../layer_semantic_b')
        if L is not None and L.par.Active.eval():
            L.par.Active = False
        parent().par.Zona = 'in pausa: uscita non visualizzata'


def passo(ch):
    """Un frame: canali del ricevitore -> uscite del modello. Un picco di sorpresa fa nascere un evento adesso."""
    out = modello().step(absTime.seconds, ch)
    V['vita'] = out['lifetime']
    if out['evento'] > 0:
        _emetti(absTime.seconds, out['evento'])
    out, schede = _figura(out, ch)
    try:
        _atmosfera(out, schede)
    except Exception as e:                # la generazione non deve mai fermare il segno
        msg = 'errore: %r' % (e,)
        if parent().par.Zona.eval() != msg:
            parent().par.Zona = msg
    return out
'''
CALCOLO_CALLBACKS = r'''"""Script CHOP 'calcolo': a ogni frame passa i canali del ricevitore PRIN al modello emotivo.

I canali escono senza nome (c1, c2, ...) e li rinomina il Rename CHOP 'nomi': i canali gia' creati di uno
Script CHOP non si possono riscrivere, quindi si ricreano con copyNumpyArray (circa 0,1 ms).
"""
import numpy as np

def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    c = parent()
    try:
        ch = {}
        for inp in scriptOp.inputs:
            for x in inp.chans():
                ch[x.name] = x[0]
        out = op('motore').module.passo(ch)
        scriptOp.clear()
        scriptOp.copyNumpyArray(np.array([[out[n]] for n in op('motore').module.nomi()], dtype=np.float32), baseName='c')
        if c.par.Stato.eval() != 'ok':
            c.par.Stato = 'ok'
    except Exception as e:
        # Un errore qui non compare sul nodo: lo si rende visibile nello stato del contenitore.
        msg = 'errore nel modello: %r' % (e,)
        if c.par.Stato.eval() != msg:
            c.par.Stato = msg
    return
'''
MAPPA_EXEC = r'''"""Quando la tabella 'mappa' cambia, il modello riparte con i nuovi valori."""

def onTableChange(dat):
    op('motore').module.ricarica()
    return
'''
PAREXEC_MODELLO = r'''"""Pulsante 'Azzera' del modello emotivo."""

def onPulse(par):
    if par.name == 'Azzera':
        op('motore').module.ricarica().reset()
        op('motore').module.ricarica_figura(azzera=True)
        w = op('../layer_sign/events_writer')
        if w is not None:
            w.module.reset()
    return
'''
EVENTS_WRITER = r'''"""LUDWIG - segno: un evento sono particelle che si staccano dalla palla. Scrive una riga nell'anello 'events'.

La durata segue l'Energia al momento della nascita (energia alta: eventi brevi), come nella sezione 3b
della tabella (lifetime = inverso dell'Energia). La passa chi fa nascere l'evento (il motore del modello).

Qui non si legge nessun operatore che dipende dal modello: un evento nasce anche mentre il modello sta
calcolando, e leggere in quel momento i parametri del segno chiude un anello di dipendenze che in
TouchDesigner lascia la palla senza parametri.
"""
import math
import random

K = 16
STATE = {'i': 0, 'rng': random.Random(1207)}


def emit_at(t0, forza, vita=0.5):
    """Evento che nasce all'istante t0, in secondi assoluti di TD. Nel futuro: resta invisibile fino a t0.
    vita: tra 0 e 1, il 'lifetime' del modello (0: durata minima, 1: durata massima)."""
    s = max(0.0, min(1.0, float(forza)))
    if s <= 0.0:
        return
    c = parent()
    vita = 0.5 if vita is None else max(0.0, min(1.0, float(vita)))
    lo, hi = float(c.par.Duratamin.eval()), float(c.par.Duratamax.eval())
    rng = STATE['rng']
    STATE['i'] = STATE['i'] % K + 1
    op('events').replaceRow(STATE['i'], [round(float(t0), 4), round(s, 3), round(rng.uniform(0.0, 2.0 * math.pi), 4),
                                           round(rng.uniform(0.0, 1000.0), 2), round(lo + (hi - lo) * vita, 3),
                                           round(float(c.par.Viaggio.eval()) * (0.4 + 0.6 * s), 4),
                                           round(float(c.par.Diametro.eval()) * (1.0 + 0.5 * s), 5), 0])


def reset():
    t = op('events')
    for i in range(1, K + 1):
        t.replaceRow(i, [-1000, 0, 0, 0, 1, 0, 0, 0])
    STATE['i'] = 0
'''
PALLA_GLSL = r'''// LUDWIG - segno della Tabella_LUDWIG_v2: una palla di particelle come unico oggetto, eventi che se ne
// staccano, bordo nel colore medio degli ultimi secondi. Nessuno stato da un frame all'altro: tutto e'
// funzione dei parametri del modello emotivo e dell'eta' degli eventi. Unita': frazioni dell'altezza.
// Ingresso 0 (facoltativo): l'immagine generata da ComfyUI, a colori. E' la materia dell'ambiente: scorre piano,
// si increspa al passaggio degli eventi, resta buia attorno alla palla e attorno alle particelle degli eventi
// e non supera mai una frazione della luminosita' del segno.
uniform float uTime;
uniform vec4 uRes;      // larghezza, altezza
uniform vec4 uForma;    // raggio, curvatura (0 stella, 1 cerchio), quota verticale, turbolenza
uniform vec4 uMoto;     // fase del moto (cicli), rotazione (giri), densita, ampiezza del moto
uniform vec4 uLuce;     // alone, finezza della turbolenza, non usato, diametro di una particella
uniform vec4 uLeve;     // opacita del corpo, forza del contorno, larghezza del bordo, numero di punte
uniform vec4 uAtmo;     // immagine generata: forza, livello di nero, larghezza del fossato (in raggi), contrasto
uniform vec4 uAi;       // tetto di luminosita' (frazione di quella del segno), ampiezza del flusso, forza dell'onda degli eventi, spegnimento agli angoli
uniform vec4 uAiT;      // proporzioni dell'immagine generata (larghezza / altezza), velocita' del flusso (per ciclo della fase del moto)
uniform vec3 uColA;
uniform vec3 uColB;
uniform vec3 uBordo;
uniform vec3 uFondo;
uniform vec4 uEvA[16];  // t0, forza, angolo, seme
uniform vec4 uEvB[16];  // durata, viaggio, diametro, non usato

out vec4 fragColor;

const float PI = 3.14159265;
const int K = 16;       // eventi contemporanei
const int M = 6;        // particelle per evento
const float ONDA_VEL = 0.45;   // velocita' dell'onda degli eventi nella materia generata (altezze al secondo)

float hash1(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash2(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float vnoise(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash1(i), hash1(i + vec2(1.0, 0.0)), f.x), mix(hash1(i + vec2(0.0, 1.0)), hash1(i + vec2(1.0, 1.0)), f.x), f.y);
}

// Raggio del contorno nella direzione ang, in unita' del raggio della palla.
// Curvatura 1: cerchio. Curvatura 0: stella con le valli al 45% del raggio. La tensione ne increspa il bordo.
float contorno(float ang)
{
    float c = clamp(uForma.y, 0.0, 1.0);
    float n = max(uLeve.w, 3.0);
    float w = abs(fract(ang * n / (2.0 * PI)) - 0.5) * 2.0;        // 1 sulla punta, 0 nella valle
    float prof = mix(1.0 - w, 0.5 + 0.5 * cos(PI * w), c);         // punte vive a curvatura bassa, lobi morbidi ad alta
    float r = 1.0 - 0.55 * (1.0 - c) * prof;
    float fine = 3.0 + 9.0 * clamp(uLuce.y, 0.0, 1.0);
    float g = vnoise(vec2(cos(ang), sin(ang)) * fine + vec2(uTime * 0.45, -uTime * 0.31)) - 0.5;
    return r * (1.0 + 0.16 * clamp(uForma.w, 0.0, 1.0) * g);       // fino a +-8% del raggio
}

void main()
{
    vec2 uv = vUV.st;
    float asp = uRes.x / max(uRes.y, 1.0);
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);

    // --- la palla, nel suo riferimento che ruota
    float R0 = max(uForma.x, 0.02);
    vec2 c0 = vec2(0.0, uForma.z);
    vec2 d = p - c0;
    float rot = 2.0 * PI * uMoto.y;
    float cs = cos(rot), sn = sin(rot);
    vec2 q = vec2(cs * d.x + sn * d.y, -sn * d.x + cs * d.y);
    float Rs = R0 * contorno(atan(q.y, q.x));
    float din = length(q) / Rs;                                    // 1 sul contorno
    float alone = clamp(uLuce.x, 0.0, 1.0);

    // --- fondo, con il bordo nel colore medio
    vec3 col = uFondo;
    vec2 e = abs(uv - 0.5) * 2.0;
    float bw = max(uLeve.z, 0.001) * 2.0;
    float fascia = smoothstep(1.0 - bw, 1.0, max(e.x, e.y));
    float vign = smoothstep(0.75, 1.35, length(e));
    col = mix(col, uBordo, clamp(0.9 * fascia + 0.45 * vign, 0.0, 1.0));

    // --- immagine generata: copre lo schermo (tagliata al centro se ha altre proporzioni) e si vede solo oltre il fossato
#if TD_NUM_2D_INPUTS > 0
    float forza = clamp(uAtmo.x, 0.0, 1.5) * (0.55 + 0.45 * alone);          // con poca Energia la materia resta in penombra
    if (forza > 0.0)
    {
        const vec3 WL = vec3(0.2126, 0.7152, 0.0722);
        float at = max(uAiT.x, 0.1);
        vec2 qa = asp > at ? vec2(uv.x, (uv.y - 0.5) * at / asp + 0.5) : vec2((uv.x - 0.5) * asp / at + 0.5, uv.y);
        // flusso: la materia si deforma piano, anche tra un'immagine e la successiva
        float tf = uMoto.x * uAiT.y;                              // l'orologio del flusso e' la fase del moto: piu' Energia, piu' svelto, senza salti
        qa += uAi.y * (vec2(vnoise(p * 2.1 + vec2(tf, -0.7 * tf)), vnoise(p * 2.1 + 31.7 + vec2(-0.8 * tf, tf))) - 0.5);
        // onda: ogni evento spinge la materia in un anello che si allarga dalla palla
        float lampo = 0.0;
        if (uAi.z > 0.0)
        {
            vec2 dc = p - c0;
            float dist = max(length(dc), 0.0001);
            for (int k = 0; k < K; k++)
            {
                float age = uTime - uEvA[k].x;
                float vita = max(uEvB[k].x, 0.05);
                if (age < 0.0 || age > vita) continue;
                float w = exp(-pow((dist - (R0 + ONDA_VEL * age)) / 0.035, 2.0)) * uEvA[k].y * (1.0 - age / vita);
                qa -= (dc / dist) * vec2(1.0 / asp, 1.0) * 0.030 * uAi.z * w;
                lampo = max(lampo, w);
            }
        }
        qa = 1.0 - abs(1.0 - mod(qa, 2.0));              // la tela si muove: oltre il bordo l'immagine si specchia, cosi' non si legge mai il nero che sta fuori
        vec2 mezzo = 0.5 / vec2(textureSize(sTD2DInputs[0], 0));
        qa = clamp(qa, mezzo, 1.0 - mezzo);              // ne' il filtro deve mescolarlo: ci si ferma a mezzo punto dal bordo
        vec3 a = texture(sTD2DInputs[0], qa).rgb;
        float k0 = dot(a, WL);
        a *= clamp((k0 - uAtmo.y) * uAtmo.w, 0.0, 1.0) / max(k0, 0.0001);         // livelli: sotto il nero niente, poi il contrasto
        a *= forza * (1.0 + 0.25 * uAi.z * lampo);
        // tetto: la luminosita' sale morbida (le luci restano distinte) e non passa mai la frazione uAi.x di quella del segno
        float tetto = clamp(uAi.x, 0.02, 0.49) * dot(pow(uColA, vec3(2.2)), WL);
        float y = dot(pow(a, vec3(2.2)), WL);
        a *= pow(tetto * pow(min(y, 1.0), 0.6) / max(y, 0.000001), 1.0 / 2.2);
        float largo = max(uAtmo.z, 0.05);
        float fossato = smoothstep(1.0 + 0.3 * largo, 1.0 + largo, din);
        float penombra = mix(0.35, 1.0, smoothstep(0.0, 0.22, (din - 1.0 - largo) * Rs));       // oltre il fossato la materia cresce piano, in 0,22 altezze
        float angoli = 1.0 - clamp(uAi.w, 0.0, 1.0) * smoothstep(0.52, 0.72, e.x * e.y);       // solo gli angoli, dove SD-Turbo mette finte firme
        col = max(col, a * fossato * penombra * angoli);           // non si somma al bordo: lo sostituisce dove e' piu' chiara
    }
#endif

    col += uColA * (0.06 + 0.30 * alone) * exp(-max(din - 1.0, 0.0) * (7.0 - 3.5 * alone));
    float dentro = 1.0 - smoothstep(0.96, 1.01, din);
    col = mix(col, uColA * 0.80, clamp(uLeve.x, 0.0, 1.0) * dentro);
    float orlo = exp(-pow((din - 0.985) / 0.03, 2.0));
    col = mix(col, uColB, clamp(uLeve.y, 0.0, 1.0) * orlo);

    // --- particelle: una per cella di una griglia, su tre piani sfalsati
    float dp = max(uLuce.w, 0.004);                                 // diametro a meta' opacita' della particella piu' piccola
    float cell = dp / 0.60;
    float turb = clamp(uForma.w, 0.0, 1.0);
    float amp = 0.08 + 0.22 * clamp(uMoto.w, 0.0, 1.0);
    float fine = 0.35 + 1.6 * clamp(uLuce.y, 0.0, 1.0);
    for (int l = 0; l < 3; l++)
    {
        float fl = float(l);
        vec2 off = vec2(0.37, 0.71) * fl + 100.0;
        vec2 ql = q / cell + off;
        vec2 ci = floor(ql);
        for (int j = -1; j <= 1; j++)
        for (int i = -1; i <= 1; i++)
        {
            vec2 id = ci + vec2(float(i), float(j));
            float h3 = hash1(id * 1.7 + fl * 31.0);
            if (h3 > 0.30 + 0.70 * clamp(uMoto.z, 0.0, 1.0)) continue;        // la densita' decide quante esistono
            vec2 h = hash2(id + fl * 17.0);
            float ph = 2.0 * PI * (uMoto.x * (0.6 + 0.8 * h.x) + h.y);
            vec2 orb = vec2(cos(ph), sin(ph * 1.3 + h.x * 6.0)) * amp;
            vec2 tb = (vec2(vnoise(id * fine + uTime * 1.3), vnoise(id * fine + 9.1 - uTime * 1.1)) - 0.5) * 0.5 * turb;
            vec2 pq = (id + 0.5 + (h - 0.5) * 0.4 + orb + tb - off) * cell;   // posizione nel riferimento della palla
            float vis = 1.0 - smoothstep(0.88, 1.0, length(pq) / Rs);         // solo dentro il contorno
            float sz = dp * (1.12 + 0.5 * hash1(id + 3.3 + fl)) * 0.5;
            float a = (1.0 - smoothstep(sz * 0.8, sz, length(q - pq))) * vis;
            col = mix(col, mix(uColA, uColB, hash1(id * 2.3 + fl * 5.0)), a * 0.92);
        }
    }

    // --- eventi: particelle che si staccano dalla palla e si allontanano
    vec3 evRGB = vec3(0.0);
    float evA = 0.0, evBuio = 0.0;
    for (int k = 0; k < K; k++)
    {
        vec4 A = uEvA[k];
        vec4 B = uEvB[k];
        float age = uTime - A.x;
        if (age < 0.0 || age > B.x) continue;
        float env = smoothstep(0.0, 0.08, age) * (1.0 - smoothstep(0.35, 1.0, age / max(B.x, 0.05)));
        for (int m = 0; m < M; m++)
        {
            vec2 h = hash2(vec2(A.w, float(m)) * 7.31 + 1.7);
            float th = A.z + (h.x - 0.5) * 1.1;
            vec2 pe = c0 + vec2(cos(th), sin(th)) * (R0 * 0.85 + B.y * (0.45 + 0.75 * h.y) * (1.0 - exp(-2.5 * age)));
            float sz = B.z * (1.12 + 0.5 * h.x) * 0.5;
            float dpe = length(p - pe);
            float a = (1.0 - smoothstep(sz * 0.8, sz, dpe)) * env;
            evRGB = evRGB * (1.0 - a) + mix(uColA, uColB, 0.5 + 0.5 * h.y) * a;
            evA = evA * (1.0 - a) + a;
            evBuio = max(evBuio, (1.0 - smoothstep(sz * 1.3, sz * 2.1, dpe)) * env);
        }
    }
    col = mix(col, uFondo, evBuio);                                // un anello buio tiene leggibile ogni particella
    col = col * (1.0 - evA) + evRGB;

    col += (hash1(gl_FragCoord.xy) - 0.5) / 255.0;                 // contro le bande nei gradienti scuri
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
'''
FIGURA_GLSL = r'''// LUDWIG - la figura: la palla di particelle come membrana che vibra (Tabella_LUDWIG_v2, 3a-3c).
// La palla resta l'unico oggetto principale, ma la sua materia si raccoglie sulle linee nodali di una figura di
// vibrazione, come la sabbia nelle figure di Chladni: linee di sabbia continue e, sopra, i grani (mai sotto il 2%
// dell'altezza). La musica decide la figura (anelli dal timbro, ordine di simmetria dalla tonalita', rottura dalla
// tensione, famiglia tonda o spigolosa dalla curvatura) e ogni attacco la scuote: la palla si allarga, un'onda di
// luce corre lungo le linee dal centro al bordo, i grani saltano via e tornano. Niente ruota da solo: i grani
// scorrono lungo le linee solo dopo gli attacchi (giro) e cadono o salgono con la direzione della melodia (caduta).
// Nessuno stato da un frame all'altro. Unita': frazioni dell'altezza.
// Ingresso 0 (facoltativo): l'immagine generata da ComfyUI. Fuori dalla palla e' la materia dell'ambiente, come
// prima; dentro la palla si intravede nei ventri della figura, mai sulle linee, e sempre piu' scura del segno.
uniform float uTime;
uniform vec4 uRes;      // larghezza, altezza
uniform vec4 uForma;    // raggio, non usato, quota verticale, turbolenza
uniform vec4 uMoto;     // fase del moto (cicli), non usato, densita, non usato
uniform vec4 uLuce;     // alone, non usato, non usato, diametro di un grano
uniform vec4 uLeve;     // opacita del corpo, forza del contorno, larghezza del bordo, opacita dei grani
uniform vec4 uFig;      // anelli, ordine di simmetria, rottura della simmetria, famiglia (0 spigolosa, 1 tonda)
uniform vec4 uFigB;     // profondita' dei petali (0 anelli quasi lisci, 1 fiore), tempo della figura (secondi, riparte ogni 20 pi), non usato x2
uniform vec4 uFig2;     // impulso dell'attacco, giro dei grani (giri), caduta (-1 giu', 1 su), fase della caduta (altezze)
uniform vec4 uFig3;     // scia, luce delle linee, materia generata dentro la palla, mezzo spessore delle linee (altezze)
uniform vec4 uAtmo;     // immagine generata: forza, livello di nero, larghezza del fossato (in raggi), contrasto
uniform vec4 uAi;       // tetto di luminosita', ampiezza del flusso, forza dell'onda degli eventi, spegnimento agli angoli
uniform vec4 uAiT;      // proporzioni dell'immagine generata, velocita' del flusso (per ciclo della fase del moto)
uniform vec3 uColA;     // primo colore della scheda
uniform vec3 uColB;     // secondo colore della scheda
uniform vec3 uColC;     // accento: la tinta segue la tonalita'
uniform vec3 uBordo;
uniform vec3 uFondo;
uniform vec4 uEvA[16];  // t0, forza, angolo, seme
uniform vec4 uEvB[16];  // durata, viaggio, diametro, non usato

out vec4 fragColor;

const float PI = 3.14159265;
const int K = 16;       // eventi contemporanei
const int M = 6;        // particelle per evento
const float ONDA_VEL = 0.45;   // velocita' dell'onda degli eventi nella materia generata (altezze al secondo)

float hash1(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash2(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float vnoise(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash1(i), hash1(i + vec2(1.0, 0.0)), f.x), mix(hash1(i + vec2(0.0, 1.0)), hash1(i + vec2(1.0, 1.0)), f.x), f.y);
}

// Il campo di vibrazione nel punto q (in raggi della palla): le linee nodali sono dove vale zero.
// Lo stesso testo sta in guida.glsl: la guida per ComfyUI disegna la stessa figura.
float campo(vec2 q)
{
    float n = uFig.x, m = uFig.y, tf = uFigB.y;
    float r = length(q), th = atan(q.y, q.x);
    float m0 = floor(m), f = m - m0;
    float petali = mix(cos(m0 * th), cos((m0 + 1.0) * th), f) * (1.0 - 0.6 * min(r, 1.0)) * (0.6 + 1.8 * uFigB.x);
    float c = cos(PI * n * r + petali);                                           // piastra tonda: anelli a m lobi, un fiore al centro
    float a = PI * n, b = a * m / (m + 2.0);
    float s = (cos(a * q.x) * cos(b * q.y) - cos(b * q.x) * cos(a * q.y)) * 0.6; // piastra quadra: quattro assi
    float tt = cos(1.31 * a * q.x + 1.7 * tf) * cos(0.83 * a * q.y - 1.3 * tf);  // onda che corre: rompe la simmetria (si chiude ogni 20 pi secondi)
    return mix(s, c, uFig.w) + 0.7 * uFig.z * tt;
}

// 1 sul contorno della palla: cerchio se la famiglia e' tonda, quadrato smussato se e' spigolosa.
float metrica(vec2 q)
{
    float pw = mix(4.0, 2.0, clamp(uFig.w, 0.0, 1.0));
    return pow(pow(abs(q.x), pw) + pow(abs(q.y), pw), 1.0 / pw);
}

// Distanza dalla linea nodale piu' vicina, in altezze: la stessa stima usata nel punto (valore del campo diviso per la sua pendenza).
float distanza_linea(vec2 q, float R)
{
    float psi = campo(q);
    float ee = 0.012;
    vec2 gr = vec2(campo(q + vec2(ee, 0.0)) - psi, campo(q + vec2(0.0, ee)) - psi) / ee;
    return abs(psi) / max(length(gr), 1.5) * R + 0.02 * smoothstep(0.30, 0.55, abs(psi));
}

// Otto punti dentro il pixel: dove le linee convergono verso il centro sono piu' fitte dei pixel, e un solo campione le rende a gradini.
const vec2 SOTTO[8] = vec2[8](vec2(0.0625, -0.1875), vec2(-0.0625, 0.1875), vec2(0.3125, 0.0625), vec2(-0.1875, -0.3125),
                              vec2(-0.3125, 0.3125), vec2(-0.4375, -0.0625), vec2(0.1875, 0.4375), vec2(0.4375, -0.4375));

void main()
{
    vec2 uv = vUV.st;
    float asp = uRes.x / max(uRes.y, 1.0);
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    const vec3 WL = vec3(0.2126, 0.7152, 0.0722);

    // --- la palla: sta ferma, si allarga un poco a ogni attacco
    float imp = clamp(uFig2.x, 0.0, 1.0);
    float R0 = max(uForma.x, 0.02);
    float R = R0 * (1.0 + 0.06 * imp);
    vec2 c0 = vec2(0.0, uForma.z);
    vec2 g = p - c0;
    vec2 q = g / R;
    float turb = clamp(uForma.w, 0.0, 1.0);
    float th = atan(q.y, q.x);
    float tfig = uFigB.y;                                          // sulla GPU seni e rumore di numeri grandi sbagliano: qui solo tempi corti e moti che si chiudono
    float din = metrica(q) / (1.0 + 0.10 * turb * (vnoise(vec2(cos(th), sin(th)) * 5.0 + 3.0 * vec2(cos(0.3 * tfig), sin(0.4 * tfig)) + 50.0) - 0.5));
    float alone = clamp(uLuce.x, 0.0, 1.0);
    float dentro = 1.0 - smoothstep(0.96, 1.01, din);

    // --- fondo, con il bordo nel colore d'ambiente
    vec3 col = uFondo;
    vec2 e = abs(uv - 0.5) * 2.0;
    float bw = max(uLeve.z, 0.001) * 2.0;
    float fascia = smoothstep(1.0 - bw, 1.0, max(e.x, e.y));
    float vign = smoothstep(0.75, 1.35, length(e));
    col = mix(col, uBordo, clamp(0.9 * fascia + 0.45 * vign, 0.0, 1.0));

    // --- la figura nel punto: valore del campo, distanza dalla linea nodale, verso della linea
    float psi = 0.0, dl = 1.0, gl = 0.0, radiale = 0.5;
    if (din < 1.06)
    {
        psi = campo(q);
        float ee = 0.012;
        vec2 gr = vec2(campo(q + vec2(ee, 0.0)) - psi, campo(q + vec2(0.0, ee)) - psi) / ee;
        gl = length(gr);
        dl = abs(psi) / max(gl, 1.5) * R + 0.02 * smoothstep(0.30, 0.55, abs(psi));        // in altezze; dove il campo non e' vicino a zero non c'e' linea
        radiale = gl > 0.001 ? pow(dot(gr, q / max(length(q), 0.0001)) / gl, 2.0) : 0.5;      // 1: linea ad anello, 0: linea a raggio
    }
    float ventre = smoothstep(0.25, 0.75, abs(psi));

    // --- i grani: un seme per cella; ogni seme scivola sulla linea nodale piu' vicina
    vec3 gRGB = vec3(0.0);
    float gA = 0.0, gBuio = 0.0;
    float opa = clamp(uLeve.w, 0.0, 1.0);
    if (opa > 0.0 && din < 1.30)
    {
        float dp = max(uLuce.w, 0.004);                            // diametro a meta' opacita' del grano piu' piccolo
        float cell = dp / 0.60;
        float dmax = 0.50 * cell;                                  // strada massima di un seme verso la sua linea
        float dens = clamp(uMoto.z, 0.0, 1.0);
        float ang = 2.0 * PI * uFig2.y;
        float cg = cos(ang), sg = sin(ang);
        vec2 scorri = vec2(0.0, uFig2.w);
        float cad = clamp(uFig2.z, -1.0, 1.0);
        float scia = clamp(uFig3.x, 0.0, 1.0) * abs(cad);
        float verso = cad < 0.0 ? 1.0 : -1.0;                      // chi cade lascia la scia verso l'alto
        float lung = 1.0 + 1.6 * scia;
        vec2 gg = g - scorri;
        vec2 sp = vec2(cg * gg.x + sg * gg.y, -sg * gg.x + cg * gg.y);       // il punto nel riferimento dei semi
        vec2 giu = vec2(sg, cg) * (-verso) * 1.3 * cell;                     // verso il grano di cui si potrebbe vedere la scia
        vec2 off = vec2(100.37, 100.71);
        vec2 c1 = floor(sp / cell + off);
        for (int b = 0; b < 2; b++)
        {
            if (b == 1 && scia < 0.02) break;
            vec2 cb = b == 0 ? c1 : floor((sp + giu) / cell + off);
            for (int j = -1; j <= 1; j++)
            for (int i = -1; i <= 1; i++)
            {
                vec2 id = cb + vec2(float(i), float(j));
                if (b == 1 && all(lessThanEqual(abs(id - c1), vec2(1.0)))) continue;     // gia' visto
                if (hash1(id * 1.7 + 31.0) > 0.35 + 0.65 * dens) continue;               // la densita' decide quanti esistono
                vec2 h = hash2(id + 17.0);
                vec2 ss = (id + 0.5 + (h - 0.5) * 0.8 - off) * cell;
                vec2 gs = vec2(cg * ss.x - sg * ss.y, sg * ss.x + cg * ss.y) + scorri;   // il seme, rispetto al centro della palla
                vec2 qs = gs / R;
                float p0 = campo(qs);
                float ee = 0.02;
                vec2 gr = vec2(campo(qs + vec2(ee, 0.0)) - p0, campo(qs + vec2(0.0, ee)) - p0) / ee;
                vec2 dq = -p0 * gr / max(dot(gr, gr), 0.25);                             // un passo verso la linea
                float strada = length(dq) * R;
                float vivo = 1.0 - smoothstep(0.70 * dmax, dmax, strada);                // chi e' troppo lontano dalle linee non si vede
                if (vivo <= 0.0) continue;
                float resta = 1.0 - 0.70 * imp * h.y;                                    // al colpo i grani saltano via dalla linea, poi tornano
                vec2 trema = (vec2(vnoise(id * 3.1 + 4.0 * vec2(cos(0.7 * tfig), sin(0.9 * tfig))), vnoise(id * 3.1 + 9.1 + 4.0 * vec2(sin(0.8 * tfig), cos(0.6 * tfig)))) - 0.5) * 0.5 * turb * cell;
                vec2 gp = gs + dq * R * resta + trema;
                float vis = 1.0 - smoothstep(0.90, 1.0, metrica(gp / R));
                float sz = dp * (1.12 + 0.5 * hash1(id + 3.3)) * 0.5;
                vec2 d = g - gp;
                float lungo = d.y * verso;                                               // positivo dalla parte della scia
                float dd = length(vec2(d.x, lungo > 0.0 ? lungo / lung : lungo));
                float coda = 1.0 - 0.6 * clamp(lungo / (sz * lung), 0.0, 1.0) * clamp(scia * 3.0, 0.0, 1.0);
                float a = (1.0 - smoothstep(sz * 0.8, sz, dd)) * vis * vivo * opa * coda;
                float hc = hash1(id * 2.3 + 5.0);
                vec3 cgr = hc < 0.08 ? uColC : (p0 > 0.0 ? uColA : uColB);
                cgr *= 0.80 + 0.26 * (1.0 - clamp(dd / sz, 0.0, 1.0)) * (0.8 + 0.2 * hash1(id * 4.1 + 7.0));     // piu' chiaro al centro: una perla
                gRGB = gRGB * (1.0 - a) + cgr * a;
                gA = gA * (1.0 - a) + a;
                gBuio = max(gBuio, (1.0 - smoothstep(sz * 1.3, sz * 2.1, dd)) * vis * vivo * opa);
            }
        }
    }

    // --- corpo: i ventri della figura, nei due colori secondo il segno della vibrazione
    vec3 pol = mix(uColB, uColA, smoothstep(-0.12, 0.12, psi));
    col = mix(col, pol * (0.22 + 0.50 * pow(clamp(abs(psi), 0.0, 1.0), 1.5)) * (1.0 + 0.35 * imp), clamp(uLeve.x, 0.0, 1.0) * dentro);

    // --- immagine generata: fuori oltre il fossato, dentro solo nei ventri e mai a ridosso di un grano
#if TD_NUM_2D_INPUTS > 0
    float forza = clamp(uAtmo.x, 0.0, 1.5) * (0.55 + 0.45 * alone);
    if (forza > 0.0)
    {
        float at = max(uAiT.x, 0.1);
        vec2 qa = asp > at ? vec2(uv.x, (uv.y - 0.5) * at / asp + 0.5) : vec2((uv.x - 0.5) * asp / at + 0.5, uv.y);
        float tf = uMoto.x * uAiT.y;
        qa += uAi.y * (vec2(vnoise(p * 2.1 + vec2(tf, -0.7 * tf)), vnoise(p * 2.1 + 31.7 + vec2(-0.8 * tf, tf))) - 0.5);
        float lampo = 0.0;
        if (uAi.z > 0.0)
        {
            float dist = max(length(g), 0.0001);
            for (int k = 0; k < K; k++)
            {
                float age = uTime - uEvA[k].x;
                float vita = max(uEvB[k].x, 0.05);
                if (age < 0.0 || age > vita) continue;
                float w = exp(-pow((dist - (R0 + ONDA_VEL * age)) / 0.035, 2.0)) * uEvA[k].y * (1.0 - age / vita);
                qa -= (g / dist) * vec2(1.0 / asp, 1.0) * 0.030 * uAi.z * w;
                lampo = max(lampo, w);
            }
        }
        qa = 1.0 - abs(1.0 - mod(qa, 2.0));              // la tela si muove: oltre il bordo l'immagine si specchia, cosi' non si legge mai il nero che sta fuori
        vec2 mezzo = 0.5 / vec2(textureSize(sTD2DInputs[0], 0));
        qa = clamp(qa, mezzo, 1.0 - mezzo);              // ne' il filtro deve mescolarlo: ci si ferma a mezzo punto dal bordo
        vec3 a = texture(sTD2DInputs[0], qa).rgb;
        float k0 = dot(a, WL);
        a *= clamp((k0 - uAtmo.y) * uAtmo.w, 0.0, 1.0) / max(k0, 0.0001);
        a *= forza * (1.0 + 0.25 * uAi.z * lampo);
        float tetto = clamp(uAi.x, 0.02, 0.49) * dot(pow(uColA, vec3(2.2)), WL);
        float y = dot(pow(a, vec3(2.2)), WL);
        a *= pow(tetto * pow(min(y, 1.0), 0.6) / max(y, 0.000001), 1.0 / 2.2);
        float largo = max(uAtmo.z, 0.05);
        float fossato = smoothstep(1.0 + 0.3 * largo, 1.0 + largo, din);
        float penombra = mix(0.35, 1.0, smoothstep(0.0, 0.22, (din - 1.0 - largo) * R));
        float angoli = 1.0 - clamp(uAi.w, 0.0, 1.0) * smoothstep(0.52, 0.72, e.x * e.y);
        float interno = pow(0.35 * clamp(uFig3.z, 0.0, 1.0) * ventre, 1.0 / 2.2) * dentro * (1.0 - gBuio);     // un terzo della luce di fuori
        col = max(col, a * max(fossato * penombra * angoli, interno));
    }
#endif

    // --- alone e contorno
    col += uColA * (0.06 + 0.30 * alone + 0.12 * imp) * exp(-max(din - 1.0, 0.0) * (7.0 - 3.5 * alone)) * (1.0 - dentro);      // l'alone sta fuori: dentro parlano la figura e la materia
    float orlo = exp(-pow((din - 0.985) / 0.022, 2.0));
    col = mix(col, mix(uColB, uColC, 0.5), clamp(uLeve.y, 0.0, 1.0) * orlo);

    // --- le linee nodali: sabbia chiara. Anelli nel primo colore, raggi nel secondo, incroci nell'accento.
    if (uFig3.y > 0.0 && dentro > 0.0)
    {
        float w = max(uFig3.w, 0.001);
        vec3 cl = mix(uColB, uColA, smoothstep(0.25, 0.75, radiale));
        cl = mix(cl, uColC, 0.75 * (1.0 - smoothstep(1.5, 7.0, gl)));
        float sabbia = 0.72 + 0.28 * vnoise(g * 420.0);            // grana ferma nello spazio
        float onda = imp * exp(-pow((length(q) - 1.25 * (1.0 - imp)) / 0.22, 2.0));           // a ogni attacco un'onda di luce va dal centro al bordo
        float luce = clamp(uFig3.y, 0.0, 1.0) * (1.0 + 0.9 * onda);
        float lin = exp(-pow(dl / w, 2.0));
        float rq = length(q);
        if (rq < 0.40)
        {
            float px = 1.0 / (R * max(uRes.y, 1.0));               // un pixel, in raggi della palla
            float somma = 0.0;
            for (int i = 0; i < 8; i++)
                somma += exp(-pow(distanza_linea(q + SOTTO[i] * px, R) / w, 2.0));
            lin = mix(somma / 8.0, lin, smoothstep(0.30, 0.40, rq));
        }
        col += cl * luce * (lin * sabbia + 0.22 * exp(-pow(dl / (4.5 * w), 2.0))) * dentro;
    }

    col = col * (1.0 - gA) + gRGB;

    // --- eventi: particelle che si staccano dalla palla e si allontanano
    vec3 evRGB = vec3(0.0);
    float evA = 0.0, evBuio = 0.0;
    for (int k = 0; k < K; k++)
    {
        vec4 A = uEvA[k];
        vec4 B = uEvB[k];
        float age = uTime - A.x;
        if (age < 0.0 || age > B.x) continue;
        float env = smoothstep(0.0, 0.08, age) * (1.0 - smoothstep(0.35, 1.0, age / max(B.x, 0.05)));
        for (int m = 0; m < M; m++)
        {
            vec2 h = hash2(vec2(A.w, float(m)) * 7.31 + 1.7);
            float te = A.z + (h.x - 0.5) * 1.1;
            vec2 pe = c0 + vec2(cos(te), sin(te)) * (R0 * 0.85 + B.y * (0.45 + 0.75 * h.y) * (1.0 - exp(-2.5 * age)));
            float sz = B.z * (1.12 + 0.5 * h.x) * 0.5;
            float dpe = length(p - pe);
            float a = (1.0 - smoothstep(sz * 0.8, sz, dpe)) * env;
            evRGB = evRGB * (1.0 - a) + (m == 0 ? uColC : mix(uColA, uColB, 0.5 + 0.5 * h.y)) * a;
            evA = evA * (1.0 - a) + a;
            evBuio = max(evBuio, (1.0 - smoothstep(sz * 1.3, sz * 2.1, dpe)) * env);
        }
    }
    col = mix(col, uFondo, evBuio);
    col = col * (1.0 - evA) + evRGB;

    col += (hash1(gl_FragCoord.xy) - 0.5) / 255.0;                 // contro le bande nei gradienti scuri
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
'''
FIGURA = r'''"""LUDWIG - la figura: la palla di particelle come membrana che vibra.

La palla resta l'unico oggetto principale della scena (Tabella_LUDWIG_v2, 3a), ma le sue particelle si
dispongono sulle linee nodali di una figura di vibrazione, come la sabbia nelle figure di Chladni, e la musica
decide la figura:
- finezza (anelli)       <- brillantezza del timbro (centroide): suono piu' acuto, figura piu' fitta;
- ordine di simmetria    <- tonalita' (tonal_center_pc, sul circolo delle quinte): ogni tonalita' la sua figura;
- rottura della simmetria<- Tensione: quando l'armonia non si risolve la figura si scompone e trema;
- famiglia               <- curvature della tabella (3b): tonda se piacevole e distesa, spigolosa se tesa;
- profondita' dei petali <- Energia: anelli quasi lisci nella calma, un fiore dai petali profondi quando la musica spinge;
- impulso e giro dei grani <- attacchi: nessun attacco, nessun movimento;
- caduta dei grani       <- direzione e schede (tristezza e nostalgia cadono, gioia e trascendenza salgono).
I colori vengono dalle nove schede 3c: lo stato (Piacevolezza, Energia, Tensione riportate alla scala delle
schede) sceglie la scheda, con passaggi morbidi; ogni scheda da' due colori; un terzo, l'accento, segue la
tonalita'. La luminosita' e' riportata nell'intervallo leggibile su fondo scuro tenendo l'ordine delle schede.
Python puro: lo stesso file gira in TouchDesigner e nelle prove. I numeri stanno in TABELLA (tabella 'figura').
"""
import math

TABELLA = [
    ('versione', 'figura-0.5', 'identifica questa taratura'),
    # dalle uscite del modello alla scala delle schede: 5°, 50° e 95° percentile sui due brani dello studio -> 0,15 / 0,5 / 0,85
    ('P_p05', 0.296, 'Piacevolezza'), ('P_p50', 0.457, ''), ('P_p95', 0.781, ''),
    ('E_p05', 0.286, 'Energia'), ('E_p50', 0.405, ''), ('E_p95', 0.629, ''),
    ('T_p05', 0.108, 'Tensione'), ('T_p50', 0.433, ''), ('T_p95', 0.638, ''),
    ('scheda_sigma', 0.18, 'quanto e larga l influenza di una scheda (scala 0-1)'),
    ('scheda_nitidezza', 3.0, 'piu alto: una scheda alla volta; piu basso: colori mescolati'),
    ('tenerezza_volume', 0.5, 'sotto questo volume la serenita diventa tenerezza'),
    # forma
    ('anelli_min', 1.5, 'anelli della figura dentro la palla con il timbro piu cupo'), ('anelli_max', 4.5, 'e con il piu brillante'),
    ('raggio_scala', 1.15, 'con la figura la palla e piu grande: raggio del modello per questo numero'),
    ('quota_scala', 0.6, 'e si sposta di meno in verticale, per restare tutta nello schermo'),
    ('grano', 0.022, 'diametro di un grano, in altezze di schermo (come la leva Diametro della scena)'), ('anelli_passo', 2.2, 'grani che devono stare tra un anello e l altro'),
    ('centroide_p2', 334.2, 'Hz'), ('centroide_p98', 2730.2, 'Hz'), ('tau_anelli', 1.2, 's'),
    ('chiarezza_min', 0.42, 'key clarity sotto cui la tonalita non conta'), ('permanenza', 1.2, 's che una tonalita deve durare'),
    ('simmetria_vel', 1.2, 'ordini di simmetria al secondo, al massimo'),
    ('rottura_da', 0.30, 'Tensione a cui la simmetria comincia a rompersi'), ('rottura_a', 0.62, 'e a cui e rotta del tutto'),
    ('petali_da', 0.25, 'Energia (scala delle schede) a cui gli anelli sono quasi lisci'), ('petali_a', 0.80, 'e a cui i petali sono profondi'),
    ('famiglia_da', 0.35, 'curvature a cui la figura e tutta spigolosa'), ('famiglia_a', 0.75, 'e tutta tonda'),
    # il campo: la stessa figura, lenta e a gradini, per la guida dell immagine generata (cambia solo quando cambia la musica)
    ('campo_tau', 3.0, 's di lisciatura prima dei gradini'), ('campo_passo_n', 0.5, 'gradino degli anelli'), ('campo_passo', 0.25, 'gradino di rottura, famiglia e petali'),
    ('campo_margine', 0.3, 'quanto oltre la meta del gradino bisogna andare per cambiare (in gradini)'),
    # movimento
    ('impulso_tau', 0.22, 's: quanto dura l impulso di un attacco'), ('impulso_pausa', 0.34, 's tra due impulsi: mai piu di tre al secondo (regola 7 della tabella)'),
    ('impulso_min', 0.30, 'impulso dell attacco piu piano'), ('volume_p2', -66.9, 'dBFS'), ('volume_p98', -13.5, 'dBFS'),
    ('giro_spinta', 0.10, 'giri al secondo che un attacco forte da ai grani'), ('giro_max', 0.30, ''), ('giro_tau', 1.0, 's: quanto ci mette il giro a spegnersi'),
    ('caduta_vel', 0.08, 'altezze di schermo al secondo a caduta piena'), ('tau_caduta', 1.0, 's'),
    # colore
    ('tau_colore', 3.0, 's: strato lento (regola 5 della tabella: 2-6 s)'), ('tau_ambiente', 18.0, 's: colore d ambiente, media lenta (3a)'),
    ('L_min', 0.70, 'luminosita OKLab del colore piu scuro delle schede: garantisce il contrasto 4,5:1'), ('L_max', 0.95, ''),
    ('fondo_L', 0.16, 'fondo a tensione nulla'), ('fondo_L_tensione', 0.09, 'a tensione piena'), ('ambiente_L', 0.22, 'luminosita del colore d ambiente (bordo dello schermo)'),
    ('accento_L', 0.86, ''), ('accento_C', 0.11, 'croma dell accento'),
    ('croma_rinforzo', 0.8, 'i colori scuri delle schede, schiariti per il fondo scuro, riprendono croma in proporzione'),
]
# le nove schede 3c: centro nello spazio (Piacevolezza, Energia, Tensione) e i due colori
SCHEDE = {
    'tristezza':    ((0.20, 0.20, 0.50), '#2E4A6B', '#6F8BA8'),
    'nostalgia':    ((0.60, 0.20, 0.20), '#C08A4E', '#7A6A58'),
    'gioia':        ((0.80, 0.80, 0.20), '#F7C843', '#FF9A3C'),
    'meraviglia':   ((0.80, 0.50, 0.50), '#E8F0FF', '#B9A8E6'),
    'serenita':     ((0.85, 0.20, 0.20), '#9FD3C7', '#CFE8F2'),
    'tensione':     ((0.30, 0.60, 0.90), '#8E1E2B', '#4B1F5C'),
    'potenza':      ((0.50, 0.80, 0.50), '#B3261E', '#D4A017'),
    'trascendenza': (None, '#FFFFFF', '#DCE6FF'),          # serenita' che sale
    'tenerezza':    (None, '#F4B6C2', '#FBE3D6'),          # serenita' a volume basso
}
NOMI = list(SCHEDE)
FIG_OUT = ['fig_n', 'fig_m', 'fig_rottura', 'fig_famiglia', 'fig_petali', 'campo_n', 'campo_m', 'campo_rottura', 'campo_famiglia', 'campo_petali', 'impulso', 'giro', 'caduta', 'cad_fase', 'scia', 'scheda',
           'pal_ar', 'pal_ag', 'pal_ab', 'pal_br', 'pal_bg', 'pal_bb', 'pal_cr', 'pal_cg', 'pal_cb',
           'pal_fr', 'pal_fg', 'pal_fb', 'pal_er', 'pal_eg', 'pal_eb']
_SERIE = {r[0]: r[1] for r in TABELLA}


def config(over=None):
    c = dict(_SERIE)
    for k, v in (over or {}).items():
        if k not in c or v is None or str(v).strip() == '':
            continue
        if isinstance(c[k], str):
            c[k] = str(v)
        else:
            try:
                c[k] = float(v)
            except (TypeError, ValueError):
                pass
    return c


def clip(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


# ------------------------------------------------------------------ scala delle schede

def norma(x, dim, c):
    """Uscita del modello -> scala delle schede: i percentili 5, 50 e 95 dei due brani vanno a 0,15 / 0,5 / 0,85."""
    lo, mid, hi = c[dim + '_p05'], c[dim + '_p50'], c[dim + '_p95']
    y = 0.5 + 0.35 * (x - mid) / ((hi - mid) if x >= mid else (mid - lo))
    return clip(y)


def denorm(y, dim, c):
    lo, mid, hi = c[dim + '_p05'], c[dim + '_p50'], c[dim + '_p95']
    return mid + (y - 0.5) / 0.35 * ((hi - mid) if y >= 0.5 else (mid - lo))


# ------------------------------------------------------------------ colore (OKLab)

def _lin(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _gam(v):
    v = clip(v)
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def srgb_to_oklab(r, g, b):
    r, g, b = _lin(r), _lin(g), _lin(b)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _oklab_lin(L, a, b):
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def oklab_to_srgb(L, a, b):
    """OKLab -> sRGB 0-1. Fuori gamma si riduce il croma e si tiene la luminosita', da cui dipende il contrasto."""
    for _ in range(30):
        lin = _oklab_lin(L, a, b)
        if min(lin) >= -1e-4 and max(lin) <= 1.0001:
            break
        a, b = a * 0.92, b * 0.92
    return tuple(_gam(v) for v in lin)


def _hex(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


_LAB = {n: (srgb_to_oklab(*_hex(s[1])), srgb_to_oklab(*_hex(s[2]))) for n, s in SCHEDE.items()}


def pesi(P, E, T, direzione, volume, c):
    """Peso di ogni scheda (somma 1) per uno stato gia' sulla scala delle schede."""
    s2 = 2.0 * max(c['scheda_sigma'], 1e-3) ** 2
    w = {}
    for n, (centro, _, _) in SCHEDE.items():
        if centro is not None:
            w[n] = math.exp(-((P - centro[0]) ** 2 + (E - centro[1]) ** 2 + (T - centro[2]) ** 2) / s2)
    ser = w['serenita']
    w['trascendenza'] = ser * clip(direzione)
    w['tenerezza'] = (ser - w['trascendenza']) * clip((c['tenerezza_volume'] - volume) / 0.25)
    w['serenita'] = ser - w['trascendenza'] - w['tenerezza']
    w = {n: v ** c['scheda_nitidezza'] for n, v in w.items()}
    tot = sum(w.values()) or 1.0
    return {n: w[n] / tot for n in NOMI}


def _leggibile(lab, c):
    """Riporta la luminosita' di un colore di scheda nell'intervallo leggibile su fondo scuro, tenendo l'ordine."""
    L = c['L_min'] + (c['L_max'] - c['L_min']) * clip((lab[0] - 0.40) / 0.60)
    k = 1.0 + c['croma_rinforzo'] * max(0.0, L - lab[0])       # schiarire sbiadisce: un rosso scuro deve restare un rosso
    return (L, lab[1] * k, lab[2] * k)


def tavolozza(w, c):
    """I due colori del segno in OKLab: media pesata delle schede."""
    out = []
    for j in (0, 1):
        out.append(tuple(sum(w[n] * _leggibile(_LAB[n][j], c)[k] for n in NOMI) for k in range(3)))
    return out


# ------------------------------------------------------------------ la figura nel tempo

class Figura:
    def __init__(self, cfg=None):
        self.cfg = config(cfg)
        self.reset()

    def reset(self):
        c = self.cfg
        self.attesi = []                                           # attacchi annunciati per un istante futuro: (t0, forza)
        self.s = {'t': None, 'n': 0.5 * (c['anelli_min'] + c['anelli_max']), 'm': 4.0, 'm_bers': 4.0, 'pc': None, 'cand': None, 't_cand': 0.0,
                  'campo': {}, 'q': {}, 'imp': 0.0, 't_imp': -10.0, 'om': 0.0, 'giro': 0.0, 'cad': 0.0, 'cad_fase': 0.0, 'a': None, 'b': None, 'e': None, 'w': None}

    def _forza(self, loud_db):
        c = self.cfg
        lo, hi = c['volume_p2'], c['volume_p98']
        n = 0.0 if hi <= lo else clip((float(loud_db) - lo) / (hi - lo))
        return c['impulso_min'] + (1.0 - c['impulso_min']) * n

    def attacco(self, now, strength, loud_db, t0=None):
        """Un attacco accettato dal ricevitore: impulso della palla e spinta al giro dei grani, all'istante t0 (di serie: adesso).
        False se troppo vicino al precedente: mai piu' di tre impulsi al secondo."""
        c, s = self.cfg, self.s
        quando = now if t0 is None else max(float(t0), now)
        if quando - s['t_imp'] < c['impulso_pausa']:
            return False
        s['t_imp'] = quando
        f = self._forza(loud_db)
        if quando > now:
            self.attesi.append((quando, f))
        else:
            self._scuoti(f)
        return True

    def _scuoti(self, f):
        c, s = self.cfg, self.s
        s['imp'] = max(s['imp'], f)
        s['om'] = min(s['om'] + c['giro_spinta'] * f, c['giro_max'])

    def scheda(self):
        w = self.s['w']
        if not w:
            return ''
        ordine = sorted(NOMI, key=lambda n: -w[n])
        testo = '%s %d%%' % (ordine[0], round(100 * w[ordine[0]]))
        return testo + (' + %s %d%%' % (ordine[1], round(100 * w[ordine[1]])) if w[ordine[1]] >= 0.2 else '')

    def step(self, now, ch, out):
        c, s = self.cfg, self.s
        dt = 0.0 if s['t'] is None else clip(now - s['t'], 0.0, 0.1)
        s['t'] = now
        k = lambda tau: 1.0 - math.exp(-dt / tau) if tau > 0 else 1.0
        g = lambda d, n, v: float(d.get(n, v))
        P, E, T = g(out, 'piacevolezza', c['P_p50']), g(out, 'energia', c['E_p50']), g(out, 'tensione', c['T_p50'])
        direzione, volume = g(out, 'direzione', 0.0), g(out, 'volume', 0.0)

        # --- finezza: brillantezza del timbro, solo quando si sente qualcosa
        if g(out, 'udibile', 0.0) > 0.5 and 'centroid' in ch:
            lo, hi = c['centroide_p2'], c['centroide_p98']
            br = clip((float(ch['centroid']) - lo) / (hi - lo)) if hi > lo else 0.0
            s['n'] += (c['anelli_min'] + (c['anelli_max'] - c['anelli_min']) * br - s['n']) * k(c['tau_anelli'])

        # --- ordine di simmetria: la tonalita', se chiara e se dura
        if g(ch, 'key_valid', 0.0) > 0.5 and g(ch, 'key_clarity', 0.0) >= c['chiarezza_min'] and 'tonal_center_pc' in ch:
            pc = int(round(float(ch['tonal_center_pc']))) % 12
            if pc != s['cand']:
                s['cand'], s['t_cand'] = pc, now
            elif pc != s['pc'] and now - s['t_cand'] >= c['permanenza']:
                s['pc'] = pc
                s['m_bers'] = 3.0 + ((pc * 7) % 12) % 5
        else:
            s['cand'] = None
        passo = c['simmetria_vel'] * dt
        s['m'] += clip(s['m_bers'] - s['m'], -passo, passo)

        # --- impulso e giro: vivono solo degli attacchi
        while self.attesi and self.attesi[0][0] <= now:
            self._scuoti(self.attesi.pop(0)[1])
        s['imp'] *= math.exp(-dt / c['impulso_tau']) if c['impulso_tau'] > 0 else 0.0
        s['giro'] = (s['giro'] + s['om'] * dt) % 1.0                # un giro intero riporta i grani dov'erano
        s['om'] *= math.exp(-dt / c['giro_tau']) if c['giro_tau'] > 0 else 0.0
        if s['om'] < 1e-4:
            s['om'] = 0.0

        # --- schede e colori
        w = pesi(norma(P, 'P', c), norma(E, 'E', c), norma(T, 'T', c), direzione, volume, c)
        s['w'] = w
        a, b = tavolozza(w, c)
        kc = k(c['tau_colore'])
        s['a'] = a if s['a'] is None else tuple(o + (n - o) * kc for o, n in zip(s['a'], a))
        s['b'] = b if s['b'] is None else tuple(o + (n - o) * kc for o, n in zip(s['b'], b))
        ke = k(c['tau_ambiente'])
        s['e'] = s['a'][1:] if s['e'] is None else tuple(o + (n - o) * ke for o, n in zip(s['e'], s['a'][1:]))
        Tn = norma(T, 'T', c)
        Lf = c['fondo_L'] - (c['fondo_L'] - c['fondo_L_tensione']) * Tn
        h = 2.0 * math.pi * (((s['pc'] or 0) * 7) % 12) / 12.0 + 0.6
        colori = {'a': oklab_to_srgb(*s['a']), 'b': oklab_to_srgb(*s['b']),
                  'c': oklab_to_srgb(c['accento_L'], c['accento_C'] * math.cos(h), c['accento_C'] * math.sin(h)),
                  'f': oklab_to_srgb(Lf, 0.25 * s['a'][1], 0.25 * s['a'][2]),
                  'e': oklab_to_srgb(c['ambiente_L'], s['e'][0], s['e'][1])}

        # --- caduta dei grani: direzione (la discesa intera, la salita a meta') e carattere delle schede
        drift = direzione if direzione < 0 else 0.5 * direzione
        cad = clip(drift - 0.6 * w['tristezza'] - 0.35 * w['nostalgia'] + 0.25 * w['gioia'] + 0.4 * w['trascendenza'], -1.0, 1.0)
        if g(out, 'udibile', 0.0) <= 0.5:
            cad = 0.0                                   # nel silenzio non cade nulla
        s['cad'] += (cad - s['cad']) * k(c['tau_caduta'])
        s['cad_fase'] += s['cad'] * c['caduta_vel'] * dt

        n = s['n']
        if 'raggio' in out and c['grano'] > 0 and c['anelli_passo'] > 0:                  # palla piccola: meno anelli, o i grani si toccano
            n = min(n, max(1.0, float(out['raggio']) / (c['anelli_passo'] * c['grano'])))
        o = {'fig_n': n, 'fig_m': s['m'],
             'fig_rottura': clip((T - c['rottura_da']) / max(c['rottura_a'] - c['rottura_da'], 1e-3)),
             'fig_famiglia': clip((g(out, 'curvature', 0.5) - c['famiglia_da']) / max(c['famiglia_a'] - c['famiglia_da'], 1e-3)),
             'fig_petali': clip((norma(E, 'E', c) - c['petali_da']) / max(c['petali_a'] - c['petali_da'], 1e-3)),
             'campo_m': s['m_bers'],
             'impulso': s['imp'], 'giro': s['giro'], 'caduta': s['cad'], 'cad_fase': s['cad_fase'], 'scia': clip(g(out, 'lifetime', 0.5)),
             'scheda': float(max(range(len(NOMI)), key=lambda i: w[NOMI[i]]))}
        # --- il campo: gli stessi caratteri, lisciati e portati a gradini (con un margine, per non ballare tra due gradini)
        kc = k(c['campo_tau'])
        for nome, vivo in (('n', s['n']), ('rottura', o['fig_rottura']), ('famiglia', o['fig_famiglia']), ('petali', o['fig_petali'])):
            lento = s['campo'].get(nome)
            lento = vivo if lento is None else lento + (vivo - lento) * kc
            s['campo'][nome] = lento
            passo = max(c['campo_passo_n'] if nome == 'n' else c['campo_passo'], 1e-3)
            q = s['q'].get(nome)
            if q is None or abs(lento - q) > passo * (0.5 + c['campo_margine']):
                q = round(lento / passo) * passo
            s['q'][nome] = q
            o['campo_' + nome] = q
        for nome, rgb in colori.items():
            for comp, v in zip('rgb', rgb):
                o['pal_' + nome + comp] = float(v)
        return {n: float(o[n]) for n in FIG_OUT}
'''
FIGURA_EXEC = r'''"""Quando la tabella 'figura' cambia, la figura riparte con i nuovi valori (giro, caduta e colori non saltano)."""

def onTableChange(dat):
    op('motore').module.ricarica_figura()
    return
'''
GENERAZIONE = r'''"""LUDWIG - regia della generazione con ComfyUI (Schema B): dallo stato emotivo alla richiesta.

Niente soglie e niente scatti: Piacevolezza ed Energia, lisciate, diventano due pesi continui che mescolano
le quattro materie dei quadranti; la Tensione ne aggiunge una quinta; l'Energia decide anche di quanto la
materia si allarga da un'immagine alla successiva. I testi e i numeri stanno nella tabella 'generazione'.

Con la figura: le materie sono nove, una per scheda della sezione 3c della tabella. Il modello passa i
pesi delle schede; le due che pesano di piu' danno i due testi dell'ambiente, mescolati secondo le loro parti, e un
testo a parte veste le linee nodali (la maschera che arriva da TouchDesigner e' quella delle linee). Il workflow e'
lo stesso dello Schema B: i due testi occupano i posti 'bassi' della cascata, quelli 'alti' li ripetono e pesano zero.
"""
import math

TABELLA = [
    ('versione', 'gen-0.6', 'identifica questa regia nei log'),
    ('testo_tristezza', 'dark ink clouds dissolving in still water, sparse slow drifting dust, heavy mist, dim cold light, soft matte grain', 'Piacevolezza bassa, Energia bassa'),
    ('testo_inquietudine', 'tangled taut black fibres and sharp cracked obsidian shards, turbulent smoke, harsh raking light, rough gritty grain', 'Piacevolezza bassa, Energia alta'),
    ('testo_serenita', 'wide smooth silk veils folding slowly, pearly translucent haze, soft diffuse glow, fine velvet grain', 'Piacevolezza alta, Energia bassa'),
    ('testo_gioia', 'dense radiant flowing threads and sparkling glass beads, swirling luminous ribbons, bright light, crisp fine grain', 'Piacevolezza alta, Energia alta'),
    ('testo_tensione', 'twisted knotted wires under strain, fractured crystalline edges, splinters, high contrast', 'si aggiunge con la Tensione'),
    ('testo_nucleo', 'corona of fine dense filaments radiating from the centre, intricate detail, flat frontal view', 'solo attorno alla palla'),
    ('coda', ', seamless all-over texture, flat frontal view, abstract macro texture', 'aggiunta ai cinque testi dell ambiente'),
    ('centro_P', 0.46, 'Piacevolezza a cui le materie di sinistra e di destra pesano uguale (a meta tra i due brani)'),
    ('larghezza_P', 0.30, 'intervallo di Piacevolezza che porta il peso da 0 a 1'),
    ('centro_E', 0.40, 'Energia a cui le materie calme e mosse pesano uguale'),
    ('larghezza_E', 0.30, 'intervallo di Energia che porta il peso da 0 a 1'),
    ('tensione_da', 0.30, 'sotto questa Tensione la quinta materia non entra'),
    ('tensione_a', 0.75, 'a questa Tensione entra al massimo'),
    ('tensione_max', 0.60, 'peso massimo della materia della Tensione (mai oltre 0,7)'),
    ('tau', 6.0, 'secondi di lisciatura dei pesi'),
    ('nucleo', 0.8, 'forza del testo del nucleo attorno alla palla'),
    ('sigma1', 9.0, 'prima passata: quanto l immagine si allontana da quella di partenza (1,6 poco - 14,6 del tutto)'),
    ('sigma1b', 0.0, 'secondo passo della prima passata (0 = un passo solo)'),
    ('sigma2', 2.5, 'seconda passata: rifinitura dopo l ingrandimento'),
    ('seed', 1207, 'seme del rumore: fermo, perche la composizione resti'),
    ('materia_tristezza', 'deep blue ink dissolving in still dark water, slow sinking pigment clouds, cold dim light, soft matte grain', 'scheda Tristezza'),
    ('materia_nostalgia', 'concentric rings of warm amber dust and worn sepia paper fibres, faded golden haze, low evening light, soft grain', 'scheda Nostalgia'),
    ('materia_gioia', 'radiant golden pollen and sparkling glass beads on flowing luminous ribbons, sunlit, crisp fine grain', 'scheda Gioia'),
    ('materia_meraviglia', 'iridescent opal nebula, pearl and lilac mist with fine stardust, soft glowing light', 'scheda Meraviglia'),
    ('materia_serenita', 'smooth pale jade silk veils and calm sea-glass water, pearly haze, soft diffuse glow, fine velvet grain', 'scheda Serenita'),
    ('materia_tensione', 'cracked black obsidian with thin glowing crimson veins, taut dark wires, splinters, harsh raking light', 'scheda Tensione'),
    ('materia_potenza', 'molten metal and embers, heavy flowing lava crust with gold seams, dense smoke, strong light', 'scheda Potenza'),
    ('materia_trascendenza', 'pure white light through high thin clouds, pale blue halo, weightless luminous mist', 'scheda Trascendenza'),
    ('materia_tenerezza', 'soft pink petals and warm cream silk, gentle blush glow, delicate fine fibres', 'scheda Tenerezza'),
    ('materia_linee', 'raised ridges of fine glowing sand, bright luminous filaments, intricate detail, flat frontal view', 'con la figura: solo sulle linee nodali'),
    ('coda_figura', ', abstract macro texture, concentric rippling ridges, flat frontal view', 'aggiunta alle materie delle schede'),
    ('linee', 1.0, 'forza della materia delle linee'),
    ('sigma1_figura', 3.0, 'prima passata con la figura: bassa, perche la materia segua le linee della guida (misurato: aderenza 0,59 a 2,6 - 0,41 a 3,2 - 0,16 a 4,2)'),
    ('zoom_figura', 1.0, 'con la figura la materia non si allarga: la figura sta ferma nello spazio'),
    ('coda_klein', ', raised ridges of fine glowing sand along the lines, abstract macro texture, flat frontal view', 'Schema C (FLUX.2 klein): aggiunta alle materie delle schede'),
    ('klein_passi', 5, 'Schema C: passi della scala'),
    ('klein_da', 2, 'Schema C: passo da cui si parte; piu alto: la guida resta di piu, la materia entra di meno (5 e 2: tre passi, circa 2 s sulla 2080 Ti)'),
    ('distacco', 0.06, 'di quanto una scheda deve superare l altra per prenderne il posto nei testi'),
    ('zoom_min', 1.02, 'di quanto la materia si allarga a ogni immagine con Energia 0'),
    ('zoom_max', 1.07, 'e con Energia 1'),
]
_TESTI = ('tristezza', 'inquietudine', 'serenita', 'gioia', 'tensione', 'nucleo')
SCHEDE = ('tristezza', 'nostalgia', 'gioia', 'meraviglia', 'serenita', 'tensione', 'potenza', 'trascendenza', 'tenerezza')
_SERIE = {r[0]: r[1] for r in TABELLA}
SIGMA_MAX = 14.62


def config(over=None):
    """Valori di serie, con sopra quelli della tabella di TouchDesigner (che arrivano come testo)."""
    c = dict(_SERIE)
    for k, v in (over or {}).items():
        if k in c and isinstance(c[k], float):
            try:
                c[k] = float(v)
            except (TypeError, ValueError):
                pass
        elif k in c and isinstance(c[k], int):
            try:
                c[k] = int(float(v))
            except (TypeError, ValueError):
                pass
        else:
            c[k] = v
    return c


def clip(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def _scala(valori, serie):
    v = [float(x) for x in valori if float(x) > 0.0]
    buona = v and all(0.0 < x <= SIGMA_MAX for x in v) and all(a > b for a, b in zip(v, v[1:]))
    return v if buona else list(serie)


class Generazione:
    def __init__(self, cfg=None):
        self.cfg = config(cfg)
        self.s = {'t': None, 'P': None, 'E': None, 'T': None, 'w': None, 'coppia': None}

    def step(self, now, P, E, T, schede=None):
        """Un frame: liscia i tre valori e, con la figura, i pesi delle nove schede. Un passo non conta mai piu' di un decimo di secondo."""
        s = self.s
        if s['t'] is None:
            s.update(t=now, P=P, E=E, T=T)
            k = 1.0
        else:
            dt = min(max(now - s['t'], 0.0), 0.1)
            k = 1.0 - math.exp(-dt / max(self.cfg['tau'], 1e-3))
            s['t'] = now
            s['P'] += (P - s['P']) * k
            s['E'] += (E - s['E']) * k
            s['T'] += (T - s['T']) * k
        if not schede:
            s['w'], s['coppia'] = None, None                       # si torna alla palla
        elif s['w'] is None:
            s['w'] = {n: float(schede.get(n, 0.0)) for n in SCHEDE}
        else:
            for n in SCHEDE:
                s['w'][n] += (float(schede.get(n, 0.0)) - s['w'][n]) * k
        return self.zona()

    def coppia(self):
        """Con la figura: le due schede che danno i testi e la parte della seconda. Chi c'e' resta finche' un'altra non la supera con distacco."""
        w, d = self.s['w'], float(self.cfg['distacco'])
        if not w:
            return None
        prima, seconda = self.s['coppia'] or (None, None)
        meglio = max(SCHEDE, key=lambda n: w[n])
        if prima is None or (meglio != prima and w[meglio] > w[prima] + d):
            prima = meglio
        altre = [n for n in SCHEDE if n != prima]
        meglio = max(altre, key=lambda n: w[n])
        if seconda is None or seconda == prima or (meglio != seconda and w[meglio] > w[seconda] + d):
            seconda = meglio
        self.s['coppia'] = (prima, seconda)
        tot = w[prima] + w[seconda]
        return prima, seconda, (w[seconda] / tot if tot > 1e-6 else 0.0)

    def pesi(self):
        c, s = self.cfg, self.s
        if s['t'] is None:
            return 0.5, 0.5, 0.0
        wP = clip(0.5 + (s['P'] - c['centro_P']) / max(c['larghezza_P'], 1e-3))
        wE = clip(0.5 + (s['E'] - c['centro_E']) / max(c['larghezza_E'], 1e-3))
        wT = clip((s['T'] - c['tensione_da']) / max(c['tensione_a'] - c['tensione_da'], 1e-3)) * min(c['tensione_max'], 0.7)
        return wP, wE, wT

    def zoom(self):
        c = self.cfg
        if self.s['w']:
            return float(c['zoom_figura'])
        return c['zoom_min'] + (c['zoom_max'] - c['zoom_min']) * self.pesi()[1]

    def zona(self):
        """La materia che pesa di piu', con la sua parte; la tensione se entra per almeno un quinto."""
        if self.s['w']:
            prima, seconda, parte = self.coppia()
            w = self.s['w']
            return '%s %d%%' % (prima, round(100 * w[prima])) + (' + %s %d%%' % (seconda, round(100 * w[seconda])) if w[seconda] >= 0.2 else '')
        wP, wE, wT = self.pesi()
        parti = {'tristezza': (1 - wP) * (1 - wE), 'inquietudine': (1 - wP) * wE, 'serenita': wP * (1 - wE), 'gioia': wP * wE}
        nome = max(parti, key=parti.get)
        testo = '%s %d%%' % (nome, round(100 * parti[nome]))
        return testo + (' + tensione %d%%' % round(100 * wT) if wT >= 0.2 else '')

    def richiesta(self):
        c = self.cfg
        if self.s['w']:
            prima, seconda, parte = self.coppia()
            a, b = str(c['materia_' + prima]) + str(c['coda_figura']), str(c['materia_' + seconda]) + str(c['coda_figura'])
            testi = {'tristezza': a, 'inquietudine': b, 'serenita': a, 'gioia': b, 'tensione': a, 'nucleo': str(c['materia_linee'])}
            try:
                passi, da = int(float(c['klein_passi'])), int(float(c['klein_da']))
            except (TypeError, ValueError):
                passi, da = 0, 0
            if not (1 <= da < passi <= 12):
                passi, da = int(_SERIE['klein_passi']), int(_SERIE['klein_da'])
            return {'testi': testi, 'wP': 0.0, 'wE': round(parte, 3), 'wT': 0.0, 'nucleo': float(c['linee']),
                    'sigma1': _scala([c['sigma1_figura']], [_SERIE['sigma1_figura']]), 'sigma2': _scala([c['sigma2']], [_SERIE['sigma2']]),
                    'seed': int(c['seed']),
                    # per lo Schema C (FLUX.2 klein): le due schede, la parte della seconda, i nove testi fissi, i passi
                    'coppia': [prima, seconda], 'parte': round(parte, 3), 'materie': {n: str(c['materia_' + n]) + str(c['coda_klein']) for n in SCHEDE},
                    'klein_passi': passi, 'klein_da': da}
        wP, wE, wT = self.pesi()
        testi = {k: str(c['testo_' + k]) + (str(c['coda']) if k != 'nucleo' else '') for k in _TESTI}
        return {'testi': testi, 'wP': round(wP, 3), 'wE': round(wE, 3), 'wT': round(wT, 3), 'nucleo': float(c['nucleo']),
                'sigma1': _scala([c['sigma1'], c['sigma1b']], [_SERIE['sigma1']]), 'sigma2': _scala([c['sigma2']], [_SERIE['sigma2']]),
                'seed': int(c['seed'])}
'''
REGIA = r'''"""LUDWIG - regia della generazione in TouchDesigner: tiene l'istanza di Generazione, le passa lo stato emotivo a
ogni frame e da' al client la richiesta per ComfyUI. Il calcolo sta nel DAT 'generazione_mod', testi e numeri
nella tabella 'generazione' (si possono cambiare mentre gira)."""
G = {'g': None}


def gen():
    if G['g'] is None:
        ricarica()
    return G['g']


def ricarica():
    """Rilegge la tabella. I pesi lisciati non ripartono: cambiare un testo non fa saltare l'immagine."""
    t = op('generazione')
    cfg = {t[r, 0].val: t[r, 1].val for r in range(1, t.numRows)} if t is not None else {}
    nuova = op('generazione_mod').module.Generazione(cfg)
    if G['g'] is not None:
        nuova.s.update(G['g'].s)
    G['g'] = nuova
    parent().par.Versione = str(nuova.cfg['versione'])
    return nuova


def passo(now, out, schede=None):
    """Un frame del modello emotivo. Restituisce la materia dominante e la scrive nel parametro Zona.
    schede: con la figura accesa, i pesi delle nove schede; senza, la generazione e' quella della palla."""
    zona = gen().step(now, out['piacevolezza'], out['energia'], out['tensione'], schede=schede)
    if parent().par.Zona.eval() != zona:
        parent().par.Zona = zona
    return zona


def richiesta():
    return gen().richiesta()


def zoom():
    return gen().zoom()
'''
GENERAZIONE_EXEC = r'''"""Quando la tabella 'generazione' cambia, la regia la rilegge."""

def onTableChange(dat):
    op('regia').module.ricarica()
    return
'''
WORKFLOW_B = r'''"""LUDWIG - workflow ComfyUI 'Schema B': atmosfera e materia generate, in formato API.

Rispetto allo Schema A (un prompt, una passata a 512x512):
- sei prompt codificati insieme; i quattro dei quadranti Piacevolezza x Energia e quello della Tensione si
  mescolano con ConditioningAverage, con pesi continui che arrivano dal modello emotivo;
- un prompt a parte per il nucleo, applicato solo attorno alla palla con una maschera che arriva da TouchDesigner
  (ConditioningSetMask + ConditioningCombine);
- immagine di partenza in 16:9 preparata da TD (guida a colori del segno mescolata con l'ultima immagine generata);
- due passate: 768x432 (uno o due passi), poi ingrandimento del latente a 1024x576 e rifinitura a sigma basso;
  le scale di sigma arrivano da TD come testo (ManualSigmas);
- FreeU_V2 sul modello. Solo nodi di serie di ComfyUI piu' i tre nodi ComfyUI-TD, e il solo modello SD-Turbo.
"""

TESTI = ('tristezza', 'inquietudine', 'serenita', 'gioia', 'tensione', 'nucleo')
N = {'modello': '4', 'freeu': '20', 'init': '10', 'scala_init': '11', 'codifica': '12',
     'immagine_maschera': '30', 'scala_maschera': '31', 'maschera': '32', 'maschera_inversa': '33',
     'testo_tristezza': '61', 'testo_inquietudine': '62', 'testo_serenita': '63', 'testo_gioia': '64', 'testo_tensione': '65', 'testo_nucleo': '66',
     'negativo': '7', 'mix_basso': '40', 'mix_alto': '41', 'mix_piacevolezza': '42', 'mix_tensione': '43',
     'area_ambiente': '44', 'area_nucleo': '45', 'condizione': '46',
     'sigma1': '18', 'sampler': '14', 'passata1': '3', 'ingrandisci': '50', 'sigma2': '52', 'passata2': '53',
     'decodifica': '8', 'uscita': '15', 'eco': '16'}


SIGMA_MAX = 14.62      # sigma piu' alta di SD-Turbo: oltre non ha senso


def testo_sigma(valori):
    """Scala di sigma per ManualSigmas: decrescente, positiva, chiusa da 0. Es. [7.0, 2.25] -> '7.0, 2.25, 0'."""
    v = [float(x) for x in valori]
    if not v or any(x <= 0.0 or x > SIGMA_MAX for x in v) or any(a <= b for a, b in zip(v, v[1:])):
        raise ValueError('scala di sigma non valida: %r' % (valori,))
    return ', '.join(repr(round(x, 3)) for x in v) + ', 0'


def workflow(w1=768, h1=432, w2=1024, h2=576, freeu=True, prova=False):
    """Il grafo in formato API. prova=True: l'uscita e' un'anteprima leggibile da /history invece dei nodi verso TD."""
    n = N
    modello = [n['freeu'], 0] if freeu else [n['modello'], 0]
    clip, vae = [n['modello'], 1], [n['modello'], 2]
    def nodo(tipo, titolo, **ingressi):
        return {'class_type': tipo, '_meta': {'title': titolo}, 'inputs': ingressi}
    def media(titolo, da, a):
        return nodo('ConditioningAverage', titolo, conditioning_to=[n[a], 0], conditioning_from=[n[da], 0], conditioning_to_strength=0.5)
    def passata(titolo, sigmas, latente, seed):
        return nodo('SamplerCustom', titolo, model=modello, add_noise=True, noise_seed=seed, cfg=1.0, positive=[n['condizione'], 0],
                    negative=[n['negativo'], 0], sampler=[n['sampler'], 0], sigmas=[n[sigmas], 0], latent_image=[n[latente], 0])
    wf = {
        n['modello']: nodo('CheckpointLoaderSimple', 'Modello SD-Turbo', ckpt_name='sd_turbo.safetensors'),
        n['freeu']: nodo('FreeU_V2', 'FreeU: piu dettaglio senza costo', model=[n['modello'], 0], b1=1.3, b2=1.4, s1=0.9, s2=0.2),
        n['init']: nodo('LoadTDImage', 'TD IN - immagine di partenza (guida + ultima generata)', image=''),
        n['scala_init']: nodo('ImageScale', 'Guardia - prima passata', image=[n['init'], 0], upscale_method='bilinear', width=w1, height=h1, crop='center'),
        n['codifica']: nodo('VAEEncode', 'VAE Encode', pixels=[n['scala_init'], 0], vae=vae),
        n['immagine_maschera']: nodo('LoadTDImage', 'TD IN - maschera del nucleo (bianco attorno alla palla)', image=''),
        n['scala_maschera']: nodo('ImageScale', 'Guardia - maschera', image=[n['immagine_maschera'], 0], upscale_method='bilinear', width=w1, height=h1, crop='center'),
        n['maschera']: nodo('ImageToMask', 'Maschera del nucleo', image=[n['scala_maschera'], 0], channel='red'),
        n['maschera_inversa']: nodo('InvertMask', 'Maschera dell ambiente', mask=[n['maschera'], 0]),
        n['negativo']: nodo('CLIPTextEncode', 'Negativo (inattivo con CFG 1)', clip=clip, text=''),
        n['mix_basso']: media('Piacevolezza bassa: tristezza -> inquietudine (peso = Energia)', 'testo_tristezza', 'testo_inquietudine'),
        n['mix_alto']: media('Piacevolezza alta: serenita -> gioia (peso = Energia)', 'testo_serenita', 'testo_gioia'),
        n['mix_piacevolezza']: media('Basso -> alto (peso = Piacevolezza)', 'mix_basso', 'mix_alto'),
        n['mix_tensione']: media('Ambiente -> tensione (peso = Tensione)', 'mix_piacevolezza', 'testo_tensione'),
        n['area_ambiente']: nodo('ConditioningSetMask', 'Ambiente: fuori dal nucleo', conditioning=[n['mix_tensione'], 0], mask=[n['maschera_inversa'], 0], strength=1.0, set_cond_area='default'),
        n['area_nucleo']: nodo('ConditioningSetMask', 'Nucleo: attorno alla palla', conditioning=[n['testo_nucleo'], 0], mask=[n['maschera'], 0], strength=1.0, set_cond_area='default'),
        n['condizione']: nodo('ConditioningCombine', 'Ambiente + nucleo', conditioning_1=[n['area_ambiente'], 0], conditioning_2=[n['area_nucleo'], 0]),
        n['sigma1']: nodo('ManualSigmas', 'TD IN - sigma della prima passata (quanto si allontana dalla partenza)', sigmas='7.0, 2.25, 0'),
        n['sampler']: nodo('KSamplerSelect', 'Sampler', sampler_name='euler_ancestral'),
        n['passata1']: passata('Prima passata 768x432', 'sigma1', 'codifica', 1207),
        n['ingrandisci']: nodo('LatentUpscale', 'Ingrandimento del latente', samples=[n['passata1'], 0], upscale_method='bislerp', width=w2, height=h2, crop='disabled'),
        n['sigma2']: nodo('ManualSigmas', 'TD IN - sigma della seconda passata (rifinitura)', sigmas='2.5, 0'),
        n['passata2']: passata('Seconda passata 1024x576', 'sigma2', 'ingrandisci', 1208),
        n['decodifica']: nodo('VAEDecode', 'VAE Decode', samples=[n['passata2'], 0], vae=vae),
    }
    for k in TESTI:
        wf[n['testo_' + k]] = nodo('CLIPTextEncode', 'TD IN - prompt: ' + k, clip=clip, text=k)
    if not freeu:
        del wf[n['freeu']]
    if prova:
        wf[n['uscita']] = nodo('PreviewImage', 'Anteprima (solo prove)', images=[n['decodifica'], 0])
    else:
        wf[n['uscita']] = nodo('ImagetoTD(JPEG)', 'TD OUT - immagine JPEG', images=[n['decodifica'], 0], quality=88, broadcast=False)
        wf[n['eco']] = nodo('StringtoTD', 'TD OUT - eco ID keyframe', text='KF-00000', prefix='kf_id=', broadcast=False)
    return wf


def sostituzioni(r, init, maschera, kf=None):
    """Cio' che TouchDesigner cambia a ogni richiesta: {nodo: {ingresso: valore}}. r viene da ludwig_generazione."""
    n = N
    s = {n['init']: {'image': init}, n['immagine_maschera']: {'image': maschera},
         n['mix_basso']: {'conditioning_to_strength': r['wE']}, n['mix_alto']: {'conditioning_to_strength': r['wE']},
         n['mix_piacevolezza']: {'conditioning_to_strength': r['wP']}, n['mix_tensione']: {'conditioning_to_strength': r['wT']},
         n['area_nucleo']: {'strength': r['nucleo']}, n['sigma1']: {'sigmas': testo_sigma(r['sigma1'])}, n['sigma2']: {'sigmas': testo_sigma(r['sigma2'])},
         n['passata1']: {'noise_seed': int(r['seed'])}, n['passata2']: {'noise_seed': int(r['seed']) + 1}}
    for k in TESTI:
        s[n['testo_' + k]] = {'text': r['testi'][k]}
    if kf is not None:
        s[n['eco']] = {'text': kf}
    return s
'''
WORKFLOW_C = r'''"""LUDWIG - workflow ComfyUI 'Schema C': FLUX.2 [klein] 4B veste di materia la guida della figura, in formato API.

Rispetto allo Schema B (SD-Turbo, due passate, sei testi mescolati a cascata, maschera):
- modello FLUX.2 [klein] 4B distillato (Apache 2.0), con il suo codificatore di testo Qwen3-4B e il suo VAE;
- una sola passata a 1024x576 che parte dalla guida (la figura estesa a tutto lo schermo) e fa solo gli ultimi passi
  della scala: cosi' la materia nasce sulle linee della figura;
- nove testi fissi, uno per scheda emotiva: a ogni richiesta cambia solo quali due si mescolano e in che parte.
  I testi non cambiano mai, quindi ComfyUI li codifica una volta e li tiene (il codificatore pesa 7,5 GiB);
- stessi numeri dei nodi di uscita dello Schema B: il client in TouchDesigner e' lo stesso.
Solo nodi di serie di ComfyUI piu' i tre nodi ComfyUI-TD. Vale solo con la figura accesa.
"""

SCHEDE = ('tristezza', 'nostalgia', 'gioia', 'meraviglia', 'serenita', 'tensione', 'potenza', 'trascendenza', 'tenerezza')
N = {'modello': '1', 'testo': '2', 'vae': '3', 'media': '5', 'guida': '6', 'passi': '7', 'sampler': '8', 'rumore': '9', 'campiona': '11', 'decodifica': '12',
     'uscita': '15', 'eco': '16', 'init': '20', 'scala_init': '21', 'codifica': '22', 'taglio': '23'}
N.update({'materia_' + s: str(40 + i) for i, s in enumerate(SCHEDE)})


def workflow(w=1024, h=576, prova=False):
    """Il grafo in formato API. prova=True: l'uscita e' un'anteprima leggibile da /history invece dei nodi verso TD."""
    n = N
    def nodo(tipo, titolo, **ingressi):
        return {'class_type': tipo, '_meta': {'title': titolo}, 'inputs': ingressi}
    wf = {
        n['modello']: nodo('UNETLoader', 'Modello FLUX.2 klein 4B', unet_name='flux-2-klein-4b-fp8.safetensors', weight_dtype='default'),
        n['testo']: nodo('CLIPLoader', 'Codificatore di testo Qwen3-4B', clip_name='qwen_3_4b.safetensors', type='flux2', device='default'),
        n['vae']: nodo('VAELoader', 'VAE di FLUX.2', vae_name='flux2-vae.safetensors'),
        n['init']: nodo('LoadTDImage', 'TD IN - guida: la figura estesa a tutto lo schermo', image=''),
        n['scala_init']: nodo('ImageScale', 'Guardia - taglia', image=[n['init'], 0], upscale_method='bilinear', width=w, height=h, crop='center'),
        n['codifica']: nodo('VAEEncode', 'VAE Encode', pixels=[n['scala_init'], 0], vae=[n['vae'], 0]),
        n['media']: nodo('ConditioningAverage', 'TD IN - le due schede dominanti (peso = parte della seconda)', conditioning_to=[n['materia_' + SCHEDE[1]], 0],
                         conditioning_from=[n['materia_' + SCHEDE[0]], 0], conditioning_to_strength=0.0),
        n['guida']: nodo('BasicGuider', 'Guida del campionamento', model=[n['modello'], 0], conditioning=[n['media'], 0]),
        n['passi']: nodo('Flux2Scheduler', 'TD IN - passi della scala', steps=5, width=w, height=h),
        n['taglio']: nodo('SplitSigmas', 'TD IN - da quale passo si parte (prima: la guida resta)', sigmas=[n['passi'], 0], step=2),
        n['sampler']: nodo('KSamplerSelect', 'Sampler', sampler_name='euler'),
        n['rumore']: nodo('RandomNoise', 'TD IN - seme', noise_seed=1207),
        n['campiona']: nodo('SamplerCustomAdvanced', 'Campionamento dagli ultimi passi', noise=[n['rumore'], 0], guider=[n['guida'], 0], sampler=[n['sampler'], 0],
                            sigmas=[n['taglio'], 1], latent_image=[n['codifica'], 0]),
        n['decodifica']: nodo('VAEDecode', 'VAE Decode', samples=[n['campiona'], 0], vae=[n['vae'], 0]),
    }
    for s in SCHEDE:
        wf[n['materia_' + s]] = nodo('CLIPTextEncode', 'TD IN - materia: ' + s, clip=[n['testo'], 0], text=s)
    if prova:
        wf[n['uscita']] = nodo('PreviewImage', 'Anteprima (solo prove)', images=[n['decodifica'], 0])
    else:
        wf[n['uscita']] = nodo('ImagetoTD(JPEG)', 'TD OUT - immagine JPEG', images=[n['decodifica'], 0], quality=88, broadcast=False)
        wf[n['eco']] = nodo('StringtoTD', 'TD OUT - eco ID keyframe', text='KF-00000', prefix='kf_id=', broadcast=False)
    return wf


def sostituzioni(r, init, maschera, kf=None):
    """Cio' che TouchDesigner cambia a ogni richiesta: {nodo: {ingresso: valore}}. r viene da ludwig_generazione (con la figura).
    La maschera non serve: qui la materia delle linee sta nel testo. I nove testi si riscrivono uguali ogni volta."""
    n = N
    prima, seconda = r['coppia']
    s = {n['init']: {'image': init},
         n['media']: {'conditioning_from': [n['materia_' + prima], 0], 'conditioning_to': [n['materia_' + seconda], 0], 'conditioning_to_strength': r['parte']},
         n['passi']: {'steps': int(r['klein_passi'])}, n['taglio']: {'step': int(r['klein_da'])}, n['rumore']: {'noise_seed': int(r['seed'])}}
    for k in SCHEDE:
        s[n['materia_' + k]] = {'text': r['materie'][k]}
    if kf is not None:
        s[n['eco']] = {'text': kf}
    return s
'''
AI_CLIENT = r'''"""LUDWIG - Schema B e Schema C: client dello strato generato verso ComfyUI.
Il parametro Modello sceglie il workflow: SD-Turbo (Schema B) o FLUX.2 klein 4B (Schema C, solo con la figura).

A ogni richiesta manda due immagini (quella di partenza e la maschera del nucleo) e cio' che la regia ha deciso
dallo stato emotivo: pesi dei testi, scale di sigma, seme. Una richiesta alla volta: se un lavoro e' in corso
la nuova richiesta si scarta. Dal Textport:  op('/project1/layer_semantic_b/client').module.send()
"""
import json, base64, uuid, struct, time
import numpy as np
import cv2

OUT_NODE = '15'   # nodo ImagetoTD(JPEG) del workflow
LATENZA = 1.8     # secondi attesi per un'immagine finche' non c'e' una misura
ETA_MAX = 3.0     # intervalli oltre i quali un'immagine smette di allargarsi
S = {'busy': False, 't0': 0.0, 'sent_at': 0.0, 'frame': 0, 'prompt_id': None, 'kf_id': None,
     'counter': 0, 'frames': {}, 'front': 'kf_a', 'echo': None, 'node': None, 'ws_pid': None,
     'sigma': '', 'seed': '', 'send_ms': '', 'arrivo': {}, 'zoom': {}}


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


def _klein(c, r):
    """Schema C (FLUX.2 klein) solo se e' scelto nel parametro Modello, la richiesta viene dalla figura e il suo workflow e' montato."""
    p = getattr(c.par, 'Modello', None)
    return p is not None and str(p.eval()) == 'klein' and bool(r.get('coppia')) and op('workflow_c_api') is not None and op('workflow_c_mod') is not None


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
        r = op('regia').module.richiesta()
        klein = _klein(c, r)
        wf = json.loads(op('workflow_c_api' if klein else 'workflow_api').text)
        init = base64.b64encode(bytes(op('init').saveByteArray('.jpg', quality=0.9))).decode('ascii')
        mask = base64.b64encode(bytes(op('maschera').saveByteArray('.jpg', quality=0.9))).decode('ascii')
        if S['counter'] == 0:          # modulo appena caricato: si riparte dal registro
            S['counter'] = _last_id()
        S['counter'] += 1
        kf = kf_id or 'KF-%05d' % S['counter']
        pid = str(uuid.uuid4())
        sigma = 'klein %d/%d' % (r['klein_passi'], r['klein_da']) if klein else '/'.join('-'.join(str(round(float(x), 2)) for x in r[k]) for k in ('sigma1', 'sigma2'))
        seed = int(r['seed'])
        for nodo, campi in op('workflow_c_mod' if klein else 'workflow_mod').module.sostituzioni(r, init, mask, kf).items():
            if nodo in wf:
                wf[nodo]['inputs'].update(campi)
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
    """Libera il client e dimentica le immagini: la prossima riparte dalla sola guida."""
    _state('pronto', False)
    S.update(prompt_id=None, kf_id=None, echo=None, node=None, ws_pid=None, frames={}, arrivo={}, zoom={})
    parent().par.Haimmagine = False
    for nome in ('kf_a', 'kf_b'):
        op(nome).cook(force=True)


def _intervallo():
    return max(0.5, float(parent().par.Interval.eval()))


def scala(nome):
    """Di quanto si e' allargata l'immagine di un buffer da quando e' arrivata: la materia continua a muoversi
    nel verso in cui la prossima immagine la portera'. Dopo ETA_MAX intervalli si ferma."""
    t = S['arrivo'].get(nome)
    if t is None:
        return 1.0
    eta = min(max(absTime.seconds - t, 0.0) / _intervallo(), ETA_MAX)
    return float(S['zoom'].get(nome, 1.0)) ** eta


def anticipo():
    """Zoom dell'immagine che torna a ComfyUI: la porta dov'e' attesa la scena quando la nuova immagine arrivera'."""
    ms = float(parent().par.Lastms.eval())
    attesa = min(ms / 1000.0 if ms > 0 else LATENZA, _intervallo())
    return float(op('regia').module.zoom()) ** (attesa / _intervallo())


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
    S['arrivo'][back] = absTime.seconds
    S['zoom'][back] = float(op('regia').module.zoom())
    op(back).cook(force=True)
    S['front'] = back
    op('target').par.const0value = 1.0 if back == 'kf_b' else 0.0
    c = parent()
    c.par.Lastms = ms
    c.par.Count = int(c.par.Count.eval()) + 1
    c.par.Haimmagine = True
    _log('ok', ms, round((time.perf_counter() - t_b) * 1000.0, 1))
    _state('keyframe %s in %d ms' % (S['kf_id'], ms), False)
'''
AI_WEBCLIENT_CB = r'''"""Web Client DAT: risposta di ComfyUI alla richiesta /prompt."""

def onConnect(dat, id):
    return

def onDisconnect(dat, id):
    return

def onResponse(dat, statusCode, headerDict, data, id):
    op('client').module.on_http(statusCode, data)
    return

def onError(dat, id, url, error):
    op('client').module.on_http_error(str(error))
    return
'''
AI_WEBSOCKET_CB = r'''"""WebSocket DAT: messaggi di ComfyUI (stato dell'esecuzione e immagini)."""

def onConnect(dat):
    parent().par.Status = 'websocket connesso'
    return

def onDisconnect(dat):
    parent().par.Status = 'websocket non connesso'
    return

def onReceiveText(dat, rowIndex, message):
    op('client').module.on_text(message)
    return

def onReceiveBinary(dat, contents):
    op('client').module.on_binary(contents)
    return

def onReceivePing(dat, contents):
    dat.sendPong(contents)
    return

def onReceivePong(dat, contents):
    return

def onMonitorMessage(dat, message):
    return
'''
AI_SCRIPT_TOP_CB = r'''"""Script TOP: mostra l'ultima immagine ricevuta per questo buffer (nera finche' non ne arriva una)."""
import numpy

def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    a = op('client').module.S['frames'].get(scriptOp.name)
    if a is None:
        a = numpy.zeros((576, 1024, 4), dtype='uint8')
        a[:, :, 3] = 255
    scriptOp.copyNumpyArray(a)
    return

def onGetCookLevel(scriptOp):
    return CookLevel.AUTOMATIC
'''
AI_PAREXEC = r'''"""Pulsanti 'Genera ora' e 'Azzera' dello strato generato."""

def onPulse(par):
    if par.name == 'Send':
        op('client').module.send()
    elif par.name == 'Reset':
        op('client').module.reset()
    return
'''
AI_CLOCK_EXEC = r'''"""Una richiesta a ComfyUI ogni 'Interval' secondi, se la generazione e' accesa."""

def onOffToOn(channel, sampleIndex, val, prev):
    if parent().par.Active.eval():
        op('client').module.send()
    return
'''
GUIDA_GLSL = r'''// LUDWIG - guida per ComfyUI (Schema B). Quattro usi dello stesso file, scelti da uForma.z:
// 0 = immagine di partenza a colori: un campo di materia nei colori dello stato, che scorre piano, con un
//     nucleo chiaro dove sta la palla; 1 = maschera del nucleo: bianca attorno alla palla, nera altrove;
// 2 = guida della figura: le linee nodali della vibrazione, nei due colori della scheda, su tutto lo schermo
//     (la figura della palla continua nello spazio); 3 = maschera delle linee: bianca sulle linee, nera nei ventri.
// Stessa inquadratura della scena. Unita': frazioni dell'altezza.
uniform float uTime;
uniform vec4 uRes;      // larghezza, altezza
uniform vec4 uForma;    // raggio della palla, quota verticale, uso (0 guida, 1 maschera), velocita' di scorrimento del campo
uniform vec4 uGuida;    // luce dell'ambiente, luce del nucleo, grana, raggio della maschera (in raggi della palla)
uniform vec4 uFig;      // anelli, ordine di simmetria, rottura della simmetria, famiglia (come nella scena)
uniform vec4 uFigB;     // profondita' dei petali, tempo della figura (come nella scena)
uniform vec4 uLinee;    // usi 2 e 3: luce delle linee, mezza larghezza in cui la linea e' piena, dove finisce (in valore del campo), non usato
uniform vec3 uColA;
uniform vec3 uColB;
uniform vec3 uBordo;
uniform vec3 uFondo;

out vec4 fragColor;

const float PI = 3.14159265;

float hash1(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash1(i), hash1(i + vec2(1.0, 0.0)), f.x), mix(hash1(i + vec2(0.0, 1.0)), hash1(i + vec2(1.0, 1.0)), f.x), f.y);
}

// Il campo di vibrazione nel punto q (in raggi della palla): le linee nodali sono dove vale zero.
// Lo stesso testo sta in figura.glsl: la guida disegna la figura della scena.
float campo(vec2 q)
{
    float n = uFig.x, m = uFig.y, tf = uFigB.y;
    float r = length(q), th = atan(q.y, q.x);
    float m0 = floor(m), f = m - m0;
    float petali = mix(cos(m0 * th), cos((m0 + 1.0) * th), f) * (1.0 - 0.6 * min(r, 1.0)) * (0.6 + 1.8 * uFigB.x);
    float c = cos(PI * n * r + petali);                                           // piastra tonda: anelli a m lobi, un fiore al centro
    float a = PI * n, b = a * m / (m + 2.0);
    float s = (cos(a * q.x) * cos(b * q.y) - cos(b * q.x) * cos(a * q.y)) * 0.6; // piastra quadra: quattro assi
    float tt = cos(1.31 * a * q.x + 1.7 * tf) * cos(0.83 * a * q.y - 1.3 * tf);  // onda che corre: rompe la simmetria (si chiude ogni 20 pi secondi)
    return mix(s, c, uFig.w) + 0.7 * uFig.z * tt;
}

void main()
{
    float asp = uRes.x / max(uRes.y, 1.0);
    vec2 p = (vUV.st - 0.5) * vec2(asp, 1.0);
    float r = max(uForma.x, 0.02);
    float d = length(p - vec2(0.0, uForma.y));

    if (uForma.z > 1.5)
    {
        float psi = campo((p - vec2(0.0, uForma.y)) / r);
        float linea = 1.0 - smoothstep(max(uLinee.y, 0.0), max(uLinee.z, uLinee.y + 0.01), abs(psi));
        if (uForma.z > 2.5)
        {
            fragColor = vec4(vec3(linea), 1.0);
            return;
        }
        vec2 s = uTime * uForma.w * vec2(0.011, 0.006);
        float k = 0.5 * vnoise(p * 2.3 + s + 3.1) + 0.3 * vnoise(p * 5.6 - s * 1.7 + 11.7) + 0.2 * vnoise(p * 22.0 + s * 3.0 + 27.3);
        vec3 tinta = uBordo / max(max(uBordo.r, max(uBordo.g, uBordo.b)), 0.001);
        vec3 pol = mix(uColB, uColA, smoothstep(-0.04, 0.04, psi));
        float lontano = mix(1.0, 0.75, smoothstep(1.0, 3.0, d / r));                   // la figura continua nello spazio, un poco piu' piano
        vec3 col = uFondo + mix(tinta, pol, 0.35) * clamp((k - 0.25) * 2.0, 0.0, 1.0) * clamp(uGuida.x, 0.0, 1.0) * (0.35 + 0.65 * clamp(abs(psi), 0.0, 1.0));
        col = mix(col, pol * clamp(uLinee.x, 0.0, 1.0) * lontano, linea);
        col += (hash1(gl_FragCoord.xy + fract(uTime * 0.37) * 91.0) - 0.5) * uGuida.z;
        fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
        return;
    }

    if (uForma.z > 0.5)
    {
        float m = clamp(exp(-pow(d / (max(uGuida.w, 0.2) * r), 2.0)) * 1.2, 0.0, 1.0);
        fragColor = vec4(vec3(m), 1.0);
        return;
    }

    vec2 s = uTime * uForma.w * vec2(0.011, 0.006);
    float k = 0.5 * vnoise(p * 2.3 + s + 3.1) + 0.3 * vnoise(p * 5.6 - s * 1.7 + 11.7) + 0.2 * vnoise(p * 22.0 + s * 3.0 + 27.3);
    k = clamp((k - 0.30) * 2.2, 0.0, 1.0);
    vec3 tinta = uBordo / max(max(uBordo.r, max(uBordo.g, uBordo.b)), 0.001);
    float amb = clamp(uGuida.x, 0.0, 1.0);
    vec3 col = uFondo + tinta * k * amb + uColA * clamp(k - 0.55, 0.0, 1.0) * amb * 1.2;
    col += (hash1(gl_FragCoord.xy + fract(uTime * 0.37) * 91.0) - 0.5) * uGuida.z;
    col += uColA * uGuida.y * exp(-pow(d / (1.6 * r), 2.0));
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
'''
ASPETTO_GLSL = r'''// LUDWIG - aspetto dell'immagine generata (Schema B): la riporta ai colori dello stato emotivo senza toccarne
// la luminosita'. Le ombre e i mezzi toni prendono la tinta del bordo, le luci il colore chiaro del segno.
// uTinta.x: 0 = l'immagine resta com'e', 1 = solo i colori dello stato. Le luci bruciate vengono piegate (mai
// oltre 0,8 circa): cosi' tengono il colore. L'uscita serve alla scena e torna a ComfyUI come punto di partenza
// dell'immagine successiva: ne' il colore ne' la luce vanno alla deriva.
uniform vec4 uTinta;
uniform vec3 uColB;
uniform vec3 uBordo;

out vec4 fragColor;

void main()
{
    const vec3 W = vec3(0.2126, 0.7152, 0.0722);
    vec3 a = texture(sTD2DInputs[0], vUV.st).rgb;
    float k = dot(a, W);
    float kp = k <= 0.55 ? k : 0.55 + 0.25 * (1.0 - exp(-(k - 0.55) / 0.25));        // ginocchio: le luci si piegano verso 0,8
    vec3 tinta = uBordo / max(max(uBordo.r, max(uBordo.g, uBordo.b)), 0.001);
    vec3 c = mix(tinta, uColB, smoothstep(0.35, 0.95, k));
    c *= kp / max(dot(c, W), 0.001);
    a *= kp / max(k, 0.001);
    fragColor = vec4(clamp(mix(a, c, clamp(uTinta.x, 0.0, 1.0)), 0.0, 1.0), 1.0);
}
'''
GUARDIA_EXEC = r'''"""A ogni frame controlla che il modello stia avanzando; se l'uscita non e' visualizzata ferma la generazione di ComfyUI."""

def onFrameStart(frame):
    op('motore').module.guardia()
    return
'''
EMULATORE = r'''"""LUDWIG - emulatore del formato OSC del motore audio PRIN.

Costruisce pacchetti identici, byte per byte, a quelli di osc_live.OscSender (prin-main, commit 27e510f):
serve a provare il ricevitore di TouchDesigner senza avviare il motore. Non analizza audio.
Solo libreria standard.

Da terminale:  python prin_emulatore.py --seconds 20 --publish-ms 20 --port 9000
"""
import math
import socket
import struct
import time

TIMES = ['frame_index', 'start_seconds', 'end_seconds', 'time_seconds']
DREX_FIELDS = TIMES + ['confirmation_time_seconds', 'raw_value', 'model_value', 'state', 'segment',
                       'n_observations', 'warmup_count', 'n_bin_frames', 'n_valid_frames',
                       'calibration_mean', 'calibration_sd', 'surprisal_bits', 'belief_dynamics_js_bits',
                       'uncertainty_iqr', 'prediction_q25', 'prediction_median', 'prediction_q75']
SCHEMAS = {
    'rms': TIMES + ['rms', 'rms_channel_1'],
    'centroid': TIMES + ['spectral_centroid_hz'],
    'spread': TIMES + ['spectral_spread_hz', 'state'],
    'onset_strength': TIMES + ['onset_strength_raw', 'onset_strength_raw_channel_1'],
    'attack_rate': TIMES + ['n_detected_attacks', 'detected_attack_rate_per_second'],
    'majorness': TIMES + ['majorness', 'state'],
    'key_clarity': TIMES + ['tonal_center', 'key_mode', 'key_clarity', 'state', 'tonal_center_persistence',
                            'n_valid_estimates', 'n_estimates_in_history', 'persistence_history_complete'],
    'detected_attacks': ['attack_time_seconds', 'confirmation_time_seconds', 'strength'],
    'drex_rms': DREX_FIELDS, 'drex_centroid': DREX_FIELDS, 'drex_onset_strength': DREX_FIELDS,
}
NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
_NOT_PRIMARY = ('frame_index', 'start_seconds', 'end_seconds', 'time_seconds',
                'attack_time_seconds', 'confirmation_time_seconds', 'state')
_TEXT = ('state', 'key_mode', 'tonal_center')


def _string(value):
    raw = value.encode('ascii') + b'\0'
    return raw + b'\0' * (-len(raw) % 4)


def _message(address, value):
    tags, payloads = [], []
    for item in value if isinstance(value, (tuple, list)) else [value]:
        if isinstance(item, (bool, int)):
            tags.append('i'); payloads.append(struct.pack('>i', int(item)))
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError('valore OSC non finito')
            tags.append('f'); payloads.append(struct.pack('>f', item))
        elif isinstance(item, str):
            tags.append('s'); payloads.append(_string(item))
        else:
            raise TypeError('tipo OSC non previsto: %r' % (item,))
    return _string(address) + _string(',' + ''.join(tags)) + b''.join(payloads)


def bundle(messages):
    parts = [b'#bundle\0', struct.pack('>Q', 1)]
    for address, value in messages:
        m = _message(address, value)
        parts.extend((struct.pack('>i', len(m)), m))
    return b''.join(parts)


def packet(seq, audio_seconds, status, interval_ms, latest, events=(), first_event_id=0, previous=None):
    """Un pacchetto di stato. latest: nome della feature -> riga (dict) oppure None.

    Restituisce (byte, firme): le firme vanno ripassate come 'previous' al pacchetto successivo,
    perche' il flag 'updated' dice se la riga e' cambiata rispetto all'invio precedente.
    """
    previous = previous or {}
    messages = [('/prin/seq', int(seq)), ('/prin/time', float(audio_seconds)),
                ('/prin/status', status), ('/prin/interval_ms', float(interval_ms))]
    frames = {}
    for name, fields in SCHEMAS.items():
        prefix = '/prin/drex/' + name[5:] if name.startswith('drex_') else '/prin/' + name
        row = latest.get(name)
        present = row is not None
        row = row or {}
        row_time = float(row.get('time_seconds', row.get('attack_time_seconds', 0)))
        if present and max(row_time, float(row.get('confirmation_time_seconds', 0))) > audio_seconds + 1e-8:
            row, present = {}, False                                  # mai dati dal futuro
        signature = (row.get('frame_index'), row.get('time_seconds'), row.get('attack_time_seconds')) if present else None
        frames[name] = signature
        primary = [v for f, v in row.items() if f not in _NOT_PRIMARY]
        valid = present and row.get('state', 'valid') == 'valid' and any(v is not None for v in primary)
        messages.extend([(prefix + '/valid', int(valid)),
                         (prefix + '/updated', int(signature is not None and signature != previous.get(name))),
                         (prefix + '/age_ms', float((audio_seconds - row_time) * 1000) if present else -1.0)])
        for field in fields:
            value = row.get(field)
            field_valid = value is not None
            if value is None:
                value = '' if field in _TEXT else 0.0
            messages.append((prefix + '/' + field, value))
            messages.append((prefix + '/' + field + '_valid', int(field_valid)))
        if name == 'key_clarity':
            tonic = row.get('tonal_center')
            messages.append((prefix + '/tonal_center_pc', NOTES.index(tonic) if tonic in NOTES else -1))
            messages.append((prefix + '/mode_code', {'major': 1, 'minor': -1}.get(row.get('key_mode'), 0)))
    for offset, event in enumerate(events):
        messages.append(('/prin/event/attack', [first_event_id + offset, float(event['attack_time_seconds']),
                                                float(event['confirmation_time_seconds']), float(event['strength'])]))
    return bundle(messages), frames


def _times(t, hop):
    return {'frame_index': int(round(t / hop)), 'start_seconds': float(t - hop), 'end_seconds': float(t), 'time_seconds': float(t)}


def rows(t, rms=0.0, centroid=None, spread=None, onset=0.0, rate=None, n_attacks=None,
         majorness=None, key=None, drex=None):
    """Righe plausibili per ogni feature al tempo audio t. None = valore non disponibile."""
    out = dict.fromkeys(SCHEMAS)
    out['rms'] = {**_times(t, 0.025), 'rms': float(rms), 'rms_channel_1': float(rms)}
    out['centroid'] = {**_times(t, 0.023), 'spectral_centroid_hz': None if centroid is None else float(centroid)}
    out['spread'] = {**_times(t, 0.023), 'spectral_spread_hz': None if spread is None else float(spread),
                     'state': 'valid' if spread is not None else 'missing'}
    out['onset_strength'] = {**_times(t, 0.004), 'onset_strength_raw': float(onset), 'onset_strength_raw_channel_1': float(onset)}
    if rate is not None:
        out['attack_rate'] = {**_times(math.floor(t), 1.0), 'n_detected_attacks': int(n_attacks or 0),
                              'detected_attack_rate_per_second': float(rate)}
    if majorness is not None:
        out['majorness'] = {**_times(math.floor(t * 2) / 2, 0.5), 'majorness': float(majorness), 'state': 'valid'}
    if key is not None:
        out['key_clarity'] = {**_times(math.floor(t * 2) / 2, 0.5), 'tonal_center': key[0], 'key_mode': key[1],
                              'key_clarity': float(key[2]), 'state': 'valid', 'tonal_center_persistence': 0.5,
                              'n_valid_estimates': 4, 'n_estimates_in_history': 4, 'persistence_history_complete': True}
    for feature, value in (drex or {}).items():
        tb = math.floor(t * 10) / 10
        ok = value is not None
        out['drex_' + feature] = {**_times(tb, 0.1), 'confirmation_time_seconds': float(tb), 'raw_value': 0.0 if ok else None,
                                  'model_value': 0.0 if ok else None, 'state': 'valid' if ok else 'warming_up', 'segment': 0,
                                  'n_observations': 30 if ok else 5, 'warmup_count': 20 if ok else 5, 'n_bin_frames': 4,
                                  'n_valid_frames': 4, 'calibration_mean': 0.0 if ok else None, 'calibration_sd': 1.0 if ok else None,
                                  'surprisal_bits': float(value) if ok else None, 'belief_dynamics_js_bits': 0.01 if ok else None,
                                  'uncertainty_iqr': 1.2 if ok else None, 'prediction_q25': -0.6 if ok else None,
                                  'prediction_median': 0.0 if ok else None, 'prediction_q75': 0.6 if ok else None}
    return out


def send(data, port=9000, host='127.0.0.1'):
    k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        return k.sendto(data, (host, port))
    finally:
        k.close()


def demo_state(t):
    """Una frase di 16 s in ciclo: piano e rado, crescendo, culmine, chiusura. Restituisce (righe, attacchi)."""
    u = t % 16.0
    if u < 4:
        db, cen, step = -34 + u, 900.0, 1.0
    elif u < 8:
        db, cen, step = -30 + 3 * (u - 4), 1400 + 290 * (u - 4), 0.5
    elif u < 12:
        db, cen, step = -15.0, 3000.0, 0.4
    else:
        db, cen, step = -22 - 4 * (u - 12), 1200 - 120 * (u - 12), 1.5
    r = rows(t, rms=10 ** (db / 20), centroid=cen, spread=cen * 0.6, onset=8.0, rate=1 / step, n_attacks=int(2 / step),
             majorness=0.2 if t > 4 else None, key=('D', 'minor', 0.7) if t > 4 else None,
             drex={f: (2.0 if t > 2 else None) for f in ('rms', 'centroid', 'onset_strength')})
    return r, step


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seconds', type=float, default=20)
    p.add_argument('--publish-ms', type=float, default=20)
    p.add_argument('--port', type=int, default=9000)
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--delay-ms', type=float, default=120, help='ritardo simulato tra attacco e pubblicazione')
    a = p.parse_args()
    k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    interval, seq, eid, prev, next_attack, pending, last = a.publish_ms / 1000, 0, 0, {}, 0.5, [], None
    start = time.perf_counter()
    try:
        while True:
            t = time.perf_counter() - start
            done = t >= a.seconds
            r, step = demo_state(t)
            while next_attack <= t - a.delay_ms / 1000:
                pending.append({'attack_time_seconds': next_attack, 'confirmation_time_seconds': next_attack + 0.012, 'strength': 400.0})
                next_attack += step
            if pending:
                last = pending[-1]
            r['detected_attacks'] = last
            data, prev = packet(seq, t, 'complete' if done else 'running', a.publish_ms, r, pending, eid, prev)
            k.sendto(data, (a.host, a.port))
            eid += len(pending); pending = []; seq += 1
            if done:
                break
            time.sleep(max(0.0, start + seq * interval - time.perf_counter()))
    except KeyboardInterrupt:
        pass
    finally:
        k.close()
    print('inviati %d pacchetti e %d attacchi a %s:%d' % (seq, eid, a.host, a.port))


if __name__ == '__main__':
    main()
'''
REPLAY = r'''"""LUDWIG - riproduzione dei descrittori registrati dal motore audio PRIN.

Strumento di prova: rimanda sulla porta del ricevitore gli stessi pacchetti OSC che il motore invierebbe
analizzando il brano dal vivo (un pacchetto per frame, con l'ultimo passo di 20 ms gia' disponibile).
I valori vengono da LUDWIG_prin_registrato.npz, calcolato con gli estrattori di prin-main sui file audio.
Un brano puo' avere un file di descrittori suo (parametro 'File' + nome del brano in minuscolo): se manca o e' vuoto
vale il file comune.
Non usarlo insieme al motore vero: i due flussi si mescolerebbero.

Con 'Audio' acceso fa anche sentire il brano: il file audio parte dallo stesso punto dei dati, nello stesso
istante, e si ferma con loro. Serve solo all'ascolto: i descrittori restano quelli registrati dal motore.
"""
import os
import socket
import numpy as np

NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
DREX = ('rms', 'centroid', 'onset_strength')
CAMPI = ['rms', 'centroid', 'spread', 'onset', 'rate', 'natt', 'maj', 'key', 'pc', 'mode', 'att_t', 'att_c', 'att_s', 'att_av'] + \
        ['%s_%s' % (a, f) for a in ('sur', 'bel', 'iqr') for f in DREX]
BRANI = ('Wagner', 'Beethoven')
S = {'z': None, 'chiave': None, 'tick': 0.02, 'n': 0, 'k': -1, 'ia': 0, 'seq': 0, 'prev': None, 't0': None, 'sock': None, 'pos': -10.0}


def _stato(msg):
    c = parent()
    if c.par.Stato.eval() != msg:
        c.par.Stato = msg


def _file(c, brano):
    """Il file dei descrittori del brano: il suo, se il parametro c'e' e non e' vuoto, altrimenti quello comune."""
    p = getattr(c.par, 'File' + brano.lower(), None)
    suo = str(p.eval()) if p is not None else ''
    return suo or str(c.par.File.eval())


def carica():
    """Legge il brano scelto dal suo file. Restituisce True se i dati sono pronti."""
    c = parent()
    brano = str(c.par.Brano.eval())
    chiave = (_file(c, brano), brano)
    if S['z'] is not None and S['chiave'] == chiave:
        return True
    S['z'] = None
    try:
        with np.load(chiave[0]) as z:
            S['tick'] = float(z['tick'])
            S['z'] = {k: np.array(z['%s_%s' % (chiave[1], k)]) for k in CAMPI}
    except Exception as e:
        _stato('file dei descrittori non leggibile: %r' % (e,))
        c.par.Play = False
        return False
    S['chiave'], S['n'] = chiave, len(S['z']['rms'])
    return True


def avvia():
    """Parte dal secondo 'Inizio' del brano."""
    c = parent()
    if not carica():
        return
    fast = op('/project1/analysis_fast')
    if fast is not None and fast.par.Simula.eval():
        fast.par.Simula = False                 # con la partitura di prova accesa il ricevitore scarta gli attacchi
    inizio = max(0.0, float(c.par.Inizio.eval()))
    S['t0'] = absTime.seconds - inizio
    S['k'] = int(inizio / S['tick'] + 1e-9) - 1
    S['ia'] = int(np.searchsorted(S['z']['att_av'], inizio, side='right'))
    S['seq'], S['prev'], S['pos'] = 0, None, -10.0
    if S['sock'] is None:
        S['sock'] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    senza = audio()
    _stato('in riproduzione: %s' % c.par.Brano.eval() + (' - senza audio: ' + senza if senza else ''))


def _righe(k, t):
    z = S['z']
    v = lambda name: None if np.isnan(z[name][k]) else float(z[name][k])
    pc, key = z['pc'][k], v('key')
    tonal = None if key is None else (NOTES[int(pc)] if not np.isnan(pc) and pc >= 0 else '',
                                      {1: 'major', -1: 'minor'}.get(0 if np.isnan(z['mode'][k]) else int(z['mode'][k]), ''), key)
    righe = op('emulatore').module.rows(t, rms=v('rms') or 0.0, centroid=v('centroid'), spread=v('spread'), onset=v('onset') or 0.0,
                                        rate=v('rate'), n_attacks=v('natt'), majorness=v('maj'), key=tonal,
                                        drex={f: v('sur_' + f) for f in DREX})
    for f in DREX:
        if v('sur_' + f) is not None:
            if v('bel_' + f) is not None:
                righe['drex_' + f]['belief_dynamics_js_bits'] = v('bel_' + f)
            if v('iqr_' + f) is not None:
                righe['drex_' + f]['uncertainty_iqr'] = v('iqr_' + f)
    return righe


def frame():
    """Da chiamare a ogni frame mentre 'Play' e' acceso: invia il passo piu' recente gia' disponibile."""
    if S['z'] is None or S['t0'] is None:
        return
    c, z, tick = parent(), S['z'], S['tick']
    t = absTime.seconds - S['t0']
    k = min(int(t / tick + 1e-9) - 1, S['n'] - 1)
    if k <= S['k']:
        return
    audio = (k + 1) * tick
    ib = int(np.searchsorted(z['att_av'], audio, side='right'))
    eventi = [{'attack_time_seconds': float(z['att_t'][i]), 'confirmation_time_seconds': float(z['att_c'][i]), 'strength': float(z['att_s'][i])}
              for i in range(S['ia'], ib)]
    data, S['prev'] = op('emulatore').module.packet(S['seq'], audio, 'running', tick * 1000.0 * (k - S['k']), _righe(k, audio), eventi,
                                                    first_event_id=S['ia'], previous=S['prev'])
    S['sock'].sendto(data, ('127.0.0.1', int(c.par.Porta.eval())))
    S['k'], S['ia'], S['seq'] = k, ib, S['seq'] + 1
    if audio - S['pos'] >= 0.5:
        S['pos'] = audio
        c.par.Posizione = round(audio, 1)
    if k >= S['n'] - 1:
        c.par.Play = False
        _stato('fine del brano')


def audio():
    """Allinea il file audio alla riproduzione: suona solo il brano scelto, dal punto in cui sono i dati piu' l'anticipo
    (che compensa il ritardo della scheda audio). Si puo' richiamare mentre suona. Restituisce '' oppure il motivo per cui
    l'audio non parte; non solleva mai: l'audio non deve fermare la riproduzione dei dati."""
    try:
        c = parent()
        if getattr(c.par, 'Audio', None) is None:
            return ''                                   # progetto montato prima dell'audio: tutto come prima
        scelto = str(c.par.Brano.eval())
        suona = S['t0'] is not None and bool(c.par.Audio.eval())
        motivo = ''
        for nome in BRANI:
            a = op('audio_' + nome.lower())
            if a is None:
                continue
            if not (suona and nome == scelto):
                a.par.play = False
                continue
            percorso = str(a.par.file.eval())
            if not os.path.exists(percorso):
                a.par.play = False
                motivo = 'brano non trovato (%s)' % (os.path.basename(percorso) or 'nessuno scelto')
                continue
            a.par.cuepoint = max(0.0, absTime.seconds - S['t0'] + float(c.par.Audioanticipo.eval()))
            a.par.cuepulse.pulse()
            a.par.play = True
        return motivo
    except Exception as e:
        return repr(e)[:80]


def ferma():
    S['t0'] = None
    audio()
    if 'fine' not in str(parent().par.Stato.eval()) and 'file' not in str(parent().par.Stato.eval()):
        _stato('fermo')
'''
REPLAY_EXEC = r'''"""A ogni frame, se 'Play' e' acceso, invia il passo successivo dei descrittori registrati."""

def onFrameStart(frame):
    if parent().par.Play.eval():
        op('replay').module.frame()
    return
'''
REPLAY_PAREXEC = r'''"""Play parte o ferma la riproduzione; cambiare brano, file o inizio mentre suona la fa ripartire.
Accendere o spegnere l'audio, o cambiarne l'anticipo, riallinea solo l'audio."""

def onValueChange(par, prev):
    m = op('replay').module
    if par.name == 'Play':
        if par.eval():
            m.avvia()
        else:
            m.ferma()
    elif par.name in ('Audio', 'Audioanticipo'):
        m.audio()                       # riallinea l'audio senza far ripartire i dati
    elif parent().par.Play.eval():
        m.avvia()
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
K = 16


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


def ensure(parent_comp, cls, name, x=0, y=0):
    """Il nodo se c'e' gia', altrimenti lo crea. Non distrugge mai."""
    o = parent_comp.op(name)
    if o is None:
        o = parent_comp.create(cls, name)
        o.nodeX, o.nodeY = x, y
        REPORT['creati'].append(o.path)
    return o


def wire(dst, *srcs):
    for i, s in enumerate(srcs):
        dst.inputConnectors[i].connect(s)
    return dst


def text(parent_comp, name, body, x=0, y=0, cls=None):
    d = ensure(parent_comp, cls or textDAT, name, x, y)
    d.text = body
    REPORT['sha'][d.path] = hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]
    return d


def docked(o, parname, suffix, body):
    """DAT agganciato che TD crea insieme al nodo (callback, pixel shader); se manca lo si crea."""
    d = getattr(o.par, parname).eval()
    if not hasattr(d, 'text'):
        d = o.parent().op(o.name + suffix) or o.parent().create(textDAT, o.name + suffix)
        d.dock = o
        setp(o, **{parname: d.name})
    d.text = body
    REPORT['sha'][d.path] = hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]
    return d


def blocks(o, seqname, n):
    try:
        getattr(o.seq, seqname).numBlocks = n
    except Exception as e:
        REPORT['parametri_mancanti'].append('%s.seq.%s (%s)' % (o.path, seqname, e))


def number(page, name, label, default, lo, hi, clamp_min=None, integer=False):
    p = (page.appendInt if integer else page.appendFloat)(name, label=label)[0]
    p.default = p.val = default
    p.normMin, p.normMax = lo, hi
    if clamp_min is not None:
        p.min, p.clampMin = clamp_min, True
    return p


def readonly(page, name, label):
    p = page.appendStr(name, label=label)[0]
    p.readOnly = True
    return p


def has_par(c, name):
    return name in [p.name for p in c.customPars]


def page_of(c, name):
    """La pagina di parametri con quel nome, creata solo se manca."""
    for pg in c.customPages:
        if pg.name == name:
            return pg
    return c.appendCustomPage(name)


def vectors_of(g, vectors):
    blocks(g, 'vec', len(vectors))
    for i, (uname, vals) in enumerate(vectors):
        setp(g, **{'vec%dname' % i: uname})
        for comp, v in zip('xyzw', vals):
            if isinstance(v, str):
                expr(g, 'vec%dvalue%s' % (i, comp), v)
            else:
                setp(g, **{'vec%dvalue%s' % (i, comp): v})
                par = getattr(g.par, 'vec%dvalue%s' % (i, comp), None)
                if par is not None and par.mode != ParMode.CONSTANT:       # era un'espressione in un montaggio precedente: scrivere il valore non basta
                    par.mode = ParMode.CONSTANT


def fill_table(c, name, righe, x, y):
    """Crea la tabella se manca e aggiunge le voci che non ci sono: i valori gia' presenti restano."""
    t = c.op(name)
    if t is None:
        t = ensure(c, tableDAT, name, x, y)
        t.clear()
        t.appendRow(['nome', 'valore', 'nota'])
    presenti = [t[r, 0].val for r in range(1, t.numRows)]
    for nome, valore, nota in righe:
        if nome not in presenti:
            t.appendRow([nome, valore, nota])
    return t


def container(name, comment, x, y):
    c = ROOT.op(name)
    new = c is None
    if new:
        c = ROOT.create(baseCOMP, name)
        c.nodeX, c.nodeY = x, y
        REPORT['creati'].append(c.path)
    c.comment = comment
    return c, new


def near(name, dx, dy):
    o = ROOT.op(name)
    return (o.nodeX + dx, o.nodeY + dy) if o is not None else (dx, dy - 900)


# ---------------------------------------------------------------- modello emotivo

def build_model():
    ns = {}
    exec(MODELLO, ns)
    c, new = container('emotion_model', 'Modello emotivo della Tabella_LUDWIG_v2: dai canali PRIN a Energia, Piacevolezza, Tensione, direzione, eventi e parametri grafici. Numeri nella tabella mappa. Uscita: Null CHOP out.', *near('mapping', 0, -300))
    if new:
        page = c.appendCustomPage('Modello')
        readonly(page, 'Versione', 'Versione della mappa')
        readonly(page, 'Stato', 'Stato')
        page.appendPulse('Azzera', label='Azzera')
    text(c, 'modello', MODELLO, 0, 250)
    text(c, 'motore', MOTORE, 200, 250)
    fill_table(c, 'mappa', ns['MAPPA'], 400, 250)
    if not has_par(c, 'Zona'):
        page = page_of(c, 'Atmosfera')
        readonly(page, 'Zona', 'Materia generata da ComfyUI')
    gx = text(c, 'guardia_atmosfera', GUARDIA_EXEC, 0, 550, executeDAT)
    setp(gx, framestart=True, active=True)
    a = ensure(c, selectCHOP, 'in_fast', 0, 50)
    setp(a, chops='../analysis_fast/prin/fast')
    b = ensure(c, selectCHOP, 'in_slow', 0, -50)
    setp(b, chops='../analysis_fast/prin/slow')
    m = wire(ensure(c, mergeCHOP, 'ingressi', 200, 0), a, b)
    s = ensure(c, scriptCHOP, 'calcolo', 400, 0)
    docked(s, 'callbacks', '_callbacks', CALCOLO_CALLBACKS)
    wire(s, m)
    nf = {}
    exec(FIGURA, nf)
    text(c, 'figura_mod', FIGURA, 0, 400)
    fill_table(c, 'figura', nf['TABELLA'], 200, 400)
    fe = text(c, 'figura_exec', FIGURA_EXEC, 600, 400, datexecuteDAT)
    setp(fe, dat='figura', tablechange=True, active=True)
    if not has_par(c, 'Figura'):
        page = page_of(c, 'Figura')
        p = page.appendToggle('Figura', label='La palla come figura di vibrazione (spento: la palla di prima)')[0]
        p.default = p.val = True
        readonly(page, 'Scheda', 'Scheda emotiva dominante (sezione 3c)')
    rn = wire(ensure(c, renameCHOP, 'nomi', 600, 0), s)
    setp(rn, renamefrom='*', renameto=' '.join(ns['OUT'] + nf['FIG_OUT']))
    wire(ensure(c, nullCHOP, 'out', 800, 0), rn)
    de = text(c, 'mappa_exec', MAPPA_EXEC, 400, 400, datexecuteDAT)
    setp(de, dat='mappa', tablechange=True, active=True)
    pe = text(c, 'parexec', PAREXEC_MODELLO, 600, 250, parameterexecuteDAT)
    expr(pe, 'op', 'parent()')
    setp(pe, pars='Azzera', custom=True, builtin=False, valuechange=False, onpulse=True)
    return c


# ---------------------------------------------------------------- scena

def build_sign():
    c, new = container('layer_sign', 'Segno della Tabella_LUDWIG_v2: una palla di particelle, eventi che se ne staccano, bordo nel colore medio. Uscita: Null TOP sign_out (1080p).', *near('layer_rhythm', 0, -300))
    if new:
        page = c.appendCustomPage('Segno')
        number(page, 'Diametro', 'Diametro di una particella (frazione altezza)', 0.022, 0.02, 0.05, clamp_min=0.02)   # mai sotto il 2% dell'altezza
        number(page, 'Corpo', 'Opacita del corpo della palla', 0.22, 0.0, 0.6, clamp_min=0.0)
        number(page, 'Contorno', 'Forza del contorno', 0.55, 0.0, 1.0, clamp_min=0.0)
        number(page, 'Bordo', 'Larghezza del bordo', 0.06, 0.0, 0.15, clamp_min=0.0)
        number(page, 'Punte', 'Punte della stella', 6, 3, 12, clamp_min=3, integer=True)
        number(page, 'Duratamin', 'Durata minima di un evento (s)', 0.4, 0.2, 2.0, clamp_min=0.1)
        number(page, 'Duratamax', 'Durata massima di un evento (s)', 2.5, 0.5, 5.0, clamp_min=0.1)
        number(page, 'Viaggio', 'Distanza percorsa da un evento', 0.26, 0.05, 0.5, clamp_min=0.0)
    if not has_par(c, 'Atmosfera'):
        page = page_of(c, 'Atmosfera')
        p = page.appendToggle('Atmosfera', label='Materia generata da ComfyUI')[0]
        p.default = p.val = True
        number(page, 'Atmoforza', 'Forza dell immagine generata', 1.3, 0.0, 1.5, clamp_min=0.0)
        number(page, 'Fossato', 'Buio attorno alla palla (in raggi)', 0.6, 0.2, 1.5, clamp_min=0.1)
    if not has_par(c, 'Atmonero'):
        page = page_of(c, 'Atmosfera')
        number(page, 'Atmonero', 'Livello di nero dell immagine generata', 0.04, 0.0, 0.5, clamp_min=0.0)
        number(page, 'Atmocontrasto', 'Contrasto dell immagine generata', 1.3, 1.0, 6.0, clamp_min=0.1)
    elif abs(float(c.par.Atmonero.eval()) - 0.10) < 1e-6 and abs(float(c.par.Atmocontrasto.eval()) - 2.5) < 1e-6:
        c.par.Atmonero, c.par.Atmocontrasto = 0.04, 1.3           # i livelli della prima versione servivano a immagini grigie e povere
        if abs(float(c.par.Atmoforza.eval()) - 1.0) < 1e-6:
            c.par.Atmoforza = 1.3
        REPORT['note'].append('Livelli dell immagine generata portati da nero 0,10 / contrasto 2,5 a 0,04 / 1,3')
    if not has_par(c, 'Tetto'):
        page = page_of(c, 'Atmosfera')
        p = number(page, 'Tetto', 'Luminosita massima dell immagine generata (frazione di quella del segno)', 0.45, 0.05, 0.49, clamp_min=0.02)
        p.max, p.clampMax = 0.49, True                             # mai oltre meta' della luminosita' del segno
        number(page, 'Flusso', 'Ampiezza del flusso lento della materia', 0.03, 0.0, 0.08, clamp_min=0.0)
        number(page, 'Flussovel', 'Velocita del flusso (per ciclo del moto)', 0.5, 0.0, 2.0, clamp_min=0.0)
        number(page, 'Onda', 'Forza dell onda degli eventi nella materia', 1.0, 0.0, 2.0, clamp_min=0.0)
        number(page, 'Angoli', 'Spegnimento agli angoli', 1.0, 0.0, 1.0, clamp_min=0.0)
    if not has_par(c, 'Grani'):
        page = page_of(c, 'Figura')
        p = number(page, 'Grani', 'Opacita dei grani sulle linee', 1.0, 0.0, 1.0, clamp_min=0.0)
        p.max, p.clampMax = 1.0, True
        p = number(page, 'Linea', 'Luce delle linee di sabbia', 0.85, 0.0, 1.0, clamp_min=0.0)
        p.max, p.clampMax = 1.0, True
        number(page, 'Spessore', 'Mezzo spessore delle linee (frazione altezza)', 0.0035, 0.0035, 0.008, clamp_min=0.0035)      # una linea non scende sotto lo 0,6% dell'altezza
        p = number(page, 'Interno', 'Materia generata dentro la palla, tra le linee', 0.7, 0.0, 1.0, clamp_min=0.0)
        p.max, p.clampMax = 1.0, True
    if not has_par(c, 'Fossatofigura'):
        page = page_of(c, 'Figura')
        number(page, 'Fossatofigura', 'Con la figura: buio attorno alla palla (in raggi)', 0.35, 0.2, 1.5, clamp_min=0.1)
    pin = ensure(c, selectCHOP, 'params_in', 0, 300)
    setp(pin, chops='../emotion_model/out')
    wire(ensure(c, nullCHOP, 'params', 200, 300), pin)
    ev = c.op('events')
    if ev is None:
        ev = ensure(c, tableDAT, 'events', 0, 100)
        ev.clear()
        ev.appendRow(['t0', 's', 'ang', 'seed', 'life', 'travel', 'size', 'x'])
        for _ in range(K):
            ev.appendRow([-1000, 0, 0, 0, 1, 0, 0, 0])
    text(c, 'events_writer', EVENTS_WRITER, 0, -50)
    ec = ensure(c, dattoCHOP, 'events_chop', 200, 100)
    setp(ec, dat='events', output='chanpercol', firstrow='names', firstcolumn='values')
    ea = ensure(c, selectCHOP, 'evA', 400, 150)
    setp(ea, chops='events_chop', channames='t0 s ang seed')
    eb = ensure(c, selectCHOP, 'evB', 400, 50)
    setp(eb, chops='events_chop', channames='life travel size x')

    # parametri lenti della palla: servono allo strato generato per la guida e la maschera
    ls = ensure(c, selectCHOP, 'lenti_sel', 400, 300)
    setp(ls, chops='params', channames='raggio curvature quota')
    lf = wire(ensure(c, filterCHOP, 'lenti', 600, 300), ls)
    setp(lf, width=3.0)
    si = ensure(c, selectTOP, 'semantic_in', 400, -50)
    setp(si, top='../layer_semantic_b/ai_out')

    g = ensure(c, glslTOP, 'palla', 650, 100)
    docked(g, 'pixeldat', '_pixel', PALLA_GLSL)
    wire(g, si)
    setp(g, outputresolution='custom', resolutionw=1920, resolutionh=1080, format='rgba8fixed')
    P = "op('params')['%s']"
    vectors = [('uTime', ['absTime.seconds', 0, 0, 0]),
               ('uRes', ['me.par.resolutionw', 'me.par.resolutionh', 0, 0]),
               ('uForma', [P % 'raggio', P % 'curvature', P % 'quota', P % 'turbulence']),
               ('uMoto', [P % 'fase', P % 'rotazione', P % 'density', P % 'motion_amount']),
               ('uLuce', [P % 'glow', P % 'turbulence_scale', 0, 'parent().par.Diametro']),
               ('uLeve', ['parent().par.Corpo', 'parent().par.Contorno', 'parent().par.Bordo', 'parent().par.Punte']),
               ('uAtmo', ['parent().par.Atmoforza if parent().par.Atmosfera else 0', 'parent().par.Atmonero', 'parent().par.Fossato', 'parent().par.Atmocontrasto']),
               ('uAi', ['parent().par.Tetto', 'parent().par.Flusso', 'parent().par.Onda', 'parent().par.Angoli']),
               ('uAiT', ["op('semantic_in').width / max(1, op('semantic_in').height)", 'parent().par.Flussovel', 0, 0]),
               ('uColA', [P % 'color_ar', P % 'color_ag', P % 'color_ab', 0]),
               ('uColB', [P % 'color_br', P % 'color_bg', P % 'color_bb', 0]),
               ('uBordo', [P % 'bordo_r', P % 'bordo_g', P % 'bordo_b', 0]),
               ('uFondo', [P % 'fondo_r', P % 'fondo_g', P % 'fondo_b', 0])]
    vectors_of(g, vectors)
    arrays = [('uEvA', 'evA'), ('uEvB', 'evB')]
    blocks(g, 'array', len(arrays))
    for i, (uname, chop) in enumerate(arrays):
        setp(g, **{'array%dname' % i: uname, 'array%dchop' % i: chop, 'array%dtype' % i: 'vec4', 'array%darraytype' % i: 'uniformarray'})
    # la figura: stessa scena, la materia della palla sulle linee nodali di una vibrazione
    f = ensure(c, glslTOP, 'figura', 650, -150)
    docked(f, 'pixeldat', '_pixel', FIGURA_GLSL)
    wire(f, si)
    setp(f, outputresolution='custom', resolutionw=1920, resolutionh=1080, format='rgba8fixed')
    vectors_of(f, [('uTime', ['absTime.seconds', 0, 0, 0]),
                   ('uRes', ['me.par.resolutionw', 'me.par.resolutionh', 0, 0]),
                   ('uForma', [P % 'raggio', 0, P % 'quota', P % 'turbulence']),
                   ('uMoto', [P % 'fase' + ' % 1000', 0, P % 'density', 0]),
                   ('uLuce', [P % 'glow', 0, 0, 'parent().par.Diametro']),
                   ('uLeve', ['parent().par.Corpo', 'parent().par.Contorno', 'parent().par.Bordo', 'parent().par.Grani']),
                   ('uFig', [P % 'fig_n', P % 'fig_m', P % 'fig_rottura', P % 'fig_famiglia']),
                   ('uFigB', [P % 'fig_petali', 'absTime.seconds % 62.83185307179586', 0, 0]),
                   ('uFig2', [P % 'impulso', P % 'giro', P % 'caduta', P % 'cad_fase']),
                   ('uFig3', [P % 'scia', 'parent().par.Linea', 'parent().par.Interno if parent().par.Atmosfera else 0', 'parent().par.Spessore']),
                   ('uAtmo', ['parent().par.Atmoforza if parent().par.Atmosfera else 0', 'parent().par.Atmonero', 'parent().par.Fossatofigura', 'parent().par.Atmocontrasto']),
                   vectors[7], vectors[8],
                   ('uColA', [P % 'color_ar', P % 'color_ag', P % 'color_ab', 0]),
                   ('uColB', [P % 'color_br', P % 'color_bg', P % 'color_bb', 0]),
                   ('uColC', [P % 'pal_cr', P % 'pal_cg', P % 'pal_cb', 0]),
                   ('uBordo', [P % 'bordo_r', P % 'bordo_g', P % 'bordo_b', 0]),
                   ('uFondo', [P % 'fondo_r', P % 'fondo_g', P % 'fondo_b', 0])])
    blocks(f, 'array', len(arrays))
    for i, (uname, chop) in enumerate(arrays):
        setp(f, **{'array%dname' % i: uname, 'array%dchop' % i: chop, 'array%dtype' % i: 'vec4', 'array%darraytype' % i: 'uniformarray'})
    sw = wire(ensure(c, switchTOP, 'scelta_segno', 800, 0), g, f)
    expr(sw, 'index', "1 if op('../emotion_model').par.Figura else 0")
    wire(ensure(c, nullTOP, 'sign_out', 900, 100), sw)
    return c


# ---------------------------------------------------------------- strato generato con ComfyUI (Schema B)

def build_ai():
    c, new = container('layer_semantic_b', 'Strato generato con ComfyUI, Schema B: guida a colori + maschera del nucleo + pesi dallo stato emotivo -> immagine 1024x576 che entra nella scena e torna a ComfyUI come partenza della successiva. Testi e numeri nella tabella generazione. Uscita: Null TOP ai_out.', *near('layer_semantic', 0, -300))
    if new:
        page = c.appendCustomPage('Generazione')
        p = page.appendToggle('Active', label='Generazione accesa (la guida il modello emotivo)')[0]
        p.default = p.val = False
        page.appendPulse('Send', label='Genera ora')
        number(page, 'Interval', 'Intervallo tra due immagini (s)', 3.0, 2.0, 10.0, clamp_min=1.0)
        number(page, 'Fade', 'Dissolvenza (s)', 1.2, 0.1, 3.0, clamp_min=0.05)
        p = number(page, 'Memoria', 'Quanto dell immagine precedente torna a ComfyUI', 0.65, 0.0, 0.9, clamp_min=0.0)
        p.max, p.clampMax = 0.9, True
        p = number(page, 'Tinta', 'Quanto i colori seguono lo stato emotivo', 0.6, 0.0, 1.0, clamp_min=0.0)
        p.max, p.clampMax = 1.0, True
        number(page, 'Timeout', 'Timeout (s)', 12.0, 2.0, 30.0, clamp_min=1.0)
        page.appendPulse('Reset', label='Azzera (riparte dalla sola guida)')
        page = c.appendCustomPage('Guida')
        number(page, 'Ambiente', 'Luce dell ambiente nella guida', 0.42, 0.0, 1.0, clamp_min=0.0)
        number(page, 'Nucleoluce', 'Luce del nucleo nella guida', 0.20, 0.0, 1.0, clamp_min=0.0)
        number(page, 'Grana', 'Grana della guida', 0.10, 0.0, 0.3, clamp_min=0.0)
        number(page, 'Mascheraraggio', 'Raggio della maschera del nucleo (in raggi della palla)', 1.25, 0.5, 3.0, clamp_min=0.2)
        number(page, 'Deriva', 'Velocita con cui scorre il campo della guida', 1.0, 0.0, 4.0, clamp_min=0.0)
        page = c.appendCustomPage('ComfyUI')
        p = page.appendStr('Host', label='Host')[0]
        p.default = p.val = '127.0.0.1'
        p = page.appendInt('Port', label='Porta')[0]
        p.default = p.val = 8188
        p.normMin, p.normMax = 1, 65535
        p = page.appendStr('Clientid', label='Client ID')[0]
        p.default = p.val = 'ludwig-ai'           # diverso da quello dello strato della prima versione: i due non si parlano sopra
        p = page.appendOP('Logtable', label='Tabella di log')[0]
        p.default = p.val = 'log/kf_log'
        page = c.appendCustomPage('Stato')
        for name, label, kind in (('Busy', 'Richiesta in corso', 'toggle'), ('Status', 'Stato', 'str'), ('Lastms', 'Ultimo tempo di generazione (ms)', 'float'),
                                  ('Count', 'Immagini ricevute', 'int'), ('Haimmagine', 'C e gia un immagine da cui ripartire', 'toggle'),
                                  ('Zona', 'Materia dominante', 'str'), ('Versione', 'Versione della regia', 'str')):
            p = {'toggle': page.appendToggle, 'str': page.appendStr, 'float': page.appendFloat, 'int': page.appendInt}[kind](name, label=label)[0]
            p.readOnly = True
        c.par.Busy = c.par.Haimmagine = False
        c.par.Status = 'pronto'

    if not has_par(c, 'Memoriafigura'):
        page = page_of(c, 'Figura')
        p = number(page, 'Memoriafigura', 'Con la figura: quanto dell immagine precedente torna a ComfyUI', 0.0, 0.0, 0.9, clamp_min=0.0)
        p.max, p.clampMax = 0.9, True
        number(page, 'Lineeluce', 'Luce delle linee nella guida', 0.85, 0.0, 1.0, clamp_min=0.0)
        number(page, 'Lineepiene', 'Dove la linea della guida e piena (valore del campo)', 0.12, 0.0, 0.3, clamp_min=0.0)
        number(page, 'Lineefine', 'Dove la linea della guida finisce (valore del campo)', 0.55, 0.1, 0.9, clamp_min=0.05)
    if not has_par(c, 'Camporaggio'):
        page = page_of(c, 'Figura')
        number(page, 'Camporaggio', 'Con la figura: misura del campo nella guida (frazione altezza)', 0.26, 0.1, 0.45, clamp_min=0.05)
    # stato emotivo e parametri lenti della palla
    pin = ensure(c, selectCHOP, 'params_in', 0, 500)
    setp(pin, chops='../emotion_model/out')
    wire(ensure(c, nullCHOP, 'params', 200, 500), pin)
    ln = ensure(c, selectCHOP, 'lenti', 400, 500)
    setp(ln, chops='../layer_sign/lenti')

    # regia: dallo stato emotivo alla richiesta; workflow in formato API
    ng, nw = {}, {}
    exec(GENERAZIONE, ng)
    exec(WORKFLOW_B, nw)
    tgen = fill_table(c, 'generazione', ng['TABELLA'], 0, 300)
    for r in range(1, tgen.numRows):                               # la versione dice quale regia gira: segue il codice, non la tabella di prima
        if tgen[r, 0].val == 'versione' and tgen[r, 1].val != ng['_SERIE']['versione']:
            tgen[r, 1].val = ng['_SERIE']['versione']
    text(c, 'generazione_mod', GENERAZIONE, 200, 300)
    text(c, 'regia', REGIA, 400, 300)
    de = text(c, 'generazione_exec', GENERAZIONE_EXEC, 600, 300, datexecuteDAT)
    setp(de, dat='generazione', tablechange=True, active=True)
    text(c, 'workflow_mod', WORKFLOW_B, 0, 150)
    text(c, 'workflow_api', json.dumps(nw['workflow'](), indent=2, ensure_ascii=False), 200, 150)
    nc = {}
    exec(WORKFLOW_C, nc)
    text(c, 'workflow_c_mod', WORKFLOW_C, 0, 0)
    text(c, 'workflow_c_api', json.dumps(nc['workflow'](), indent=2, ensure_ascii=False), 200, 0)
    if not has_par(c, 'Modello'):
        page = page_of(c, 'ComfyUI')
        p = page.appendMenu('Modello', label='Modello di generazione')[0]
        p.menuNames = ['sdturbo', 'klein']
        p.menuLabels = ['SD-Turbo (Schema B)', 'FLUX.2 klein 4B (Schema C, solo con la figura)']
        p.default = p.val = 'sdturbo'                              # klein va scaricato: tre file, 12,45 GB

    # scambio con ComfyUI
    text(c, 'client', AI_CLIENT, 400, 150)
    wc = ensure(c, webclientDAT, 'webclient1', 600, 150)
    setp(wc, timeout=15000)
    docked(wc, 'callbacks', '_callbacks', AI_WEBCLIENT_CB)
    ws = ensure(c, websocketDAT, 'websocket1', 800, 150)
    setp(ws, active=False)
    docked(ws, 'callbacks', '_callbacks', AI_WEBSOCKET_CB)
    expr(ws, 'netaddress', "parent().par.Host.eval() + '/ws?clientId=' + parent().par.Clientid.eval()")
    expr(ws, 'port', 'parent().par.Port')
    setp(ws, active=True)
    pe = text(c, 'parexec1', AI_PAREXEC, 1000, 150, parameterexecuteDAT)
    expr(pe, 'op', 'parent()')
    setp(pe, pars='Send Reset', custom=True, builtin=False, valuechange=False, onpulse=True)
    lfo = ensure(c, lfoCHOP, 'clock', 1000, 0)
    setp(lfo, wavetype='square', amp=0.5, offset=0.5)
    expr(lfo, 'frequency', '1.0 / max(1.0, parent().par.Interval.eval())')
    ce = text(c, 'clock_exec', AI_CLOCK_EXEC, 1200, 0, chopexecuteDAT)
    setp(ce, chop='clock', offtoon=True, valuechange=False)

    # guida a colori e maschera del nucleo: lo stesso shader, due usi
    P, LNT = "op('params')['%s']", "op('lenti')['%s']"
    tops = {}
    for nome, uso, y in (('guida', 0, -100), ('maschera', 1, -250)):
        g = ensure(c, glslTOP, nome, 0, y)
        docked(g, 'pixeldat', '_pixel', GUIDA_GLSL)
        setp(g, outputresolution='custom', resolutionw=768, resolutionh=432, format='rgba8fixed')
        vectors_of(g, [('uTime', ['absTime.seconds', 0, 0, 0]),
                       ('uRes', ['me.par.resolutionw', 'me.par.resolutionh', 0, 0]),
                       ('uForma', ["parent().par.Camporaggio if op('../emotion_model').par.Figura else " + LNT % 'raggio', "0 if op('../emotion_model').par.Figura else " + LNT % 'quota',
                                   "%d if op('../emotion_model').par.Figura else %d" % (uso + 2, uso), 'parent().par.Deriva']),
                       ('uGuida', ['parent().par.Ambiente * (0.6 + 0.4 * ' + P % 'glow' + ')', 'parent().par.Nucleoluce', 'parent().par.Grana', 'parent().par.Mascheraraggio']),
                       ('uColA', [P % 'color_ar', P % 'color_ag', P % 'color_ab', 0]),
                       ('uBordo', [P % 'bordo_r', P % 'bordo_g', P % 'bordo_b', 0]),
                       ('uFondo', [P % 'fondo_r', P % 'fondo_g', P % 'fondo_b', 0]),
                       ('uFig', [P % 'campo_n', P % 'campo_m', P % 'campo_rottura', P % 'campo_famiglia']),      # il campo: la figura lenta e a gradini, ferma nel tempo
                       ('uFigB', [P % 'campo_petali', 0, 0, 0]),
                       ('uLinee', ['parent().par.Lineeluce', 'parent().par.Lineepiene', 'parent().par.Lineefine', 0]),
                       ('uColB', [P % 'color_br', P % 'color_bg', P % 'color_bb', 0])])
        tops[nome] = g

    # immagini ricevute: due buffer che si allargano piano, dissolvenza, aspetto (colori dello stato)
    zoomati = []
    for buf, z, y in (('kf_a', 'za', -100), ('kf_b', 'zb', -250)):
        k = ensure(c, scriptTOP, buf, 300, y)
        docked(k, 'callbacks', '_callbacks', AI_SCRIPT_TOP_CB)
        zt = wire(ensure(c, transformTOP, z, 500, y), k)
        expr(zt, 'sx', "op('client').module.scala('%s')" % buf)
        expr(zt, 'sy', 'me.par.sx')
        expr(zt, 'py', '0.5 + ' + LNT % 'quota')           # la materia si allarga dal centro della palla (perno in frazioni: 0,5 = centro)
        zoomati.append(zt)
    tg = c.op('target')
    if tg is None:
        tg = ensure(c, constantCHOP, 'target', 500, -400)
        setp(tg, const0name='cross', const0value=0)
    fd = wire(ensure(c, filterCHOP, 'fade', 700, -400), tg)
    setp(fd, type='box', widthunit='seconds')
    expr(fd, 'width', 'parent().par.Fade')
    cr = wire(ensure(c, crossTOP, 'cross1', 700, -175), *zoomati)
    expr(cr, 'cross', "op('fade')['cross']")
    asp = wire(ensure(c, glslTOP, 'aspetto', 900, -175), cr)
    docked(asp, 'pixeldat', '_pixel', ASPETTO_GLSL)
    setp(asp, outputresolution='custom', resolutionw=1024, resolutionh=576, format='rgba8fixed')
    vectors_of(asp, [('uTinta', ['parent().par.Tinta', 0, 0, 0]),
                     ('uColB', [P % 'color_br', P % 'color_bg', P % 'color_bb', 0]),
                     ('uBordo', [P % 'bordo_r', P % 'bordo_g', P % 'bordo_b', 0])])
    wire(ensure(c, nullTOP, 'ai_out', 1100, -175), asp)

    # ritorno: cio' che si vede torna a ComfyUI, portato avanti del tempo di generazione e mescolato alla guida
    rt = wire(ensure(c, transformTOP, 'ritorno', 300, -550), asp)
    expr(rt, 'sx', "op('client').module.anticipo()")
    expr(rt, 'sy', 'me.par.sx')
    expr(rt, 'py', '0.5 + ' + LNT % 'quota')
    mx = wire(ensure(c, crossTOP, 'init_mix', 500, -550), tops['guida'], rt)
    expr(mx, 'cross', "(parent().par.Memoriafigura if op('../emotion_model').par.Figura else parent().par.Memoria) if op('client').module.S['frames'] else 0")      # senza immagini in mano si parte dalla sola guida
    setp(mx, outputresolution='custom', resolutionw=768, resolutionh=432)
    wire(ensure(c, nullTOP, 'init', 700, -550), mx)
    return c


# ---------------------------------------------------------------- riproduzione dei descrittori registrati

def piano(s):
    """Minuscole senza segni diacritici ('é' -> 'e'), comunque sia scritto il nome nel file system."""
    return ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch)).lower()


def audio_in_cartella(parola):
    """Il primo file audio della cartella del prototipo che ha quella parola nel nome, oppure ''."""
    try:
        for f in sorted(os.listdir(CARTELLA)):
            if parola in piano(f) and f.lower().endswith(('.mp3', '.wav', '.flac', '.aif', '.aiff', '.m4a', '.ogg')):
                return os.path.join(CARTELLA, f)
    except OSError:
        pass
    return ''


# i brani della riproduzione: nome (chiave nel file dei descrittori), etichetta, parola per trovare il file audio
BRANI_REPLAY = (('Wagner', 'Wagner, Preludio del Tristano', 'tristan'), ('Beethoven', 'Beethoven, op. 132, V', 'quartet'))


def build_replay():
    c, new = container('prin_replay', 'Strumento di prova: rimanda al ricevitore i pacchetti OSC del motore PRIN registrati sui due brani dello studio. Non usarlo insieme al motore vero.', *near('analysis_fast', 0, -300))
    if new:
        page = c.appendCustomPage('Riproduzione')
        page.appendFile('File', label='File dei descrittori (.npz)')
        p = page.appendMenu('Brano', label='Brano')[0]
        p.menuNames = ['Wagner', 'Beethoven']
        p.menuLabels = ['Wagner, Preludio del Tristano', 'Beethoven, op. 132, V']
        p.default = p.val = 'Wagner'
        p = page.appendToggle('Play', label='Riproduci')[0]
        p.default = p.val = False
        number(page, 'Inizio', 'Parti dal secondo', 0.0, 0.0, 480.0, clamp_min=0.0)
        p = number(page, 'Posizione', 'Posizione (s)', 0.0, 0.0, 480.0)
        p.readOnly = True
        readonly(page, 'Stato', 'Stato')
        p = page.appendInt('Porta', label='Porta OSC del ricevitore')[0]
        p.default = p.val = 9000
        expr(c, 'Porta', "op('/project1/analysis_fast/prin').par.Porta")
        f = os.path.join(CARTELLA, 'LUDWIG_prin_registrato.npz')
        if os.path.exists(f):
            c.par.File = f
        else:
            REPORT['note'].append('File dei descrittori non trovato in %s: impostare prin_replay.par.File' % CARTELLA)
    # l'elenco dei brani si aggiorna a ogni montaggio; la scelta fatta resta
    c.par.Brano.menuNames = [b[0] for b in BRANI_REPLAY]
    c.par.Brano.menuLabels = [b[1] for b in BRANI_REPLAY]
    c.par.Inizio.normMax = c.par.Posizione.normMax = 480.0
    if not has_par(c, 'Audio'):
        page = page_of(c, 'Audio')
        p = page.appendToggle('Audio', label='Fai sentire il brano')[0]
        p.default = p.val = True
        p = number(page, 'Audiovolume', 'Volume', 1.0, 0.0, 1.0, clamp_min=0.0)
        p.max, p.clampMax = 1.0, True
        number(page, 'Audioanticipo', 'Anticipo dell audio sui dati (s): compensa il ritardo della scheda audio', 0.15, -0.3, 0.5)
        for nome, etichetta, parola in (('Audiowagner', 'File audio del Wagner', 'tristan'), ('Audiobeethoven', 'File audio del Beethoven', 'quartet')):
            p = page.appendFile(nome, label=etichetta)[0]
            trovato = audio_in_cartella(parola)
            if trovato:
                p.val = trovato
            else:
                REPORT['note'].append('File audio (%s) non trovato in %s: impostare prin_replay.par.%s' % (parola, CARTELLA, nome))
    text(c, 'emulatore', EMULATORE, 0, 200)
    text(c, 'replay', REPLAY, 200, 200)
    # ascolto: un lettore per brano (cosi' cambiare brano non deve aprire un file), commutati e mandati alla scheda audio
    lettori = []
    for i, nome in enumerate(b[0].lower() for b in BRANI_REPLAY):
        nuovo = c.op('audio_' + nome) is None
        a = ensure(c, audiofileinCHOP, 'audio_' + nome, 0, -200 - 150 * i)
        if nuovo:
            setp(a, play=False)                    # un lettore appena creato suonerebbe da solo il file di esempio
        expr(a, 'file', 'parent().par.Audio%s' % nome)
        setp(a, playmode='sequential', repeat='off', cuepointunit='seconds')
        lettori.append(a)
    sel = wire(ensure(c, switchCHOP, 'audio_sel', 300, -275), *lettori)
    expr(sel, 'index', '%r.get(parent().par.Brano.eval(), 0)' % ({b[0]: i for i, b in enumerate(BRANI_REPLAY)},))
    out = wire(ensure(c, audiodeviceoutCHOP, 'audio_out', 600, -275), sel)
    expr(out, 'active', 'parent().par.Audio')
    expr(out, 'volume', 'parent().par.Audiovolume')
    ex = text(c, 'ogni_frame', REPLAY_EXEC, 0, 0, executeDAT)
    setp(ex, framestart=True, active=True)
    pe = text(c, 'parexec', REPLAY_PAREXEC, 200, 0, parameterexecuteDAT)
    expr(pe, 'op', 'parent()')
    setp(pe, pars='Play Brano Inizio File Audio Audioanticipo', custom=True, builtin=False, valuechange=True, onpulse=False)
    return c


# ---------------------------------------------------------------- innesti nella rete esistente

def graft():
    C = ROOT.op('comp')
    if C is None or C.op('out') is None or C.op('strati') is None:
        REPORT['note'].append('comp senza strati/out: il segno non e collegato all uscita (collegare layer_sign/sign_out a mano)')
    else:
        if C.op('scelta') is None:
            page = C.appendCustomPage('Uscita')
            p = page.appendToggle('Segno', label='Mostra il segno della tabella v2 (spento: strati della prima versione)')[0]
            p.default = p.val = True
        s = ensure(C, selectTOP, 'in_sign', 0, -450)
        setp(s, top='../layer_sign/sign_out')
        sw = ensure(C, switchTOP, 'scelta', 350, -320)
        wire(sw, C.op('strati'), s)
        expr(sw, 'index', 'int(parent().par.Segno)')
        wire(C.op('out'), sw)
    L = ROOT.op('layer_semantic')
    E = ROOT.op('emotion_model')
    if L is not None and L.op('control_in') is not None and L.op('control_in').par.top.mode == ParMode.EXPRESSION:
        # nella versione 0.3 questo strato era stato piegato a fare l'atmosfera del segno: ora lo fa layer_semantic_b
        ci = L.op('control_in').par.top
        ci.mode = ParMode.CONSTANT
        ci.val = '../layer_rhythm/control_out'
        L.par.Active = False
        if abs(float(L.par.Fade.eval()) - 2.0) < 1e-6:
            L.par.Fade = 1.0
        if abs(float(L.par.Sigma.eval()) - 11.0) < 1e-6:
            L.par.Sigma = 4.4
        prima = E.par.Promptprima.eval() if E is not None and has_par(E, 'Promptprima') else ''
        if prima:
            L.par.Prompt = prima
            E.par.Promptprima = ''
        REPORT['note'].append('layer_semantic riportato alla prima versione (controllo dello strato ritmico, suo prompt, sigma 4,4, dissolvenza 1 s, spento)')
    M = ROOT.op('mapping')
    if M is None:
        REPORT['note'].append('mapping assente: gli attacchi non arrivano al modello')
    else:
        text(M, 'eventi', MAPPING_EVENTI, 0, 250)
    pr = ROOT.op('analysis_fast/prin')
    if pr is None:
        REPORT['note'].append('analysis_fast/prin assente: lanciare prima ludwig_build_prin.py')
    elif abs(float(pr.par.Strengthmin.eval()) - 200.0) < 1e-6:
        pr.par.Strengthmin = 55.0
        pr.par.Strengthmin.default = 55.0
        REPORT['note'].append('Strengthmin del ricevitore portato da 200 a 55')


build_model()
build_sign()
build_ai()
build_replay()
graft()
REPORT['errori'] = {n: ROOT.op(n).errors(recurse=True) for n in ('emotion_model', 'layer_sign', 'layer_semantic_b', 'prin_replay', 'comp', 'mapping')
                    if ROOT.op(n) is not None and ROOT.op(n).errors(recurse=True)}
print('LUDWIG segno:', json.dumps(REPORT, ensure_ascii=False))
_result = REPORT
