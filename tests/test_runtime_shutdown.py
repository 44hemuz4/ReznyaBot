import subprocess
import sys
import unittest
from clipbot.runtime_processes import RuntimeChildren

class RuntimeShutdownTests(unittest.TestCase):
    def test_only_owned_child_is_stopped(self):
        manager=RuntimeChildren()
        cmd=[sys.executable,'-c','import time; time.sleep(60)']
        own=manager.popen(cmd)
        other=subprocess.Popen(cmd)
        try:
            manager.begin_close()
            with self.assertRaises(InterruptedError): manager.popen(cmd)
            manager.terminate()
            own.wait(timeout=5)
            self.assertIsNone(other.poll())
        finally:
            for p in (own,other):
                if p.poll() is None: p.kill()
                p.wait(timeout=5)
