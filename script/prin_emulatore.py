"""LUDWIG - emulatore del formato OSC del motore audio PRIN.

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
