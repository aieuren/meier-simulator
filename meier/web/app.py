"""FastAPI-webbapp för Meier-agenterna.

Webbappen låter dig skriva in tärningsutfallet (två tärningar) och få
spelarens svar från en LLM-baserad agent. Du kan välja roll och ange ett
tidigare påstående om spelaren slår efter någon annan.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import rules
from ..agents.roster import ROSTER, make_player, make_players, role_keys
from ..llm import LLMClient, LLMError
from ..match import (
    GameRecord,
    match_brief,
    match_detail,
    read_jsonl,
    run_matches,
    summarize,
)
from ..opponents import OpponentTracker, describe_params
from ..session import Session
from ..taktik import BLUFFKLIV_MENINGAR, tal_rader
from .. import analysis, logrepo, query, quota, simanalys, simulering, tables

STATIC_DIR = Path(__file__).parent / "static"
RULES_PDF = Path(__file__).resolve().parents[2] / "docs" / "regler" / "meier-regler.pdf"

app = FastAPI(title="Meier-agenten", version="2.0.0")

#: Högsta antal matcher i en serie. Utan LLM går 1000 matcher på en
#: kvart, och statistikfliken behöver många matcher för att skilja spelstilar
#: från slump. Taket finns för att en felskrivning inte ska fylla disken.
MAX_MATCHES = 2000

#: Högsta antal matcher i en simuleringskörning, räknat som simuleringar ×
#: matcher. Utan LLM tar en match omkring 30 ms här, så 25 000 matcher är en
#: dryg kvart. Jobbet lever bara i processen, och containern startar om då och
#: då; en längre körning hinner inte bli klar och tappar resten.
MAX_SIM_MATCHES = 25_000

# En agent per roll, skapade på begäran så att LLM-klienten återanvänds.
_agents: dict[str, object] = {}


#: Spelarna som är med när appen startar. Slumpspelarna är **inte** med: de drar
#: om sin profil för varje match, och ett bord på tretton spelare som standard skulle
#: göra varje serie dyrare och långsammare utan att någon bett om det. De klickas
#: i i fliken Spelarna när de ska vara med.
STANDARD_SPELARE = (
    "axel",
    "berit",
    "cecilia",
    "david",
    "elsa",
    "filip",
    "görel",
    "helge",
    "inga",
    "johan",
)


class ActivePlayers:
    """Vilka spelare som är med, i registrets ordning.

    Valet i fliken Spelarna gäller hela appen: enskilda anrop, sessioner och
    matchserier. Det ligger i processminnet med flit – efter en omstart är
    standardspelarna med igen, vilket är lättare att förstå än att en serie
    plötsligt spelar med ett urval som valdes förra veckan.
    """

    def __init__(self) -> None:
        self._keys: list[str] = [k for k in role_keys() if k in STANDARD_SPELARE]

    def keys(self) -> list[str]:
        return list(self._keys)

    def set(self, keys: list[str]) -> None:
        unknown = [k for k in keys if k not in ROSTER]
        if unknown:
            raise HTTPException(
                status_code=400, detail=f"Okänd spelare: {', '.join(unknown)}"
            )
        chosen = [k for k in role_keys() if k in set(keys)]
        if len(chosen) < 2:
            raise HTTPException(
                status_code=400, detail="Minst två spelare måste vara med"
            )
        self._keys = chosen


_active = ActivePlayers()

# Den aktiva interaktiva sessionen (en åt gången).
_session: Session | None = None

# Senaste batchkörningen av matcher (för nedladdning och statistik).
#
# Filen måste ligga i /workspace: containern startar om efter 20 minuters
# inaktivitet, och då nollställs /tmp och /home. En serie som bara skrevs till
# /tmp försvann vid omstarten, utan att något fel syntes förrän sidan sökte
# status. Standard är nu en egen katalog under /workspace, skild från
# loggrepets klon.
def _local_log_dir() -> Path:
    """Katalog för lokala seriefiler som inte checkas in.

    Läses vid anrop, inte vid import, så att ``MEIER_LOCAL_LOG_DIR`` och
    ``MEIER_LOGS_DIR`` kan sättas i efterhand (t.ex. i tester).

    Katalogen ligger **utanför** loggrepets klon. Låg den i klonen skulle
    lokala, ej incheckade serier dyka upp i analysen som om de vore
    incheckade, och de skulle skräpa ner git-arbetskatalogen.
    """
    return Path(
        os.environ.get("MEIER_LOCAL_LOG_DIR")
        or "/workspace/meier-runs"
    )


_current_match_file: Path = _local_log_dir() / "meier_matches.jsonl"

#: Pekfil med senaste serien. Servern tappar allt i minnet vid omstart, men
#: filen ligger kvar i /workspace. Utan pekfil svarar status 404 och serien ser
#: förlorad ut fast den finns på disk.
_LAST_SERIES = "last-series.json"

_restored = False


def _last_series_path() -> Path:
    return _local_log_dir() / _LAST_SERIES


def _remember_series(path: Path, count: int, started_at: float | None = None) -> None:
    """Skriv pekfil så att serien hittas igen efter en omstart."""
    _write_series_pointer(
        {
            "file": str(path),
            "count": count,
            "started_at": started_at if started_at is not None else time.time(),
        }
    )


def _write_series_pointer(data: dict) -> None:
    try:
        _last_series_path().parent.mkdir(parents=True, exist_ok=True)
        _last_series_path().write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        # Pekfilen är en bekvämlighet. Går den inte att skriva får serien
        # fortfarande sin loggfil, och den syns i analysen.
        pass


def _remember_series_end(finished_at: float) -> None:
    """Spara sluttiden i pekfilen, så tiderna finns kvar efter omstart."""
    info = _last_series_info()
    if not info:
        return
    info["finished_at"] = finished_at
    _write_series_pointer(info)


def _restore_last_series() -> None:
    """Läs pekfilen en gång och peka om till serien från förra körningen."""
    global _current_match_file, _restored
    if _restored:
        return
    _restored = True
    try:
        data = json.loads(_last_series_path().read_text(encoding="utf-8"))
        path = Path(data["file"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    if path.is_file():
        _current_match_file = path


def _last_series_count() -> int:
    """Antalet matcher i serien enligt pekfilen, annars 0."""
    try:
        return int(_last_series_info().get("count") or 0)
    except (TypeError, ValueError):
        return 0


def _last_series_info() -> dict:
    """Innehållet i pekfilen, eller en tom dict om den saknas."""
    try:
        data = json.loads(_last_series_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _match_file() -> Path:
    _restore_last_series()
    return _current_match_file


def _get_agent(role_key: str):
    if role_key not in _agents:
        _agents[role_key] = _build_agent(role_key)
    return _agents[role_key]


def _build_agent(role_key: str):
    """Bygg spelaren för webbappen.

    Axel är regelspelare och får ingen klient. Övriga roller är LLM-spelare och
    kräver en: utan den avbryts matchen i stället för att tyst spela vidare på
    räkneregeln.

    En slumpspelare får en dragen profil redan här, så att fliken Enskild
    spelare visar en verklig profil och inte mallens platshållare. Draget gäller
    så länge spelaren ligger i cachen; varje match drar ändå nytt.
    """
    from ..agents.roster import get_profile
    from ..slump import drag_profiler

    profile = drag_profiler([role_key]).get(role_key) or get_profile(role_key)
    if not profile.uses_llm:
        return make_player(role_key, profile=profile)
    return make_player(role_key, llm=LLMClient(), profile=profile)


def _serie_kvitto(records, summary, *, count=None, från=None, till=None):
    """Kvittot för en serie som ren text, eller ``None`` om inget spelats."""
    if not records:
        return None
    from ..kvitto import av_serie

    return av_serie(records, summary, count=count, från=från, till=till)


def _session_kvitto(session, data: dict) -> str | None:
    """Kvittot för en enskild match, när den är slut."""
    if not session.finished:
        return None
    from ..kvitto import en_match
    from ..match import params_dict, session_stats

    spelare = [
        {
            "namn": p.name,
            "params": params_dict(p) or {},
            "taktik": getattr(getattr(p, "taktik", None), "namn", None),
            "slump": getattr(p.role, "slump", False),
        }
        for p in session.players
    ]
    vinnare = (data.get("winner") or {}).get("name")
    return en_match(
        spelare=spelare,
        stats=session_stats(session),
        liv={p.name: session.lives[i] for i, p in enumerate(session.players)},
        vinnare=vinnare,
        omgångar=session.round,
        när=time.time(),
        liv_start=session.lives_start,
    )


def _session_payload(session) -> dict:
    """Sessionens tillstånd, med kvittot på plats när matchen är slut."""
    data = session.to_dict()
    data["kvitto"] = _session_kvitto(session, data)
    return data


class AnnounceRequest(BaseModel):
    die1: int = Field(..., ge=1, le=6, description="Första tärningen")
    die2: int = Field(..., ge=1, le=6, description="Andra tärningen")
    role: str = Field("cecilia", description="Agentens roll")
    previous_claim: int | None = Field(
        None, description="Tidigare påstående om spelaren slår efter någon annan"
    )


class DecideRequest(BaseModel):
    claim: int = Field(..., description="Motståndarens påstående")
    role: str = Field("cecilia", description="Agentens roll")
    lives: int = Field(3, ge=0, le=3)


@app.get("/")
def index() -> FileResponse:
    # Ingen cachning: filerna ändras ofta och gamla kopior gav "undefined" i UI:t.
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store, must-revalidate"},
    )


@app.get("/regler.pdf")
def rules_pdf() -> FileResponse:
    """Reglerna som PDF, så de går att läsa utan att lämna appen."""
    return FileResponse(
        RULES_PDF,
        media_type="application/pdf",
        filename="meier-regler.pdf",
    )


class NoCacheStaticFiles(StaticFiles):
    """Serverar statiska filer utan cachning så att UI:t alltid är färskt."""

    def file_response(self, *args, **kwargs):  # type: ignore[override]
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store, must-revalidate"
        return response


@app.get("/api/roles")
def list_roles() -> dict:
    active = _active.keys()
    return {
        "roles": [
            {
                "key": p.key,
                "name": p.name,
                "description": p.description,
                "profil": p.profile_key,
                "uses_llm": p.uses_llm,
                "slump": p.slump,
                "active": p.key in active,
                "params": {
                    "försiktighet": p.params.försiktighet,
                    "statistiktilltro": p.params.statistiktilltro,
                    "oförutsägbarhet": p.params.oförutsägbarhet,
                    "motståndarkoll": p.params.motståndarkoll,
                    "förutseende": p.params.förutseende,
                    "minne": p.params.minne,
                },
                "style_text": describe_params(
                    p.params.försiktighet,
                    p.params.statistiktilltro,
                    p.params.oförutsägbarhet,
                    p.params.motståndarkoll,
                ),
            }
            for p in ROSTER.values()
        ],
        "ranking": [{"value": v, "name": rules.name(v)} for v in rules.RANKING],
        "active": active,
    }


@app.get("/api/taktik")
def list_taktik(roll: str | None = None) -> dict:
    """Speltaktiken för en spelare, med talen utskrivna som meningar.

    ``roll`` väljer spelare. Utan den visas den första aktiva spelarens taktik,
    alltså bastaktiken så länge Axel sitter vid bordet. ``val`` räknar upp de
    aktiva spelarna med sin taktik, så att gränssnittet kan bygga väljaren ur
    samma svar i stället för att gissa vilka som sitter vid bordet.
    """
    val = _active.keys()
    vald = roll or val[0]
    if vald not in val:
        raise HTTPException(status_code=400, detail=f"Okänd roll: {vald}")
    profil = ROSTER[vald]
    taktik = profil.taktik
    return {
        "roll": vald,
        "spelare": profil.name,
        "taktik": taktik.namn,
        "spelregler": taktik.spelregler,
        "beskrivning": taktik.beskrivning,
        "fil": f"taktiker/{taktik.namn}.yaml",
        "bluffkliv": taktik.bluffkliv,
        "bluffkliv_text": BLUFFKLIV_MENINGAR[taktik.bluffkliv],
        "tal": tal_rader(taktik.tal),
        "taktikregler": [
            {"om": u.text, "gör": u.gör} for u in taktik.taktikregler
        ],
        "val": [
            {"roll": k, "spelare": ROSTER[k].name, "taktik": ROSTER[k].taktik.namn}
            for k in val
        ],
    }


class ActivePlayersRequest(BaseModel):
    roles: list[str] = Field(
        default_factory=list, description="Spelarna som ska vara med"
    )


@app.get("/api/players")
def players_get() -> dict:
    """Vilka spelare som är med. Valet gäller alla flikar och matchserier."""
    return {"active": _active.keys(), "all": role_keys(), "min": 2}


@app.put("/api/players")
def players_put(req: ActivePlayersRequest) -> dict:
    """Sätt vilka spelare som är med. Minst två krävs, okända avvisas."""
    _active.set(req.roles)
    return {"active": _active.keys(), "all": role_keys(), "min": 2}


@app.post("/api/announce")
def announce(req: AnnounceRequest) -> dict:
    """Givet ett tärningsutfall: hur svarar spelaren?"""
    if req.role not in ROSTER:
        raise HTTPException(status_code=400, detail=f"Okänd roll: {req.role}")
    try:
        shown = rules.read_dice(req.die1, req.die2)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if req.previous_claim is not None and not rules.is_valid_value(req.previous_claim):
        raise HTTPException(status_code=400, detail=f"Ogiltigt tidigare påstående: {req.previous_claim}")

    agent = _get_agent(req.role)
    try:
        if req.previous_claim is None:
            # Omgångens första påstående: spelaren har tittat i smyg.
            ann = agent.announce((req.die1, req.die2))
        elif rules.is_meier(req.previous_claim):
            # Meier går inte att höja. Reglerna låter i stället den som bär
            # påståendet slå om
            # och börja en ny omgång, så det finns inget slag att svara på här.
            raise HTTPException(
                status_code=400,
                detail=(
                    "21 – Meier går inte att höja. I spelet slår den som bär påståendet om "
                    "bägaren och börjar en ny omgång i stället."
                ),
            )
        else:
            # Ett slag efter ett tidigare påstående. Spelaren får lyfta på locket
            # och avgör själv om den vill det.
            ann = agent.announce_shake(
                (req.die1, req.die2), previous_claim=req.previous_claim
            )
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "shown": shown,
        "shown_name": rules.name(shown),
        "previous_claim": req.previous_claim,
        "announcement": ann.to_dict(),
    }


@app.post("/api/decide")
def decide(req: DecideRequest) -> dict:
    """Givet en motståndares påstående: slår, synar eller skickar spelaren vidare?"""
    if req.role not in ROSTER:
        raise HTTPException(status_code=400, detail=f"Okänd roll: {req.role}")
    if not rules.is_valid_value(req.claim):
        raise HTTPException(status_code=400, detail=f"Ogiltigt påstående: {req.claim}")

    agent = _get_agent(req.role)
    try:
        decision = agent.decide(req.claim, lives=req.lives)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc

    result = decision.to_dict()
    if decision.action == "syna":
        # Vad som händer vid en syn beror på de dolda tärningarna; visa regeln.
        result["note"] = (
            "Vid syn: visar tärningarna lägre än påståendet förlorar den som påstod, "
            "annars förlorar den som synar. Meier kostar dubbelt."
        )
    elif decision.action == "slå":
        result["note"] = (
            "Vid slag: bägaren skakas om utan att spelaren tittar, och nästa påstående måste vara högre, "
            "oavsett vad tärningarna visar."
        )
    else:
        result["note"] = (
            "Vid skicka vidare: påståendet står kvar och spelaren tar över ansvaret "
            "för det. Bägaren går vidare utan att slås om."
        )
    return result


@app.get("/api/health")
def health() -> dict:
    """Appen svarar även utan LLM-nyckel; då är llm false och modellen null.

    run.sh, SessionStart-kroken och Canvas-panelen avgör om appen kör med
    hjälp av den här slutpunkten. En 500 på grund av en saknad nyckel skulle
    få dem att tro att appen är nere och starta om den i tid och otid, trots
    att regelbaserat spel fungerar.
    """
    try:
        cfg = LLMClient().config
    except LLMError:
        return {"status": "ok", "llm": False, "provider": None, "model": None}
    return {"status": "ok", "llm": True, "provider": cfg.provider, "model": cfg.model}


# -- Interaktiv spelsession ------------------------------------------------


class NewSessionRequest(BaseModel):
    roles: list[str] | None = Field(
        default=None,
        description="Roller som spelar. Standard: spelarna som är aktiva.",
    )
    decide_with_llm: bool = Field(
        True,
        description="Låt modellen välja dragen. False ger regelspelare.",
    )
    read_with_llm: bool = Field(
        True,
        description="Låt modellen bedöma motståndarna. False räknar bilden.",
    )


def _require_session() -> Session:
    if _session is None:
        raise HTTPException(status_code=404, detail="Ingen aktiv session. Skapa en först.")
    return _session


@app.post("/api/session/new")
def session_new(req: NewSessionRequest) -> dict:
    """Skapa en ny session: slumpad ordning och första tärningsslag."""
    global _session
    roles = req.roles if req.roles is not None else _active.keys()
    for key in roles:
        if key not in ROSTER:
            raise HTTPException(status_code=400, detail=f"Okänd roll: {key}")
    if len(roles) < 2:
        raise HTTPException(status_code=400, detail="Minst två roller krävs")

    from ..slump import drag_profiler

    # Slumpspelarna dras om för varje match. Det är därför de inte kan komma ur
    # cachen: en cachad spelare behåller förra matchens profil.
    dragna = drag_profiler(roles)

    if req.decide_with_llm and req.read_with_llm and not dragna:
        # Standardläget: de cachade spelarna, med modellen på båda posterna.
        players = [_get_agent(key) for key in roles]
        tracker = OpponentTracker()
        for p in players:
            p.tracker = tracker
    else:
        # Bara ena rollen med LLM, eller en slumpspelare med färska värden:
        # spelarna byggs för den här sessionen i stället.
        from ..agents.roster import make_players

        players, tracker = make_players(
            roles,
            llm_factory=LLMClient if req.decide_with_llm else None,
            reader_factory=LLMClient if req.read_with_llm else None,
            profiles=dragna,
        )
    _session = Session.new(players)
    _session.tracker = tracker
    return _session_payload(_session)


@app.get("/api/session")
def session_state() -> dict:
    """Hämta hela sessionens tillstånd, inklusive loggen."""
    return _require_session().to_dict()


@app.post("/api/session/advance")
def session_advance() -> dict:
    """Bekräfta (OK) det aktuella steget och utför det."""
    session = _require_session()
    try:
        session.advance()
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _session_payload(session)


@app.post("/api/session/run")
def session_run() -> dict:
    """Kör hela flödet fram till en syn (stänger av grinden)."""
    session = _require_session()
    try:
        session.run_to_call()
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _session_payload(session)


@app.post("/api/session/round")
def session_round() -> dict:
    """Kör flödet fram till omgångens slut (en syn eller en ny omgång)."""
    session = _require_session()
    try:
        session.run_to_round_end()
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _session_payload(session)


@app.post("/api/session/end")
def session_end() -> dict:
    """Spela hela matchen klart, tills någon står kvar som vinnare."""
    session = _require_session()
    try:
        session.run_to_end()
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _session_payload(session)


@app.post("/api/session/stop")
def session_stop() -> dict:
    session = _require_session()
    session.stop()
    return _session_payload(session)


# -- Batchkörning: många matcher för statistik -----------------------------
#
# En match är hundratals LLM-anrop och tar minuter. Att köra hela serien i en
# synkron HTTP-begäran skulle blockera i upp till en timme. Därför körs serien i
# en bakgrundstråd och klienten följer den med statuspollning.


class MatchRequest(BaseModel):
    roles: list[str] | None = Field(
        default=None,
        description="Roller som spelar. Standard: spelarna som är aktiva.",
    )
    count: int = Field(
        5,
        ge=1,
        le=MAX_MATCHES,
        description=f"Antal matcher (högst {MAX_MATCHES})",
    )
    lives: int = Field(3, ge=1, le=10)
    decide_with_llm: bool = Field(
        False,
        description=(
            "Låt modellen välja dragen. False ger regelspelare enligt "
            "BasePolicy: snabbt, deterministiskt och utan kvotförbrukning."
        ),
    )
    read_with_llm: bool = Field(
        False,
        description=(
            "Låt modellen bedöma motståndarna. False räknar sekreterarens "
            "aritmetik bilden i stället."
        ),
    )
    check_in: bool = Field(
        True,
        description=(
            "Checka in loggfilen till loggrepet på GitHub när serien är klar. "
            "Alltid på: serier ska hamna i git, inte bara på disk. Fältet finns "
            "kvar för äldre klienter men styr inget — servern checkar alltid in."
        ),
    )


class _MatchJob:
    """Ett bakgrundsjobb som spelar en serie matcher."""

    def __init__(
        self,
        roles: list[str],
        count: int,
        lives: int,
        check_in: bool = False,
        decide_with_llm: bool = True,
        read_with_llm: bool = True,
    ):
        self.roles = roles
        self.count = count
        self.lives = lives
        self.check_in = check_in
        self.decide_with_llm = decide_with_llm
        self.read_with_llm = read_with_llm
        self.done = 0
        self.records: list[GameRecord] = []
        #: Matcher som inte kunde spelas klart. Serien fortsätter ändå.
        self.failures: list[dict] = []
        self.error: str | None = None
        self.push_status: str | None = None
        #: Redan sagts att loggen är för stor att checka in. En varning räcker.
        self.size_warned = False
        #: När serien startade och när sista matchen var klar (epoch-sekunder).
        self.started_at = time.time()
        self.finished_at: float | None = None
        #: Pågående matcher: {"game", "round", "alive"}. En match tar minuter,
        #: så statusraden behöver något som rör sig medan den spelas.
        self.live: dict[int, dict] = {}
        self.file: Path = _current_match_file
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _open_log(self) -> tuple[Path, logrepo.LogRepo | None]:
        """Välj fil för serien och en loggreps-klon.

        Incheckning är alltid på: serier ska hamna i git. Går den inte att
        starta (token saknas, fjärren onåbar, MEIER_LOGS_PUSH=0) sparas serien
        i stället lokalt i /workspace, och statusraden säger var.
        """
        global _current_match_file
        repo: logrepo.LogRepo | None = None
        if not logrepo.push_enabled():
            # MEIER_LOGS_PUSH=0 stänger av incheckningen på riktigt. Det är en
            # nödbroms för tester och för en trasig fjärr, inte ett val i UI:t.
            self.push_status = "Incheckning avstängd (MEIER_LOGS_PUSH=0)."
        else:
            repo = logrepo.LogRepo()
            try:
                repo.ensure_clone()
                repo.sync()
            except logrepo.LogRepoError as exc:
                self.push_status = f"Incheckning avstängd: {exc}"
                repo = None
        if repo is not None:
            path = logrepo.series_dir(repo.directory) / logrepo.series_filename()
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.push_status = f"Kunde inte skapa {path.parent}: {exc}"
        else:
            # Den lokala reserven ligger kvar platt: den är en undantagskatalog
            # i /workspace, inte loggrepet, och inget man bläddrar i.
            path = _local_log_dir() / logrepo.series_filename()
            # En lokal serie får eget namn, så att en ny körning inte skriver
            # över den förra. Incheckade serier har redan datum i namnet.
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.push_status = f"Kunde inte skapa {path.parent}: {exc}"
            if self.push_status and not self.push_status.startswith("Incheckning avstängd (MEIER_LOGS_PUSH"):
                # Incheckningen gick inte att starta. Säg var serien hamnar i
                # stället, så att den går att hitta efter en omstart.
                self.push_status = f"{self.push_status} Serien sparas lokalt i {path.parent}"
        self.file = path
        _current_match_file = path
        _remember_series(path, self.count, self.started_at)
        return path, repo

    def _run(self) -> None:
        repo: logrepo.LogRepo | None = None
        try:
            path, repo = self._open_log()
            # Skriv protokollet radvis medan serien spelas, så att nedladdningen
            # fungerar även innan hela serien är klar.
            with open(path, "w", encoding="utf-8") as fh:
                for rec in run_matches(
                    self.roles,
                    self.count,
                    lives=self.lives,
                    decide_with_llm=self.decide_with_llm,
                    read_with_llm=self.read_with_llm,
                    on_match_progress=self._on_match_progress,
                    on_match_done=self._on_match_done,
                ):
                    data = rec.to_dict()
                    with self.lock:
                        if data.get("failed"):
                            self.failures.append(data)
                        else:
                            self.records.append(rec)
                        self.done += 1
                    fh.write(json.dumps(data, ensure_ascii=False) + "\n")
                    fh.flush()
                    self._note_size()
        except Exception as exc:  # pragma: no cover - skyddsnät
            self.error = f"Oväntat fel: {exc}"
        finally:
            with self.lock:
                self.finished_at = time.time()
                self.live.clear()
            _remember_series_end(self.finished_at)
            if repo is not None:
                self._finish_check_in(repo)
            self.running = False

    def _on_match_progress(self, game: int, round_no: int, alive: int) -> None:
        """En match har bytt omgång. Spara läget så statusraden kan visa det."""
        with self.lock:
            self.live[game] = {"game": game, "round": round_no, "alive": alive}

    def _on_match_done(self, game: int) -> None:
        """Matchen är slut och ska bort ur live-listan direkt.

        Anropas från tråden som spelade matchen, innan skrivloopen hunnit
        skriva raden till fil.
        """
        with self.lock:
            self.live.pop(game, None)

    def _note_size(self) -> None:
        """Säg till i statusraden när loggen blivit för stor att checka in.

        Filen skrivs klart ändå; det är bara incheckningen som hoppas över.
        Beskedet ska komma medan serien spelas, inte först när den är slut.
        """
        if self.size_warned or self.file is None:
            return
        try:
            size = self.file.stat().st_size
        except OSError:
            return
        if size <= logrepo.MAX_COMMIT_BYTES:
            return
        self.size_warned = True
        with self.lock:
            self.push_status = logrepo.oversized_message(self.file, size)

    def _finish_check_in(self, repo: logrepo.LogRepo) -> None:
        """Se till att hela serien ligger på fjärren när den är klar.

        Loggen checkas in här och inte efter varje match: en serie på 1000
        matcher blev 1000 commits med nästan samma fil i varje, och repot växte
        till flera gigabyte. Avbröts serien i förtid checkas det som skrivits in
        ändå.
        """
        if self.file is None:
            return
        msg = f"Meier: serien klar ({self.done}/{self.count})"
        try:
            status = repo.commit_and_push(self.file, msg, push=True)
            if status.startswith("Inga ändringar"):
                status = repo.push_pending()
        except Exception as exc:  # pragma: no cover - skyddsnät
            # Får aldrig fälla tråden: då blir serien stående som pågående.
            status = f"Sista incheckningen misslyckades: {exc}"
        with self.lock:
            self.push_status = status

    def status(self, include_records: bool = True) -> dict:
        """Läget för serien. ``include_records=False`` utelämnar matchlistan.

        Statuspollningen går var tredje sekund. För en serie på 1000 matcher är
        listan den tunga delen, och den behövs bara när någon fäller upp den.
        """
        with self.lock:
            # Serien spelas i ordning, men en återläst fil kan ligga i en annan
            # ordning. Visa matcherna i matchnummer, så att listan blir läsbar.
            snapshot = [rec.to_dict() for rec in sorted(self.records, key=lambda r: r.game)]
            failures = list(self.failures)
            live = sorted(self.live.values(), key=lambda m: m["game"])
            started_at = self.started_at
            finished_at = self.finished_at
        summary = summarize(snapshot + failures) if snapshot or failures else None
        data = {
            "kvitto": _serie_kvitto(
                snapshot + failures,
                summary,
                count=self.count,
                från=started_at,
                till=finished_at,
            )
            if summary
            else None,
            "running": self.running,
            "done": self.done,
            "count": self.count,
            "error": self.error,
            "push_status": self.push_status,
            "file": self.file.name,
            "games": len(snapshot),
            "failures": failures,
            "summary": summary,
            "live": live,
            "started_at": started_at,
            "finished_at": finished_at,
            "download_url": "/api/matches/download",
            # Detaljvyn hämtar händelserna per match härifrån, i stället för
            # att få alla 1800 händelser i varje statuspoll.
            "source": self.file.name,
        }
        if include_records:
            data["records"] = snapshot
        return data


_match_job: _MatchJob | None = None


@app.post("/api/matches/run")
def matches_run(req: MatchRequest) -> dict:
    """Starta en serie matcher i bakgrunden. Följ den med /api/matches/status."""
    global _match_job
    roles = req.roles if req.roles is not None else _active.keys()
    for key in roles:
        if key not in ROSTER:
            raise HTTPException(status_code=400, detail=f"Okänd roll: {key}")
    if len(roles) < 2:
        raise HTTPException(status_code=400, detail="Minst två roller krävs")
    if _match_job is not None and _match_job.running:
        raise HTTPException(status_code=409, detail="En matchserie kör redan.")

    _match_job = _MatchJob(
        roles,
        req.count,
        req.lives,
        check_in=req.check_in,
        decide_with_llm=req.decide_with_llm,
        read_with_llm=req.read_with_llm,
    )
    _match_job.thread.start()
    return _match_job.status()


@app.get("/api/matches/status")
def matches_status(records: bool = True) -> dict:
    """Läget för den senaste (eller pågående) matchserien.

    Efter en omstart finns inget jobb i minnet. Då läses serien tillbaka från
    filen i stället, så att status, nedladdning och sammanfattning fortsätter
    fungera. Tidigare gavs 404 och serien såg förlorad ut fast den låg kvar.

    ``records=false`` ger bara läget och sammanfattningen. Klienten pollar var
    tredje sekund och hämtar matchlistan för sig (/api/matches/list) när den
    behövs, så att en serie på 1000 matcher inte skickar tiotals megabyte i
    varje poll.
    """
    if _match_job is None:
        return _status_from_file(include_records=records)
    return _match_job.status(include_records=records)


#: En serie på tusentals matcher läses annars om vid varje poll. Filen ändras
#: bara medan serien spelas, så resultatet sparas per (namn, mtime, storlek).
_file_status_cache: tuple[tuple, dict] | None = None


def _status_from_file(include_records: bool = True) -> dict:
    """Bygg en statusrad ur den senaste seriefilen, för visning efter omstart."""
    global _file_status_cache
    path = _match_file()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Ingen matchserie startad.")
    stat = path.stat()
    key = (path.name, stat.st_mtime_ns, stat.st_size)
    if _file_status_cache is None or _file_status_cache[0] != key:
        _file_status_cache = (key, _read_status(path))
    data = dict(_file_status_cache[1])
    if not include_records:
        data.pop("records", None)
    return data


def _read_status(path: Path) -> dict:
    records: list[dict] = []
    failures: list[dict] = []
    for rec in read_jsonl(path):
        (failures if rec.get("failed") else records).append(rec)
    # Filen skrivs i den ordning matcherna blev klara. Den som läser vill se dem i
    # matchnummer, precis som den levande listan.
    records.sort(key=lambda r: r.get("game") or 0)
    failures.sort(key=lambda r: r.get("game") or 0)
    # Antalet matcher i serien står i pekfilen. Faller tillbaka på antalet
    # rader om pekfilen saknas, t.ex. för en serie spelad före den infördes.
    info = _last_series_info()
    count = _last_series_count() or len(records) + len(failures)
    # Tiderna finns i pekfilen. Saknas de (äldre serie) visas ingen tid alls
    # hellre än en påhittad.
    started_at = info.get("started_at") if isinstance(info.get("started_at"), (int, float)) else None
    finished_at = info.get("finished_at") if isinstance(info.get("finished_at"), (int, float)) else None
    return {
        "running": False,
        "done": len(records) + len(failures),
        "count": count,
        "error": None,
        "push_status": None,
        "file": path.name,
        "games": len(records),
        "failures": failures,
        # Händelserna hämtas per match när raden fälls upp. Utan det här blir
        # en serie på 1000 matcher ~70 MB i varje svar.
        "records": [_list_row(rec) for rec in records],
        "summary": summarize(records + failures) if records or failures else None,
        "kvitto": _serie_kvitto(
            records + failures,
            summarize(records + failures) if records or failures else None,
            count=count,
            från=started_at,
            till=finished_at,
        ),
        "live": [],
        "started_at": started_at,
        "finished_at": finished_at,
        "download_url": "/api/matches/download",
        "restored": True,
        "source": path.name,
    }


#: Fält som bara hör hemma i protokollet, inte i matchningslistan. Raderna i
#: listan behöver bara vinnare, omgångar och siffror; händelserna och
#: motståndarbilderna hämtas per match när raden fälls upp.
_LIST_OMIT = ("events", "reads")


def _list_row(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k not in _LIST_OMIT}


@app.get("/api/matches/list")
def matches_list() -> dict:
    """Matcherna i serien, en rad per match, utan händelselistan.

    Listan i fliken behöver bara vinnare, omgångar och spelarsiffror; händelserna
    hämtas per match när raden fälls upp (/api/analysis/match). Skickas allt
    blir en serie på 1000 matcher omkring 70 MB, och webbläsaren orkar inte
    bygga listan.
    """
    data = matches_status(records=True)
    return {
        "source": data.get("source"),
        "count": data.get("count"),
        "games": data.get("games"),
        "records": [_list_row(rec) for rec in data.get("records") or []],
    }


@app.get("/api/matches/summary")
def matches_summary() -> dict:
    """Sammanfatta den senaste batchkörningen."""
    path = _match_file()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Ingen batchkörning gjord ännu.")
    return summarize(read_jsonl(path))


@app.get("/api/matches/download")
def matches_download() -> FileResponse:
    """Ladda ner protokollet från den senaste batchkörningen (JSONL)."""
    path = _match_file()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Ingen batchkörning gjord ännu.")
    return FileResponse(
        path,
        media_type="application/x-ndjson",
        filename=path.name,
    )


@app.get("/api/matches/logrepo")
def matches_logrepo() -> dict:
    """Om loggrepet är konfigurerat för automatisk incheckning."""
    repo = logrepo.LogRepo()
    return {
        "ready": repo.ready(),
        "push_enabled": logrepo.push_enabled(),
        "dir": str(repo.directory),
        "repo": logrepo.logs_repo(),
    }


@app.get("/api/quota")
def quota_state() -> dict:
    """Dagskvoten för Gemini: använt, kvar och när den fylls på.

    Google redovisar inte återstående kvot i något API, så siffrorna bygger på
    vår egen räkning (``meier/quota.py``) och gränsen för fri nivå. Ett 429
    som säger att dygnstaket är nått sparas med Googles egen väntetid.
    """
    try:
        model = LLMClient().config.model
    except LLMError:
        model = None
    return quota.snapshot(model)


# -- Analys: ställ frågor mot insamlade matchprotokoll ---------------------
#
# Användaren väljer en eller flera loggar som redan checkats in i loggrepet.
# De sammanställs till en kompakt digest som en LLM får svara på frågor om.
# Digesten hålls liten med flit: hela händelseloggarna ryms inte i
# modellkontexten.

_store = analysis.AnalysisStore()


def _count_lines(path: Path) -> int:
    """Antal spelade matcher i en JSONL-fil.

    Bara protokoll i en version vi känner igen räknas. En logg från en äldre
    protokollversion visas därför som 0 matcher i listan i stället för att se
    ut som en serie som går att analysera men ger tomma svar. Rader som
    markerats som misslyckade räknas inte heller.
    """
    from ..protocol import is_supported

    ok = 0
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if is_supported(rec) and not rec.get("failed"):
                    ok += 1
    except OSError:
        return 0
    return ok


@app.get("/api/analysis/data")
def analysis_data() -> dict:
    """Vad som finns inläst: antal matcher, källor, tabeller och datamodellen."""
    info = _store.info()
    digest = _store.digest()
    return {
        **info,
        "source_labels": [logrepo.series_label(s) for s in info["sources"]],
        "source_times": {s: logrepo.series_epoch(s) for s in info["sources"]},
        "digest": digest,
        "digest_text": analysis.render_digest_text(digest),
        "schema": digest.get("schema") or {},
        "schema_text": tables.render_schema(),
        "table_rows": digest.get("table_rows") or {},
    }


@app.get("/api/analysis/logs")
def analysis_logs() -> dict:
    """Lista loggar: de incheckade i loggrepet och de lokala i /workspace."""
    repo = logrepo.LogRepo()
    logs: list[dict] = []
    if repo.is_repo():
        try:
            logs = repo.list_logs()
        except logrepo.LogRepoError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    local = _local_log_files()
    known = {e["name"] for e in logs}
    # En lokal serie kan heta samma sak som en incheckad (samma tidsstämpel),
    # då vinner den incheckade. Ordningen blir den nyaste serien först, oavsett
    # om den ligger i loggrepet eller bara lokalt.
    logs = logrepo.newest_first(logs + [e for e in local if e["name"] not in known])
    loaded = set(_store.sources())
    for entry in logs:
        entry["games"] = _count_lines(_path_for_log(entry))
        entry["loaded"] = entry["name"] in loaded
    return {"ready": True, "logs": logs, "local_dir": str(_local_log_dir())}


def _source_records(source: str) -> list[dict]:
    """Protokollen för en källa, från minnet om den är inläst, annars från disk.

    Detaljvyn ska fungera även för en serie som inte är inläst i analysen, och
    efter en omstart då butiken är tom. Filen läses då direkt, med samma
    versionskontroll som analysen använder: en post i en äldre version visas
    inte alls, i stället för att visas halvt.
    """
    records = _store.records_for(source)
    if records:
        return records
    for entry in _local_log_files():
        if entry["name"] == source:
            return _supported_records(_local_log_dir() / source)
    try:
        return _supported_records(logrepo.LogRepo().log_path(source))
    except (logrepo.LogRepoError, FileNotFoundError, ValueError):
        return []


def _supported_records(path: Path) -> list[dict]:
    """Bara poster i en protokollversion vi kan läsa."""
    from ..protocol import is_supported

    return [rec for rec in read_jsonl(path) if is_supported(rec)]


@app.get("/api/analysis/matches")
def analysis_matches(source: str) -> dict:
    """Matcherna i en källa, för detaljvyn i flikarna.

    Svaret är en lätt lista utan händelser. Händelserna hämtas per match med
    ``/api/analysis/match``, så att en stor serie inte skickas i onödan.
    """
    records = _source_records(source)
    if not records:
        raise HTTPException(status_code=404, detail=f"Källan finns inte: {source}")
    return {
        "source": source,
        "games": len(records),
        "matches": [match_brief(i, rec) for i, rec in enumerate(records, start=1)],
    }


@app.get("/api/analysis/match")
def analysis_match(source: str, game: int) -> dict:
    """En match med alla sina händelser, för utvikning till omgång och händelse."""
    records = _source_records(source)
    if not records:
        raise HTTPException(status_code=404, detail=f"Källan finns inte: {source}")
    for i, rec in enumerate(records, start=1):
        if (rec.get("game") or i) == game:
            return {
                "source": source,
                "match": match_detail(rec),
            }
    raise HTTPException(status_code=404, detail=f"Matchen finns inte: {game}")


def _local_log_files() -> list[dict]:
    """JSONL-serier i den lokala katalogen, nyaste först.

    Simuleringskörningarna ligger i samma katalog men hoppas över: de är en rad
    per simulering, inte ett matchprotokoll, och ger inga tabeller i analysen.
    """
    directory = _local_log_dir()
    out: list[dict] = []
    if not directory.is_dir():
        return out
    for p in sorted(directory.glob("*.jsonl")):
        if p.name.startswith(simulering.FILPREFIX):
            continue
        try:
            stat = p.stat()
        except OSError:
            continue
        out.append(
            {
                "name": p.name,
                "label": logrepo.series_label(p.name),
                "started_at": logrepo.series_epoch(p.name),
                "size": stat.st_size,
                "modified": int(stat.st_mtime),
                "local": True,
            }
        )
    return logrepo.newest_first(out)


def _path_for_log(entry: dict) -> Path:
    """Sökvägen till en logg, antingen i loggrepet eller lokalt."""
    if entry.get("local"):
        return _local_log_dir() / entry["name"]
    return logrepo.series_dir(logrepo.LogRepo().directory) / entry["name"]


class _SelectLogsRequest(BaseModel):
    names: list[str] = Field(default_factory=list, description="Valda loggfilnamn")


@app.post("/api/analysis/select")
def analysis_select(req: _SelectLogsRequest) -> dict:
    """Sätt vilka loggar som är inlästa. Valda läses in, övriga tas bort."""
    repo = logrepo.LogRepo()
    local_names = {e["name"]: e for e in _local_log_files()}
    wanted = list(dict.fromkeys(req.names))
    loaded = set(_store.sources())
    for name in wanted:
        if name in loaded:
            continue
        try:
            if name in local_names:
                path = _local_log_dir() / name
            else:
                path = repo.log_path(name)
        except logrepo.LogRepoError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        _store.add_file(path)
    for name in loaded:
        if name not in wanted:
            _store.remove(name)
    return _store.info()


class _DeleteLogsRequest(BaseModel):
    names: list[str] = Field(default_factory=list, description="Loggfilnamn som ska bort")


@app.post("/api/analysis/delete")
def analysis_delete(req: _DeleteLogsRequest) -> dict:
    """Ta bort loggar helt: ur loggrepet (commit + push) och från disk.

    Borttagningen gäller filen, inte bara inläsningen. En logg som raderas här
    försvinner därför också från GitHub, och det går inte att ångra. Gränssnittet
    frågar en gång extra innan det anropar den här vägen.
    """
    global _current_match_file
    names = list(dict.fromkeys(n for n in req.names if n))
    if not names:
        raise HTTPException(status_code=400, detail="Inga loggar angivna.")
    try:
        for name in names:
            logrepo.check_name(name)
    except logrepo.LogRepoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if _match_job is not None and _match_job.running and _match_job.file.name in names:
        raise HTTPException(
            status_code=409,
            detail="Serien som spelas just nu skriver till den loggen.",
        )

    repo = logrepo.LogRepo()
    local_dir = _local_log_dir()
    in_repo = [n for n in names if (logrepo.series_dir(repo.directory) / n).is_file()]
    local = [n for n in names if (local_dir / n).is_file()]
    if not in_repo and not local:
        raise HTTPException(status_code=404, detail="Loggarna finns inte längre.")

    for name in names:
        _store.remove(name)
    for name in local:
        try:
            (local_dir / name).unlink()
        except OSError as exc:
            raise HTTPException(
                status_code=500, detail=f"Kunde inte ta bort {name}: {exc}"
            ) from exc
    status = ""
    if in_repo:
        status = repo.delete_logs(in_repo, f"Meier: tar bort {len(in_repo)} logg(ar)")
    if _current_match_file.name in names:
        # Serien som fliken Matchserie pekar på finns inte längre. Släpp
        # pekfilen, så att fliken säger "ingen serie" i stället för att leta
        # efter en fil som är borta.
        _current_match_file = local_dir / "meier_matches.jsonl"
        try:
            _last_series_path().unlink()
        except OSError:
            pass
    return {
        "deleted": names,
        "in_repo": in_repo,
        "local": local,
        "status": status,
        **_store.info(),
    }


def _run_query(table_data: dict, spec: dict, schema: dict) -> dict:
    """Kör en fråga och lämna tabellen som den är, plus textvyn.

    Felen går tillbaka precis som frågespråket skriver dem – de räknar upp
    kolumnerna som finns – så att frågan går att rätta i verktyget.
    """
    try:
        result = query.run(table_data, spec, schema=schema)
    except query.QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**result, "text": query.render(result)}


class AnalysisAskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Frågan till analysen")


@app.post("/api/analysis/ask")
def analysis_ask(req: AnalysisAskRequest) -> dict:
    """Ställ en fråga mot det inlästa materialet och få svar (+ ev. diagram)."""
    if not _store.snapshot():
        raise HTTPException(
            status_code=400,
            detail="Inget material inläst. Markera en eller flera loggar i listan ovan.",
        )
    try:
        result = analysis.ask(_store.tables(), _store.digest(), req.question)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


class QueryRequest(BaseModel):
    query: dict = Field(..., description="Frågan: tabell, filter, gruppering och mått")


@app.post("/api/analysis/query")
def analysis_query(req: QueryRequest) -> dict:
    """Kör en fråga direkt mot materialet. Ingen modell, inga tokens."""
    if not _store.snapshot():
        raise HTTPException(
            status_code=400,
            detail="Inget material inläst. Markera en eller flera loggar i listan ovan.",
        )
    return _run_query(_store.tables(), req.query, tables.TABLES)


# -- Spelarsimulering: många simuleringar med ny dragning av slumpspelarna --------
#
# Skillnaden mot matchserien är vad som sparas. Serien skriver varje match med
# alla händelser; simuleringen skriver en rad per simulering med den dragna profilen
# och nyckeltalen. Körningen checkas in samlad när alla simuleringar är klara,
# under simuleringar/ i loggrepet — skilt från serieloggarna, eftersom det är
# ett annat slags innehåll. Den lokala kopian ligger kvar för nedladdning.

_SIM_POINTER = "last-sim.json"


def _sim_pointer_path() -> Path:
    return _local_log_dir() / _SIM_POINTER


def _write_sim_pointer(data: dict) -> None:
    try:
        _sim_pointer_path().parent.mkdir(parents=True, exist_ok=True)
        _sim_pointer_path().write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        # Pekfilen är en bekvämlighet. Går den inte att skriva ligger raderna
        # ändå kvar i filen.
        pass


def _sim_pointer() -> dict:
    try:
        data = json.loads(_sim_pointer_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _sim_file() -> Path | None:
    if _sim_job is not None and _sim_job.file is not None:
        return _sim_job.file
    info = _sim_pointer()
    path = info.get("file")
    return Path(path) if path else None


class SimRequest(BaseModel):
    simulations: int = Field(
        5, ge=1, le=200, description="Antal simuleringar (högst 200)"
    )
    matches: int = Field(
        20, ge=1, le=MAX_MATCHES, description="Matcher i varje simulering"
    )
    lives: int = Field(3, ge=1, le=10)
    decide_with_llm: bool = Field(
        False, description="Låt modellen välja dragen. Annars grundtaktiken."
    )
    read_with_llm: bool = Field(
        False, description="Låt modellen bedöma motståndarna. Annars räknas bilden."
    )
    roles: list[str] | None = Field(
        None,
        description=(
            "Spelarna vid bordet. Utan den spelas standardbordet: "
            "räkneregelspelaren och slumpspelarna."
        ),
    )


class _SimJob:
    """Bakgrundsjobb som spelar många simuleringar och sparar en rad per simulering."""

    def __init__(
        self,
        simulations: int,
        matches: int,
        lives: int,
        decide_with_llm: bool,
        read_with_llm: bool,
        roles: list[str] | None = None,
    ):
        self.simulations = simulations
        self.matches = matches
        self.lives = lives
        self.decide_with_llm = decide_with_llm
        self.read_with_llm = read_with_llm
        self.roles = list(roles) if roles else simulering.bordet()
        self.rows: list[dict] = []
        self.done = 0
        self.error: str | None = None
        #: Simuleringen och matchen som spelas just nu, till statusraden.
        self.current = 0
        self.match_no = 0
        self.file: Path | None = None
        self.push_status: str | None = None
        self.started_at = time.time()
        self.finished_at: float | None = None
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            path = _local_log_dir() / simulering.filnamn(self.started_at)
            path.parent.mkdir(parents=True, exist_ok=True)
            self.file = path
            _write_sim_pointer(
                {
                    "file": str(path),
                    "simulations": self.simulations,
                    "started_at": self.started_at,
                }
            )
            with open(path, "w", encoding="utf-8") as fh:
                for row in simulering.kör_simuleringar(
                    simuleringar=self.simulations,
                    matcher=self.matches,
                    liv=self.lives,
                    decide_with_llm=self.decide_with_llm,
                    read_with_llm=self.read_with_llm,
                    roller=self.roles,
                    on_progress=self._on_progress,
                ):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    fh.flush()
                    with self.lock:
                        self.rows.append(row)
                        self.done += 1
            self.push_status = simulering.checka_in(
                path, antal=self.simulations, matcher=self.matches
            )
        except Exception as exc:  # pragma: no cover - skyddsnät
            self.error = f"Oväntat fel: {exc}"
        finally:
            with self.lock:
                self.finished_at = time.time()
                self.running = False
            info = _sim_pointer()
            if info:
                info["finished_at"] = self.finished_at
                info["push_status"] = self.push_status
                _write_sim_pointer(info)

    def _on_progress(self, nr: int, match_nr: int, antal: int) -> None:
        with self.lock:
            self.current = nr
            self.match_no = match_nr

    def status(self, från: int = 0) -> dict:
        with self.lock:
            rows = list(self.rows)
            return {
                "running": self.running,
                "done": self.done,
                "count": self.simulations,
                "matches": self.matches,
                "lives": self.lives,
                "current": self.current,
                "match_no": self.match_no,
                "error": self.error,
                "file": self.file.name if self.file else None,
                "rows": rows[max(0, från):],
                "push_status": self.push_status,
                "sim_folder": simulering.MAPPA,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "download_url": "/api/sim/download",
            }


_sim_job: _SimJob | None = None


@app.get("/api/sim/bord")
def sim_bord() -> dict:
    """Standardbordet för simuleringen, och alla spelare som går att välja."""
    return {"bord": simulering.bordet(), "all": role_keys(), "min": 2}


def _tusental(tal: int) -> str:
    """Ett heltal med vanligt mellanslag som tusentalsavgränsare."""
    return f"{tal:,}".replace(",", " ")


@app.post("/api/sim/run")
def sim_run(req: SimRequest) -> dict:
    """Starta en simuleringskörning i bakgrunden. Följ den med /api/sim/status.

    Bordet är ``req.roles`` om det ges, annars :func:`meier.simulering.bordet`:
    Axel och slumpspelarna. Valet i fliken Spelarna styr inte simuleringen; den
    har sitt eget bord.
    """
    global _sim_job
    roles = req.roles if req.roles else simulering.bordet()
    for key in roles:
        if key not in ROSTER:
            raise HTTPException(status_code=400, detail=f"Okänd roll: {key}")
    if len(roles) < 2:
        raise HTTPException(status_code=400, detail="Minst två roller krävs")
    totalt = req.simulations * req.matches
    if totalt > MAX_SIM_MATCHES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Högst {_tusental(MAX_SIM_MATCHES)} matcher per körning: "
                f"{req.simulations} × {req.matches} = {_tusental(totalt)}. "
                "Dela upp körningen i flera."
            ),
        )
    if _sim_job is not None and _sim_job.running:
        raise HTTPException(status_code=409, detail="En simulering kör redan.")

    _sim_job = _SimJob(
        req.simulations,
        req.matches,
        req.lives,
        req.decide_with_llm,
        req.read_with_llm,
        roles,
    )
    _sim_job.thread.start()
    return _sim_job.status()


@app.get("/api/sim/status")
def sim_status(från: int = 0) -> dict:
    """Läget för simuleringen, och raderna från simuleringarna som är klara.

    Efter en omstart finns inget jobb i minnet. Då läses raderna tillbaka från
    filen via pekfilen, så att resultatet inte ser förlorat ut.

    ``från`` hoppar över rader som klienten redan har. Gränssnittet frågar
    varannan sekund och behöver bara det som är nytt; utan det bär varje svar
    hela filen, och den växer med antalet simuleringar.
    """
    if _sim_job is not None:
        return _sim_job.status(från)
    return _sim_status_from_file(från)


def _sim_status_from_file(från: int = 0) -> dict:
    info = _sim_pointer()
    path = _sim_file()
    rows: list[dict] = []
    if path is not None and path.is_file():
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        rows.append(json.loads(line))
        except (OSError, ValueError):
            rows = []
    return {
        "running": False,
        "done": len(rows),
        "count": info.get("simulations") or len(rows),
        "matches": rows[0].get("matcher") if rows else None,
        "lives": rows[0].get("liv") if rows else None,
        "current": 0,
        "match_no": 0,
        "error": None,
        "file": path.name if path is not None else None,
        "rows": rows[max(0, från):],
        "push_status": info.get("push_status"),
        "sim_folder": simulering.MAPPA,
        "started_at": info.get("started_at"),
        "finished_at": info.get("finished_at"),
        "download_url": "/api/sim/download",
        "restored": True,
    }


@app.get("/api/sim/download")
def sim_download() -> FileResponse:
    """Ladda ner simuleringsraderna (JSONL), en rad per simulering."""
    path = _sim_file()
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="Ingen simulering gjord ännu.")
    return FileResponse(path, media_type="application/x-ndjson", filename=path.name)


# -- Simuleringsanalys: frågor mot de incheckade körningarna --------------------
#
# Samma flöde som matchanalysen – välj källor, ställ en fråga, få svar med de
# frågor som kördes – men mot simuleringsraderna: en rad per simulering, inte
# per match. Materialet ligger under simuleringar/ i loggrepet, skilt från
# serierna, och läses därifrån.

_sim_store = analysis.AnalysisStore(
    parse=simanalys.parse_text,
    build_tables=simanalys.build_many,
    digest_builder=simanalys.build_digest,
    count_key="simulations",
)


def _count_simulations(path: Path) -> int:
    """Antal simuleringsrader i en fil, i en version vi kan läsa."""
    antal = 0
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    if simanalys.is_row(json.loads(line)):
                        antal += 1
                except ValueError:
                    continue
    except OSError:
        return 0
    return antal


def _sim_entry(path: Path, *, local: bool) -> dict:
    try:
        stat = path.stat()
    except OSError:
        stat = None
    # Tidsstämpeln står efter filprefixet, inte först som i serienamnen.
    namn = path.name
    stamp = (
        namn[len(simulering.FILPREFIX):]
        if namn.startswith(simulering.FILPREFIX)
        else namn
    )
    return {
        "name": namn,
        "label": logrepo.series_label(stamp),
        "started_at": logrepo.series_epoch(stamp),
        "size": stat.st_size if stat else 0,
        "modified": int(stat.st_mtime) if stat else 0,
        "local": local,
        "simulations": _count_simulations(path),
    }


def _sim_log_files() -> list[dict]:
    """Simuleringsfiler i loggrepet och lokalt, nyaste först.

    En lokal fil kan heta samma sak som en incheckad (samma tidsstämpel); då
    vinner den incheckade, precis som för serierna.
    """
    out: list[dict] = []
    repo = logrepo.LogRepo()
    if repo.is_repo():
        for p in sorted(simulering.map_path(repo.directory).glob("*.jsonl")):
            out.append(_sim_entry(p, local=False))
    kanda = {e["name"] for e in out}
    for p in sorted(_local_log_dir().glob(f"{simulering.FILPREFIX}*.jsonl")):
        if p.name not in kanda:
            out.append(_sim_entry(p, local=True))
    return logrepo.newest_first(out)


def _sim_path(name: str) -> Path:
    """Sökvägen till en simuleringsfil, i loggrepet eller lokalt."""
    logrepo.check_name(name)
    local = _local_log_dir() / name
    if local.is_file():
        return local
    path = simulering.map_path(logrepo.LogRepo().directory) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Simuleringen finns inte: {name}")
    return path


_SIM_SELECTION = "last-simanalys.json"
_sim_restored = False


def _sim_selection_file() -> Path:
    return _local_log_dir() / _SIM_SELECTION


def _write_sim_selection(names: list[str]) -> None:
    """Kom ihåg valet, så att det överlever en omstart av servern."""
    try:
        path = _sim_selection_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"names": names}, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass  # materialet ligger kvar i minnet; filen är bara en hjälp


def _read_sim_selection() -> list[str]:
    try:
        data = json.loads(_sim_selection_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    names = data.get("names") if isinstance(data, dict) else None
    return [n for n in names or [] if isinstance(n, str)]


def _sim_store_restore() -> None:
    """Läs in förra valet, en gång per process.

    Urvalet ligger i processminnet. Startar servern om står materialet tomt
    medan kryssen i webbläsaren ser satta ut, och då går frågan inte att
    besvara. Namnen sparas därför i en liten fil bredvid körningarna.
    """
    global _sim_restored
    if _sim_restored:
        return
    _sim_restored = True
    sparade = _read_sim_selection()
    kvar: list[str] = []
    for name in sparade:
        try:
            _sim_store.add_file(_sim_path(name))
        except (HTTPException, OSError, logrepo.LogRepoError):
            continue  # filen är borta sedan dess
        kvar.append(name)
    if kvar != sparade:
        _write_sim_selection(kvar)


@app.get("/api/simanalysis/logs")
def simanalysis_logs() -> dict:
    """Lista simuleringskörningarna: de incheckade och de lokala."""
    _sim_store_restore()
    logs = _sim_log_files()
    loaded = set(_sim_store.sources())
    for entry in logs:
        entry["loaded"] = entry["name"] in loaded
    return {"ready": True, "logs": logs, "local_dir": str(_local_log_dir())}


class SimAnalysisSelectRequest(BaseModel):
    names: list[str] = Field(default_factory=list, description="Valda filnamn")


@app.post("/api/simanalysis/select")
def simanalysis_select(req: SimAnalysisSelectRequest) -> dict:
    """Sätt vilka körningar som är inlästa. Valda läses in, övriga tas bort."""
    _sim_store_restore()
    wanted = list(dict.fromkeys(n for n in req.names if n))
    loaded = set(_sim_store.sources())
    for name in wanted:
        if name in loaded:
            continue
        try:
            path = _sim_path(name)
        except logrepo.LogRepoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _sim_store.add_file(path)
    for name in loaded:
        if name not in wanted:
            _sim_store.remove(name)
    _write_sim_selection([n for n in wanted if n in set(_sim_store.sources())])
    return _sim_store.info()


@app.get("/api/simanalysis/data")
def simanalysis_data() -> dict:
    """Vad som finns inläst: antal simuleringar, tabeller och datamodellen."""
    _sim_store_restore()
    info = _sim_store.info()
    digest = _sim_store.digest()
    return {
        **info,
        "digest": digest,
        "digest_text": simanalys.render_digest_text(digest),
        "schema": digest.get("schema") or {},
        "schema_text": simanalys.render_schema(),
        "table_rows": digest.get("table_rows") or {},
    }


class SimAnalysisAskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Frågan till analysen")


@app.post("/api/simanalysis/ask")
def simanalysis_ask(req: SimAnalysisAskRequest) -> dict:
    """Ställ en fråga mot simuleringsmaterialet och få svar (+ ev. diagram)."""
    _sim_store_restore()
    if not _sim_store.snapshot():
        raise HTTPException(
            status_code=400,
            detail="Inget material inläst. Markera en eller flera körningar i listan ovan.",
        )
    try:
        result = simanalys.ask(_sim_store.tables(), _sim_store.digest(), req.question)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"LLM-fel: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@app.post("/api/simanalysis/query")
def simanalysis_query(req: QueryRequest) -> dict:
    """Kör en fråga direkt mot simuleringsmaterialet. Ingen modell."""
    _sim_store_restore()
    if not _sim_store.snapshot():
        raise HTTPException(
            status_code=400,
            detail="Inget material inläst. Markera en eller flera körningar i listan ovan.",
        )
    return _run_query(_sim_store.tables(), req.query, simanalys.TABLES)


app.mount("/static", NoCacheStaticFiles(directory=STATIC_DIR), name="static")