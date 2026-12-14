"""Tester för automatisk incheckning av matchloggar till loggrepet.

Testerna kör mot ett lokalt bare-repo (file://-remote), så ingen
nätverkstrafik eller riktig GitHub-token behövs.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from meier import logrepo
from meier.logrepo import LogRepo


def _git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    )


@pytest.fixture
def log_repo(tmp_path: Path):
    """Ett bare-repo som remote och en klon av det – som loggrepet."""
    remote = tmp_path / "remote.git"
    _git("init", "--bare", "-q", str(remote))
    work = tmp_path / "work"
    _git("clone", "-q", str(remote), str(work))
    _git("config", "user.name", "Test", cwd=work)
    _git("config", "user.email", "test@example.com", cwd=work)
    (work / "README.md").write_text("loggrepo\n", encoding="utf-8")
    _git("add", "README.md", cwd=work)
    _git("commit", "-q", "-m", "init", cwd=work)
    _git("push", "-q", "origin", "HEAD", cwd=work)

    token = tmp_path / "token"
    token.write_text("dummy-token\n", encoding="utf-8")
    return LogRepo(directory=work, token_path=token), remote, work


def test_series_filename_is_a_bare_timestamp_in_utc():
    """Filnamnet bär tiden i UTC, oavsett containerns tidszon.

    En stämpel utan zon gick att läsa som lokal tid, och då blev etiketten i
    gränssnittet två timmar fel. Namnet ska alltid vara UTC, då går det att
    räkna om till användarens tid.
    """
    name = logrepo.series_filename(datetime(2026, 11, 12, 1, 48, 13))
    assert name == "2026-11-12-014813.jsonl"

    # Samma ögonblick, angivet i en annan zon, ska ge samma namn.
    stockholm = timezone(timedelta(hours=1))
    name_local = logrepo.series_filename(
        datetime(2026, 11, 12, 2, 48, 13, tzinfo=stockholm)
    )
    assert name_local == name


def test_series_time_is_utc_aware():
    """Tiden ur namnet ska bära UTC, inte vara naiv."""
    when = logrepo.parse_series_time("2026-11-12-014813.jsonl")
    assert when == datetime(2026, 11, 12, 1, 48, 13, tzinfo=timezone.utc)
    assert when.tzinfo is not None


def test_series_epoch_matches_the_stamp():
    """Epoch-värdet ska vara samma ögonblick som stämpeln, i UTC."""
    epoch = logrepo.series_epoch("2026-11-12-014813.jsonl")
    assert datetime.fromtimestamp(epoch, timezone.utc) == datetime(
        2026, 11, 12, 1, 48, 13, tzinfo=timezone.utc
    )
    assert logrepo.series_epoch("trasig.jsonl") is None


def test_series_label_is_marked_as_utc():
    label = logrepo.series_label("2026-11-12-014813.jsonl")
    assert label == "12 november 2026, 01:48:13 (UTC)"


def test_series_label_handles_legacy_prefixed_name():
    """Gamla loggar med prefixet meier-matcher- ska fortsätta läsas."""
    label = logrepo.series_label("meier-matcher-2026-11-12-014813.jsonl")
    assert label == "12 november 2026, 01:48:13 (UTC)"
    assert logrepo.parse_series_time("meier-matcher-2026-11-12-014813.jsonl") == datetime(
        2026, 11, 12, 1, 48, 13, tzinfo=timezone.utc
    )


def test_series_label_handles_minute_only_name():
    label = logrepo.series_label("2026-11-12-0148.jsonl")
    assert label == "12 november 2026, 01:48 (UTC)"


def test_series_label_falls_back_to_the_name():
    assert logrepo.series_label("nagot-annat.jsonl") == "nagot-annat.jsonl"
    assert logrepo.parse_series_time("trasig.jsonl") is None


def _serie(work: Path, namn: str) -> Path:
    """Lägg en seriefil där serierna ska ligga, i klonen."""
    katalog = logrepo.series_dir(work)
    katalog.mkdir(parents=True, exist_ok=True)
    path = katalog / namn
    path.write_text('{"game": 1}\n', encoding="utf-8")
    return path


def test_commit_and_push_publishes_the_file(log_repo):
    repo, remote, work = log_repo
    path = _serie(work, "2026-11-12-014813.jsonl")

    status = repo.commit_and_push(path, "Meier: 1 match")

    assert "pushat" in status.lower()
    # Filen ska finnas i fjärren efter push, i seriekatalogen.
    names = _git("--git-dir", str(remote), "ls-tree", "-r", "--name-only", "HEAD").stdout
    assert "matchserier/2026-11-12-014813.jsonl" in names
    # Och en commit ska ha skapats.
    log = _git("--git-dir", str(remote), "log", "--oneline", "HEAD").stdout
    assert "Meier: 1 match" in log


def test_commit_without_changes_is_a_noop(log_repo):
    repo, _remote, work = log_repo
    path = work / "tom.jsonl"
    path.write_text("x\n", encoding="utf-8")
    repo.commit_and_push(path, "första")
    status = repo.commit_and_push(path, "igen")
    assert "inga ändringar" in status.lower()


def test_push_failure_is_reported_not_raised(log_repo):
    repo, remote, work = log_repo
    # Gör fjärren oåtkomlig.
    subprocess.run(["rm", "-rf", str(remote)], check=True)
    path = _serie(work, "2026-11-12-014813.jsonl")

    status = repo.commit_and_push(path, "Meier: 1 match")

    # Felet rapporteras som en sträng – körningen får aldrig fällas av en push.
    assert "misslyckades" in status.lower()


def test_configured_requires_token(tmp_path: Path):
    repo = LogRepo(directory=tmp_path / "saknas", token_path=tmp_path / "ingen-token")
    assert repo.configured() is False
    assert repo.ready() is False


def test_ensure_clone_without_token_raises(tmp_path: Path):
    repo = LogRepo(directory=tmp_path / "ny", token_path=tmp_path / "ingen-token")
    with pytest.raises(logrepo.LogRepoError):
        repo.ensure_clone()


def test_delete_logs_removes_the_file_from_the_remote(log_repo):
    """Borttagningen ska gå till fjärren, inte bara till disk."""
    repo, remote, work = log_repo
    path = _serie(work, "2026-11-12-014813.jsonl")
    repo.commit_and_push(path, "Meier: 1 match")

    status = repo.delete_logs(["2026-11-12-014813.jsonl"], "Meier: tar bort 1 logg")

    assert "pushat" in status.lower()
    assert not path.exists()
    names = _git("--git-dir", str(remote), "ls-tree", "-r", "--name-only", "HEAD").stdout
    assert "2026-11-12-014813.jsonl" not in names
    log = _git("--git-dir", str(remote), "log", "--oneline", "HEAD").stdout
    assert "tar bort 1 logg" in log


def test_delete_logs_handles_a_file_that_was_never_committed(log_repo):
    """En olokaliserad fil i klonen ska gå att ta bort utan att git klagar."""
    repo, remote, work = log_repo
    path = _serie(work, "2026-11-12-020000.jsonl")

    status = repo.delete_logs(["2026-11-12-020000.jsonl"], "städar")

    assert not path.exists()
    assert "inga ändringar" in status.lower()


def test_delete_logs_rejects_names_outside_the_clone(log_repo):
    repo, _remote, work = log_repo
    with pytest.raises(logrepo.LogRepoError):
        repo.delete_logs(["../rymmer.jsonl"], "städar")
    assert not (work.parent / "rymmer.jsonl").exists()


def test_delete_logs_reports_push_failure(log_repo):
    repo, remote, work = log_repo
    path = _serie(work, "2026-11-12-030000.jsonl")
    repo.commit_and_push(path, "Meier: 1 match")
    subprocess.run(["rm", "-rf", str(remote)], check=True)

    status = repo.delete_logs(["2026-11-12-030000.jsonl"], "städar")

    assert "misslyckades" in status.lower()


def test_list_logs_reads_the_series_folder_only(log_repo):
    """Serierna listas ur matchserier/, inte ur klonens rot."""
    repo, _remote, work = log_repo
    _serie(work, "2026-11-12-014813.jsonl")
    (work / "2026-11-13-014813.jsonl").write_text('{"game": 1}\n', encoding="utf-8")

    namn = [e["name"] for e in repo.list_logs(sync=False)]

    assert namn == ["2026-11-12-014813.jsonl"]


def test_log_path_finds_a_series_in_the_folder(log_repo):
    repo, _remote, work = log_repo
    _serie(work, "2026-11-12-014813.jsonl")

    assert repo.log_path("2026-11-12-014813.jsonl") == (
        work / "matchserier" / "2026-11-12-014813.jsonl"
    )
    with pytest.raises(logrepo.LogRepoError):
        repo.log_path("../rymmer.jsonl")


def test_newest_first_sorts_on_the_stamp_in_the_name():
    """Ordningen ska komma ur seriens tid, inte ur filens mtime.

    En logg som hämtats med git pull får mtime när den checkas ut, så en
    mtime-ordning kunde visa en gammal serie över en ny.
    """
    entries = [
        {"name": "2026-01-02-090000.jsonl", "started_at": 200.0, "modified": 100},
        {"name": "2026-01-01-100000.jsonl", "started_at": 100.0, "modified": 900},
    ]
    assert [e["name"] for e in logrepo.newest_first(entries)] == [
        "2026-01-02-090000.jsonl",
        "2026-01-01-100000.jsonl",
    ]


def test_newest_first_falls_back_to_mtime_without_a_stamp():
    """En serie som pågår har ingen tidsstämpel i namnet; då gäller mtime."""
    entries = [
        {"name": "2026-01-01-120000.jsonl", "started_at": 100.0, "modified": 100},
        {"name": "meier_matches.jsonl", "started_at": None, "modified": 500},
    ]
    assert [e["name"] for e in logrepo.newest_first(entries)] == [
        "meier_matches.jsonl",
        "2026-01-01-120000.jsonl",
    ]


def test_a_file_over_the_github_limit_is_not_pushed(log_repo, monkeypatch):
    """GitHub avvisar filer över 100 MB. Då ska vi inte ladda upp dem igen.

    En serie på 1000 matcher blev 115 MB. Varje ny match försökte pusha hela
    filen, fick samma nej och lämnade serien som "pågående" i timmar.
    """
    repo, remote, work = log_repo
    monkeypatch.setattr(logrepo, "MAX_PUSH_BYTES", 1024)
    big = work / "2026-12-10-215339.jsonl"
    big.write_text("x" * 4096, encoding="utf-8")

    status = repo.commit_and_push(big, "Meier: serien klar")

    assert "Push hoppades över" in status
    assert "2026-12-10-215339.jsonl" in status
    # Ingen commit ska ha nått fjärren.
    log = _git("log", "--oneline", "HEAD", cwd=remote).stdout
    assert "serien klar" not in log


def test_a_file_over_the_commit_limit_is_not_staged(log_repo, monkeypatch):
    """En logg över gränsen ska inte ens checkas in.

    GitHub avvisar filer över 100 MB. En sådan fil i historiken blockerar varje
    senare push, även sedan serien är bortglömd, så den ska stanna på disk.
    """
    repo, remote, work = log_repo
    monkeypatch.setattr(logrepo, "MAX_COMMIT_BYTES", 1024)
    big = work / "2026-12-14-135543.jsonl"
    big.write_text("x" * 4096, encoding="utf-8")

    status = repo.commit_and_push(big, "Meier: serien klar")

    assert "över gränsen för incheckning" in status
    assert "2026-12-14-135543.jsonl" in status
    assert big.stat().st_size == 4096, "filen ska ligga kvar på disk"
    log = _git("log", "--oneline", "HEAD", cwd=work).stdout
    assert "serien klar" not in log


def test_a_small_file_is_pushed_as_usual(log_repo):
    repo, remote, work = log_repo
    small = work / "2026-12-10-220000.jsonl"
    small.write_text('{"game": 1}\n', encoding="utf-8")

    status = repo.commit_and_push(small, "Meier: match 1/1 klar")

    assert status.startswith("Incheckat")
    log = _git("log", "--oneline", "HEAD", cwd=remote).stdout
    assert "match 1/1" in log
