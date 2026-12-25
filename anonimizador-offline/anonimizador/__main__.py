import sys
import webbrowser

from .deteccao import ModeloAusente, carregar_modelo
from .servidor import bloquear_rede, criar


def main():
    bloquear_rede()
    print("Abrindo o anonimizador...")
    try:
        carregar_modelo()
    except ModeloAusente as e:
        sys.exit(str(e))
    servidor, chave = criar()
    # A chave vai depois do #, parte que o navegador não envia nem registra no servidor.
    endereco = f"http://127.0.0.1:{servidor.server_port}/#{chave}"
    print(f"Se o navegador não abrir, copie este endereço:\n{endereco}\nPara encerrar, feche esta janela.")
    if "--sem-navegador" not in sys.argv:
        webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
