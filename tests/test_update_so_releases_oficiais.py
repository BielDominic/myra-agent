# -*- coding: utf-8 -*-
import os, tempfile, unittest
from pathlib import Path
from unittest import mock
from tasks import updater
from tasks.version import VERSION
ROOT=Path(__file__).resolve().parent.parent
class SoReleases(unittest.TestCase):
 def env(self,tmp): return mock.patch.dict(os.environ,{"MYRA_DATA_DIR":tmp,"MYRA_UPDATE_REPO":"dono/myra","MYRA_UPDATE_CHANNEL":"branch"})
 def test_main_nova_sem_release_nao_aparece(self):
  with tempfile.TemporaryDirectory() as tmp,self.env(tmp):
   urls=[]
   def fetch(url):
    urls.append(url); raise RuntimeError('404')
   info=updater.check(fetch_json=fetch,root=Path(tmp),fetch_text=lambda u:'VERSION="9.9.9"')
   self.assertEqual(info['channel'],'release'); self.assertFalse(info['update_available']); self.assertFalse(info['repair']); self.assertTrue(all('releases/latest' in u for u in urls))
 def test_mesma_release_divergencia_sem_reparacao(self):
  with tempfile.TemporaryDirectory() as tmp,self.env(tmp):
   root=Path(tmp); (root/'agent.py').write_text('divergente')
   info=updater.check(fetch_json=lambda u:{'tag_name':'v'+VERSION,'assets':[]},root=root)
   self.assertEqual(info['state'],'up_to_date'); self.assertFalse(info['update_available']); self.assertFalse(info['repair'])
 def test_release_oficial_maior_aparece(self):
  with tempfile.TemporaryDirectory() as tmp,self.env(tmp):
   info=updater.check(fetch_json=lambda u:{'tag_name':'v9.9.9','assets':[],'zipball_url':'u'} if 'releases/latest' in u else (_ for _ in ()).throw(RuntimeError('ref')),root=Path(tmp))
   self.assertTrue(info['update_available']); self.assertEqual(info['latest']['kind'],'release')
 def test_footer_sem_main_ou_reparacao(self):
  js=(ROOT/'src/update-footer.js').read_text(encoding='utf-8'); py=(ROOT/'tasks/updater.py').read_text(encoding='utf-8')
  self.assertIn('releases/latest',js); self.assertNotIn('raw.githubusercontent.com/BielDominic/myra-agent/main',js)
  self.assertNotIn('repairTriedKey',js); self.assertNotIn('branch_info',py)
if __name__=='__main__': unittest.main()
