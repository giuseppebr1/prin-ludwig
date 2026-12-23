"""LUDWIG - workflow ComfyUI 'Schema C': FLUX.2 [klein] 4B veste di materia la guida della figura, in formato API.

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
