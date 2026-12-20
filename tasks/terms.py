# -*- coding: utf-8 -*-
"""Termos de uso e consentimento da Myra (linguagem simples, pt-BR/en).

Texto cuidadoso e completo para uso local/pessoal. Não é aconselhamento
jurídico nem promete proteção legal absoluta; antes de um lançamento
público/comercial, recomenda-se revisão por advogado(a) na jurisdição
de uso. O consentimento é registrado localmente com a versão aceita;
se os termos mudarem (nova TERMS_VERSION), a Myra pede novo aceite.
"""
from __future__ import annotations

import json
import os
import time

from tasks.identity import CAPABILITY_REGISTRY, normalize_lang
from tasks.user_data import data_dir
from tasks.version import VERSION

TERMS_VERSION = "2.0"

OWNERSHIP_EN = """MYRA — FOUNDER, DEVELOPER & INTELLECTUAL PROPERTY OWNERSHIP

Founder, Original Developer & Intellectual Property Rights Holder

GABRIEL ENRIQUE S.C.

GABRIEL ENRIQUE S.C. is identified as the founder and original developer of the MYRA project and claims ownership of the intellectual property rights in the original work created by him for the MYRA platform, subject to applicable law, third-party rights, contributor agreements and valid open-source licences.

The MYRA project includes, but is not limited to:
* Software architecture and original system design.
* Original source code and software components.
* MYRA Desktop and associated interfaces.
* Original AI agent implementations and workflows.
* Original automation systems and integrations.
* Original documentation and technical materials.
* Original branding, visual identity and product concepts.
* Subsequent original developments and improvements created by or legally assigned to the rights holder.

No person or entity is authorised to reproduce, distribute, commercially exploit, claim ownership of, or otherwise use protected MYRA intellectual property without the appropriate authorisation or licence.

All rights are reserved to the extent permitted by applicable law.

Founder: GABRIEL ENRIQUE S.C.
Role: Founder, Original Developer & Intellectual Property Rights Holder
Project: MYRA
Copyright notice: © 2026 GABRIEL ENRIQUE S.C. — All rights reserved, subject to applicable third-party licences and rights."""

OWNERSHIP_PT = """MYRA — FUNDADOR, DESENVOLVEDOR E TITULARIDADE DA PROPRIEDADE INTELECTUAL

Fundador, Desenvolvedor Original e Titular dos Direitos de Propriedade Intelectual

GABRIEL ENRIQUE S.C.

GABRIEL ENRIQUE S.C. é identificado como o fundador e desenvolvedor original do projeto MYRA e reivindica a titularidade dos direitos de propriedade intelectual sobre a obra original criada por ele para a plataforma MYRA, observados a legislação aplicável, os direitos de terceiros, os acordos com colaboradores e as licenças válidas de código aberto.

O projeto MYRA inclui, entre outros:
* Arquitetura de software e design original do sistema.
* Código-fonte original e componentes de software.
* MYRA Desktop e interfaces associadas.
* Implementações e fluxos originais do agente de IA.
* Sistemas e integrações originais de automação.
* Documentação original e materiais técnicos.
* Marca original, identidade visual e conceitos do produto.
* Desenvolvimentos e melhorias originais posteriores criados pelo titular dos direitos ou legalmente cedidos a ele.

Nenhuma pessoa ou entidade está autorizada a reproduzir, distribuir, explorar comercialmente, reivindicar a titularidade ou utilizar de outra forma a propriedade intelectual protegida da MYRA sem a autorização ou licença adequada.

Todos os direitos são reservados na medida permitida pela legislação aplicável.

Fundador: GABRIEL ENRIQUE S.C.
Função: Fundador, Desenvolvedor Original e Titular dos Direitos de Propriedade Intelectual
Projeto: MYRA
Aviso de direitos autorais: © 2026 GABRIEL ENRIQUE S.C. — Todos os direitos reservados, observadas as licenças e os direitos aplicáveis de terceiros."""

# Um unico aceite obrigatorio consolidado (termos + aviso de
# titularidade + dados locais + responsabilidade, texto completo
# acima). Opcionais ficam separados por finalidade (aprendizagem e
# diagnostico nao se agrupam num so consentimento), recolhidos na UI.
CONSENTS = [
    {"id": "terms", "required": True,
     "pt": "Li e aceito os Termos de Uso desta versão, incluindo o aviso de fundação e titularidade da MYRA acima. Entendo que meus dados ficam neste computador por padrão, que conectores/modelos externos só são usados se eu os ativar e que devo revisar e aprovar ações sensíveis, sendo responsável pelo uso da Myra nas minhas contas e neste computador.",
     "en": "I have read and accept this version of the Terms of Use, including the MYRA founder and ownership notice above. I understand my data stays on this computer by default, external connectors/models are only used if I enable them, and I must review and approve sensitive actions and am responsible for using Myra with my accounts and on this computer."},
    {"id": "learning", "required": False,
     "pt": "Permitir aprendizagem local de preferências para personalizar a Myra. Posso desligar e apagar depois.",
     "en": "Allow local preference learning to personalize Myra. I can turn it off and erase it later."},
    {"id": "diagnostics", "required": False,
     "pt": "Permitir preparar diagnósticos de suporte. Nada é enviado sem minha confirmação.",
     "en": "Allow preparing support diagnostics. Nothing is sent without my confirmation."},
]

