# Segurança

Regra permanente: nota de contexto, documentação, teste, log e commit nunca contêm segredo. Use variáveis de ambiente ou arquivo local fora do repositório e referencie apenas o nome da variável.

Se um segredo entrar no Git, considere-o comprometido: rotacione/revogue primeiro, remova da árvore depois e só então avalie reescrever o histórico. Tornar o repositório privado não desfaz cópias já feitas.

O token local da API é gerado automaticamente fora do repositório. Clientes locais (Desktop/widget) leem o mesmo arquivo. Não copie o valor para documentação, issues ou chats.

## API local

- Padrão: `MYRA_AUTH_MODE=enforce`, bind `127.0.0.1:8000`, CORS apenas para origens locais/Tauri conhecidas.
- O token principal é criado fora do repo (`%LOCALAPPDATA%\Myra\local_token` no Windows ou `~/.local/share/myra/local_token` no Linux), salvo se `MYRA_LOCAL_TOKEN`/`MYRA_LOCAL_TOKEN_FILE` forem definidos.
- Widget oficial, widgets antigos, chamadas internas, Telegram e ferramentas internas enviam `Authorization: Bearer ...`. O overlay usa fetch streaming para o SSE, sem token na URL.
- Escopos opcionais: `MYRA_READ_TOKEN`, `MYRA_WRITE_TOKEN`, `MYRA_EXECUTE_TOKEN` e `MYRA_PC_TOKEN`. Cada um também pode ler estado; nenhum substitui o token principal. Bridge e `/remote/v1/*` mantêm autenticação própria.
- Bind não-loopback (`MYRA_BIND_HOST=0.0.0.0`) só com `MYRA_AUTH_MODE=enforce` e token configurado; com auth desligada/warn é recusado. A interface própria usa loopback.
- Visão (`iniciar_visao.ps1`) escuta em `127.0.0.1:8081`.

## Providers externos de modelos

- O Ollama continua como padrão local do planner.
- Providers OpenAI-compatible são opt-in. A configuração visual fica em
  Configurações → Modelos; as preferências não secretas são guardadas na pasta
  de dados local e a chave vai para o cofre de credenciais.
- No Windows, novas credenciais do cofre são protegidas com DPAPI no escopo
  do usuário atual. Credenciais antigas sem o marcador DPAPI continuam legíveis
  para compatibilidade; ao substituí-las, passam a ser protegidas.
- Variáveis `MYRA_LLM_*` são tudo-ou-nada: só contam com
  `MYRA_LLM_PROVIDER` definido e, nesse caso, nenhum campo vem das
  preferências/cofre. Nunca coloque chaves em scripts versionados,
  issues, logs ou documentação.
- A chave guardada fica associada a provider+host; mudar de endpoint
  sem nova chave é recusado e a chave antiga nunca é enviada a outro
  host. Guardar/testar o provider exige o escopo `execute` (um token
  só-`write` não consegue exfiltrar a chave via teste).
- HTTP só em loopback; HTTPS para IPs privados/reservados/link-local é
  recusado. Redirects do provider nunca são seguidos, para não vazar o
  header `Authorization`. Respostas têm limite de tamanho.
- Com provider remoto ativo, mensagens do chat e prompts do planner
  vão para o serviço escolhido; o modo só-local força o Ollama.
- O adaptador não implementa retry de ações/ferramentas; apenas retorna texto
  do modelo ao planner. As regras existentes de escopo e aprovação continuam
  sendo aplicadas pelo executor.
