import re, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def read(p): return (ROOT/p).read_text(encoding="utf-8")
class StableTest(unittest.TestCase):
    def test_sem_x_nem_fechar_widget(self):
        html=read("src/index.html")
        self.assertNotIn("btn-close-widget",html); self.assertNotIn("btn-widget-hide",html)
        self.assertNotIn("appWin.close",read("src/main.js"))
    def test_rust_so_toggle_oculta(self):
        lib=read("src-tauri/src/lib.rs")
        self.assertIn('"main" => { api.prevent_close(); }',lib)
        self.assertIn("Minimizar a plataforma NÃO esconde o widget",lib)
    def test_ok_volta_compacto(self):
        self.assertIn('document.body.dataset.compact = "on"',read("src/main.js"))
    def test_sem_alert_confirm_prompt_nativos(self):
        for p in (ROOT/"src").glob("*.js"):
            if p.name=="myra-modal.js": continue
            s=p.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'(?<![\w.])(window\.)?(alert|confirm|prompt)\(',s),p.name)
    def test_miniplayer_compacto_completo(self):
        html=read("src/index.html"); css=read("src/style.css"); music=read("src/music.js")
        self.assertIn("music-compact-bar",html); self.assertIn("music-volume",html)
        self.assertIn("484px",css); self.assertIn("setVolume",music)
        self.assertIn("filaIndice",music)
    def test_modelos_automaticos(self):
        from tasks import local_models
        data=local_models.detect(start_service=False)
        self.assertIn("fontes",data); self.assertIn("message",data)
        self.assertEqual(local_models.test_model("")["status"],"erro")
    def test_icone_oficial_script(self):
        s=read("scripts/gerar_icones.py")
        self.assertIn("icon.ico",s); self.assertIn("Square310x310Logo",s)
        self.assertIn("gerar_icones.py",read("scripts/atualizar_e_abrir.ps1"))
    def test_rodape_versao_sem_local_build(self):
        self.assertNotIn("LOCAL BUILD",read("src/desktop.html"))
        self.assertIn("data-myra-update-footer",read("src/desktop.html"))
if __name__=="__main__": unittest.main()