# Ids obrigatorios antigos (pre-consolidacao): payloads e registros
# antigos continuam validos, sem pedir novo aceite so por isto.
_LEGACY_REQUIRED = ("ownership", "local_data", "responsibility")


_SECTIONS = [
    ("1. O que é a Myra",
     "A Myra é um assistente pessoal que roda no seu próprio computador "
     "(local-first). Ela conversa, pesquisa, organiza arquivos e notas, "
     "executa tarefas e, quando você ativar, usa conectores com as suas "
     "próprias contas. Você é a pessoa responsável pelo computador, pelas "
     "contas e pelo uso que faz dela.",
     "1. What Myra is",
     "Myra is a personal assistant that runs on your own computer "
     "(local-first). She chats, searches, organizes files and notes, runs "
     "tasks and, when you enable them, uses connectors with your own "
     "accounts. You are responsible for your computer, your accounts and "
     "how you use her."),
    ("2. Uso local e seus dados",
     "Por padrão, memória, histórico, configurações e arquivos ficam na "
     "sua pasta de dados local. Nada é enviado para terceiros sem você "
     "ativar um conector, modelo externo ou função que precise de rede. "
     "Você pode exportar e apagar seus dados locais nas configurações. "
     "Faça cópias de segurança do que for importante: apagar dados, "
     "falhas de disco ou erros podem causar perda.",
     "2. Local use and your data",
     "By default, memory, history, settings and files stay in your local "
     "data folder. Nothing is sent to third parties unless you enable a "
     "connector, an external model or a feature that needs the network. "
     "You can export and erase your local data in settings. Back up what "
     "matters: erasing data, disk failures or errors can cause loss."),
    ("3. Privacidade",
     "A Myra só deve acessar o que você permitir (arquivos, tela, "
     "microfone, contas). Evite guardar senhas, documentos sensíveis ou "
     "dados de outras pessoas sem necessidade e sem permissão delas. Se "
     "você conectar serviços externos, valem também os termos e a "
     "privacidade desses serviços. Nenhum sistema é 100% seguro: proteja "
     "seu computador com senha, atualizações e antivírus.",
     "3. Privacy",
     "Myra should only access what you allow (files, screen, microphone, "
     "accounts). Avoid storing passwords, sensitive documents or other "
     "people's data without need and their permission. If you connect "
     "external services, their terms and privacy policies also apply. No "
     "system is 100% secure: protect your computer with a password, "
     "updates and antivirus."),
    ("4. Permissões do computador, microfone e tela",
     "Algumas funções pedem permissões do sistema (acessibilidade, "
     "gravação de tela, microfone, automação). Conceda só o que quiser "
     "usar e revogue quando quiser nas configurações do sistema. "
     "Capturas de tela e contexto de tela só devem ser usados quando "
     "você pedir ou confirmar. A chamada de voz usa o microfone enquanto "
     "estiver ativa; encerre para parar de ouvir.",
     "4. Computer, microphone and screen permissions",
     "Some features ask for system permissions (accessibility, screen "
     "recording, microphone, automation). Grant only what you want to "
     "use and revoke anytime in system settings. Screenshots and screen "
     "context should only be used when you ask or confirm. The voice "
     "call uses the microphone while active; end it to stop listening."),
    ("5. Automação, aprovações e sua responsabilidade",
     "A Myra pode executar ações reais: abrir programas e sites, criar, "
     "mover ou apagar arquivos, enviar mensagens quando você mandar, e "
     "outras tarefas. Ações sensíveis ou destrutivas pedem confirmação, "
     "mas você deve ler antes de aprovar. Confira resultados importantes "
     "(valores, destinatários, arquivos) antes de confiar neles. Você é "
     "responsável pelas ações aprovadas e pelo uso em conformidade com a "
     "lei e com os termos dos serviços que usar. Não use a Myra para "
     "prejudicar outras pessoas, invadir contas, burlar regras de "
     "serviços ou praticar atos ilegais.",
     "5. Automation, approvals and your responsibility",
     "Myra can perform real actions: open apps and sites, create, move or "
     "delete files, send messages when you tell her to, and other tasks. "
     "Sensitive or destructive actions ask for confirmation, but you "
     "should read before approving. Check important results (amounts, "
     "recipients, files) before relying on them. You are responsible for "
     "approved actions and for using her lawfully and within the terms of "
     "the services you use. Do not use Myra to harm others, break into "
     "accounts, evade service rules or commit unlawful acts."),
    ("6. Conectores e contas suas",
     "Conectores (e-mail, Telegram, Instagram, casa inteligente etc.) "
     "usam credenciais e contas suas. Nunca compartilhe tokens e senhas "
     "com outras pessoas nem os coloque em repositórios públicos. Cada "
     "usuário deve criar as próprias contas/bots e parear só os próprios "
     "dispositivos. Você pode revogar tokens e desconectar conectores a "
     "qualquer momento; revogue também no serviço de origem quando "
     "quiser encerrar de vez.",
     "6. Connectors and your accounts",
     "Connectors (email, Telegram, Instagram, smart home, etc.) use your "
     "credentials and accounts. Never share tokens and passwords with "
     "others or put them in public repositories. Each user should create "
     "their own accounts/bots and pair only their own devices. You can "
     "revoke tokens and disconnect connectors anytime; also revoke at "
     "the source service to fully end access."),
    ("7. Plugins e licenças de terceiros",
     "Plugins podem baixar pacotes, modelos e programas de terceiros "
     "(por exemplo Ollama, Docker, ffmpeg) e cada um tem a própria "
     "licença e riscos. A instalação de um clique tenta configurar e "
     "testar, e desfaz quando falha, mas você deve instalar só o que "
     "confiar e manter tudo atualizado. Componentes de código aberto "
     "usados pela Myra mantêm as licenças originais (avisos incluídos no "
     "projeto).",
     "7. Plugins and third-party licenses",
     "Plugins may download third-party packages, models and programs "
     "(for example Ollama, Docker, ffmpeg), each with its own license "
     "and risks. One-click install tries to set up and test, and rolls "
     "back on failure, but you should only install what you trust and "
     "keep everything updated. Open-source components used by Myra keep "
     "their original licenses (notices included in the project)."),
    ("8. Modelos locais e externos",
     "Modelos locais rodam no seu computador e podem errar, inventar "
     "informações ou responder de forma inadequada. Modelos e serviços "
     "externos, se você ativar, recebem o conteúdo enviado a eles e "
     "seguem as regras deles. Não tome decisões médicas, jurídicas, "
     "financeiras ou de segurança só com base na Myra; procure "
     "profissionais qualificados quando necessário.",
     "8. Local and external models",
     "Local models run on your computer and can make mistakes, invent "
     "information or answer inappropriately. External models and "
     "services, if you enable them, receive the content sent to them and "
     "follow their own rules. Do not make medical, legal, financial or "
     "safety decisions based only on Myra; seek qualified professionals "
     "when needed."),
    ("9. Limites, sem garantia",
     "A Myra é fornecida \"como está\", sem garantia de que funcionará "
     "sem erros, de que estará sempre disponível ou de que servirá para "
     "um fim específico. Na medida permitida pela lei aplicável, quem "
     "desenvolve/distribui a Myra não se responsabiliza por perdas "
     "indiretas decorrentes do uso, sem prejuízo de direitos que a lei "
     "não permita excluir. Este texto busca ser claro e cuidadoso, mas "
     "não garante proteção legal absoluta para nenhuma das partes.",
     "9. Limits, no warranty",
     "Myra is provided \"as is\", without warranty that it will work "
     "error-free, always be available, or fit a particular purpose. To "
     "the extent permitted by applicable law, those who develop/distribute "
     "Myra are not liable for indirect losses arising from use, without "
     "prejudice to rights that cannot be excluded by law. This text aims "
     "to be clear and careful, but does not guarantee absolute legal "
     "protection for any party."),
    ("10. Atualizações e rollback",
     "Atualizações podem mudar funções, corrigir erros e alterar estes "
     "termos (com nova versão e novo aceite quando mudarem). A "
     "atualização tenta preservar seus dados e fazer rollback se falhar, "
     "mas cópias de segurança continuam sendo sua responsabilidade.",
     "10. Updates and rollback",
     "Updates may change features, fix errors and change these terms "
     "(with a new version and new acceptance when they change). Updating "
     "tries to preserve your data and roll back on failure, but backups "
     "remain your responsibility."),
    ("11. Exportar, apagar e encerrar",
     "Você pode exportar seus dados locais, apagar memória/histórico/"
     "configurações e desinstalar a Myra quando quiser. Apagar dados "
     "locais não apaga automaticamente dados já enviados a serviços "
     "externos; apague também nesses serviços se quiser.",
     "11. Export, erase and stop",
     "You can export your local data, erase memory/history/settings and "
     "uninstall Myra anytime. Erasing local data does not automatically "
     "erase data already sent to external services; erase it there too "
     "if you wish."),
    ("12. Mudanças destes termos",
     "Se estes termos mudarem de forma relevante, a versão muda e a "
     "Myra pede novo aceite antes de continuar. Se você não concordar, "
     "não aceite e pare de usar; exporte/apague seus dados se quiser. "
     "Para lançamento público ou comercial, recomenda-se revisão "
     "jurídica destes termos na jurisdição de uso.",
     "12. Changes to these terms",
     "If these terms change materially, the version changes and Myra "
     "asks for new acceptance before continuing. If you do not agree, do "
     "not accept and stop using it; export/erase your data if you wish. "
     "For a public or commercial launch, legal review of these terms in "
     "the jurisdiction of use is recommended."),
]


