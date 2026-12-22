import socket
import tempfile
import threading
import unittest
from pathlib import Path
from skycom.cmux_connection import diagnose


class CmuxConnectionTests(unittest.TestCase):
    def test_real_socket_rejection_is_not_lost_as_broken_pipe(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            path=str(Path(directory)/'s')
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(path)
                server.listen(1)
                def reject():
                    client,_=server.accept()
                    with client:
                        client.sendall(b'ERROR: Access denied -- only processes started inside cmux can connect\n')
                worker=threading.Thread(target=reject)
                worker.start()
                result=diagnose(path)
                worker.join(2)
                self.assertEqual(result['kind'],'ancestry_restricted')

    def test_missing_socket_creates_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            result=diagnose(str(Path(directory)/'absent'))
            self.assertEqual(result['kind'],'missing_socket')
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_no_cmux_is_optional(self):
        self.assertEqual(diagnose(None)['kind'],'unknown')
