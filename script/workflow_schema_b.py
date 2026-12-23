"""LUDWIG - workflow ComfyUI 'Schema B': atmosfera e materia generate, in formato API.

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
