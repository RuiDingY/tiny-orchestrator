import os
import py_compile
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class InstallTests(unittest.TestCase):
    def test_offline_hosts(self):
        src = Path(__file__).resolve().parent
        for host in 'codex claude gemini agy'.split():
            folder = {'codex': 'custom', 'claude': '.claude'}.get(host, '.gemini')
            with tempfile.TemporaryDirectory() as home:
                self.check_host(src, host, folder, home)

    def check_host(self, src, host, folder, home):
        env = dict(os.environ, HOME=home, CODEX_HOME=home + '/custom')
        def run(*args, **kw):
            return subprocess.run(args, cwd=home, env=env, capture_output=True, **kw)
        cmd = ['sh', src / 'install-skill.sh', host]
        if host == 'codex':
            env['CODEX_HOME'] = 'relative'
            self.assertTrue(run(*cmd).returncode)
            env['CODEX_HOME'] = home + '/custom'
        run(*cmd, check=True)
        pkg = Path(home, folder, 'skills/local-consensus')
        if host == 'codex':
            self.assertTrue((pkg / 'agents/openai.yaml').is_file())
        scripts = pkg / 'scripts'
        (scripts / 'adapters').mkdir()
        (scripts / 'adapters/__init__.py').write_text('raise RuntimeError')
        mod = scripts / 'git_ops.py'
        source = mod.read_bytes()
        mod.write_text('raise RuntimeError')
        py_compile.compile(str(mod), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        mod.write_bytes(source)
        for name in ['pair', 'trio', 'codex-agy', 'final']:
            run(sys.executable, '-EsB', scripts / 'orchestrator.py', '--config',
                scripts / (name + '.json'), '--preview', '--review-existing', check=True)
        doc = pkg / 'SKILL.md'
        self.assertEqual(doc.read_bytes(), (src / 'skills/local-consensus/SKILL.md').read_bytes())
        doc.write_text('keep')
        self.assertTrue(run(*cmd).returncode)
        self.assertEqual(doc.read_text(), 'keep')
