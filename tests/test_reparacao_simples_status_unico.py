import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def read(r): return (ROOT/r).read_text(encoding='utf-8')
class T(unittest.TestCase):
 def test_sem_reparacao_por_divergencia(self):
  js=read('src/update-footer.js'); py=read('tasks/updater.py')
  self.assertNotIn('Corrigindo a instalação',js+py)
  self.assertNotIn('ficheiros divergem',js+py)
  self.assertNotIn('Reparação disponível',js+py)
  self.assertIn('if (!last.auto_update) return;',js)
  self.assertNotIn('myra-repair-tried',js)
  self.assertNotIn('Corrigir agora',js)
 def test_status_trabalhando_nao_duplica(self):
  js=read('src/desktop.js')
  self.assertNotIn('MYRA trabalhando — a próxima mensagem',js)
  self.assertNotIn('Na fila: executa assim que a atual terminar.',js)
  self.assertIn('placeholder="Pergunta ou pede uma tarefa..."',js)
if __name__=='__main__': unittest.main()