def terms(lang="pt-BR") -> dict:
    en = normalize_lang(lang) == "en"
    return {
        "version": TERMS_VERSION,
        "app_version": VERSION,
        "titulo": "Terms of Use and Consent" if en else
                  "Termos de Uso e Consentimento",
        "ownership": OWNERSHIP_EN if en else OWNERSHIP_PT,
        "consents": [{"id": c["id"], "required": c["required"],
                      "label": c["en" if en else "pt"]} for c in CONSENTS],
        "secoes": [{"titulo": s[2] if en else s[0],
                    "texto": s[3] if en else s[1]} for s in _SECTIONS],
    }


def _consent_path():
    return data_dir() / "consent.json"


def _read_state() -> dict:
    try:
        data = json.loads(_consent_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state(state: dict) -> None:
    path = _consent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(state, ensure_ascii=False, indent=2))
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)
    # Le de volta: aceite so conta se persistiu fora do codigo.
    if _read_state().get("accepted_terms_version") != \
            state.get("accepted_terms_version"):
        raise OSError("consentimento nao persistiu em " + str(path))


def consent_status() -> dict:
    state = _read_state()
    return {
        "terms_version": TERMS_VERSION,
        "accepted_version": state.get("accepted_terms_version"),
        "accepted_at": state.get("accepted_at"),
        "needs_acceptance": state.get("accepted_terms_version") != TERMS_VERSION,
        "seen_app_version": state.get("seen_app_version"),
        "accepted_language": state.get("accepted_language"),
        "consents": state.get("consents") or {},
    }


