import contextlib
import io
import unittest
from unittest.mock import patch
from skycom import tools, cli


class PackagedToolsTests(unittest.TestCase):
    def test_help_does_not_require_optional_dependencies(self):
        output=io.StringIO()
        with patch.object(tools,'missing',return_value=['pypdf']),contextlib.redirect_stdout(output):
            self.assertEqual(tools.main(['pdffill','--help']),0)
        self.assertIn('AcroForm',output.getvalue())

    def test_missing_dependencies_are_actionable_and_do_not_run(self):
        output=io.StringIO()
        with patch.object(tools,'missing',return_value=['pypdf']),patch.object(tools.runpy,'run_module') as run,contextlib.redirect_stderr(output):
            self.assertEqual(tools.main(['pdffill','fields','example.pdf']),2)
        run.assert_not_called()
        self.assertIn('skycom[pdf]',output.getvalue())

    def test_unknown_tool_is_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tools.main(['invented']),2)

    def test_explicit_packaged_tool_resolves_through_current_python(self):
        r=cli.execute_command('skycom tool pdffill --help')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('AcroForm',r.stdout)
        self.assertEqual(r.args[:3],[cli.sys.executable,'-m','skycom.tools'])
