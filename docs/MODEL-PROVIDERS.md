# Providers de modelos do planner

A MYRA mantém o Ollama como provider padrão. O adaptador OpenAI-compatible é
opt-in e usa apenas a biblioteca padrão do Python; não instala outro runtime.

## Ollama (padrão)

Sem variáveis adicionais, o planner continua a chamar:

- URL: `http://127.0.0.1:11434/api/generate`
- Modelo: `qwen2.5:3b-instruct-q5_K_M`

É possível substituir o modelo local com `MYRA_LLM_MODEL`, sem alterar o
comportamento padrão de instalações existentes.

## API DeepSeek ou outro endpoint compatível

O adaptador aceita endpoints que implementem **OpenAI Chat Completions**.
Para DeepSeek, configure a URL base e o identificador de modelo atualmente
disponíveis na sua conta/documentação do provider:

| Variável | Obrigatória | Exemplo |
|---|---:|---|
| `MYRA_LLM_PROVIDER` | Sim | `deepseek` ou `openai-compatible` |
| `MYRA_LLM_BASE_URL` | Sim | `https://api.deepseek.com/v1` |
| `MYRA_LLM_MODEL` | Recomendada | ID de modelo publicado pelo provider |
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
DeepSeek antes de utilizar. Para voltar ao Ollama, remova
`MYRA_LLM_PROVIDER` do ambiente ou defina-o como `ollama`.

A configuração também pode ser feita em **Configurações → Modelos** na
MYRA Desktop. O endpoint e o nome do modelo são guardados nas preferências
locais; a chave é guardada no cofre de credenciais. No Windows, novas chaves
são protegidas com DPAPI no escopo do usuário atual. O campo da chave nunca
a revela novamente; deixá-lo vazio mantém a chave existente. Variáveis
`MYRA_LLM_*` definidas no ambiente têm precedência sobre as preferências
visuais.

## Compatibilidade e limites

- Aceita URLs `http://` e `https://`; rejeita esquemas diferentes e URLs
  com credenciais embutidas, query ou fragmento.
- Aceita base URL com ou sem `/v1`, ou o caminho completo
  `/chat/completions`.
- Envia modo JSON quando o planner pede JSON.
- Resposta vazia, formato inesperado, provider desconhecido ou URL ausente
  produzem erro explícito; não são apresentados como sucesso.
- O adaptador só gera texto. Não faz retry de ferramentas, não executa
  ações e não altera as regras de aprovação.
- O provider também pode ser usado no chat principal quando selecionado
  explicitamente. O modelo remoto entra antes da cadeia local; se falhar,
  a MYRA tenta os modelos locais disponíveis sem repetir ações ou ferramentas.
- Pedidos que contenham imagens permanecem nos modelos locais de visão. A MYRA
  não envia imagens para o provider remoto nesta fase.
- Voz (STT/TTS) e visão continuam locais. A configuração de providers fica
  em Configurações → Modelos; o teste de conexão envia uma mensagem curta ao
  endpoint selecionado e pode gerar cobrança no serviço externo.

## Testes

```powershell
python -m unittest tests.test_model_provider -v
python -m unittest discover -s tests -t . -v
```
