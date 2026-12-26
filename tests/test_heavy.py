import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from replicore import heavy
from replicore.heavy import heavy_job

HERE = {**os.environ, "PYTHONPATH": str(Path(heavy.__file__).parents[1])}  # or another copy of RepliCore would be tested
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the lock is a Windows mutex")


def test_second_process_waits_for_the_first(tmp_path):
    name = f"Local\\replicore-test-{time.time_ns()}"
    code = f"from replicore.heavy import heavy_job\nwith heavy_job({name!r}): print('in', flush=True)"
    with heavy_job(name):
        other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=HERE)
        assert "Waiting" in other.stdout.readline()
        assert other.poll() is None
    assert other.stdout.readline().strip() == "in"
    assert other.wait(10) == 0


def test_whoever_waits_first_goes_first():
    """Other projects wait once, for as long as it takes. A job that waited a second at a time went back to the end of the
    line every time, so it never got a turn while they had work."""
    name = f"Local\\replicore-test-{time.time_ns()}"
    ours = f"""import time
from replicore.heavy import heavy_job
with heavy_job({name!r}): print(time.monotonic(), flush=True); time.sleep(0.2)"""
    theirs = f"""import ctypes, time
from ctypes import wintypes
k = ctypes.WinDLL("kernel32")
k.CreateMutexW.restype, k.WaitForSingleObject.argtypes = wintypes.HANDLE, (wintypes.HANDLE, wintypes.DWORD)
lock = k.CreateMutexW(None, False, {name!r})
print("Waiting", flush=True)
k.WaitForSingleObject(lock, 0xFFFFFFFF); print(time.monotonic(), flush=True); time.sleep(0.2)"""
    with heavy_job(name):
        waiting = []
        for code in (ours, theirs):
            waiting.append(subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=HERE))
            assert "Waiting" in waiting[-1].stdout.readline()
        time.sleep(2.5)
    first, second = (float(w.stdout.readline()) for w in waiting)
    assert first < second
    assert [w.wait(10) for w in waiting] == [0, 0]


def test_ctrl_c_ends_the_wait():
    name = f"Local\\replicore-test-{time.time_ns()}"
    code = f"""import signal, threading
from replicore.heavy import heavy_job
threading.Timer(0.5, signal.raise_signal, [signal.SIGINT]).start()
try:
    with heavy_job({name!r}): print("in")
except KeyboardInterrupt: print("stopped")"""
    with heavy_job(name):
        other = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=HERE, timeout=60)
    assert other.stdout.split()[-1] == "stopped"
