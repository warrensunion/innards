"""The benchmark never scores a clip or evidence that older code made."""

import importlib
import json
import sys

import pytest

import score
from innards import version
from innards.evidence import Evidence
from innards.version import CodeChanged, code_of


@pytest.fixture
def package(tmp_path, monkeypatch):
    """A tiny package where stage.py uses helper.py, and nothing uses other.py."""
    folder = tmp_path / "toy"
    folder.mkdir()
    (folder / "__init__.py").write_text("")
    (folder / "helper.py").write_text("SIZE = 1\n")
    (folder / "other.py").write_text("SIZE = 1\n")
    (folder / "stage.py").write_text("import json\nfrom .helper import SIZE\n\ndef make():\n    return SIZE\n")
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.setattr(version, "STARTED", float("inf"))  # as if this program started after every edit below
    importlib.invalidate_caches()
    yield folder, importlib.import_module("toy.stage").make
    for name in [n for n in sys.modules if n.split(".")[0] == "toy"]:
        del sys.modules[name]


@pytest.mark.parametrize("changed, matters", [("stage.py", True), ("helper.py", True), ("other.py", False)])
def test_code_of_changes_with_the_code_a_stage_uses(package, changed, matters):
    folder, make = package
    before = code_of(make)
    assert code_of(make) == before
    with (folder / changed).open("a") as f:
        f.write("# changed\n")
    assert (code_of(make) != before) == matters


def test_code_of_follows_modules_imported_by_name(package):
    folder, make = package
    (folder / "stage.py").write_text("from . import helper\n\ndef make():\n    return helper.SIZE\n")
    before = code_of(make)
    (folder / "helper.py").write_text("SIZE = 2\n")
    assert code_of(make) != before


def test_code_edited_while_the_program_runs_is_refused(package, monkeypatch):
    """The program still runs what it loaded, so the file's new fingerprint would be put on old code's work."""
    folder, make = package
    code_of(make)
    monkeypatch.setattr(version, "STARTED", (folder / "helper.py").stat().st_mtime - 1)
    with pytest.raises(CodeChanged, match="Start it again"):
        code_of(make)


def test_the_list_of_stages_is_not_followed():
    """It imports every stage, so following it would refilm every clip whenever any stage changes."""
    from innards.pipeline import observe

    assert "innards.simple.weigh" not in version.modules_of(observe, score.stages.track)
    assert {"innards.pipeline", "innards.simple.track"} <= version.modules_of(observe, score.stages.track).keys()


def test_line_endings_do_not_count_as_a_change(package):
    folder, make = package
    before = code_of(make)
    stage = folder / "stage.py"
    stage.write_bytes(stage.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    unix = code_of(make)
    stage.write_bytes(stage.read_bytes().replace(b"\r\n", b"\n"))
    assert code_of(make) == unix == before


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """A benchmark whose generator only writes the answer, and counts how often it was asked to."""
    monkeypatch.setattr(score, "BENCH", tmp_path)
    monkeypatch.setattr(score, "code_of", lambda *functions: bench.code)
    bench.code, bench.filmed, bench.dies = "first", [], False

    def make_clip(m, folder, **_):
        folder.mkdir(parents=True, exist_ok=True)
        bench.filmed.append(folder)
        (folder / "truth.json").write_text(json.dumps({"mechanism": m.to_json(), "recording": {"noise_db": 0}}))
        if bench.dies:
            raise KeyboardInterrupt

    monkeypatch.setattr(score.stages, "make_clip", make_clip)
    return bench


def test_a_clip_is_filmed_once(bench):
    assert score.film(5) == score.film(5)
    assert len(bench.filmed) == 1


def test_a_new_generator_never_gets_the_old_ones_clips(bench):
    old = score.film(5)
    bench.code = "second"
    assert score.film(5) != old
    assert len(bench.filmed) == 2
    assert (old / "truth.json").exists()  # and nothing is thrown away


def test_a_clip_cut_off_while_filming_is_filmed_again(bench):
    bench.dies = True
    with pytest.raises(KeyboardInterrupt):
        score.film(5)
    assert not list(score.BENCH.glob("*/00005"))
    bench.dies = False
    score.film(5)
    assert len(bench.filmed) == 2


def test_two_programs_filming_the_same_clip_do_not_mix_their_files(bench, monkeypatch):
    alone = score.stages.make_clip

    def beaten(m, folder, **kwargs):
        first = folder.parent / "00005"
        first.mkdir(parents=True)
        (first / "truth.json").write_text("from the program that finished first")
        alone(m, folder, **kwargs)

    monkeypatch.setattr(score.stages, "make_clip", beaten)
    folder = score.film(5)
    assert (folder / "truth.json").read_text() == "from the program that finished first"
    assert [f.name for f in folder.parent.iterdir()] == ["00005"]  # and the second copy is thrown away


def test_the_benchmark_edited_while_it_runs_is_refused(bench, monkeypatch):
    monkeypatch.setattr(version, "STARTED", 0)
    with pytest.raises(CodeChanged, match="score.py"):
        score.film(5)


def test_the_seed_names_the_folder(bench):
    assert score.film(5).name == "00005"  # the clip's name is part of the answers that speed.py compares


def test_changed_video_or_sound_code_measures_again(bench, monkeypatch):
    seen = []
    monkeypatch.setattr(score.Clip, "open", staticmethod(lambda folder: folder))
    monkeypatch.setattr(score, "observe", lambda clip: seen.append(clip) or Evidence(clip.name, "crank_steady"))
    folder = score.film(5)
    assert score.measured(folder) == score.measured(folder)
    assert len(seen) == 1
    score.measured(folder, fresh=True)
    assert len(seen) == 2
    bench.code = "second"
    score.measured(folder)
    assert len(seen) == 3
