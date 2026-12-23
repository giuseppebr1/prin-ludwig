"""LUDWIG - regia della generazione con ComfyUI (Schema B): dallo stato emotivo alla richiesta.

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
