"""Automatisk incheckning av matchloggar till ett separat GitHub-repo.

Varje matchserie skrivs som en egen JSONL-fil med datum och klockslag i
namnet, i katalogen ``matchserier/`` i en klon av loggrepet. Efter varje färdig
match checkas filen in (commit + push) så att resultatet finns kvar även om
miljön rivs.

Token skickas till git via en credential-helper som läser den från en fil,
så att den aldrig hamnar på kommandoraden (och därmed inte i processlistan).

Miljövariabler:
    MEIER_LOGS_DIR         katalog för klonen (standard /workspace/meier-logs)
    MEIER_LOGS_REPO        GitHub-repo (standard aieuren/meier-simulator-logs)
    MEIER_LOGS_TOKEN_FILE  fil med åtkomsttoken
                           (standard /workspace/meier-secrets/logs.token)
    MEIER_LOGS_PUSH        "0" stänger av automatisk push
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DIR = "/workspace/meier-logs"
DEFAULT_REPO = "aieuren/meier-simulator-logs"
DEFAULT_TOKEN_FILE = "/workspace/meier-secrets/logs.token"
COMMIT_NAME = "Meier Bot"
COMMIT_EMAIL = "meier-bot@users.noreply.github.com"


class LogRepoError(RuntimeError):
    """Fel när loggrepet ska läsas eller uppdateras."""


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


#: Katalogen i loggrepet där serieloggarna ligger. Simuleringarna har en egen
#: (``simulering.MAPPA``), så att de två slagen av innehåll inte blandas.
MAPPA = "matchserier"


def logs_dir() -> Path:
    return Path(_env("MEIER_LOGS_DIR", DEFAULT_DIR))


def series_dir(directory: Path | str | None = None) -> Path:
    """Katalogen för serieloggarna, i en klon eller i den lokala reserven."""
    return (Path(directory) if directory else logs_dir()) / MAPPA


def logs_repo() -> str:
    return _env("MEIER_LOGS_REPO", DEFAULT_REPO)


def remote_url() -> str:
    """Klonings-URL. Kan överstyras helt med MEIER_LOGS_REMOTE_URL."""
    override = _env("MEIER_LOGS_REMOTE_URL")
    if override:
        return override
    return f"https://github.com/{logs_repo()}.git"


def token_file() -> Path:
    return Path(_env("MEIER_LOGS_TOKEN_FILE", DEFAULT_TOKEN_FILE))


def push_enabled() -> bool:
    """Är automatisk push påslagen? (stäng av med MEIER_LOGS_PUSH=0)"""
    return _env("MEIER_LOGS_PUSH", "1").lower() not in ("0", "false", "no", "off")


#: GitHubs hårda gräns för en fil i ett repo är 100 MB. Marginalen under gör
#: att gränsen slår till innan GitHub hinner avvisa pushen.
MAX_PUSH_BYTES = 95 * 1024 * 1024

#: Över den här storleken checkas en logg inte in alls. Gränsen ligger under
#: MAX_PUSH_BYTES med marginal, så att inget hamnar i historiken som ändå inte
#: går att pusha. En serie på 333 matcher blir omkring 115 MB.
MAX_COMMIT_BYTES = 90 * 1024 * 1024


def oversized_message(path: Path, size: int) -> str:
    """Statusraden när en logg är för stor att checka in."""
    return (
        f"Loggen {path.name} är {size / (1024 * 1024):.0f} MB, över gränsen för "
        f"incheckning ({MAX_COMMIT_BYTES / (1024 * 1024):.0f} MB). "
        f"Den ligger kvar på disk."
    )


_SERIES_STAMP = "%Y-%m-%d-%H%M%S"
_SERIES_STAMP_LEGACY = "%Y-%m-%d-%H%M"
#: Prefix som äldre seriefiler har. Nya filer är bara en tidsstämpel.
_SERIES_PREFIX = "meier-matcher-"


def series_filename(now: datetime | None = None) -> str:
    """Filnamn för en serie: ÅÅÅÅ-MM-DD-TTMMSS.jsonl, alltid i UTC.

    Tidsstämpeln skrivs i UTC med flit. Containern kan stå i en annan tidszon än
    den som läser loggen, och en stämpel utan zon är då omöjlig att tolka. Med
    UTC i namnet går den alltid att räkna om till användarens tid.
    """
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return f"{stamp.strftime(_SERIES_STAMP)}.jsonl"


#: Svenska månadsnamn för läsbara etiketter.
_MONTHS = (
    "januari", "februari", "mars", "april", "maj", "juni",
    "juli", "augusti", "september", "oktober", "november", "december",
)


def _parse_stamp(stamp: str) -> tuple[datetime, bool] | None:
    """Tidpunkt (i UTC) och om namnet har sekunder, ur en tidsstämpel."""
    for fmt, has_seconds in ((_SERIES_STAMP_LEGACY, False), (_SERIES_STAMP, True)):
        try:
            return datetime.strptime(stamp, fmt).replace(tzinfo=timezone.utc), has_seconds
        except ValueError:
            continue
    return None


def _series_stamp(name: str) -> str | None:
    """Tidsstämpeln ur ett seriefilnamn, gammalt eller nytt format."""
    if not name.endswith(".jsonl"):
        return None
    stem = name[: -len(".jsonl")]
    if stem.startswith(_SERIES_PREFIX):
        stem = stem[len(_SERIES_PREFIX):]
    return stem


def parse_series_time(name: str) -> datetime | None:
    """Tidpunkten ur ett seriefilnamn, som en zonmedveten UTC-tid.

    Zonen sätts med flit. Filnamnet bär ingen zon, och ett naivt datetime skulle
    tolkas som lokal tid av den som läser det — vilket är precis hur etiketten
    och gränssnittet hamnade två timmar ifrån varandra.
    """
    stamp = _series_stamp(name)
    if stamp is None:
        return None
    parsed = _parse_stamp(stamp)
    return parsed[0] if parsed else None


def series_epoch(name: str) -> float | None:
    """Seriens starttid som epoch-sekunder, eller None om namnet inte går att läsa.

    Gränssnittet formaterar epoch i användarens egen tidszon, så att loggens
    etikett och övriga klockslag i appen alltid visar samma tid.
    """
    when = parse_series_time(name)
    return when.timestamp() if when is not None else None


def newest_first(entries: list[dict]) -> list[dict]:
    """Sortera en logglista med den nyaste serien överst.

    Tiden tas ur filnamnet (seriens starttid), inte ur filens mtime: en logg
    som hämtats med git pull får mtime när den checkas ut, så en mtime-ordning
    kastar om historiken. Etiketten i gränssnittet visar namnets tid, och
    listan ska följa samma tid. Ett namn utan tidsstämpel (t.ex. en serie som
    pågår) sorteras på filens mtime i stället.
    """

    def key(entry: dict) -> float:
        started = entry.get("started_at")
        if started is not None:
            return float(started)
        return float(entry.get("modified") or 0)

    return sorted(entries, key=key, reverse=True)


def series_label(name: str) -> str:
    """Läsbar etikett ur filnamnet: "12 november 2026, 01:48:13" (i UTC).

    Används bara som reserv när tiden inte kan skickas som epoch till
    gränssnittet. Nya vyer ska formatera :func:`series_epoch` i användarens tidszon
    i stället, så att etiketten stämmer med resten av appen.
    """
    stamp = _series_stamp(name)
    if stamp is None:
        return name
    parsed = _parse_stamp(stamp)
    if parsed is None:
        return name
    when, has_seconds = parsed
    clock = f"{when:%H:%M:%S}" if has_seconds else f"{when:%H:%M}"
    return f"{when.day} {_MONTHS[when.month - 1]} {when.year}, {clock} (UTC)"


def check_name(name: str) -> str:
    """Validera ett loggfilnamn och returnera det.

    Namnet ska vara ett bart filnamn som slutar på ``.jsonl``. Kontrollen
    skyddar mot sökvägar utanför klonen, både när en logg ska läsas och när en
    ska tas bort.
    """
    if not name or Path(name).name != name or not name.endswith(".jsonl"):
        raise LogRepoError(f"Ogiltigt loggnamn: {name!r}")
    return name


class LogRepo:
    """Klonen av loggrepet: filnamn, commit och push."""

    def __init__(self, directory: Path | str | None = None, token_path: Path | str | None = None):
        self.directory = Path(directory) if directory else logs_dir()
        self.token_path = Path(token_path) if token_path else token_file()

    # -- status ------------------------------------------------------------
    @property
    def token(self) -> str:
        try:
            return self.token_path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def configured(self) -> bool:
        """Finns en token så att vi kan autentisera mot GitHub?"""
        return bool(self.token)

    def is_repo(self) -> bool:
        return (self.directory / ".git").is_dir()

    def ready(self) -> bool:
        return self.configured() and self.is_repo()

    # -- git-hjälpare ------------------------------------------------------
    def _credential_config(self) -> tuple[str, ...]:
        # Helpern läser token från fil, så att själva token aldrig står på
        # kommandoraden (den skulle annars synas i `ps`).
        #
        # Tomt värde först nollställer listan av helpers. Git lägger annars
        # ihop alla helpers som finns (t.ex. OpenHands globala
        # git-credential-helper) och frågar dem i tur och ordning; den
        # globala svarar med en token som saknar rättighet till loggrepet och
        # då blir pushen 403 trots att vår egen token fungerar.
        helper = (
            '!f() { echo "username=x-access-token"; '
            f'echo "password=$(cat {self.token_path})"; }}; f'
        )
        return ("credential.helper=", f"credential.helper={helper}")

    def _git(self, *args: str, check: bool = True, config: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"  # fråga aldrig interaktivt
        # -c-flaggor måste stå före subkommandot.
        conf: list[str] = []
        for c in config:
            conf += ["-c", c]
        cmd = ["git", "-C", str(self.directory), *conf, *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if check and proc.returncode != 0:
            raise LogRepoError(proc.stderr.strip() or proc.stdout.strip() or "git misslyckades")
        return proc

    # -- klon --------------------------------------------------------------
    def ensure_clone(self) -> None:
        """Klona loggrepet om klonen saknas."""
        if self.is_repo():
            return
        if not self.configured():
            raise LogRepoError(f"Ingen åtkomsttoken hittad i {self.token_path}")
        self.directory.parent.mkdir(parents=True, exist_ok=True)
        url = remote_url()
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        conf: list[str] = []
        for c in self._credential_config():
            conf += ["-c", c]
        proc = subprocess.run(
            ["git", *conf, "clone", url, str(self.directory)],
            capture_output=True,
            text=True,
            env=env,
        )
        if proc.returncode != 0:
            raise LogRepoError(proc.stderr.strip() or "git clone misslyckades")
        self._git("config", "user.name", COMMIT_NAME)
        self._git("config", "user.email", COMMIT_EMAIL)

    def sync(self) -> None:
        """Best-effort: hämta eventuella ändringar från fjärren före körning."""
        self._git("pull", "--rebase", "--autostash", check=False)

    # -- läsa loggar -------------------------------------------------------
    def list_logs(self, sync: bool = True) -> list[dict]:
        """Lista JSONL-filerna i klonen, nyaste först.

        Hämtar nya commits från fjärren först (om möjligt), så att loggar som
        checkats in från en annan körning också syns.
        """
        if not self.is_repo():
            return []
        if sync:
            self.sync()
        out: list[dict] = []
        for p in sorted(series_dir(self.directory).glob("*.jsonl")):
            try:
                stat = p.stat()
            except OSError:
                continue
            out.append({
                "name": p.name,
                "label": series_label(p.name),
                "started_at": series_epoch(p.name),
                "size": stat.st_size,
                "modified": int(stat.st_mtime),
            })
        return newest_first(out)

    def log_path(self, name: str) -> Path:
        """Sökväg till en logg i klonen. Skyddar mot sökvägar utanför klonen."""
        path = series_dir(self.directory) / check_name(name)
        if not path.is_file():
            raise LogRepoError(f"Loggen finns inte: {name}")
        return path

    # -- commit och push ---------------------------------------------------
    def commit_and_push(self, path: Path, message: str, push: bool = True) -> str:
        """Checka in ``path`` och pusha. Returnerar en statusrad (fel kastas ej).

        ``push=False`` checkar bara in lokalt. Seriekörningen använder det inte
        längre — loggen checkas in en gång, när serien är klar — men flaggan
        finns kvar för anrop som vill samla flera commits före nästa push.

        En fil över :data:`MAX_COMMIT_BYTES` checkas inte in alls. Den skulle
        ändå inte gå att pusha, och en sådan fil i historiken blockerar varje
        senare push.
        """
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        if size > MAX_COMMIT_BYTES:
            return oversized_message(path, size)
        try:
            self._git("add", "--", str(path))
            staged = self._git("diff", "--cached", "--quiet", check=False)
            if staged.returncode == 0:
                return "Inga ändringar att checka in."
            self._git(
                "commit", "-q", "-m", message,
                config=(f"user.name={COMMIT_NAME}", f"user.email={COMMIT_EMAIL}"),
            )
        except LogRepoError as exc:
            return f"Incheckning misslyckades: {exc}"
        if not push:
            return "Incheckat lokalt (pushas med nästa)."
        return self._push_with_retry()

    def push_pending(self) -> str:
        """Pusha det som redan ligger i lokala commits."""
        return self._push_with_retry()

    def delete_logs(self, names: list[str], message: str, push: bool = True) -> str:
        """Ta bort loggfiler ur klonen och checka in borttagningen.

        Filerna försvinner ur git (``git rm``), inte bara från disk, så att
        borttagningen går att pusha. Returnerar en statusrad; fel kastas inte,
        eftersom anroparen redan har tagit bort filerna från disk och behöver
        veta hur incheckningen gick. Ogiltiga namn kastar däremot
        :class:`LogRepoError` — de ska aldrig nå git.
        """
        paths = [series_dir(self.directory) / check_name(n) for n in names]
        removed = 0
        for path in paths:
            proc = self._git("rm", "-q", "--", str(path), check=False)
            if proc.returncode != 0:
                # Filen kan ligga i klonen utan att vara incheckad än.
                path.unlink(missing_ok=True)
            removed += 1
        if not removed:
            return "Inga filer att ta bort."
        staged = self._git("diff", "--cached", "--quiet", check=False)
        if staged.returncode == 0:
            return "Inga ändringar att checka in."
        try:
            self._git(
                "commit", "-q", "-m", message,
                config=(f"user.name={COMMIT_NAME}", f"user.email={COMMIT_EMAIL}"),
            )
        except LogRepoError as exc:
            return f"Borttagningen kunde inte checkas in: {exc}"
        if not push:
            return "Borttaget lokalt (pushas med nästa)."
        return self._push_with_retry("Borttaget och pushat.")

    def _oversized(self) -> tuple[str, int] | None:
        """Första filen i de väntande commits som är för stor att pusha.

        GitHub avvisar varje fil över 100 MB, och ett protokoll på 1000 matcher
        kan bli 115 MB. Utan den här kontrollen laddar varje ny match upp hela
        filen igen och får samma nej tillbaka.
        """
        upstream = self._git(
            "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False
        )
        if upstream.returncode != 0 or not upstream.stdout.strip():
            return None
        changed = self._git(
            "diff", "--name-only", f"{upstream.stdout.strip()}..HEAD", check=False
        )
        for name in changed.stdout.split():
            path = self.directory / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_PUSH_BYTES:
                return name, size
        return None

    def _push_with_retry(self, ok: str = "Incheckat och pushat.") -> str:
        big = self._oversized()
        if big is not None:
            name, size = big
            return (
                f"Push hoppades över: {name} är {size / (1024 * 1024):.0f} MB, "
                f"över GitHubs gräns på 100 MB. Filen ligger kvar i klonen och "
                f"blockerar fler pushar tills den tas bort ur historiken."
            )
        try:
            self._git("push", "origin", "HEAD", config=self._credential_config())
            return ok
        except LogRepoError as exc:
            # Vanligaste orsaken är att fjärren hunnit få nya commits: hämta
            # och försök en gång till innan vi ger upp.
            self._git("pull", "--rebase", "--autostash", check=False)
            try:
                self._git("push", "origin", "HEAD", config=self._credential_config())
                return f"{ok.rstrip('.')} (efter omsynk)."
            except LogRepoError as exc2:
                return f"Push misslyckades: {exc2 or exc}"
