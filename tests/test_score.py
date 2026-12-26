"""The benchmark never scores a clip or evidence that older code made."""

import contextlib
import importlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import replicore
import score
import speed
from replicore import version
from replicore.evidence import Evidence
from replicore.inference import infer
from replicore.measure import observe
from replicore.posterior import Hypothesis, Posterior
from replicore.simple.generate import one_mesh
from replicore.version import CodeChanged, code_of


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
    monkeypatch.setattr(replicore, "STARTED", float("inf"))  # as if this program started after every edit below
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


def test_code_of_tells_two_functions_in_one_file_apart(package):
    folder, make = package
    (folder / "stage.py").write_text("def make():\n    return 1\n\ndef remake():\n    return 2\n")
    stage = importlib.reload(sys.modules["toy.stage"])
    assert code_of(stage.make) != code_of(stage.remake)


def test_the_start_is_noted_before_any_stage_loads():
    """An edit made while the program is still loading has to count too."""
    code = "import replicore, sys; assert replicore.STARTED; print([m for m in sys.modules if m.startswith('replicore.')])"
    here = Path(replicore.__file__).parents[1]
    done = subprocess.run([sys.executable, "-c", code], cwd=here, capture_output=True, text=True)
    assert done.stdout.strip() == "[]", done.stderr


def test_code_edited_while_the_program_runs_is_refused(package, monkeypatch):
    """The program still runs what it loaded, so the file's new fingerprint would be put on old code's work."""
    folder, make = package
    code_of(make)
    monkeypatch.setattr(replicore, "STARTED", (folder / "helper.py").stat().st_mtime - 1)
    with pytest.raises(CodeChanged, match="Start it again"):
        code_of(make)


def test_the_list_of_stages_is_not_followed():
    """It imports every stage, so following it would refilm every clip whenever any stage changes."""
    assert "replicore.simple.weigh" not in version.modules_of(observe, score.stages.track)
    assert {"replicore.measure", "replicore.simple.track"} <= version.modules_of(observe, score.stages.track).keys()


def test_what_a_run_writes_can_change_without_measuring_every_clip_again():
    """Nor may a change to how the odds are kept, except that the simple dynamics share a file with a stage that uses them."""
    assert not {"replicore.pipeline", "replicore.inference", "replicore.posterior"} & version.modules_of(observe, score.stages.track, score.stages.listen).keys()
    assert "replicore.pipeline" not in version.modules_of(observe, infer, *(f for f in vars(score.stages).values() if callable(f)))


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
    monkeypatch.setattr(score, "code_of", lambda *functions: bench.asked.append(functions) or bench.code)
    bench.code, bench.filmed, bench.dies, bench.asked = "first", [], False, []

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
    monkeypatch.setattr(replicore, "STARTED", 0)
    with pytest.raises(CodeChanged, match="score.py"):
        score.film(5)


def test_a_clips_label_covers_everything_that_shapes_it(bench, monkeypatch):
    folder = score.film(5)
    assert set(bench.asked[-1]) == {score.stages.make_clip, score.stages.synthesize, score.one_mesh, score.two_mesh}
    monkeypatch.setattr(score, "ROUND", score.ROUND[:-1])
    assert score.film(5) != folder


def test_the_evidences_label_covers_everything_that_measures(bench, monkeypatch):
    monkeypatch.setattr(score.Clip, "open", staticmethod(lambda folder: folder))
    monkeypatch.setattr(score, "observe", lambda clip: Evidence(clip.name, "crank_steady"))
    score.measured(score.film(5))
    wanted = (score.observe, score.stages.track, score.stages.listen, score.stages.measure_dynamics)
    assert set(bench.asked[-1]) == set(wanted)


def test_evidence_cut_off_while_saving_is_measured_again(bench, monkeypatch):
    class Dies(Evidence):
        def save(self, path):
            path.write_text("{")
            raise KeyboardInterrupt

    monkeypatch.setattr(score.Clip, "open", staticmethod(lambda folder: folder))
    monkeypatch.setattr(score, "observe", lambda clip: Dies(clip.name, "crank_steady"))
    folder = score.film(5)
    with pytest.raises(KeyboardInterrupt):
        score.measured(folder)
    monkeypatch.setattr(score, "observe", lambda clip: Evidence(clip.name, "crank_steady"))
    assert score.measured(folder).clip == "00005"


def test_a_busy_file_is_waited_for(tmp_path, monkeypatch):
    """Windows refuses to replace a file that another program is reading."""
    (tmp_path / "new").write_text("new")
    (tmp_path / "old").write_text("old")
    reader = (tmp_path / "old").open()
    monkeypatch.setattr(score.time, "sleep", lambda _: reader.close())
    score._put(tmp_path / "new", tmp_path / "old")
    assert (tmp_path / "old").read_text() == "new"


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


