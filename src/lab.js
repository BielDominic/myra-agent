// Laboratório 0.26.39 — traces consentidos, otimização avaliada,
// benchmarks, skills importáveis, presets, doctor, motores e spec.
// PT-BR/EN pela língua escolhida (localStorage "myra-lang").
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  var STR = {
    "pt-BR": {
      title: "Laboratório", sub: "Aprendizado consentido, benchmarks reais, skills importáveis, presets, doctor e motores locais. Nada fictício: sem modelo, sensor ou fonte, a Myra diz que falta.",
      doctor: "Doctor / instalação", doctorP: "Verifica Python, módulos, pasta de dados, disco, identidade e modelos. Correções só com a sua aprovação.",
      diagnose: "Diagnosticar", oneClick: "Instalar/corrigir (um clique)",
      traces: "Traces locais (consentidos)", tracesP: "Desligado por omissão. Ligado, guarda execuções só neste computador; pode ver, apagar e exportar.",
      consentOn: "Ligar traces", consentOff: "Desligar traces", exportT: "Exportar", deleteAll: "Apagar todos",
      optimize: "Otimização avaliada", optimizeP: "Candidato de prompt/ferramenta/skill/modelo avaliado em casos antes/depois; só ativa se não piorar. Rollback disponível.",
      create: "Criar candidato", runOpt: "Avaliar e ativar se não piorar", rollback: "Rollback",
      name: "nome do candidato", content: "conteúdo (template com {input}, ou JSON palavra→ferramenta)",
      cases: "casos JSON", bench: "Benchmarks locais", benchP: "Qualidade, latência, tokens e custo (0, local) dos modelos instalados. Energia só com sensor real; senão “não mensurável”.",
      runBench: "Correr benchmark", skills: "Skills importáveis",
      skillsP: "Formato aberto SKILL.md/manifest. Importar nunca executa código; scripts ficam bloqueados e ativar exige conceder as permissões pedidas.",
      github: "URL do GitHub (repo/pasta com SKILL.md)", importGh: "Importar do GitHub",
      importB: "Importar", enable: "Ativar", disable: "Desativar", test: "Testar (seco)", remove: "Remover",
      presets: "Presets / agentes", run: "Executar", input: "entrada (tema, objetivo, código…)",
      engines: "Motores e spec modular", refresh: "Atualizar", loading: "A carregar…",
      overview:"Visão geral", learning:"Aprendizado", agents:"Agentes / presets", details:"Detalhes e opções avançadas", open:"Abrir", ovDoctor:"Saúde da instalação e correções guiadas.", ovLearn:"Traces consentidos e otimização avaliada com rollback.", ovBench:"Compare modelos locais por qualidade e latência.", ovSkills:"Importe skills abertas com permissões explícitas.", ovAgents:"Pesquisa, resumo, monitor e CodeAct prontos.", ovEngines:"Motores locais e arquitetura modular.", confirmFix: "Aplicar as correções disponíveis agora?",
      confirmEnable: "Conceder as permissões pedidas e ativar esta skill?",
      confirmPreset: "Este preset precisa da sua aprovação. Continuar?",
      error: "Erro: ", noModel: "Nenhum modelo local a responder."
    },
    en: {
      title: "Lab", sub: "Consented learning, real benchmarks, importable skills, presets, doctor and local engines. Nothing fake: without a model, sensor or source, Myra says so.",
      doctor: "Doctor / install", doctorP: "Checks Python, modules, data folder, disk, identity and models. Fixes only with your approval.",
      diagnose: "Diagnose", oneClick: "Install/fix (one click)",
      traces: "Local traces (consented)", tracesP: "Off by default. When on, runs are stored only on this computer; you can view, delete and export them.",
      consentOn: "Turn traces on", consentOff: "Turn traces off", exportT: "Export", deleteAll: "Delete all",
      optimize: "Evaluated optimization", optimizeP: "Prompt/tool/skill/model candidate evaluated on cases before/after; only activates if it does not regress. Rollback available.",
      create: "Create candidate", runOpt: "Evaluate and activate if no regression", rollback: "Rollback",
      name: "candidate name", content: "content (template with {input}, or JSON keyword→tool)",
      cases: "cases JSON", bench: "Local benchmarks", benchP: "Quality, latency, tokens and cost (0, local) of installed models. Energy only with a real sensor; otherwise “not measurable”.",
      runBench: "Run benchmark", skills: "Importable skills",
      skillsP: "Open SKILL.md/manifest format. Importing never runs code; scripts stay blocked and enabling requires granting the requested permissions.",
      github: "GitHub URL (repo/folder with SKILL.md)", importGh: "Import from GitHub",
      importB: "Import", enable: "Enable", disable: "Disable", test: "Test (dry run)", remove: "Remove",
      presets: "Presets / agents", run: "Run", input: "input (topic, objective, code…)",
      engines: "Engines and modular spec", refresh: "Refresh", loading: "Loading…",
      overview:"Overview", learning:"Learning", agents:"Agents / presets", details:"Details and advanced options", open:"Open", ovDoctor:"Install health and guided fixes.", ovLearn:"Consented traces and evaluated optimization with rollback.", ovBench:"Compare local models by quality and latency.", ovSkills:"Import open skills with explicit permissions.", ovAgents:"Research, digest, monitor and CodeAct ready to run.", ovEngines:"Local engines and modular architecture.", confirmFix: "Apply the available fixes now?",
      confirmEnable: "Grant the requested permissions and enable this skill?",
      confirmPreset: "This preset needs your approval. Continue?",
      error: "Error: ", noModel: "No local model responding."
    }
  };
  function lang() {
    return (localStorage.getItem("myra-lang") || "pt-BR").startsWith("en") ? "en" : "pt-BR";
  }
  function t() { return STR[lang()]; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function api(path, body) {
    var opts = body ? { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body) } : {};
    return fetch(API + path, opts).then(function (r) {
      return r.json().then(function (data) {
        if (!r.ok) throw new Error(data.detail || ("HTTP " + r.status));
        return data;
      });
    });
  }
  var lastCandidate = null;
  function ask(message) {
    if (window.myraConfirm) return window.myraConfirm(message);
    return Promise.resolve(false);
  }

  var activeTab = "overview";
  function render() {
    var root = document.getElementById("view-lab");
    if (!root) return;
    var s = t();
    var tabs = [["overview", s.overview], ["learning", s.learning],
      ["bench", s.bench], ["skills", s.skills], ["presets", s.agents],
      ["doctor", "Doctor"], ["engines", s.engines]];
    function panel(id, inner) {
      return '<div class="lab-panel" data-lab-panel="' + id + '"' +
        (activeTab === id ? "" : " hidden") + ">" + inner + "</div>";
    }
    function ovCard(tab, title, text) {
      return '<button type="button" class="lab-ov-card" data-lab-tab="' + tab +
        '"><strong>' + esc(title) + "</strong><span>" + esc(text) +
        '</span><em>' + esc(s.open) + " →</em></button>";
    }
    root.innerHTML =
      '<div class="lab-wrap"><header class="lab-head"><p class="lab-eyebrow">MYRA · 0.26.44</p><h1>' + s.title +
      "</h1><p>" + s.sub + '</p></header>' +
      '<nav class="lab-tabs" role="tablist" aria-label="' + esc(s.title) + '">' +
      tabs.map(function (x) {
        return '<button type="button" role="tab" data-lab-tab="' + x[0] +
          '" aria-selected="' + (activeTab === x[0]) + '" class="' +
          (activeTab === x[0] ? "active" : "") + '">' + esc(x[1]) + "</button>";
      }).join("") + "</nav>" +
      panel("overview", '<div class="lab-overview">' +
        ovCard("doctor", s.doctor, s.ovDoctor) +
        ovCard("learning", s.learning, s.ovLearn) +
        ovCard("bench", s.bench, s.ovBench) +
        ovCard("skills", s.skills, s.ovSkills) +
        ovCard("presets", s.agents, s.ovAgents) +
        ovCard("engines", s.engines, s.ovEngines) + "</div>") +
      panel("learning", '<div class="lab-stack">' +
        card("traces", s.traces, s.tracesP,
          '<div class="lab-row"><button class="primary" data-lab="consent">' + s.consentOn +
          '</button><button data-lab="export">' + s.exportT +
          '</button><button data-lab="delete-all">' + s.deleteAll +
          '</button></div><div class="lab-out" id="lab-traces-out"></div>') +
        card("optimize", s.optimize, s.optimizeP,
          '<details class="lab-details"><summary>' + esc(s.details) + "</summary>" +
          '<div class="lab-form"><select id="lab-opt-kind" aria-label="kind"><option>prompt</option><option>tool</option>' +
          '<option>skill</option><option>model</option></select>' +
          '<input id="lab-opt-name" placeholder="' + s.name + '">' +
          '<textarea id="lab-opt-content" placeholder="' + s.content + '"></textarea>' +
          '<textarea id="lab-opt-cases" aria-label="' + s.cases + '">[{"input":"diz olá","expected_contains":["olá"]}]</textarea></div></details>' +
          '<div class="lab-row"><button data-lab="candidate">' + s.create +
          '</button><button class="primary" data-lab="optimize">' + s.runOpt +
          '</button><button data-lab="rollback">' + s.rollback +
          '</button></div><div class="lab-out" id="lab-opt-out"></div>') + "</div>") +
      panel("bench", card("bench", s.bench, s.benchP,
        '<div class="lab-row"><button class="primary" data-lab="benchmark">' + s.runBench +
        '</button></div><div class="lab-out" id="lab-bench-out"></div>')) +
      panel("skills", card("skills", s.skills, s.skillsP,
        '<div id="lab-skills-list"></div>' +
        '<details class="lab-details"><summary>' + esc(s.importGh) + "</summary>" +
        '<input id="lab-skill-github" placeholder="' + s.github + '">' +
        '<div class="lab-row"><button data-lab="import-github">' + s.importGh +
        '</button></div></details><div class="lab-out" id="lab-skills-out"></div>')) +
      panel("presets", card("presets", s.agents, "",
        '<div id="lab-presets-list"></div><div class="lab-out" id="lab-presets-out"></div>')) +
      panel("doctor", card("doctor", s.doctor, s.doctorP,
        '<div class="lab-row"><button class="primary" data-lab="diagnose">' + s.diagnose +
        '</button><button data-lab="one-click">' + s.oneClick + '</button></div><div class="lab-out" id="lab-doctor-out"></div>')) +
      panel("engines", card("engines", s.engines, "",
        '<div class="lab-row"><button data-lab="refresh-engines">' + s.refresh +
        '</button></div><div class="lab-out" id="lab-engines-out"></div>')) +
      "</div>";
    root.querySelectorAll("[data-lab-tab]").forEach(function (b) {
      b.addEventListener("click", function () { activeTab = b.dataset.labTab; render(); });
    });
    root.querySelectorAll("[data-lab]").forEach(function (b) {
      b.addEventListener("click", function () { action(b.dataset.lab, b); });
    });
    refreshTraces(); refreshSkills(); refreshPresets(); refreshEngines();
  }
  function card(id, title, text, inner) {
    return '<section class="lab-card" id="lab-card-' + id + '"><h2>' + esc(title) +
      "</h2>" + (text ? "<p>" + esc(text) + "</p>" : "") + inner + "</section>";
  }
  function out(id, value) {
    var el = document.getElementById(id);
    if (el) el.textContent = typeof value === "string" ? value
      : JSON.stringify(value, null, 2);
  }
  function fail(id) {
    return function (err) { out(id, t().error + err.message); };
  }
  function refreshTraces() {
    api("/lab/traces").then(function (d) {
      var c = d.summary.consent;
      out("lab-traces-out",
        (c.enabled ? "● " : "○ ") + (lang() === "en" ? c.note_en : c.note_pt) +
        "\nTotal: " + d.summary.total + " · OK: " + d.summary.ok +
        " · " + (lang() === "en" ? "failed" : "falhas") + ": " + d.summary.failed +
        (d.traces.length ? "\n" + d.traces.slice(0, 5).map(function (x) {
          return "#" + x.id + " [" + x.kind + "] " + x.input.slice(0, 80);
        }).join("\n") : ""));
      var btn = document.querySelector('[data-lab="consent"]');
      if (btn) btn.textContent = c.enabled ? t().consentOff : t().consentOn;
      btn && (btn.dataset.enabled = c.enabled ? "1" : "");
    }).catch(fail("lab-traces-out"));
  }
  function refreshSkills() {
    api("/lab/skills").then(function (d) {
      var s = t(), html = '<ul class="lab-list">';
      d.catalog.forEach(function (k) {
        html += "<li><b>" + esc(k.name) + "</b> — " + esc(k.description) +
          '<br><span class="lab-badge">' + esc(k.permissions.join(", ") || "read") +
          '</span><button data-skill-import="' + esc(k.name) + '">' + s.importB + "</button></li>";
      });
      d.imported.forEach(function (k) {
        html += "<li><b>" + esc(k.name) + "</b> " +
          '<span class="lab-badge">' + (k.enabled ? "on" : "off") + "</span>" +
          '<span class="lab-badge">sha256 ' + esc(k.hash.slice(0, 12)) + "…</span>" +
          (k.scripts_blocked ? '<span class="lab-badge">scripts bloqueados/blocked</span>' : "") +
          '<div class="lab-row"><button data-skill-toggle="' + esc(k.name) + '">' +
          (k.enabled ? s.disable : s.enable) + '</button>' +
          '<button data-skill-test="' + esc(k.name) + '">' + s.test + "</button>" +
          '<button data-skill-remove="' + esc(k.name) + '">' + s.remove + "</button></div></li>";
      });
      html += "</ul>";
      var list = document.getElementById("lab-skills-list");
      if (!list) return;
      list.innerHTML = html;
      list.querySelectorAll("[data-skill-import]").forEach(function (b) {
        b.addEventListener("click", function () {
          api("/lab/skills/import", { bundled: b.dataset.skillImport })
            .then(function (r) { out("lab-skills-out", r.skill); refreshSkills(); })
            .catch(fail("lab-skills-out"));
        });
      });
      list.querySelectorAll("[data-skill-toggle]").forEach(function (b) {
        b.addEventListener("click", function () {
          var name = b.dataset.skillToggle;
          var skill = d.imported.find(function (k) { return k.name === name; });
          var enable = !skill.enabled;
          var proceed = enable
            ? ask(t().confirmEnable + "\n" + skill.permissions.join(", "))
            : Promise.resolve(true);
          proceed.then(function (ok) {
            if (!ok) return;
            api("/lab/skills/enable", { name: name, enabled: enable,
              granted_permissions: skill.permissions })
              .then(function () { refreshSkills(); }).catch(fail("lab-skills-out"));
          });
        });
      });
      list.querySelectorAll("[data-skill-test]").forEach(function (b) {
        b.addEventListener("click", function () {
          api("/lab/skills/test", { name: b.dataset.skillTest })
            .then(function (r) { out("lab-skills-out", r); })
            .catch(fail("lab-skills-out"));
        });
      });
      list.querySelectorAll("[data-skill-remove]").forEach(function (b) {
        b.addEventListener("click", function () {
          api("/lab/skills/remove", { name: b.dataset.skillRemove })
            .then(function () { refreshSkills(); }).catch(fail("lab-skills-out"));
        });
      });
    }).catch(fail("lab-skills-out"));
  }
  function refreshPresets() {
    api("/lab/presets").then(function (d) {
      var s = t(), en = lang() === "en";
      var list = document.getElementById("lab-presets-list");
      if (!list) return;
      list.innerHTML = '<ul class="lab-list">' + d.presets.map(function (p) {
        return "<li><b>" + esc(en ? p.title_en : p.title_pt) + "</b><br>" +
          esc(en ? p.description_en : p.description_pt) +
          '<input data-preset-input="' + p.id + '" placeholder="' + s.input + '">' +
          '<div class="lab-row"><button data-preset-run="' + p.id +
          '" data-approval="' + (p.needs_approval ? "1" : "") + '">' + s.run +
          "</button></div></li>";
      }).join("") + "</ul>";
      list.querySelectorAll("[data-preset-run]").forEach(function (b) {
        b.addEventListener("click", function () {
          var id = b.dataset.presetRun;
          var value = list.querySelector('[data-preset-input="' + id + '"]').value;
          var proceed = b.dataset.approval
            ? ask(t().confirmPreset) : Promise.resolve(true);
          proceed.then(function (approved) {
            if (b.dataset.approval && !approved) return;
            out("lab-presets-out", t().loading);
            api("/lab/presets/run", { preset: id, input: value, topic: value,
              objective: value, code: value, target: value, kind: "site",
              approved: Boolean(approved), speak: id === "resumo-diario-falado" })
              .then(function (r) { out("lab-presets-out", r.answer || r.text || r); })
              .catch(fail("lab-presets-out"));
          });
        });
      });
    }).catch(fail("lab-presets-out"));
  }
  function refreshEngines() {
    Promise.all([api("/lab/engines"), api("/lab/spec")]).then(function (rs) {
      var en = lang() === "en", lines = [];
      rs[0].engines.forEach(function (e) {
        lines.push((e.running ? "● " : "○ ") + e.title + " — " +
          e.models.filter(function (m) { return m.disponivel; })
            .map(function (m) { return m.name; }).join(", ") ||
          (e.running ? "● " : "○ ") + e.title);
      });
      lines.push("");
      rs[1].layers.forEach(function (l) {
        lines.push("• " + (en ? l.title_en : l.title_pt) + ": " +
          l.modules.join(", "));
      });
      out("lab-engines-out", lines.join("\n"));
    }).catch(fail("lab-engines-out"));
  }
  function action(name, btn) {
    var s = t();
    if (name === "diagnose") {
      out("lab-doctor-out", s.loading);
      api("/lab/doctor").then(function (d) {
        out("lab-doctor-out", d.checks.map(function (c) {
          return (c.ok ? "✓ " : "✗ ") +
            (lang() === "en" ? c.detail_en : c.detail_pt);
        }).join("\n"));
      }).catch(fail("lab-doctor-out"));
    } else if (name === "one-click") {
      ask(s.confirmFix).then(function (ok) {
        if (!ok) return;
        out("lab-doctor-out", s.loading);
        api("/lab/doctor/fix", { one_click: true, approved: true })
          .then(function (d) { out("lab-doctor-out", d); })
          .catch(fail("lab-doctor-out"));
      });
    } else if (name === "consent") {
      api("/lab/traces/consent", { enabled: !btn.dataset.enabled })
        .then(refreshTraces).catch(fail("lab-traces-out"));
    } else if (name === "export") {
      api("/lab/traces/export").then(function (d) {
        var blob = new Blob([JSON.stringify(d, null, 2)],
          { type: "application/json" });
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "myra-traces.json"; a.click();
        URL.revokeObjectURL(a.href);
      }).catch(fail("lab-traces-out"));
    } else if (name === "delete-all") {
      api("/lab/traces/delete", { all: true }).then(refreshTraces)
        .catch(fail("lab-traces-out"));
    } else if (name === "candidate") {
      api("/lab/optimize/candidate", {
        kind: document.getElementById("lab-opt-kind").value,
        name: document.getElementById("lab-opt-name").value,
        content: document.getElementById("lab-opt-content").value
      }).then(function (d) {
        lastCandidate = d.candidate.id; out("lab-opt-out", d.candidate);
      }).catch(fail("lab-opt-out"));
    } else if (name === "optimize") {
      var cases;
      try { cases = JSON.parse(document.getElementById("lab-opt-cases").value); }
      catch (e) { out("lab-opt-out", s.error + e.message); return; }
      if (!lastCandidate) { out("lab-opt-out", s.error + s.create); return; }
      api("/lab/optimize/run", { candidate_id: lastCandidate, cases: cases })
        .then(function (d) {
          out("lab-opt-out", (lang() === "en" ? d.note_en : d.note_pt) +
            "\n" + JSON.stringify(d.candidate) +
            (d.baseline ? " vs " + JSON.stringify(d.baseline) : ""));
        }).catch(fail("lab-opt-out"));
    } else if (name === "rollback") {
      api("/lab/optimize/rollback",
        { kind: document.getElementById("lab-opt-kind").value })
        .then(function (d) { out("lab-opt-out", d); }).catch(fail("lab-opt-out"));
    } else if (name === "benchmark") {
      out("lab-bench-out", s.loading);
      api("/lab/benchmarks/run", {}).then(function (d) {
        if (d.status !== "ok") {
          out("lab-bench-out", lang() === "en" ? d.message_en : d.message_pt);
          return;
        }
        out("lab-bench-out", d.results.map(function (r) {
          return r.engine + "/" + r.model + " · qualidade/quality " +
            r.quality.toFixed(2) + " · " + r.avg_latency_ms + " ms · " +
            (lang() === "en" ? r.cost.label_en : r.cost.label_pt) +
            " · energia/energy: " +
            (r.energy.joules != null ? r.energy.joules + " J"
              : (lang() === "en" ? r.energy.label_en : r.energy.label_pt));
        }).join("\n"));
      }).catch(fail("lab-bench-out"));
    } else if (name === "import-github") {
      api("/lab/skills/import",
        { github_url: document.getElementById("lab-skill-github").value })
        .then(function (d) { out("lab-skills-out", d.skill); refreshSkills(); })
        .catch(fail("lab-skills-out"));
    } else if (name === "refresh-engines") {
      refreshEngines();
    }
  }
  document.addEventListener("DOMContentLoaded", function () {
    render();
    var nav = document.querySelector('[data-view="lab"]');
    if (nav) nav.addEventListener("click", function () {
      var top = document.getElementById("top-context");
      if (top) top.textContent = t().title;
      render();
    });
  });
  document.addEventListener("myra-language", render);
})();
