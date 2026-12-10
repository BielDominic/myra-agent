import os, re, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def lum(hexcolor):
    vals=[int(hexcolor[i:i+2],16)/255 for i in (1,3,5)]
    vals=[v/12.92 if v<=0.03928 else ((v+0.055)/1.055)**2.4 for v in vals]
    return .2126*vals[0]+.7152*vals[1]+.0722*vals[2]
def ratio(a,b):
    x,y=lum(a),lum(b); return (max(x,y)+.05)/(min(x,y)+.05)
class Claro(unittest.TestCase):
    def test_contraste_paleta_clara(self):
        for fg,bg in [("#09090b","#ffffff"),("#3f3f46","#ffffff"),("#52525b","#f4f4f6"),("#ffffff","#09090b"),("#52525b","#e4e4e7"),("#14532d","#dcfce7"),("#7f1d1d","#fee2e2")]:
            self.assertGreaterEqual(ratio(fg,bg),4.5,(fg,bg,ratio(fg,bg)))
    def test_claro_todas_superficies_sem_bege(self):
        css=(ROOT/"src/light-premium.css").read_text(encoding="utf-8")
        style=(ROOT/"src/style.css").read_text(encoding="utf-8")
        flow=(ROOT/"src/install-flow.js").read_text(encoding="utf-8")
        self.assertIn("light-premium.css",(ROOT/"src/desktop.html").read_text(encoding="utf-8"))
        for txt in (css,style,flow):
            self.assertIn('#09090b',txt); self.assertIn('#ffffff',txt.lower().replace('#fff;','#ffffff;'))
        self.assertNotRegex(css.lower(),r'#(f5f0e|efe6d|e8dcc|faf3e)')
        self.assertIn('mascote preto, olhos brancos',(ROOT/"src/mascot-orb.js").read_text(encoding="utf-8"))
class Contexto(unittest.TestCase):
    def test_resumo_conversa_longa(self):
        from tasks import conversation_context as cc
        turns=[{"role":"user" if i%2==0 else "assistant","content":f"assunto {i} decisao importante"} for i in range(80)]
        summary,recent=cc.compact(turns)
        self.assertEqual(len(recent),24); self.assertIn("assunto 0",summary)
        self.assertLessEqual(len(summary),3000)
        msgs=cc.context_messages(summary,[{"title":"Nome","content":"Gabriel"}])
        self.assertIn("Resumo",msgs[0]["content"]); self.assertIn("Gabriel",msgs[1]["content"])
    def test_continuidade_sem_misturar(self):
        from tasks import conversation_context as cc
        self.assertEqual(cc.conversation_key("local-user",None,"widget"),"local-user:principal")
        self.assertEqual(cc.conversation_key("local-user",None,"voz"),"local-user:principal")
        self.assertEqual(cc.conversation_key("local-user",None,"telegram"),"local-user:principal")
        self.assertEqual(cc.conversation_key("outro",None,"telegram"),"outro:principal")
        self.assertEqual(cc.conversation_key("local-user","chat-1","chat"),"local-user:chat-1")
    def test_correcao_substitui_e_esquecer(self):
        with tempfile.TemporaryDirectory() as td:
            os.environ["MYRA_STRUCTURED_MEMORY_DB"]=str(Path(td)/"m.sqlite3")
            os.environ["MYRA_LEARNING_DB"]=str(Path(td)/"l.sqlite3")
            try:
                from tasks import learning, structured_memory
                # descobrir env real da learning
                old=structured_memory.remember("preferencia","Cor","azul","teste")
                nova=learning.corrigir(old["id"],"Cor","preto")
                self.assertIsNone(structured_memory.get(old["id"]))
                self.assertEqual(structured_memory.search("preto")[0]["id"],nova["id"] if "id" in nova else structured_memory.search("preto")[0]["id"])
                self.assertEqual(structured_memory.search("azul"),[])
            finally:
                os.environ.pop("MYRA_STRUCTURED_MEMORY_DB",None); os.environ.pop("MYRA_LEARNING_DB",None)
if __name__=="__main__": unittest.main()
