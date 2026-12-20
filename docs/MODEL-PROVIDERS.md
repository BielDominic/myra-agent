# Providers de modelos do planner

A MYRA mantém o Ollama como provider padrão. O adaptador OpenAI-compatible é
opt-in e usa apenas a biblioteca padrão do Python; não instala outro runtime.

## Ollama (padrão)

Sem variáveis adicionais, o planner continua a chamar:

- URL: `http://127.0.0.1:11434/api/generate`
- Modelo: `qwen2.5:3b-instruct-q5_K_M`

Sem `MYRA_LLM_PROVIDER` no ambiente, as restantes variáveis
`MYRA_LLM_*` são ignoradas (a configuração é tudo-ou-nada, nunca mista
com as preferências guardadas) e o planner local usa o modelo padrão.

## API DeepSeek ou outro endpoint compatível

O adaptador aceita endpoints que implementem **OpenAI Chat Completions**.
Para DeepSeek, configure a URL base e o identificador de modelo atualmente
disponíveis na sua conta/documentação do provider:

| Variável | Obrigatória | Exemplo |
|---|---:|---|
| `MYRA_LLM_PROVIDER` | Sim | `deepseek` ou `openai-compatible` |
| `MYRA_LLM_BASE_URL` | Para `openai-compatible` | `https://api.deepseek.com/v1` |
| `MYRA_LLM_MODEL` | Para `openai-compatible` | ID de modelo publicado pelo provider |
| `MYRA_LLM_API_KEY` | Quando exigida | Chave API do provider |

Exemplo temporário no PowerShell (vale apenas para processos iniciados
a partir desta janela):

```powershell
$env:MYRA_LLM_PROVIDER = "deepseek"
$env:MYRA_LLM_BASE_URL = "https://api.deepseek.com/v1"
$env:MYRA_LLM_MODEL = "deepseek-chat"
$env:MYRA_LLM_API_KEY = "<sua-chave>"
# Inicie o backend/launcher da MYRA nesta mesma janela.
```

O nome de modelo acima é apenas um exemplo: confirme o ID ativo na conta
DeepSeek antes de utilizar. Para `deepseek`/`openai`, endpoint e modelo têm padrões
(`https://api.deepseek.com/v1` + `deepseek-chat`;
`https://api.openai.com/v1` + `gpt-4o-mini`); para
`openai-compatible`, endpoint e modelo são obrigatórios e modelo vazio
é erro explícito antes de qualquer pedido. Para voltar ao Ollama,
remova `MYRA_LLM_PROVIDER` do ambiente ou defina-o como `ollama`.
Com `MYRA_LLM_PROVIDER` definido, base/modelo/chave vêm só do
ambiente — a chave do cofre e as preferências guardadas não são
misturadas.

A configuração também pode ser feita em **Configurações → Modelos** na
MYRA Desktop. O endpoint e o nome do modelo são guardados nas preferências
locais; a chave é guardada no cofre de credenciais, associada ao
provider+host a que pertence. No Windows, novas chaves são protegidas
com DPAPI no escopo do usuário atual. O campo da chave nunca a revela
novamente; deixá-lo vazio mantém a chave existente apenas se o
provider/host forem os mesmos — mudar de provider ou endpoint sem
colar uma chave nova é recusado, nunca reutiliza a chave antiga noutro
host. Chaves guardadas antes desta associação têm de ser coladas outra
vez ao mudar de endpoint. Trocar de provider na interface repõe
endpoint/modelo para os padrões desse provider. O botão de teste testa
a configuração guardada (guarde antes de testar); com Ollama, testa a
ligação local real (`/api/tags`).

## Compatibilidade e limites

- Aceita URLs `http://` e `https://`; rejeita esquemas diferentes e URLs
  com credenciais embutidas, query ou fragmento. HTTP só em loopback;
  IPs privados/reservados/link-local são recusados mesmo via HTTPS
  (só loopback explícito é aceite, para gateways locais). Redirects
  nunca são seguidos, para o header `Authorization` não vazar para
  outro host. Respostas têm limite de tamanho e parse defensivo.
- Aceita base URL com ou sem `/v1`, ou o caminho completo
  `/chat/completions`.
- Envia modo JSON quando o planner pede JSON.
- Resposta vazia, formato inesperado, provider desconhecido, URL ausente
  ou modelo vazio produzem erro explícito; não são apresentados como
  sucesso. Erros de configuração falham fechados, sem rede.
- Com provider remoto ativo, os prompts do planner (planeamento de
  tarefas, incluindo o pedido do utilizador) são enviados ao serviço
  escolhido, tal como as mensagens do chat. Se o remoto falhar
  (rede/HTTP/formato), o planner cai para o Ollama local dentro do
  mesmo prazo total. O modo só-local (`local_only`) força o Ollama e
  ignora o provider remoto; um modelo local pedido explicitamente
  também não é sobreposto pelo remoto.
- O adaptador só gera texto. Não faz retry de ferramentas, não executa
  ações e não altera as regras de aprovação.
- O provider também pode ser usado no chat principal quando selecionado
  explicitamente. O modelo remoto entra antes da cadeia local; se falhar,
  a MYRA tenta os modelos locais disponíveis sem repetir ações ou ferramentas.
- Pedidos que contenham imagens permanecem nos modelos locais de visão. A MYRA
  não envia imagens para o provider remoto nesta fase.
- Voz (STT/TTS) e visão continuam locais. A configuração de providers fica
  em Configurações → Modelos; o teste de conexão envia uma mensagem curta ao
  endpoint guardado e pode gerar cobrança no serviço externo. Guardar
  ou testar o provider exige o escopo `execute` da API local.

## Testes

```powershell
python -m unittest tests.test_model_provider -v
python -m unittest discover -s tests -t . -v
```
