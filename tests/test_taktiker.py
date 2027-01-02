"""De sex speltaktikerna: att de går att läsa och att de skiljer sig.

Proven mäter inte spel. De ser till att en fil är läsbar, att två taktiker inte
är samma taktik i förklädnad, och att en LLM-spelare får olika text beroende på
vilken taktik profilen pekar på.
"""

from dataclasses import fields

from meier.agents.roster import ROSTER
from meier.taktik import TAKTIKER, Tal, ladda_taktik, taktik_text

FILER = sorted(TAKTIKER.glob("*.yaml"))
TAKTIKER_NAMN = [p.stem for p in FILER]


def _tal(taktik) -> dict[str, float]:
    return {f.name: getattr(taktik.tal, f.name) for f in fields(Tal)}


def test_filnamnet_och_taktiknamnet_stammer():
    assert "default" in TAKTIKER_NAMN
    for path in FILER:
        assert ladda_taktik(path).namn == path.stem


def test_alla_taktiker_har_en_beskrivning_som_ar_en_mening():
    for path in FILER:
        text = ladda_taktik(path).beskrivning
        assert text, f"{path.stem} saknar beskrivning"
        assert text.endswith("."), f"{path.stem}: beskrivningen slutar inte med punkt"


def test_de_fyra_nya_skiljer_sig_fran_bastaktiken():
    # Minst tre av fem tal ska vara egna, annars är det samma taktik.
    bastaktik = _tal(ladda_taktik(TAKTIKER / "default.yaml"))
    for path in FILER:
        if path.stem == "default":
            continue
        egen = _tal(ladda_taktik(path))
        olika = [n for n in bastaktik if abs(egen[n] - bastaktik[n]) > 1e-9]
        assert len(olika) >= 3, f"{path.stem} liknar bastaktiken för mycket: {olika}"


def test_ingen_taktik_ar_en_kopia_av_en_annan():
    """Två taktiker är samma taktik bara om talen och flaggan är lika.

    ``listig`` har ``beräknande``s tal med flit: den skiljer sig i flaggan, och
    det är hela poängen med paret Helge/Inga. Minnet kan inte längre skilja två
    taktiker åt, för det ligger i profilen.
    """
    sedda: dict[tuple, str] = {}
    for path in FILER:
        taktik = ladda_taktik(path)
        nyckel = (tuple(sorted(_tal(taktik).items())), taktik.sätt_att_bluffa)
        assert nyckel not in sedda, f"{path.stem} är samma taktik som {sedda[nyckel]}"
        sedda[nyckel] = path.stem


def test_varje_profil_pekar_pa_en_taktik_som_finns():
    for nyckel, profil in ROSTER.items():
        assert profil.taktik.namn, f"{nyckel} saknar taktik"
        assert (TAKTIKER / f"{profil.taktik.namn}.yaml").exists()


def test_axel_behaller_bastaktiken_och_de_andra_har_egna():
    """Alla utom Axel har en egen taktik. Två par delar, av egna skäl.

    Filip, Görel och Helge delar ``beräknande``. David och Johan delar
    ``oberäknelig``: deras skillnad är minnet, och det ligger i profilen.
    """
    assert ROSTER["axel"].taktik.namn == "default"
    andras = [
        p.taktik.namn for k, p in ROSTER.items() if k != "axel" and not p.slump
    ]
    assert all(namn != "default" for namn in andras), andras
    delade = [namn for namn in set(andras) if andras.count(namn) > 1]
    assert sorted(delade) == ["beräknande", "oberäknelig"], (
        f"fler spelare delar taktik än Filip, Görel och Helge och paret "
        f"David/Johan: {sorted(delade)}"
    )
    delare = sorted(
        k for k, p in ROSTER.items() if not p.slump and p.taktik.namn == "beräknande"
    )
    assert delare == ["filip", "görel", "helge"]
    oberäkneliga = sorted(
        k for k, p in ROSTER.items() if not p.slump and p.taktik.namn == "oberäknelig"
    )
    assert oberäkneliga == ["david", "johan"]


def test_inga_ar_helge_med_en_enda_skillnad():
    """Paret Helge/Inga mäter flaggan och inget annat.

    Samma fyra tal, samma undantag, samma tal i taktiken. Det enda som skiljer är
    ``sätt_att_bluffa``, så en serie med båda svarar på vad det är värt att dölja klivet.
    """
    helge, inga = ROSTER["helge"], ROSTER["inga"]
    assert helge.params == inga.params
    assert helge.taktik.namn != inga.taktik.namn
    assert _tal(helge.taktik) == _tal(inga.taktik)
    assert helge.taktik.taktikregler == inga.taktik.taktikregler
    assert helge.taktik.sätt_att_bluffa == "minsta"
    assert inga.taktik.sätt_att_bluffa == "trolig"


def test_ingen_taktik_synar_sitt_eget_sanna_pastående():
    """Formeln vet inte om påståendet höll, så varje fil måste säga det själv.

    Utan regeln räknar formeln med tärningarnas bild och synar gärna ett
    påstående som spelaren vet är sant. Meier är nästan alltid sant och syns
    oftare än det håller.
    """
    from meier import rules
    from meier.policy import AgentParams, BasePolicy

    for path in FILER:
        taktik = ladda_taktik(path)
        policy = BasePolicy(
            AgentParams(), tal=taktik.tal, taktikregler=taktik.taktikregler
        )
        for claim in rules.RANKING:
            beslut = policy.decide_lap_end(claim, lives=3, knows_false=False)
            assert beslut.action != "syna", (
                f"{path.stem}: synar {rules.name(claim)}, som den vet är sant"
            )


def test_en_llm_spelare_far_olika_text_for_olika_taktiker():
    texter = {p.taktik.namn: taktik_text(p.taktik) for p in ROSTER.values()}
    assert len(set(texter.values())) == len(texter), "två taktiker ger samma prompttext"


def test_johan_ar_david_med_ett_minne():
    """Paret David/Johan mäter minnet och inget annat.

    Samma fyra tal och samma taktik. Det enda som skiljer är profilens
    ``minne``, så en serie med båda svarar på vad det är värt att glömma. Paret
    ligger hos David med flit: hans motståndarkoll är 0,8, så bilden får styra.
    """
    from dataclasses import replace

    david, johan = ROSTER["david"], ROSTER["johan"]
    assert david.params.minne is None
    assert johan.params.minne == 20
    assert replace(johan.params, minne=None) == david.params
    assert david.taktik == johan.taktik