@pytest.mark.parametrize(
    "teeth, none, right, exact, claim, answer",
    [
        ((22, 66), 0.1, True, False, 0.6, (20, 60)),
        ((20, 60), 0.1, True, True, 0.6, (20, 60)),
        ((45, 15), 0.1, False, False, 0.6, (20, 60)),
        ((20, 60), 0.65, False, False, 0.65, None),
    ],
)
def test_the_true_train_has_to_be_in_the_likeliest_answer(tmp_path, monkeypatch, teeth, none, right, exact, claim, answer):
    """Four trains that can't be told apart beat a likelier one on its own, and "none of these" is an answer too."""
    true = one_mesh(*teeth)
    (tmp_path / "truth.json").write_text(json.dumps({"mechanism": true.to_json(), "recording": {"noise_db": -20}}))
    together = [Hypothesis(one_mesh(20 + k, 60 + 3 * k), 0.15, 1) for k in range(4)]
    monkeypatch.setattr(score, "film", lambda seed: tmp_path)
    monkeypatch.setattr(score, "measured", lambda folder, fresh: None)
    monkeypatch.setattr(score, "infer", lambda evidence: Posterior((Hypothesis(one_mesh(45, 15), 0.3, 0), *together), none))
    row = score.score((5, False))
    assert (row["group_right"], row["exact"], row["group_probability"]) == (right, exact, pytest.approx(claim))
    assert (row["group_size"], row["answer"]) == ((4, ((*answer, "external"),)) if answer else (0, ()))


def test_code_of_counts_the_package_a_stage_sits_in(package):
    """Python runs it before the stage, so it can change what the stage does. The stage never names it."""
    folder, make = package
    before = code_of(make)
    (folder / "__init__.py").write_text("SIZE = 2\n")
    assert code_of(make) != before


def test_code_of_counts_every_package_above_a_stage(package):
    folder, _ = package
    (folder / "deep").mkdir()
    (folder / "deep" / "__init__.py").write_text("")
    (folder / "deep" / "stage.py").write_text("def make():\n    return 1\n")
    importlib.invalidate_caches()
    make = importlib.import_module("toy.deep.stage").make
    before = code_of(make)
    (folder / "__init__.py").write_text("SIZE = 2\n")
    assert code_of(make) != before


def test_code_of_changes_when_an_installed_package_is_upgraded(package, monkeypatch):
    _, make = package
    before = code_of(make)
    monkeypatch.setitem(version.VERSIONS, "opencv-python-headless", "99.0")
    assert code_of(make) != before


def test_an_upgrade_while_the_program_runs_does_not_change_its_label(package, monkeypatch):
    """The program still runs the version it loaded, and every worktree shares one set of packages."""
    _, make = package
    before = code_of(make)
    monkeypatch.setattr(version, "installed", lambda name: "99.0")
    assert code_of(make) == before


def test_every_package_a_stage_can_use_is_counted():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert {re.match(r"[\w-]+", d)[0] for d in project["dependencies"]} == set(version.INSTALLED)


def timed(answer="a", cpu=1.0):
    return {"answer": answer, "took": {name: (2 * cpu, cpu) for name in speed.STAGES}}


def test_a_speed_check_without_clips_in_common_fails():
    """It used to print nan and pass, having compared nothing."""
    _, wrong = speed.against({"1": timed()}, {"2": timed()})
    assert "no clips in common" in wrong


def test_a_speed_check_fails_when_an_answer_changes_or_went_unchecked():
    assert not speed.against({"1": timed()}, {"1": timed(cpu=2.0)})[1]
    assert "['1']" in speed.against({"1": timed("b")}, {"1": timed("a")})[1]
    assert "['2']" in speed.against({"1": timed(), "2": timed()}, {"1": timed()})[1]
    assert "['2']" in speed.against({"1": timed()}, {"1": timed(), "2": timed("b")})[1]  # saved with more clips


def test_a_speed_check_reports_the_slow_clips_too():
    """The target names both. Here a typical clip takes half the time, and the slow one takes just as long."""
    before = {str(i): timed(cpu=4.0) for i in range(20)}
    after = {k: timed(cpu=4.0 if int(k) > 17 else 2.0) for k in before}
    said, _ = speed.against(after, before)
    assert "p50 0.50" in said and "p95 1.00" in said


def test_the_speed_command_fails_when_an_answer_changed_even_if_it_saves_over_the_old_run(tmp_path, monkeypatch):
    saved = tmp_path / "run.json"
    monkeypatch.setattr(speed, "film", lambda seed, make_clip: seed)
    monkeypatch.setattr(speed.Clip, "open", lambda folder: folder)
    monkeypatch.setattr(speed, "heavy_job", contextlib.nullcontext)

    def run(answer: str, *args: str):
        monkeypatch.setattr(speed, "run_once", lambda clip: timed(answer))
        monkeypatch.setattr(sys, "argv", ["speed.py", "--clips", "2", *args])
        speed.main()

    run("a", "--save", str(saved))
    with pytest.raises(SystemExit) as end:
        run("a", "--compare", str(saved))
    assert end.value.code == 0
    with pytest.raises(SystemExit) as end:
        run("b", "--save", str(saved), "--compare", str(saved))
    assert "changed" in end.value.code
