"""Ritardo di disponibilita' degli estrattori a blocchi da 1024 campioni, e falsi attacchi in funzione del rumore di fondo."""
import sys, math
import numpy as np
sys.path.insert(0, sys.argv[1])
from prin_features.detected_attack_rate import DetectedAttackRateStream
from prin_features.onset_strength import OnsetStrengthStream
from prin_features.rms import RMSStream
from prin_features.spectral_centroid import SpectralCentroidStream

sr = 48000
def signal(floor_db, dur=20.0, seed=1207):
    rng = np.random.default_rng(seed)
    x = np.zeros(int(dur * sr)) if floor_db is None else rng.normal(0, 10 ** (floor_db / 20), int(dur * sr))
    onsets = []
    t = 1.0; i = 0
    while t < dur - 1.0:
        n = int(0.6 * sr); tt = np.arange(n) / sr
        f0 = [220, 330, 440, 660][i % 4]
        env = np.minimum(tt / 0.003, 1.0) * np.exp(-tt / 0.18)
        tone = sum(np.sin(2 * np.pi * f0 * k * tt) / k for k in (1, 2, 3))
        x[int(t * sr):int(t * sr) + n] += tone / np.max(np.abs(tone)) * 10 ** (-20 / 20) * env
        onsets.append(t); t += 0.75 + 0.0137 * (i % 5); i += 1
    return x.astype(np.float32), onsets

def stats(v):
    v = np.array(v) * 1000
    return 'n=%d min %.0f med %.0f p95 %.0f max %.0f ms' % (len(v), v.min(), np.median(v), np.percentile(v, 95), v.max())

for block in (1024, 256):
    x, onsets = signal(-70)
    fl, rm, ce = OnsetStrengthStream(sr, 1), RMSStream(sr, 1), SpectralCentroidStream(sr, 1)
    lag = {'onset_strength': [], 'rms': [], 'centroid': []}; per_push = []
    for s in range(0, len(x) - block + 1, block):
        b = x[s:s + block][:, None]; avail = (s + block) / sr
        rows = fl.push(b); per_push.append(len(rows))
        lag['onset_strength'] += [avail - r['time_seconds'] for r in rows]
        lag['rms'] += [avail - r['time_seconds'] for r in rm.push(b)]
        lag['centroid'] += [avail - r['time_seconds'] for r in ce.push(b)]
    pp = np.array(per_push)
    print('--- blocco %d campioni (%.1f ms)' % (block, block / sr * 1000))
    for k, v in lag.items(): print('  ritardo di disponibilita %-15s %s' % (k, stats(v)))
    print('  righe onset per push: zero nel %.0f%% delle push, max %d; prima riga dopo push n. %d' % (100 * (pp == 0).mean(), pp.max(), int(np.argmax(pp > 0))))
    print('  ritardo dichiarato dal resampler: %.1f ms' % (fl.resampler_delay_seconds() * 1000))

print('--- falsi attacchi e attacchi persi, blocco 1024, soglia 10 (default)')
for floor in (None, -90, -70, -50):
    for thr in (10.0, 40.0):
        x, onsets = signal(floor)
        ar = DetectedAttackRateStream(sr, 1, threshold=thr); ev = []
        for s in range(0, len(x) - 1024 + 1, 1024):
            ar.push(x[s:s + 1024][:, None])
            for e in ar.last_events: ev.append(dict(e))
        hit = 0; used = set(); d = []
        for o in onsets:
            c = [(i, e) for i, e in enumerate(ev) if -0.005 <= e['attack_time_seconds'] - o <= 0.040 and i not in used]
            if c: hit += 1; used.add(c[0][0]); d.append(c[0][1]['attack_time_seconds'] - o)
        extra = [e['strength'] for i, e in enumerate(ev) if i not in used]
        st = [ev[i]['strength'] for i in used]
        print('  fondo %-6s soglia %4.0f | veri %2d/%2d (strength %s) | eventi in piu %3d in %.0f s (%.1f/s, strength max %s)' % (
            'zero' if floor is None else floor, thr, hit, len(onsets), ('%.0f-%.0f' % (min(st), max(st))) if st else '-', len(extra), len(x) / sr, len(extra) / (len(x) / sr), ('%.0f' % max(extra)) if extra else '-'))
