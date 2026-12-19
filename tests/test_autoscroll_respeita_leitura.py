# -*- coding: utf-8 -*-
"""Foto Gabriel 2026-12-19: nao conseguia rolar a resposta enquanto
ela escrevia (cada trecho forcava scrollTop=fim). Autoscroll so se
usuario colado no fim; subir para ler nao puxa a tela e mostra o
botao de voltar ao fim."""
import json, shutil, subprocess, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "src/desktop.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/desktop-polish.css").read_text(encoding="utf-8")

class Autoscroll(unittest.TestCase):
    def test_sem_scroll_forcado_restante(self):
        self.assertNotIn('$("chat-scroll").scrollTop=$("chat-scroll").scrollHeight', JS)
        self.assertIn('if(scroll)chatIrParaFim(role==="user")', JS)  # enviar cola; assistente nao puxa
        self.assertIn("chat-back-to-bottom", JS)
        self.assertIn(".chat-back-to-bottom", CSS)
        self.assertIn(".chat-back-to-bottom[hidden]{display:none!important}", CSS)

    def test_logica_colado_subiu_botao(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node ausente")
        ini = JS.index("let chatColadoNoFim")
        fim = JS.index(chr(10), JS.index('"wheel"', ini)) + 1
        trecho = JS[ini:fim]
        harness = """
const el={scrollHeight:1000,clientHeight:400,scrollTop:600,style:{},
  _h:{},addEventListener(t,f){this._h[t]=f},
  scrollTo(o){this.scrollTop=o.top}};
let btn=null;
const view={append(b){btn=b}};
const $=id=>id==="chat-scroll"?el:id==="view-chat"?view:btn;
const document={documentElement:{lang:"pt-BR"},
  createElement(){return{hidden:false,textContent:"",setAttribute(){},
    addEventListener(t,f){this._click=f}}}};
""" + trecho + """
const out={};
// colado no fim: trecho novo acompanha
el.scrollHeight=1200; chatIrParaFim(); out.acompanha=el.scrollTop===1200;
// usuario sobe para ler: evento de scroll descola e botao aparece
el.scrollTop=300; el._h.scroll(); out.botaoAparece=btn.hidden===false;
// resposta continua escrevendo: nao puxa a tela
el.scrollHeight=1600; chatIrParaFim(); out.naoPuxa=el.scrollTop===300;
// botao volta ao fim e religa o acompanhamento
btn._click(); out.voltou=el.scrollTop===1600&&btn.hidden===true;
el.scrollHeight=1800; chatIrParaFim(); out.religou=el.scrollTop===1800;
// voltar manualmente para perto do fim religa sem botao
el.scrollTop=900; el._h.wheel(); el._h.scroll(); out.descolou=btn.hidden===false;
el.scrollTop=1350; el._h.scroll(); out.recolou=btn.hidden===true;
console.log(JSON.stringify(out));
"""
        r = subprocess.run([node, "-e", harness], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(all(out.values()), out)

if __name__ == "__main__":
    unittest.main()
