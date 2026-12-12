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

- 0.26.44: calendário do resumo = Agenda interna (fonte única) + conectar Google Calendar (OAuth próprio, só leitura, sincroniza para a Agenda sem duplicar); resumo 1x/dia automático ou manual, nunca insiste; permissões persistentes; plugins com deteção automática do que já está na máquina, estado real, Testar com resultado no cartão e engrenagem própria de configuração (chave/conta/pasta/permissões, segredo nunca exibido); correções de corte do widget expandido/resumo/compacto e nome da música.
- 0.26.43: compacto música vidro desfocado aprovado, sem hover, resultados YouTube visíveis, compacto dinâmico sem corte/sobreposição, timer direto, voz com fila/barge-in e abrir site em paralelo; completo opção 5 ilha dinâmica (cabeçalho+player fundidos, cartão Hoje, busca só por botão); aprovação/sugestões no compacto em balão fora da pílula (Aprovar/Recusar reais, sem hover) e completo com chips+campo livre (PR #51, merge `a5e49cb`, checks Windows verdes).
- 0.26.42: índice por modelo local (forças/fraquezas/recomendação por tarefa) + fallback automático com aviso.
- 0.26.41: sugestões de resposta clicáveis + campo de comentário livre, auditoria de sincronia/segurança.
- 0.26.40: release confiável, callbacks OAuth sem isenção de auth, plataforma só YouTube (PR #46).
- 0.26.39: Laboratório local (traces consentidos, otimização avaliada, benchmarks, skills importáveis, presets, doctor, motores e spec modular).
- 0.26.38: player único sem corte, extras auditados, termos consultáveis e atualização automática.
- 0.26.37: termos primeiro com consentimentos/propriedade, perfil nome/idade, login local, player/clipe, histórico em Automação e separação widget/Desktop.
