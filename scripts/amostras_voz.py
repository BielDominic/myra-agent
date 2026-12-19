# -*- coding: utf-8 -*-
"""Amostras comparativas da voz: estilos x tons, para ouvir e escolher.

Uso: python scripts/amostras_voz.py [pasta]
Sem Kokoro instalado, imprime só o plano de prosódia (honesto)."""
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tasks import voice_local


def main(destino="amostras-voz"):
    pasta = Path(destino)
    for estilo, segs in voice_local.amostras_prosodia().items():
        print(f"\n[{estilo}]")
        for s in segs:
            print(f"  {s['tipo']:12} pausa={s['pausa_ms']:4}ms "
                  f"vel={s['velocidade_rel']:.2f}  {s['texto']}")
    if not voice_local.status()["tts"]["pronto"]:
        print("\nKokoro não instalado: sem áudio aqui. "
              "pip install -r requirements/requirements-audio.txt")
        return
    pasta.mkdir(parents=True, exist_ok=True)
    for estilo in voice_local.ESTILOS_FALA:
        for tom in (-3.0, -1.5, 0.0):
            r = voice_local.sintetizar(voice_local.FRASE_AMOSTRA,
                                       estilo=estilo, tom=tom)
            nome = pasta / f"amostra-{estilo}-tom{tom:+.1f}.wav"
            nome.write_bytes(base64.b64decode(r["audio_base64"]))
            print("gerado", nome)


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