def accept_terms(version: str, consents=None, lang="pt-BR") -> dict:
    en = normalize_lang(lang) == "en"
    if str(version) != TERMS_VERSION:
        return {"status": "erro", "result": "Outdated terms version. Reload and read the current version." if en else "Versão dos termos desatualizada. Recarregue e leia a versão atual.",
                "erro_pt": "Versão dos termos desatualizada. Recarregue e leia a versão atual.",
                "erro_en": "Outdated terms version. Reload and read the current version."}
    given = consents if isinstance(consents, dict) else {}
    aceite = given.get("terms") is True or all(
        given.get(i) is True for i in ("terms",) + _LEGACY_REQUIRED)
    missing = [] if aceite else ["terms"]
    if missing:
        return {"status": "erro", "missing_consents": missing,
                "result": "Mark every required consent to continue." if en else "Marque todos os consentimentos obrigatórios para continuar."}
    state = _read_state()
    state["accepted_terms_version"] = TERMS_VERSION
    state["accepted_at"] = time.time()
    state["accepted_language"] = "en" if en else "pt-BR"
    state["consents"] = {c["id"]: bool(given.get(c["id"])) for c in CONSENTS}
    state["consents"]["terms"] = True
    for _legacy in _LEGACY_REQUIRED:
        state["consents"][_legacy] = True
    state["seen_app_version"] = VERSION
    _write_state(state)
    return {"status": "ok", **consent_status()}


