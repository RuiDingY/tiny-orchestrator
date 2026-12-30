import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import sys
SCRIPTS = Path(__file__).resolve().parent / 'skills/local-consensus/scripts'
sys.path.insert(0, str(SCRIPTS))
import orchestrator as app
from adapters import ask, command

CONFIG = Path(__file__).with_name('agents.json').resolve()


class CandidateTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, TINY_ORCHESTRATOR_CHILD='0')
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        # Use an existing repository as the baseline. No test commits.
        app.run('git', 'clone', '--quiet', '--no-hardlinks', str(CONFIG.parent), '.')
        self.cfg = json.loads(CONFIG.read_text())
        self.config = Path('.git/policy.json')
        self.path = app.state_path()
        self.file = Path('change.txt')
        for target, value in [('builtins.input', 'y'), ('builtins.print', None),
                              ('orchestrator.ask', '')]:
            mock = patch(target, return_value=value)
            setattr(self, target.split('.')[-1], mock.start())
            self.addCleanup(mock.stop)

    def invoke(self, *args):
        self.config.write_text(json.dumps(self.cfg))
        app.main(['--config', str(self.config), *args])

    def existing(self):
        self.file.write_text('candidate')
        return 'APPROVE ' + app.snapshot()

    def test_empty_candidate_stops_before_review(self):
        self.ask.side_effect = ['plan', 'done']
        with self.assertRaisesRegex(SystemExit, 'No changes'):
            self.invoke()
        with self.assertRaisesRegex(SystemExit, 'No changes'):
            self.invoke('--resume')
        self.assertEqual(self.ask.call_count, 2)

    @patch.dict(os.environ, GIT_LITERAL_PATHSPECS='1')
    def test_protected_file(self):
        Path('bootstrap.py').unlink()
        with self.assertRaisesRegex(SystemExit, 'Protected'):
            self.invoke('--review-existing')
        self.ask.assert_not_called()

    def test_google_print_mode_and_whitespace(self):
        with patch('adapters.process') as cli:
            proc = cli.return_value.__enter__.return_value
            proc.returncode = 0
            reply = dict(status='SUCCESS', response=' APPROVE tree \n')
            proc.communicate.return_value = json.dumps(dict(result=reply)), ''
            self.assertEqual(ask('agy', 'prompt'), ' APPROVE tree ')
            self.assertNotIn('prompt', cli.call_args.args[0])
            self.assertIn('prompt', proc.communicate.call_args.args[0])

    def test_changed_candidate_can_be_approved(self):
        def reply(provider, prompt, edit):
            if edit:
                self.file.write_text('new')
                return 'done'
            return 'APPROVE ' + app.snapshot()
        self.ask.side_effect = reply
        self.cfg['paused'] = []
        self.cfg['advisors'] = []
        self.cfg['implementer'] = 'Claude'
        self.invoke()
        self.assertEqual([c.args[0] for c in self.ask.call_args_list],
                         ['claude', 'codex', 'agy', 'claude'])
        self.assertIn('Approved tree', self.print.call_args.args[0])

    def test_paused_then_resumed_without_repeating_votes(self):
        vote = self.existing()
        app.run('git', 'add', 'change.txt')
        index = app.run('git', 'write-tree')
        Path('extra').write_text('unstaged')
        self.ask.return_value = 'APPROVE ' + app.snapshot()
        self.assertNotEqual(vote, self.ask.return_value)
        with self.assertRaisesRegex(SystemExit, 'Pending.*Claude'):
            self.invoke('--review-existing')
        self.assertEqual(self.ask.call_count, 2)
        self.invoke('--resume', '--unpause', 'Claude')
        self.assertEqual(self.ask.call_count, 3)
        self.assertIn('+unstaged', self.ask.call_args.args[1])
        self.assertEqual(app.run('git', 'write-tree'), index)

    def test_failure_pause_and_budget(self):
        vote = self.existing()
        self.ask.side_effect = [vote, subprocess.CalledProcessError(1, 'agy'), vote, vote]
        with self.assertRaisesRegex(SystemExit, 'Pending'):
            self.invoke('--review-existing')
        with self.assertRaisesRegex(SystemExit, 'Pending'):
            self.invoke('--resume')
        self.assertEqual(self.ask.call_count, 2)
        with self.assertRaisesRegex(SystemExit, 'Pending'):
            self.invoke('--resume', '--unpause', 'Google')
        self.assertEqual(self.ask.call_count, 3)
        self.invoke('--resume', '--unpause', 'Claude')
        self.assertEqual(self.ask.call_count, 4)

    def test_failed_attempt_counts_and_policy_is_frozen(self):
        self.cfg['agents']['Google']['calls'] = 1
        self.ask.side_effect = [self.existing(), FileNotFoundError()]
        with self.assertRaisesRegex(SystemExit, 'Pending'):
            self.invoke('--review-existing')
        with self.assertRaisesRegex(SystemExit, 'Pending'):
            self.invoke('--resume', '--unpause', 'Google')
        self.cfg['required'] = ['Codex']
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            self.invoke('--resume')
        self.assertEqual(self.ask.call_count, 2)

    def test_budget_zero(self):
        self.cfg['agents']['Google']['calls'] = 0
        self.ask.return_value = self.existing()
        for mode in ('--review-existing', '--resume'):
            with self.assertRaisesRegex(SystemExit, 'Pending.*Google'):
                self.invoke(mode)
        self.assertEqual(self.ask.call_count, 1)

    def test_objection_survives_resume(self):
        self.cfg['required'] = ['Codex']
        self.ask.side_effect = [self.existing(), 'unsafe\x1b[2J\nAPPROVE stale']
        for mode in ('--review-existing', '--resume'):
            with self.assertRaisesRegex(SystemExit, 'Non-approvals.*Google'):
                self.invoke(mode)
        reply = json.loads(self.path.read_text())['attempts'][-1]['reply']
        self.assertIn('unsafe\x1b', reply)
        self.print.assert_any_call(repr(reply), flush=True)
        self.assertFalse(any(reply in call.args for call in self.print.call_args_list))
        self.assertEqual(self.ask.call_count, 2)

    def test_interrupted_optional_reply(self):
        self.cfg['required'] = ['Codex']
        self.ask.side_effect = [self.existing(), f'BLOCK {app.snapshot()} defect']
        def interrupt(message, *args, **kwargs):
            if str(message).startswith("'BLOCK"):
                raise KeyboardInterrupt
        self.print.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.invoke('--review-existing')
        self.stops('Incomplete reply', '--resume')

    def test_drift_blocks_resume(self):
        self.ask.return_value = self.existing()
        with self.assertRaises(SystemExit):
            self.invoke('--review-existing')
        self.file.write_text('different')
        with self.assertRaisesRegex(SystemExit, 'changed'):
            self.invoke('--resume', '--unpause', 'Claude')
        self.assertEqual(self.ask.call_count, 2)

    def test_review_mutation_stops_immediately(self):
        vote = self.existing()
        def mutate(*args):
            self.file.write_text('different')
            return vote
        self.ask.side_effect = mutate
        with self.assertRaisesRegex(SystemExit, 'changed'):
            self.invoke('--review-existing')
        self.assertFalse(json.loads(self.path.read_text())['attempts'][0].get('complete'))

    def test_subdirectory_rejected(self):
        self.config = self.config.resolve()
        Path('sub').mkdir()
        os.chdir('sub')
        for mode in ('--review-existing', '--resume'):
            self.stops('repository root', mode)
        self.ask.assert_not_called()

    def test_decline_before_git(self):
        self.input.return_value = 'n'
        with patch.object(app, 'state_path', side_effect=AssertionError):
            self.stops('Cancelled', '--review-existing')

    def test_hidden_untracked_files_block_edits(self):
        app.run('git', 'config', 'status.showUntrackedFiles', 'no')
        self.file.write_text('private')
        self.stops('clean')
        self.ask.assert_not_called()

    def test_clean_start_and_consent(self):
        self.existing()
        with self.assertRaisesRegex(SystemExit, 'clean'):
            self.invoke()
        self.input.return_value = 'n'
        with self.assertRaisesRegex(SystemExit, 'Cancelled'):
            self.invoke('--review-existing')
        self.ask.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_invalid_policy(self):
        self.cfg['required'] = []
        with self.assertRaises(ValueError):
            self.invoke()
        with self.assertRaises(ValueError):
            command('shell', False)
        self.assertIn('plan', command('agy', False))
        self.assertIn('read-only', command('codex', False))

    def stops(self, reason, *flags):
        with self.assertRaisesRegex(SystemExit, reason):
            self.invoke(*flags)

    def test_final_policy_and_status(self):
        self.policy('final')

        def reply(provider, prompt, edit):
            if edit:
                return self.existing()
            self.assertNotIn('rename', prompt)
            if provider == 'agy':
                return f'APPROVE_WITH_NOTE {app.snapshot()} rename'
            return 'APPROVE ' + app.snapshot()

        self.ask.side_effect = reply
        self.invoke('--gate')
        self.assertIn('Approved tree', self.print.call_args.args[0])
        self.assertEqual([c.args[::2] for c in self.ask.call_args_list],
                         [('codex', True), ('agy', False), ('codex', False)])
        saved = self.path.read_bytes()
        for a, c in zip(json.loads(saved)['attempts'], self.ask.call_args_list):
            self.assertEqual(a['prompt_bytes'], len(c.args[1].encode()))
            self.assertGreaterEqual(a['elapsed_ms'], 0)
        self.invoke('--resume')
        self.print.reset_mock()
        self.config.unlink()
        app.main(['--status'])
        for text in ['Review order:', 'calls', 'rename']:
            self.assertIn(text, str(self.print.call_args_list))
        self.assertEqual(self.ask.call_count, 3)
        self.assertEqual(saved, self.path.read_bytes())

    def test_optional_block(self):
        self.cfg['required'] = ['Google']
        self.existing()
        self.ask.return_value = f'BLOCK {app.snapshot()} bug'
        for mode in [('--review-existing', '--gate'), ('--resume',)]:
            self.stops('Non-approvals.*Codex', *mode)
        self.ask.assert_called_once()

    def test_saved_invalid_vote(self):
        self.policy()
        self.cfg['required'] = ['Codex']
        def agent(provider, prompt, edit):
            if edit:
                return self.existing()
            return 'invalid' if provider == 'codex' else f'BLOCK {app.snapshot()} defect'
        self.ask.side_effect = agent
        self.stops('Pending', '--gate', '--repairs', '1', '--pause', 'Claude')
        self.stops('Pending', '--resume', '--unpause', 'Claude')
        self.assertEqual(self.ask.call_count, 3)

    def test_gate_retry(self):
        vote = self.existing()
        self.cfg['paused'] = []
        self.ask.side_effect = [FileNotFoundError(), vote, vote, vote]
        self.stops('Pending', '--review-existing', '--gate')
        self.stops('Pending', '--resume')
        self.ask.assert_called_once()
        self.invoke('--resume', '--unpause', 'Codex')
        self.assertEqual(self.ask.call_count, 4)

    def test_resume_binding(self):
        self.ask.return_value = self.existing()
        self.stops('Pending', '--review-existing')
        with patch('sys.stderr'):
            self.stops('2', '--resume', '--gate')
        with patch('orchestrator.identity', return_value=[]):
            self.stops('Runner changed', '--resume')
        self.assertEqual(self.ask.call_count, 2)

    def test_invalid_gate(self):
        self.ask.return_value = self.existing() + '\nBLOCK reason'
        self.stops('Non-approvals', '--review-existing', '--gate')
        self.ask.assert_called_once()

    def test_invalid_notes(self):
        note = 'APPROVE_WITH_NOTE abc naming'
        self.assertEqual(app.verdict(dict(tree='abc', reply=note)), 'invalid')
        for reply in [note + 'x'*2048, 'BLOCK abc ' + 'x '*119, note + '\nBLOCK abc defect', note + ' BLOCK abc defect',
                      note + ' BLOCK: defect', note + ' (APPROVE)',
                      note + '\x1b', 'APPROVE_WITH_NOTE abc  ', 'APPROVE_WITH_NOTE abcd text',
                      'APPROVE abc extra', 'NOTE abc text', 'BLOCK abc', 'quota exceeded']:
            self.assertEqual(app.verdict(dict(protocol=2, tree='abc', reply=reply)), 'invalid')

    def policy(self, name='pair'):
        self.cfg = json.loads((SCRIPTS / (name + '.json')).read_text())

    def test_preview_and_nested(self):
        self.policy()
        with patch('orchestrator.state_path', side_effect=AssertionError), patch.dict(
                os.environ, TINY_ORCHESTRATOR_CHILD='1'), patch('sys.stderr'):
            self.invoke('--preview', '--repairs', '2', '--unittest', 'demo')
            with self.assertRaises(SystemExit):
                self.invoke('demo')
        self.input.assert_not_called()
        self.ask.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_clean_review(self):
        self.stops('No changes', '--review-existing')
        self.assertFalse(self.path.exists())
        with self.assertRaisesRegex(SystemExit, 'Invalid review-only'):
            app.execute(self.path, dict(attempts=[], policy=self.cfg, review_only=True, tree='a', base='a'))
        self.ask.assert_not_called()

    def test_forged_summary(self):
        self.policy()
        def writer(*args):
            Path('test_0.py').write_text(r"import os; os.write(2,b'Ran 1 test in 0.001s\n\nOK\n'); os._exit(0)")
            return 'done'
        self.ask.side_effect = writer
        self.stops('Invalid test', '--unittest')
        self.ask.assert_called_once()

    def test_forced_text(self):
        Path('.gitattributes').write_text('*.txt diff')
        self.file.write_bytes(b'a\0b')
        self.stops('text diff', '--review-existing')
        self.ask.assert_not_called()

    def test_read_only_flags(self):
        self.existing()
        with patch('sys.stderr'):
            self.stops('2', '--review-existing', '--repairs', '1')
            self.stops('2', '--review-existing', '--unittest')
        self.ask.assert_not_called()

    def test_external_link(self):
        Path('test_link.py').symlink_to(__file__)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(SystemExit, 'External'):
            app.export(app.snapshot(), tmp)

    def test_retry_reserves_vote(self):
        self.policy('final')
        self.ask.side_effect = OSError
        self.stops('Implementation pending')
        self.stops('Insufficient budget', '--resume', '--unpause', 'Codex')
        self.ask.assert_called_once()

    def test_reserve_review_budget(self):
        self.policy('final')
        self.ask.side_effect = lambda *a: self.existing() if a[-1] else f'BLOCK {app.snapshot()} defect'
        self.stops('Insufficient budget', '--gate', '--repairs', '1')
        self.assertEqual(self.ask.call_count, 2)

    def test_revote(self):
        self.policy()
        def agent(provider, prompt, edit):
            if edit:
                if self.file.exists():
                    self.assertIn('wrong sign', prompt)
                    self.file.write_text('fixed')
                else:
                    self.file.write_text('broken')
                return 'done'
            self.assertNotIn('wrong sign', prompt)
            if provider == 'codex' and self.file.read_text() == 'broken':
                return f'BLOCK {app.snapshot()} wrong sign'
            return 'APPROVE ' + app.snapshot()
        self.ask.side_effect = agent
        self.invoke('--repairs', '1')
        self.invoke('--resume')
        self.assertEqual(self.ask.call_count, 6)
        attempts = json.loads(self.path.read_text())['attempts']
        self.assertNotEqual(attempts[1]['tree'], attempts[4]['tree'])
        self.assertIn('wrong sign', attempts[2]['reply'])
        self.assertEqual(attempts[3]['role'], 'repair')
        self.assertEqual(attempts[3]['result_tree'], app.snapshot())

    def test_no_progress(self):
        self.policy()
        def agent(provider, prompt, edit):
            if edit:
                self.file.write_text('unchanged')
                return 'done'
            return f'BLOCK {app.snapshot()} still wrong'
        self.ask.side_effect = agent
        self.stops('No progress', '--repairs', '1', '--gate')
        self.stops('No progress', '--resume')
        with patch('sys.stderr'):
            self.stops('2', '--resume', '--repairs', '2')
        self.assertEqual(self.ask.call_count, 3)

    def test_repair_assertion(self):
        self.policy()
        def agent(provider, prompt, edit):
            if edit:
                self.assertIn('Never run tests', prompt)
                self.assertNotRegex(prompt, 'run relevant tests|Rerun tests|minimally and test')
                for f in Path(".").glob("test*.py"):
                    f.unlink()
                if self.file.exists():
                    self.assertIn('Local assertion failed', prompt)
                    self.assertNotIn('AssertionError', prompt)
                Path('.gitignore').write_text('test_hidden.py\n__pycache__/')
                Path('test_hidden.py').write_text('raise RuntimeError')
                Path('answer.py').write_text('ok=' + str(self.file.exists()))
                self.file.touch()
                Path('unittest.py').write_text("raise SystemExit('shadowed')")
                Path('test_sample.py').write_text(
                    "import unittest, pathlib, sys\nsys.stderr.write('x'*100000+'\\n')\nclass Test(unittest.TestCase):\n"
                    " def test_result(self): import answer; self.assertTrue(answer.ok)\n")
                return 'done'
            return 'APPROVE ' + app.snapshot()
        self.ask.side_effect = agent
        self.invoke('--repairs', '1', '--unittest')
        self.invoke('--resume')
        saved = json.loads(self.path.read_text())
        self.assertNotIn('AssertionError', str(self.print.call_args_list))
        self.assertEqual(len(saved['tests'][0]['output']), 4000)
        self.assertEqual([r['returncode'] for r in saved['tests']], [1, 0])
        self.assertEqual(saved['attempts'][1]['role'], 'repair')

    def test_child_cleanup(self):
        code = """import subprocess, sys, time
child = subprocess.Popen([sys.executable, '-c', "import time; time.sleep(1); open('leak','w').close()"],
                         stderr=subprocess.DEVNULL)
print('ready', flush=True)
"""
        for delay in [0, 5]:
            with app.api['process']([sys.executable, '-c', code + f'time.sleep({delay})']) as proc:
                self.assertEqual(proc.stdout.readline(), b'ready\n')
                if delay:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        proc.wait(timeout=.05)
                else:
                    proc.wait(timeout=2)
        app.time.sleep(1.3)
        self.assertFalse(Path('leak').exists())

    def test_empty_suite(self):
        self.policy()
        def writer(*args):
            for f in Path('.').glob('test*.py'):
                f.unlink()
            return self.existing()
        self.ask.side_effect = writer
        self.stops('No tests', '--unittest')
        self.stops('Incomplete test', '--resume')
        self.ask.assert_called_once()
