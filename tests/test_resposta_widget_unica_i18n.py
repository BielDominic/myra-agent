import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text(encoding='utf-8')
class RespostaUnicaTest(unittest.TestCase):
    def test_x_discreto_volta_compacto_sem_ocultar(self):
        html,main=read('src/index.html'),read('src/main.js')
        self.assertEqual(html.count('class="btn-close"'),2)
        self.assertIn('onclick="resetWidget()"',html)
        self.assertIn('document.body.dataset.compact = "on"',main)
        self.assertNotIn('set_widget_visible',main.split('async function resetWidget')[1].split('async function cancelTask')[0])
    def test_render_idempotente_e_sugestoes_uma_vez(self):
        main,sug=read('src/main.js'),read('src/reply-suggestions.js')
        self.assertIn('estado.assinatura === assinatura',main)
        self.assertIn('b.trim() !== arr[i - 1].trim()',main)
        self.assertIn('container.dataset.sig === assinatura',sug)
        self.assertIn('reply-free-pill',sug)
    def test_i18n_deterministico_pt_en(self):
        main,i18n=read('src/main.js'),read('src/i18n.js')
        for txt in ['"Myra\'s reply"','"Resposta da Myra"','en ? "Copy" : "Copiar"','en ? "Repeat" : "Repetir"','en ? "Done" : "Concluído"','en ? "Close reply" : "Fechar resposta"']:
            self.assertIn(txt,main)
        self.assertIn('.view-done, .view-error, .reply-suggestions',i18n)
        self.assertIn('lang: idiomaResposta()',main)
    def test_altura_e_largura_expandida(self):
        main,css=read('src/main.js'),read('src/widget-design.css')
        self.assertIn('[540, alturaResposta()]',main)
        self.assertIn('sugestoes.scrollHeight',main)
        self.assertIn('.island.done',css)
    def test_logo_sidebar_unica_claro_escuro(self):
        html,css,logo=read('src/desktop.html'),read('src/desktop-fixes.css'),read('src/brand-logo.js')
        self.assertEqual(html.count('class="brand-mark"'),1)
        self.assertIn('body[data-theme="light"] .sidebar .brand .brand-mark img{filter:invert(1)}',css)
        self.assertIn('aplicar(document); // sidebar',logo)
if __name__=='__main__': unittest.main()

class AutomacaoSemConversaTest(unittest.TestCase):
    def test_conversa_fora_atividade_historico(self):
        ex,desk,main=read('tasks/execution.py'),read('src/desktop.js'),read('src/main.js')
        self.assertIn('if not t.get("conversa")',ex)
        self.assertIn('registo.get("conversa")',ex)
        self.assertIn('state=s.conversa?"idle"',desk)
        self.assertIn('items.filter(x=>!x.conversa)',desk)
        self.assertIn('if (status.conversa) return',main)
    def test_rotulos_automacao_pt(self):
        desk=read('src/desktop.js')
        for txt in ['Concluída','Em execução','Pausada','Cancelada']:
            self.assertIn(txt,desk)
