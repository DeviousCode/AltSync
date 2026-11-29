"""Keep UI mocks in a subprocess so discovery cannot replace real app modules."""
import subprocess
import sys
import unittest
from pathlib import Path


class DashboardTests(unittest.TestCase):
    def test_offline_ui(self):
        root=Path(__file__).resolve().parent
        result=subprocess.run([sys.executable,str(root/'dashboard_smoke.py')],
                              cwd=root,capture_output=True,text=True,
                              encoding='utf-8',errors='replace',timeout=60)
        self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
        self.assertIn('PASS: dashboard regressions',result.stdout)


if __name__=='__main__':
    unittest.main()