# Novidades do welcome em linguagem de utilizador: so funcoes novas,
# correcoes e ajustes que o utilizador precisa saber. Nunca detalhes
# internos/criticos (seguranca, auth, tokens, arquivos, testes,
# arquitetura). O CHANGELOG tecnico continua completo no repo; o
# welcome usa estas notas curadas e, sem nota curada, um filtro que
# descarta itens internos em vez de os expor.
_WELCOME_NOTES = {
    "0.26.52": {
        "pt": {
            "novidades": [
                "O navegador da Myra agora funciona sem extensão, no perfil próprio dela: você faz login uma vez e fica salvo só ali.",
                "Quando ela precisar de uma permissão, aparece uma carta no chat para você permitir uma vez, permitir sempre ou recusar.",
                "Você pode ligar ou desligar o fallback automático de cada modelo nas configurações.",
                "Nas configurações do navegador, você pode escolher entre o perfil da Myra e o seu perfil do Chrome.",
            ],
            "corrigido": [
                "A fila funciona de verdade: a segunda mensagem espera a primeira terminar, sem erro e sem interromper.",
                "Saiu a faixa duplicada no topo da tela; só o widget mostra o estado.",
                "A atualização não fica mais lenta fazendo backup de arquivos de build.",
            ],
            "ajustes": [],
        },
        "en": {
            "novidades": [
                "Myra's browser now works without an extension, in her own profile: log in once and it stays saved only there.",
                "When she needs a permission, a card appears in the chat so you can allow once, always allow, or decline.",
                "You can turn automatic fallback on or off for each model in settings.",
                "In the browser settings, you can choose between Myra's profile and your Chrome profile.",
            ],
            "corrigido": [
                "The queue really works: the second message waits for the first to finish, with no error and no interruption.",
                "The duplicated banner at the top of the screen is gone; only the widget shows the state.",
                "Updating is no longer slowed down by backing up build files.",
            ],
            "ajustes": [],
        },
    },
    "0.26.51": {
        "pt": {
            "novidades": [],
            "corrigido": [
                "O widget voltou a mostrar só o mascote, sem o M ao lado.",
                "A atualização não trava mais em pasta temporária de teste.",
                "Os ajustes de voz guardam sozinhos e aplicam de verdade, incluindo ouvir a amostra.",
            ],
            "ajustes": [],
        },
        "en": {
            "novidades": [],
            "corrigido": [
                "The widget shows only the mascot again, without the M beside it.",
                "Updating no longer gets stuck on a temporary test folder.",
                "Voice settings save automatically and really apply, including the preview sample.",
            ],
            "ajustes": [],
        },
    },
    "0.26.50": {
        "pt": {
            "novidades": [
                "Respostas longas sem corte no meio: se bater no limite, a Myra continua sozinha.",
                "Fila de verdade: uma mensagem de cada vez, sem a segunda falhar.",
                "Atualização só quando sair uma versão oficial nova.",
                "Você pode rolar a resposta enquanto ela escreve, sem a tela puxar de volta.",
            ],
            "corrigido": [
                "O relógio do widget não sobrepõe mais o estado.",
                "Capa e título da música voltaram ao compacto, sem pílula vazia.",
                "A busca de música no expandido não corta nem sobrepõe mais.",
                "Pedido na interface não abre mais a resposta no widget.",
            ],
            "ajustes": [],
        },
        "en": {
            "novidades": [
                "Long replies without cutting off midway: if a limit is hit, Myra continues on her own.",
                "A real queue: one message at a time, without the second one failing.",
                "Updates only when a new official version is released.",
                "You can scroll the reply while it is being written, without the screen pulling back.",
            ],
            "corrigido": [
                "The widget clock no longer overlaps the state.",
                "Music cover and title are back in compact mode, without an empty pill.",
                "Music search in expanded mode no longer clips or overlaps.",
                "Asking in the interface no longer opens the reply in the widget.",
            ],
            "ajustes": [],
        },
    },
    "0.26.49": {
        "pt": {
            "novidades": [
                "A Myra responde na sua língua: fale ou escreva em espanhol, francês, alemão, japonês e várias outras que ela responde na mesma.",
                "Resposta numa superfície só: interface ou widget, sem duplicar nos dois.",
                "YouTube contido na aba Música, sem invadir as outras telas.",
                "Compacto com música na estrutura aprovada, estável com tarefa ao mesmo tempo.",
            ],
            "corrigido": [
                "O YouTube não invade mais outras telas: trocar de aba esconde o vídeo sem parar a música.",
                "Widget com música e tarefa ao mesmo tempo não corta nem pisca mais.",
                "A resposta aparece numa superfície só: pediu na interface, fica na interface; pediu no widget, fica no widget.",
                "O compacto com música voltou à estrutura aprovada, sem esticar nem ficar transparente.",
            ],
            "ajustes": [],
        },
        "en": {
            "novidades": [
                "Myra replies in your language: speak or write in Spanish, French, German, Japanese and many others and she answers in the same one.",
                "Replies on one surface only: interface or widget, never duplicated in both.",
                "YouTube contained in the Music tab, without invading other screens.",
                "Compact mode with music in the approved structure, stable while a task runs.",
            ],
            "corrigido": [
                "YouTube no longer invades other screens: switching tabs hides the video without stopping the music.",
                "The widget with music and a task at the same time no longer clips or flickers.",
                "Replies appear on one surface only: asked in the interface, they stay there; asked in the widget, they stay in the widget.",
                "Compact mode with music is back to the approved structure, without stretching or going transparent.",
            ],
            "ajustes": [],
        },
    },
    "0.26.48": {
        "pt": {
            "novidades": [
                "WhatsApp por voz: guarde contatos, fale com quem quer falar, confirme a mensagem e envie pela sua conta.",
                "Ponte de aparelhos: pareie outro aparelho com código, escolha permissões e revogue quando quiser.",
                "Resumo diário automático uma vez por dia no horário escolhido, ou manualmente quando pedir.",
                "Gerar e editar imagem pelo ComfyUI quando ele estiver instalado com um modelo.",
            ],
            "corrigido": [
                "Boas-vindas aparecem uma vez só, com a logo oficial e sem texto cortado.",
                "O mascote reage à brincadeira sem deformar nem duplicar os olhos.",
                "Resposta e sugestões do widget não duplicam nem misturam idiomas; há um X discreto para voltar ao compacto.",
                "Conversa normal não entra mais na Automação; lá ficam só tarefas e ações reais.",
                "A Myra ficou mais leve parada e o atualizador limpa versões antigas em silêncio.",
            ],
            "ajustes": [
                "Estrutura aprovada do widget restaurada no compacto e no completo, com e sem música.",
                "Respostas mais diretas, sem sermão, trocando de modelo local se um recusar tema permitido.",
            ],
        },
        "en": {
            "novidades": [
                "WhatsApp by voice: save contacts, say who you want to message, confirm it and send from your account.",
                "Device bridge: pair another device with a code, choose permissions and revoke whenever you want.",
                "Automatic daily summary once a day at your chosen time, or manually whenever you ask.",
                "Generate and edit images through ComfyUI when it is installed with a model.",
            ],
            "corrigido": [
                "Welcome appears only once, with the official logo and no clipped text.",
                "The mascot reacts to play without deforming or duplicating its eyes.",
                "Widget replies and suggestions no longer duplicate or mix languages; a discreet X returns to compact mode.",
                "Normal conversation no longer enters Automation; only real tasks and actions belong there.",
                "Myra is lighter while idle and the updater silently cleans old versions.",
            ],
            "ajustes": [
                "The approved widget structure is restored in compact and full modes, with and without music.",
                "More direct replies without moralising, switching local models if one refuses an allowed topic.",
            ],
        },
    },
    "0.26.47": {
        "pt": {
            "novidades": [
                "O calendário do resumo diário é a Agenda da própria Myra: eventos, lembretes e reuniões de hoje aparecem no resumo.",
                "Botão Conectar Google Calendar na Agenda e no resumo: os eventos do seu Google entram na Agenda da Myra, sem duplicar.",
                "Cada plugin tem a sua engrenagem de configuração: chave, conta ou pasta, permissões, testar e remover, guardado só neste computador.",
                "Botão Testar em todos os plugins, com o resultado no próprio cartão.",
            ],
            "corrigido": [
                "Resumo diário aparece uma vez por dia ou quando você pedir; nunca repete nem insiste.",
                "Permissões do resumo salvam e ficam até você desativar.",
                "Plugins já instalados na máquina (como Docker e Obsidian) são reconhecidos automaticamente, sem oferecer instalar de novo.",
                "Botão Testar dos plugins mostra o resultado no próprio cartão.",
                "Widget expandido não corta mais ao carregar, executar ou mostrar o resumo; o nome da música no compacto rola calmo sem cortar.",
            ],
            "ajustes": [
                "Cartões de plugins responsivos, sem corte, com estado real de cada um.",
            ],
        },
        "en": {
            "novidades": [
                "The daily summary calendar is Myra's own Agenda: today's events, reminders and meetings appear in the summary.",
                "Connect Google Calendar button in the Agenda and summary: your Google events enter Myra's Agenda, without duplicates.",
                "Each plugin has its own settings gear: key, account or folder, permissions, test and remove, stored only on this computer.",
                "Test button on every plugin, with the result on the card itself.",
            ],
            "corrigido": [
                "The daily summary appears once a day or when you ask for it; it never repeats or insists.",
                "Summary permissions save and stay until you turn them off.",
                "Plugins already installed on your machine (such as Docker and Obsidian) are detected automatically, without offering to install again.",
                "The plugin Test button shows its result on the card itself.",
                "The expanded widget no longer clips while loading, running or showing the summary; the song name in compact mode scrolls calmly without clipping.",
            ],
            "ajustes": [
                "Responsive plugin cards, no clipping, with each plugin's real state.",
            ],
        },
    },
    "0.26.46": {
        "pt": {
            "novidades": [
                "O fundo do widget segue as cores da capa da música que está a tocar, no compacto e no expandido.",
                "A reprodução automática continua a sequência sem repetir as músicas que já tocaram.",
                "Assistir ao clipe ficou mais compacto, com os controlos logo abaixo do vídeo e sugestões clicáveis.",
                "O selo de concluído e o brilho do mascote apagam sozinhos passado um bocado, sem apagar a resposta.",
                "GitHub de verdade continua: ligue a sua conta e veja os seus repositórios dentro da Myra.",
            ],
            "corrigido": [
                "A pensar com música já não sobrepõe o cartão aos controlos do player, nem duplica estados.",
                "A pílula compacta já não mostra conteúdo cortado por baixo.",
            ],
            "ajustes": [],
        },
        "en": {
            "novidades": [
                "The widget background follows the colours of the playing track's cover, compact and expanded.",
                "Autoplay continues the sequence without repeating tracks that already played.",
                "Watching the clip is more compact, with controls right below the video and clickable suggestions.",
                "The done badge and the mascot glow fade away on their own after a while, without erasing the reply.",
                "Real GitHub stays: connect your account and see your repositories inside Myra.",
            ],
            "corrigido": [
                "Thinking with music no longer overlaps the card over the player controls or duplicates states.",
                "The compact pill no longer shows clipped content underneath.",
            ],
            "ajustes": [],
        },
    },
    "0.26.45": {
        "pt": {
            "novidades": [
                "GitHub de verdade continua: ligue a sua conta em poucos passos guiados e veja os seus repositórios dentro da Myra.",
                "Pedir uma página ou site funciona de ponta a ponta, com a resposta a aparecer enquanto a Myra trabalha.",
                "A Myra edita ficheiros com precisão, encontra ficheiros por padrão e mantém a lista de passos da tarefa visível.",
                "Pode escolher um serviço de conversa externo nas configurações, com aviso claro do que é enviado; o modo só-local continua a forçar o modelo da sua máquina.",
            ],
            "corrigido": [
                "Widget sem resumo diário e com cabeçalho completo: mascote, nome, relógio e botões sempre visíveis, também ao voltar das configurações.",
                "Plataforma sem resumo sobreposto, fundo contínuo sem corte e sem setas estranhas nas caixas de texto.",
                "Código ao vivo só aparece enquanto a Myra está a programar; erros já não deixam a tela presa em a trabalhar.",
                "A atualização traz a versão nova completa e confere tudo no fim; se algo falhar, volta atrás sozinha.",
            ],
            "ajustes": [
                "A logo oficial é a mesma em todo o lado, sem bordas brancas.",
            ],
        },
        "en": {
            "novidades": [
                "Real GitHub stays: connect your account in a few guided steps and see your repositories inside Myra.",
                "Asking for a page or site works end to end, with the reply appearing while Myra works.",
                "Myra edits files precisely, finds files by pattern and keeps the task step list visible.",
                "You can choose an external chat service in settings, with a clear notice of what is sent; local-only mode still forces the model on your machine.",
            ],
            "corrigido": [
                "Widget without a daily summary and with a complete header: mascot, name, clock and buttons always visible, including after returning from settings.",
                "Platform without an overlapping summary, continuous background with no cut and no stray arrows in text boxes.",
                "Live code only appears while Myra is coding; errors no longer leave the screen stuck on working.",
                "Updating brings the complete new version and checks everything at the end; if something fails, it rolls back on its own.",
            ],
            "ajustes": [
                "The official logo is the same everywhere, without white borders.",
            ],
        },
    },
    "0.26.44": {
        "pt": {
            "novidades": [
                "GitHub de verdade: ligue a sua conta em poucos passos guiados e veja os seus repositórios dentro da Myra.",
                "Integrações mais fáceis: Gmail e Telegram com passos numerados, validação na hora e estado honesto da ligação.",
                "GPS com mapa real: rota desenhada, instruções passo a passo, a sua localização e destinos favoritos.",
                "Código ao vivo só aparece quando a Myra está a programar; planear um projeto já não abre a barra.",
            ],
            "corrigido": [
                "Widget sem cortes: boas-vindas e resumo diário já não se sobrepõem nem repetem, e os botões ficam sempre visíveis.",
                "Mascote expressivo de volta no cabeçalho do widget, com botões maiores e mais fáceis de clicar.",
                "Plataforma em ecrã pequeno sem rótulos cortados, Agenda sem rodapé por cima do conteúdo e perfil carregado.",
                "Idioma consistente: botão mostra o idioma atual e o estado a pensar acompanha a sua escolha.",
            ],
            "ajustes": [
                "Resumo diário dispensado não volta a aparecer no mesmo dia.",
            ],
        },
        "en": {
            "novidades": [
                "Real GitHub: connect your account in a few guided steps and see your repositories inside Myra.",
                "Easier integrations: Gmail and Telegram with numbered steps, instant validation and honest connection state.",
                "GPS with a real map: drawn route, step-by-step directions, your location and favorite destinations.",
                "Live code only appears while Myra is actually coding; planning a project no longer opens the bar.",
            ],
            "corrigido": [
                "Widget without clipping: welcome and daily summary no longer overlap or repeat, and buttons stay visible.",
                "Expressive mascot back in the widget header, with larger, easier-to-tap buttons.",
                "Platform on small screens without cut labels, Calendar footer no longer overlaps content, profile loads.",
                "Consistent language: the button shows the current language and the thinking state follows your choice.",
            ],
            "ajustes": [
                "A dismissed daily summary does not come back the same day.",
            ],
        },
    },
    "0.26.43": {
        "pt": {
            "novidades": [
                "Compacto com música em vidro desfocado: a capa da faixa vira o fundo colorido da pílula, com o mascote dançando, progresso da música e engrenagem discreta.",
                "Menu da música por clique no compacto: buscar, ver o clipe, esconder o player, encerrar e ajustar o volume real do computador, sem perder nenhuma função.",
                "Cronômetro pedido por texto ou voz começa na hora: pausar, retomar, reiniciar e cancelar também diretos.",
                "Na chamada de voz, falar enquanto a Myra fala interrompe e o novo pedido entra sem ser descartado.",
            ],
            "corrigido": [
                "Passar o mouse por cima do compacto não abre mais nada; avisos só quando algo acontece de verdade.",
                "Resultados de música no widget expandido aparecem inteiros e clicáveis.",
                "Trabalhando, pensando e o cronômetro não ficam mais cortados nem sobrepostos no compacto.",
                "Pedir para abrir o Google foca o navegador já aberto, mesmo com outra tarefa em andamento.",
            ],
            "ajustes": [
                "Compacto com música menor e mais discreto; sem música, continua só mascote, horário, estado e engrenagem.",
            ],
        },
        "en": {
            "novidades": [
                "Compact music in blurred glass: the track cover becomes the pill's colored background, with the dancing mascot, song progress and a discreet gear.",
                "Music menu by click in compact mode: search, watch the clip, hide the player, end playback and adjust the computer's real volume, without losing any function.",
                "A timer asked by text or voice starts right away: pause, resume, restart and cancel are direct too.",
                "On a voice call, speaking while Myra speaks interrupts her and the new request is never discarded.",
            ],
            "corrigido": [
                "Hovering over the compact widget no longer opens anything; notices only appear when something really happens.",
                "Music results in the expanded widget now show in full and are clickable.",
                "Working, thinking and the timer are no longer clipped or overlapped in compact mode.",
                "Asking to open Google focuses the already-open browser, even while another task is running.",
            ],
            "ajustes": [
                "Compact music is smaller and more discreet; with no music, it stays just mascot, time, state and gear.",
            ],
        },
    },
    "0.26.42": {
        "pt": {
            "novidades": [
                "Layout novo: barra lateral flutuante de vidro, página inicial centrada e abas redesenhadas, no claro e no escuro.",
                "Widget novo: relógio no modo compacto, cronômetro, música pedida por texto ou voz tocando no próprio widget e volume sincronizado com o computador.",
                "Mascote sem boca, só olhos, com todas as expressões e personalização de forma, olhos, cor e tamanho.",
                "Índice de modelos locais: veja pontos fortes e fracos de cada modelo baixado e qual é recomendado para cada tarefa.",
                "Se um modelo não responder, a Myra tenta outro automaticamente e avisa você da troca.",
            ],
            "corrigido": [
                "A lista do que mudou volta a aparecer nas boas-vindas.",
                "Aceitar os termos uma vez chega: não pede de novo a cada entrada.",
                "Atualizar pela própria Myra passa a trazer a interface nova, sem abrir terminais.",
            ],
            "ajustes": [
                "Termos com um único aceite obrigatório; opcionais agrupados e recolhidos.",
            ],
        },
        "en": {
            "novidades": [
                "New layout: floating glass sidebar, centered home page and redesigned tabs, in light and dark mode.",
                "New widget: clock in compact mode, timer, music requested by text or voice playing in the widget itself, and volume synced with your computer.",
                "Mascot with no mouth, eyes only, with every expression and shape, eye, color and size personalization.",
                "Local model index: see each downloaded model's strengths and weaknesses and which one is recommended per task.",
                "If a model does not respond, Myra automatically tries another one and tells you about the switch.",
            ],
            "corrigido": [
                "The what-changed list shows up in the welcome again.",
                "Accepting the terms once is enough: no more asking on every entry.",
                "Updating from within Myra now brings the new interface, without opening terminals.",
            ],
            "ajustes": [
                "Terms with a single required acceptance; optional choices grouped and collapsed.",
            ],
        },
    },
}

