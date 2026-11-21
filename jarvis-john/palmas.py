# palmas.py: acorda o John com duas palmas.
#
# Baseado no palmas.py do guia "Como montar o seu próprio Jarvis com o Claude"
# (castilhoia.com), com estas mudanças:
#   - voz masculina pm_alex e saudação do John para o Jônatas;
#   - o modo --calibrar agora mostra o ruído da sala de verdade (no original
#     o valor ficava parado em 0,010);
#   - descobre sozinho o comando do Jarvis no Windows (instalador nativo);
#   - --microfones lista os microfones e JOHN_MIC escolhe um deles;
#   - carrega a voz uma vez só, no começo, para a saudação sair sem atraso.
#
# Não acessa a internet e não envia nada para ninguém: só escuta o microfone,
# fala a saudação e abre o Jarvis no seu computador.
#
# Instalar (de preferência no mesmo Python do OpenJarvis):
#   pip install sounddevice numpy kokoro soundfile
# Rodar:
#   python palmas.py               # modo normal
#   python palmas.py --calibrar    # mostra o volume de cada som para ajustar o LIMIAR
#   python palmas.py --microfones  # lista os microfones disponíveis
#
# Variáveis opcionais:
#   JOHN_LIMIAR   volume mínimo de uma palma (ex.: 0.4). Sobrepõe o LIMIAR abaixo.
#   JOHN_MIC      número do microfone (veja --microfones).
#   JOHN_FRASE    saudação falada ao acordar.
#   JOHN_VOZ      voz do Kokoro (padrão pm_alex; feminina: pf_dora).
#   JARVIS_CMD    comando que abre o Jarvis (padrão: descoberto automaticamente).
#   JARVIS_DIR    pasta onde rodar o JARVIS_CMD.
import os
import queue
import shlex
import shutil
import subprocess
import sys
import time

import numpy as np

SR = 16000            # amostras por segundo do microfone
BLOCO = 512           # ~32 ms por leitura
LIMIAR = float(os.environ.get('JOHN_LIMIAR', '0.30'))  # ajuste com --calibrar
CONTRASTE = 6.0       # a palma precisa ser X vezes mais alta que o ruído da sala
JANELA = (0.12, 0.9)  # tempo entre a 1ª e a 2ª palma, em segundos
SURDO = 0.10          # ignora o eco da mesma palma por esse tempo
# 'Djón' é proposital: o leitor de português pronunciaria 'John' como 'Jo-ão'.
FRASE = os.environ.get('JOHN_FRASE', 'Fala, Jônatas! Djón online. Manda ver.')
VOZ = os.environ.get('JOHN_VOZ', 'pm_alex')  # voz masculina em português do Kokoro
WINDOWS = os.name == 'nt'


class Detector:
    """Recebe o pico e a média de cada bloco e diz quando ouviu duas palmas."""

    def __init__(self, limiar=LIMIAR, contraste=CONTRASTE):
        self.limiar = limiar
        self.contraste = contraste
        self.ruido = 0.01      # média móvel do som ambiente
        self.ultimo = -10.0    # último som forte aceito
        self.primeira = None   # quando veio a 1ª palma

    def forte(self, pico):
        return pico >= self.limiar and pico >= self.ruido * self.contraste

    def aprender_ruido(self, media):
        self.ruido = 0.98 * self.ruido + 0.02 * max(media, 1e-4)

    def passo(self, pico, media, agora):
        if not self.forte(pico):
            # só aprende o ruído com blocos que não são palma
            self.aprender_ruido(media)
            if self.primeira is not None and agora - self.primeira > JANELA[1]:
                self.primeira = None
            return False
        if agora - self.ultimo < SURDO:
            return False
        self.ultimo = agora
        if self.primeira is not None and JANELA[0] <= agora - self.primeira <= JANELA[1]:
            self.primeira = None
            return True
        self.primeira = agora
        return False


_pipe = None


def preparar_voz():
    """Carrega o Kokoro uma vez. Se não der, o John segue sem voz (só texto)."""
    global _pipe
    try:
        from kokoro import KPipeline
        _pipe = KPipeline(lang_code='p', repo_id='hexgrad/Kokoro-82M')  # 'p' = português do Brasil
    except Exception as erro:  # sem kokoro / sem espeak-ng
        print(f'(voz indisponível, sigo só com texto: {erro})')


