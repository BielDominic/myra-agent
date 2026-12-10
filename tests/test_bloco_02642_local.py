import pathlib
import unittest


class TestWelcomePersistenciaReinicio(unittest.TestCase):
    def test_aceite_persiste_entre_processos_e_changelog_visivel(self):
        import subprocess, sys, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            env = {**__import__('os').environ, 'MYRA_DATA_DIR': tmp}
            code_accept = (
                "from tasks import terms;"
                "consents={c['id']: True for c in terms.CONSENTS if c['required']};"
                "print(terms.accept_terms(terms.TERMS_VERSION, consents))"
            )
            r1 = subprocess.run([sys.executable, '-c', code_accept],
                                capture_output=True, text=True, env=env)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertTrue((pathlib.Path(tmp) / 'consent.json').exists())
            # Processo novo = reiniciar a app: nao mostra de novo.
            code_check = (
                "from tasks import terms;"
                "w=terms.welcome_popup();"
                "print(w['mostrar'], w['needs_acceptance'],"
                " len(w['release']['novidades']))"
            )
            r2 = subprocess.run([sys.executable, '-c', code_check],
                                capture_output=True, text=True, env=env)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            mostrar, precisa, n = r2.stdout.split()
            self.assertEqual((mostrar, precisa), ('False', 'False'))
            self.assertGreaterEqual(int(n), 4)
