import contextlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from bench import ordinary_composed_memory as bench


class ComposedBenchmarkTests(unittest.TestCase):
    def test_failure_is_graded_before_recovery_with_lock_held(self):
        state={'locked':False,'dark':True,'pid':11}
        @contextlib.contextmanager
        def acquire():
            state['locked']=True
            try:yield
            finally:state['locked']=False
        def read():
            self.assertTrue(state['locked'])
            return state['dark']
        def restore(value):
            self.assertTrue(state['locked']);state['dark']=value
        def focus(pid):
            self.assertTrue(state['locked']);state['pid']=pid
        def model(*args,**kwargs):
            state['dark']=False;state['pid']=22
            return 0  # A model's completion claim cannot override failed checks.
        with tempfile.TemporaryDirectory() as directory, patch.object(bench,'acquire',acquire), \
             patch.object(bench,'read_dark',side_effect=read),patch.object(bench,'set_dark',side_effect=restore), \
             patch.object(bench,'frontmost_application',side_effect=lambda:Mock(processIdentifier=lambda:state['pid'])), \
             patch.object(bench,'activate_pid',side_effect=focus),patch.object(bench.cli,'do_task',side_effect=model):
            row=bench.trial({'compute_model':'fixture'},Path(directory))
        self.assertFalse(row['passed']);self.assertFalse(row['final_appearance_restored'])
        self.assertFalse(row['final_focus_restored']);self.assertEqual(state,{'locked':False,'dark':True,'pid':11})

    def test_exception_recovers_desktop_before_releasing_lock(self):
        state={'dark':True,'locked':False}
        @contextlib.contextmanager
        def acquire():
            state['locked']=True
            try:yield
            finally:state['locked']=False
        def model(*args,**kwargs):
            state['dark']=False;raise RuntimeError('interrupted')
        def restore(value):
            self.assertTrue(state['locked']);state['dark']=value
        with tempfile.TemporaryDirectory() as directory,patch.object(bench,'acquire',acquire), \
             patch.object(bench,'read_dark',side_effect=lambda:state['dark']),patch.object(bench,'set_dark',side_effect=restore), \
             patch.object(bench,'frontmost_application',return_value=Mock(processIdentifier=lambda:11)), \
             patch.object(bench.cli,'do_task',side_effect=model):
            with self.assertRaisesRegex(RuntimeError,'interrupted'):
                bench.trial({'compute_model':'fixture'},Path(directory))
        self.assertEqual(state,{'dark':True,'locked':False})

    def test_runtime_admission_failure_never_observes_or_restores_desktop(self):
        remote=Mock();remote.call.return_value={'models':[{'id':bench.MODELS[0]}]}
        @contextlib.contextmanager
        def unavailable(*args):
            raise RuntimeError('busy')
            yield
        remote.model=unavailable
        with tempfile.TemporaryDirectory() as directory,patch('sys.argv',['probe','--output',str(Path(directory)/'out')]), \
             patch.object(bench,'Remote',return_value=remote),patch.object(bench,'read_dark') as read, \
             patch.object(bench,'set_dark') as restore,patch.object(bench,'frontmost_application') as front, \
             patch.object(bench,'activate_pid') as focus:
            with self.assertRaisesRegex(RuntimeError,'busy'):bench.main()
            for operation in (read,restore,front,focus):operation.assert_not_called()