# Termos que denunciam detalhe interno/critico: item do changelog com
# qualquer um deles nunca entra no welcome.
_WELCOME_BLOCK = (
    "auth", "token", "callback", "escopo", "oauth", "backend", "tauri",
    "asset", "updater", "rollback", "hash", "endpoint", "rota", "api",
    "teste", "test_", "sintaxe", "hardcoded", "branch", "commit",
    "segurança:", "vulnerab", "credencial", "senha", ".py", ".js",
    "scripts/", "tasks/", "src/", "docs/", "changelog", "readme",
    "consent.json", "frontend", "cargo", "git ",
)


def _welcome_filtro(itens):
    limpos = []
    for item in itens:
        baixo = item.lower()
        if any(t in baixo for t in _WELCOME_BLOCK):
            continue
        # Frase curta e direta para o utilizador, sem parentese tecnico.
        texto = item.split(" (")[0].strip().rstrip(";")
        if len(texto) > 180:
            texto = texto[:177].rsplit(" ", 1)[0] + "…"
        if texto and texto not in limpos:
            limpos.append(texto)
    return limpos[:6]


def release_notes(lang="pt-BR") -> dict:
    """O que mudou, para o utilizador: novidades/corrigido/ajustes."""
    en = normalize_lang(lang) == "en"
    curado = _WELCOME_NOTES.get(VERSION, {}).get("en" if en else "pt")
    if curado:
        return {"novidades": curado["novidades"],
                "corrigido": curado["corrigido"],
                "ajustes": curado["ajustes"],
                "implementado": curado["ajustes"]}
    from pathlib import Path as _P
    texto = ""
    try:
        texto = (_P(__file__).resolve().parent.parent
                 / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        pass
    secao = ""
    for parte in texto.split("\n## ")[1:]:
        cabecalho = parte.splitlines()[0] if parte.splitlines() else ""
        if VERSION in cabecalho:
            secao = parte
            break
    itens, atual = [], ""
    for linha in secao.splitlines()[1:]:
        linha = linha.strip()
        if linha.startswith("- "):
            if atual:
                itens.append(atual)
            atual = linha[2:].strip()
        elif atual and linha:
            atual += " " + linha
    if atual:
        itens.append(atual)
    limpos = _welcome_filtro(itens)
    corrigido = [i for i in limpos if any(
        k in i.lower() for k in ("corrig", "nunca", "sem ", "não ", "fix"))]
    novidades = [i for i in limpos if i not in corrigido]
    return {"novidades": novidades, "corrigido": corrigido,
            "ajustes": [], "implementado": []}


def welcome_popup(lang="pt-BR") -> dict:
    """Pop-up na primeira vez e a cada atualização (versão nova)."""
    en = normalize_lang(lang) == "en"
    state = _read_state()
    primeira = not state.get("seen_app_version")
    atualizou = bool(state.get("seen_app_version")) and \
        state.get("seen_app_version") != VERSION
    consent = consent_status()
    mostrar = primeira or atualizou or consent["needs_acceptance"]
    key = "en" if en else "pt"
    return {
        "status": "ok",
        "mostrar": mostrar,
        "primeira_vez": primeira,
        "atualizou": atualizou,
        "versao": VERSION,
        "terms_version": TERMS_VERSION,
        "needs_acceptance": consent["needs_acceptance"],
        "titulo": ("Welcome to Myra " if en else "Boas-vindas à Myra ") + VERSION,
        "novidades": [cap[key][0] for cap in CAPABILITY_REGISTRY],
        "release": release_notes(lang),
        "termos": terms(lang),
    }


def mark_welcome_seen() -> dict:
    state = _read_state()
    state["seen_app_version"] = VERSION
    _write_state(state)
    return {"status": "ok", **consent_status()}
