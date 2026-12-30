"""Meshing from threads that come and go, as the GUI does."""
import subprocess
import sys
import threading

import pytest

from opentcad.geometry.gmsh_thread import on_gmsh_thread

SCRIPT = """
import threading
from opentcad.geometry.formats import Material
from opentcad.geometry.structure import Structure

def mesh():
    s = Structure(width_um=1.0, name="t").add_substrate("s", 1.0, Material.SI)
    sizes.append(s.to_meshfield(mesh_size_um=0.1).n_points)

sizes = []
for _ in range(8):
    t = threading.Thread(target=mesh)
    t.start()
    t.join()
mesh()
assert len(sizes) == 9 and len(set(sizes)) == 1, sizes
print("done")
"""


def test_meshing_from_many_threads_does_not_crash():
    """In its own process: the failure is a segmentation fault."""
    r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "done" in r.stdout, r.stderr[-1000:]


def _from_new_thread(fn):
    out = {}

    def call():
        try:
            out["value"] = fn()
        except Exception as exc:
            out["error"] = exc
    t = threading.Thread(target=call)
    t.start()
    t.join()
    return out


def test_main_thread_runs_directly_and_others_share_one_worker():
    where = on_gmsh_thread(threading.current_thread)
    assert where() is threading.main_thread()
    a, b = _from_new_thread(where)["value"], _from_new_thread(where)["value"]
    assert a is b and a is not threading.main_thread()
    nested = on_gmsh_thread(where)                       # must not wait for itself
    assert _from_new_thread(nested)["value"] is a


def test_errors_and_provenance_reach_the_caller():
    from opentcad.provenance import _current

    @on_gmsh_thread
    def fail():
        raise ValueError("no such layer")
    with pytest.raises(ValueError, match="no such layer"):
        raise _from_new_thread(fail)["error"]

    def recorded():
        _current.set("record")
        return on_gmsh_thread(_current.get)()
    assert _from_new_thread(recorded)["value"] == "record"
