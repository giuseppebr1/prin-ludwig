"""LUDWIG - la figura: la palla di particelle come membrana che vibra.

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
