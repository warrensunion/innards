import subprocess
import sys
import time

import pytest

from innards.heavy import heavy_job


@pytest.mark.skipif(sys.platform != "win32", reason="the lock is a Windows mutex")
def test_second_process_waits_for_the_first(tmp_path):
    name = f"Local\\innards-test-{time.time_ns()}"
    code = f"from innards.heavy import heavy_job\nwith heavy_job({name!r}): print('in', flush=True)"
    with heavy_job(name):
        other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        assert "Waiting" in other.stdout.readline()
        assert other.poll() is None
    assert other.stdout.readline().strip() == "in"
    assert other.wait(10) == 0
