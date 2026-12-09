# Myra — Bibliotecas, dependências e licenças

Inventário das bibliotecas de terceiros usadas pela Myra, com a licença de
cada uma. Fontes: ficheiros em `requirements/` (+ `requirements.txt` da
raiz), `src-tauri/Cargo.toml`, `src/vendor/` e `src/assets/fonts/`.

> **Regras:** (1) nenhuma dependência nova entra sem registo aqui;
> (2) licenças copyleft (GPL/AGPL) exigem decisão consciente antes de
> qualquer distribuição — estão assinaladas com ⚠️; (3) este inventário é
> informativo e não substitui os ficheiros de licença de cada pacote;
> confirmar a licença no pacote instalado antes de redistribuir.
> A Myra em si **ainda não declarou uma licença pública** (ver README).

## Python — núcleo (`requirements/requirements-core.txt`)

Instalado por padrão (Windows e macOS/Linux).

| Pacote | Versão fixada | Licença | Uso |
|---|---|---|---|
| FastAPI | 0.141.1 | MIT | API/backend |
| Uvicorn | 0.53.0 | BSD-3-Clause | Servidor ASGI |
| Pydantic | 2.13.5 | MIT | Validação de dados |
| Playwright | 1.63.0 | Apache-2.0 | Automação de navegador |
| Requests | 2.34.2 | Apache-2.0 | HTTP |
| Pillow | 12.3.0 | HPND (permissiva, estilo MIT) | Imagens/screenshots |
| psutil | 7.2.2 | BSD-3-Clause | Estado do sistema/processos |
| PyYAML | 6.0.3 | MIT | YAML |
| Jinja2 | 3.1.6 | BSD-3-Clause | Templates |
| yt-dlp | 2026.8.19 | Unlicense (domínio público) | YouTube/mídia |
| youtube-transcript-api | 1.2.4 | MIT | Transcrições do YouTube |

## Python — documentos (`requirements/requirements-documents.txt`)

Opcional mas instalado por padrão pelo `setup.sh`; o núcleo de leitura
(DOCX/PPTX/XLSX/CSV/texto e PDF básico) funciona só com a biblioteca
padrão do Python (PSF License).

| Pacote | Versão | Licença | Uso |
|---|---|---|---|
| pypdf | >=4.0 | BSD-3-Clause | PDFs complexos |

## Python — áudio (`requirements/requirements-audio.txt`)

Opcional e gratuito; modelo baixa uma vez e depois funciona offline.

| Pacote | Versão | Licença | Uso |
|---|---|---|---|
| faster-whisper | >=1.0 | MIT | Transcrição local (CPU) |

Alternativa sem pip: binário **whisper.cpp** (MIT) + modelo local.
Modelos Whisper têm licenças próprias (os modelos oficiais OpenAI Whisper
são MIT); confirmar a do modelo concreto descarregado.

## Python — visão e desktop (`requirements/requirements-vision.txt`)

Opcional e pesado (torch/ultralytics); instalar só para visão/OCR e
controlo de PC. No macOS, itens só-Windows levam marcador de plataforma.

| Pacote | Versão fixada | Licença | Uso |
|---|---|---|---|
| NumPy | 2.5.4 | BSD-3-Clause | Arrays/visão |
| opencv-python | 5.0.0.93 | Apache-2.0 | Visão computacional |
| ONNX Runtime | 1.31.0 | MIT | Inferência OCR/modelos |
| rapidocr-onnxruntime | 1.2.3 | Apache-2.0 | OCR local |
| PyTorch | 2.14.1 | BSD-3-Clause | Inferência (YOLO) |
| ⚠️ Ultralytics (YOLO) | 8.4.175 | **AGPL-3.0** | Deteção de objetos — copyleft forte: distribuir a Myra com este componente pode obrigar a disponibilizar o código-fonte sob AGPL ou a obter licença comercial da Ultralytics. Decidir antes de distribuir; alternativa é tornar o YOLO opcional/removível |
| PyAutoGUI | 0.9.54 | BSD-3-Clause | Rato/teclado |
| ⚠️ PyGetWindow | 0.0.9 (só Windows) | **GPL-3.0** | Janelas — copyleft: mesmo cuidado de distribuição |
| mss | 10.2.0 | MIT | Captura de tela |
| keyboard | 0.13.5 (só Windows) | MIT | Teclas/hotkeys |
| pywebview | 5.4 | BSD-3-Clause | Janela do widget (alternativa) |

