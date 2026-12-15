# Myra — Roadmap

> **O roadmap único e canónico é [MYRA-COMPLETE-TRAIL.md](MYRA-COMPLETE-TRAIL.md).**
> Objetivo, capacidades reais, estado de cada item
> (funciona-testado / validar na máquina / planeado), arquitetura,
> segurança, plugins/conectores, instalação e atualização sem licença
> Apple, suporte via GitHub, fases futuras e itens concluídos com
> evidência vivem lá — e só lá, para nunca haver duas versões divergentes.

Este ficheiro existe apenas como ponteiro (links antigos continuam a
funcionar). **Não adicionar conteúdo de roadmap aqui**; atualizar sempre a
trilha completa, marcando cada atividade como concluída com evidência
(commit, PR ou teste) quando terminar.

O roadmap histórico detalhado (fases numeradas e checklists antigos, até
2026-10-20) permanece consultável no histórico Git deste ficheiro:

```bash
git log --follow -- docs/ROADMAP.md
git show <commit>:docs/ROADMAP.md
```

Documentos relacionados: [ARCHITECTURE.md](ARCHITECTURE.md) ·
[TOOLS.md](TOOLS.md) · [SECURITY.md](SECURITY.md) ·
[LIBRARIES.md](LIBRARIES.md) · [CHANGELOG.md](CHANGELOG.md) ·
[WELCOME.md](WELCOME.md)

- 0.26.44: auditoria Windows corrigida (widget/plataforma/testes), código ao vivo só a programar, conta GitHub real com repositórios, integrações guiadas e GPS com mapa/passo a passo.
- 0.26.43: compacto música vidro desfocado aprovado, sem hover, resultados YouTube visíveis, compacto dinâmico sem corte/sobreposição, timer direto, voz com fila/barge-in e abrir site em paralelo.
- 0.26.42: índice por modelo local (forças/fraquezas/recomendação por tarefa) + fallback automático com aviso.
- 0.26.41: sugestões de resposta clicáveis + campo de comentário livre, auditoria de sincronia/segurança.
- 0.26.40: release confiável, callbacks OAuth sem isenção de auth, plataforma só YouTube (PR #46).
- 0.26.39: Laboratório local (traces consentidos, otimização avaliada, benchmarks, skills importáveis, presets, doctor, motores e spec modular).
- 0.26.38: player único sem corte, extras auditados, termos consultáveis e atualização automática.
- 0.26.37: termos primeiro com consentimentos/propriedade, perfil nome/idade, login local, player/clipe, histórico em Automação e separação widget/Desktop.

## Próximo bloco local (sem publicar) — voz/WhatsApp + ponte de aparelhos

- Vídeo Kobi: produto proprietário/pago, sem repositório oficial
  público; `openKobi` sem LICENSE — não copiar código/marca.
  Equivalente próprio: fluxo determinístico de WhatsApp por voz
  (desambiguação, confirmação falada, link oficial wa.me pronto
  para o usuário enviar) em `tasks/whatsapp_voice.py`. Envio
  mãos-livres por cliente não oficial fica fora por risco de ban;
  só como plugin opcional com consentimento de risco explícito.
- Vídeo TwinDesk: ponte própria em `tasks/device_bridge.py`
  (pareamento por código com validade, token só como hash,
  permissões por aparelho, fila validada mouse/teclado/clipboard/
  arquivos). Transporte/agente por sistema atrás da interface.
- GPS com mapa da 0.26.44 preservado; trânsito ao vivo continua
  dependente de fonte, sem fingir.
