# MYRA — Instalação no Windows

## Requisitos

- Windows 10 ou Windows 11, 64 bits.
- Espaço livre recomendado: pelo menos 4 GB na unidade de destino para extração, ambiente Python, dependências e recursos de voz.
- Conexão à Internet para integrações externas e para instalar o Ollama ou baixar modelos, caso essas opções sejam selecionadas.
- O instalador inclui o runtime Python, dependências principais, Chromium do Playwright e os recursos locais de voz.

## Instalação

1. Abra a [página de releases da MYRA](https://github.com/BielDominic/myra-agent/releases).
2. Baixe `MYRA_0.26.12_x64-setup.exe`.
3. Execute o instalador e aguarde a preparação do backend local.
4. Abra a MYRA pelo menu Iniciar.
5. Na primeira execução, use a tela **Bem-vindo à MYRA / Primeiros passos** para configurar os recursos disponíveis.

## Configuração inicial

Na primeira abertura, você pode configurar os recursos agora ou adiar a configuração:

- **Visão e ML:** instala os pacotes opcionais incluídos para visão computacional e OCR. A ativação é feita localmente.
- **Ollama:** permite instalar ou configurar o serviço local de modelos.
- **Modelo local:** você pode baixar um modelo compatível pelo Ollama. Os pesos dos modelos não estão incluídos no instalador.
- **Adiar:** abre o workspace sem ativar os recursos opcionais. A configuração continua disponível em **Primeiros passos**.

## Voz offline

O pacote Windows inclui recursos locais de reconhecimento e síntese de voz:

- faster-whisper para reconhecimento de fala.
- Kokoro ONNX para síntese de voz.
- Recursos de idioma para português brasileiro, inglês dos Estados Unidos e inglês britânico.

O processamento de voz é local; o áudio não precisa ser enviado a um serviço de transcrição hospedado.

## Pacotes de instalação

Na página da release v0.26.12 também estão disponíveis:

- **MYRA Backend Setup:** pacote offline do backend.
- **Optional Offline Engines:** recursos opcionais adicionais para execução local.
- **SHA256SUMS.txt:** hashes SHA-256 publicados para verificar os arquivos.

Baixe os pacotes adicionais quando precisar de uma instalação offline manual ou dos motores opcionais.

## Dados e privacidade

Os dados de trabalho da MYRA são armazenados no perfil local do usuário Windows, em `%LOCALAPPDATA%\MYRA`. O workspace inclui projetos, downloads, artefatos, memória, perfil do navegador e configurações locais.

Os dados não são compartilhados automaticamente entre contas Windows diferentes. A API local usa o endereço `127.0.0.1:8000`; não exponha essa API à rede sem configurar e compreender os controles de segurança.

## Diagnóstico

- Backend local: http://127.0.0.1:8000
- Estado da configuração: `GET http://127.0.0.1:8000/setup/status`
- Logs: `%LOCALAPPDATA%\MYRA\logs`
- Script de reparo: `%LOCALAPPDATA%\MYRA\setup_backend.ps1`

Se o backend não iniciar, consulte os logs antes de reinstalar. Não apague a pasta de dados da MYRA sem fazer uma cópia de segurança.