## Python — testes (`requirements/requirements-test.txt`)

| Pacote | Versão | Licença | Uso |
|---|---|---|---|
| pytest | (não fixada) | MIT | Runner da suíte |
| httpx2 | (não fixada) | BSD-3-Clause (confirmar no pacote) | TestClient do Starlette nos testes |
| mss | (não fixada) | MIT | Import de captura nos testes de visão |

`requirements.txt` da raiz reúne núcleo + YouTube + visão + desktop +
widget para o ambiente Windows verificado (Python 3.14); no Mac usar
`./setup.sh`, não instalar esse ficheiro inteiro.

## Widget desktop — Rust/Tauri (`src-tauri/Cargo.toml`)

| Crate | Versão | Licença | Uso |
|---|---|---|---|
| Tauri | 2.5 | MIT OR Apache-2.0 | Shell desktop do widget |
| tauri-plugin-log | 2.2 | MIT OR Apache-2.0 | Logs |
| serde / serde_json | 1.0 | MIT OR Apache-2.0 | Serialização |
| log | 0.4 | MIT OR Apache-2.0 | Logging |

Dependências transitivas constam de `src-tauri/Cargo.lock`; auditar com
`cargo license` (ou equivalente) antes de uma release pública.

## Código vendorizado

| Componente | Origem | Licença | Onde |
|---|---|---|---|
| open-mascot-studio (motor do mascote/Orb) | github.com/0oooh/open-mascot-studio | **MIT**, Copyright © 2026 0oooh | `src/vendor/open-mascot/` com `LICENSE` e `README-MYRA.md` |

Manter o aviso de copyright e a licença em qualquer redistribuição.

## Fontes

| Fonte | Licença | Onde |
|---|---|---|
| Michroma (marca/títulos) | SIL Open Font License 1.1 | `src/assets/fonts/` + `LICENSE-Michroma.txt` |
| Sora (corpo) | SIL Open Font License 1.1 | `src/assets/fonts/` + `LICENSE-Sora.txt` |

A OFL permite uso e redistribuição com a licença incluída; as fontes não
podem ser vendidas isoladamente nem usar nomes reservados em versões
modificadas.

## Serviços e modelos externos (não são bibliotecas do repo)

| Componente | Licença/termos | Notas |
|---|---|---|
| Ollama | MIT | Runtime de modelos locais; instalado pelo utilizador |
| Modelos LLM/visão (ex.: Qwen) | Licença de cada modelo | Confirmar antes de redistribuir pesos; a Myra não distribui pesos |
| Open WebUI | Licença própria do projeto Open WebUI | Interface de chat opcional em Docker; confirmar termos da versão usada |
| Docker Desktop / Chrome | Termos dos respetivos fornecedores | Ferramentas do utilizador, não redistribuídas |
| Web Speech API / speechSynthesis | Plataforma (WebView/SO) | STT/TTS atuais do Hey Myra, sem chave |
| Piper (TTS local, planeado) | MIT | Ainda não integrado; vozes têm licenças próprias |

## Pendências de licenciamento

1. ⚠️ Decidir o destino de **Ultralytics (AGPL-3.0)** e **PyGetWindow
   (GPL-3.0)** antes de qualquer distribuição pública: remover, tornar
   estritamente opcional com aviso, substituir, ou licenciar.
2. Declarar a licença da própria Myra (hoje: nenhuma declarada).
3. Confirmar `httpx2` e licenças transitivas (pip: `pip-licenses`;
   Rust: `cargo license`) na preparação de cada release.
4. Confirmar licença de cada modelo/voz descarregado pelos plugins
   um-clique e mostrar ao utilizador antes de instalar.
