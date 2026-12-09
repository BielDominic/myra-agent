# Segurança

Regra permanente: nota de contexto, documentação, teste, log e commit nunca contêm segredo. Use variáveis de ambiente ou arquivo local fora do repositório e referencie apenas o nome da variável.

Se um segredo entrar no Git, considere-o comprometido: rotacione/revogue primeiro, remova da árvore depois e só então avalie reescrever o histórico. Tornar o repositório privado não desfaz cópias já feitas.

O token local da API é gerado automaticamente fora do repositório. Clientes locais leem o mesmo arquivo; Open WebUI em Docker recebe `MYRA_LOCAL_TOKEN` no ambiente do container. Não copie o valor para documentação, issues ou chats.

## API local

- Padrão: `MYRA_AUTH_MODE=enforce`, bind `127.0.0.1:8000`, CORS apenas para origens locais/Tauri conhecidas.
- O token principal é criado fora do repo (`%LOCALAPPDATA%\Myra\local_token` no Windows ou `~/.local/share/myra/local_token` no Linux), salvo se `MYRA_LOCAL_TOKEN`/`MYRA_LOCAL_TOKEN_FILE` forem definidos.
- Widget oficial, widgets antigos, chamadas internas, Telegram e ferramentas Open WebUI enviam `Authorization: Bearer ...`. O overlay usa fetch streaming para o SSE, sem token na URL.
- Escopos opcionais: `MYRA_READ_TOKEN`, `MYRA_WRITE_TOKEN`, `MYRA_EXECUTE_TOKEN` e `MYRA_PC_TOKEN`. Cada um também pode ler estado; nenhum substitui o token principal. Bridge e `/remote/v1/*` mantêm autenticação própria.
- Open WebUI em Docker: como o container chama `host.docker.internal:8000`, inicie o backend com `MYRA_BIND_HOST=0.0.0.0` **somente** com `MYRA_AUTH_MODE=enforce` e configure o mesmo `MYRA_LOCAL_TOKEN` no ambiente do container. Bind não-loopback com auth desligada/warn é recusado na inicialização direta.
- Visão (`iniciar_visao.ps1`) escuta em `127.0.0.1:8081`.