def falar(texto):
    print(f'\n>>> {texto}\n')
    if _pipe is None:
        return
    try:
        import sounddevice as sd
        for _, _, audio in _pipe(texto, voice=VOZ):
            audio = audio.numpy() if hasattr(audio, 'numpy') else np.asarray(audio)
            sd.play(audio, 24000)
            sd.wait()
    except Exception as erro:
        print(f'(não consegui falar: {erro})')


def comando_jarvis():
    """Descobre como abrir o Jarvis neste computador."""
    if os.environ.get('JARVIS_CMD'):
        cmd = shlex.split(os.environ['JARVIS_CMD'], posix=not WINDOWS)
        return cmd, os.environ.get('JARVIS_DIR') or None
    if shutil.which('jarvis'):
        return ['jarvis', 'chat', '--voice'], os.environ.get('JARVIS_DIR') or None
    # caminhos onde os instaladores oficiais colocam o comando
    for caminho in (os.path.join(os.environ.get('LOCALAPPDATA', ''), 'OpenJarvis', 'bin', 'jarvis.cmd'),
                    os.path.expanduser('~/.local/bin/jarvis')):
        if os.path.isfile(caminho):
            return [caminho, 'chat', '--voice'], os.environ.get('JARVIS_DIR') or None
    if WINDOWS:
        pasta = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'OpenJarvis', 'src')
        if os.path.isdir(pasta) and shutil.which('uv'):
            return ['uv', 'run', 'jarvis', 'chat', '--voice'], pasta
    return ['jarvis', 'chat', '--voice'], None


def abrir_jarvis():
    cmd, pasta = comando_jarvis()
    print('Abrindo:', ' '.join(cmd), f'(em {pasta})' if pasta else '')
    exe = shutil.which(cmd[0])
    if exe:
        cmd = [exe] + cmd[1:]  # no Windows resolve jarvis.cmd / uv.exe sem shell
    try:
        subprocess.run(cmd, cwd=pasta)
    except FileNotFoundError:
        print('Não achei o comando do Jarvis. Rode "jarvis doctor" ou defina JARVIS_CMD.')


def microfone():
    valor = os.environ.get('JOHN_MIC')
    return int(valor) if valor and valor.isdigit() else None


def listar_microfones():
    import sounddevice as sd
    padrao = sd.default.device[0]
    for i, dev in enumerate(sd.query_devices()):
        if dev['max_input_channels'] > 0:
            marca = '  <- padrão' if i == padrao else ''
            print(f'{i:3d}  {dev["name"]}{marca}')
    print('\nPara usar outro, defina JOHN_MIC com o número (ex.: set JOHN_MIC=3).')


def ouvir(calibrar=False):
    import sounddevice as sd
    fila = queue.Queue()

    def callback(dados, frames, tempo, status):
        x = np.abs(dados[:, 0])
        fila.put((float(x.max()), float(x.mean())))

    if not calibrar:
        print('Carregando a voz do John…')
        preparar_voz()
    det = Detector()
    if calibrar:
        print('Bata palmas algumas vezes. Coloque o LIMIAR um pouco abaixo do pico das palmas.')
    print('Esperando duas palmas… (Ctrl+C para sair)')
    while True:
        with sd.InputStream(samplerate=SR, blocksize=BLOCO, channels=1,
                            device=microfone(), callback=callback):
            inicio = time.monotonic()
            n = 0
            while True:
                pico, media = fila.get()
                agora = inicio + n * BLOCO / SR
                n += 1
                if calibrar:
                    if not det.forte(pico):
                        det.aprender_ruido(media)
                    if pico > 0.05:
                        print(f'pico {pico:.2f}   ruído da sala {det.ruido:.3f}')
                    continue
                if det.passo(pico, media, agora):
                    break
        while not fila.empty():
            fila.get()
        falar(FRASE)
        abrir_jarvis()
        det = Detector()
        print('\nEsperando duas palmas de novo…')


if __name__ == '__main__':
    try:
        if '--microfones' in sys.argv:
            listar_microfones()
        else:
            ouvir(calibrar='--calibrar' in sys.argv)
    except KeyboardInterrupt:
        print('\nFalou, Jônatas. Até mais.')
