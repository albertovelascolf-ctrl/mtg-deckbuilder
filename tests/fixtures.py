"""Fixtures de CardData para tests: cartas reales simplificadas a mano,
sin llamar a la API (para que los tests sean rápidos y deterministas)."""

from mtg_deckbuilder.deck import CardData, Color


def make_card(
    scryfall_id: str,
    name: str,
    type_line: str,
    colors: frozenset[Color] = frozenset(),
    color_identity: frozenset[Color] = frozenset(),
    oracle_text: str = "",
    mana_cost: str = "",
    cmc: float = 0.0,
    is_basic_land: bool = False,
) -> CardData:
    """Helper para construir CardData de prueba con menos boilerplate."""
    return CardData(
        scryfall_id=scryfall_id,
        name=name,
        mana_cost=mana_cost,
        cmc=cmc,
        type_line=type_line,
        colors=colors,
        color_identity=color_identity,
        oracle_text=oracle_text,
        is_basic_land=is_basic_land,
    )


# Comandante único, sin partner
WILHELT = make_card(
    "wilhelt-id",
    "Wilhelt, the Rotcleaver",
    "Legendary Creature — Zombie Knight",
    colors=frozenset({Color.BLACK, Color.GREEN}),
    color_identity=frozenset({Color.BLACK, Color.GREEN}),
    oracle_text="Whenever one or more non-Zombie creatures you control die...",
    mana_cost="{2}{B}{G}",
    cmc=4.0,
)

# Partner restringido: Will y Rowan solo se emparejan entre sí
WILL = make_card(
    "will-id",
    "Will, Scholar of Frost",
    "Legendary Creature — Human Wizard",
    colors=frozenset({Color.BLUE}),
    color_identity=frozenset({Color.BLUE, Color.RED}),
    oracle_text="Partner with Rowan, Scholar of Sparks\nWhen Will enters the battlefield, scry 2.",
    mana_cost="{1}{U}",
    cmc=2.0,
)

ROWAN = make_card(
    "rowan-id",
    "Rowan, Scholar of Sparks",
    "Legendary Creature — Human Wizard",
    colors=frozenset({Color.RED}),
    color_identity=frozenset({Color.BLUE, Color.RED}),
    oracle_text="Partner with Will, Scholar of Frost\nWhenever you draw your second card each turn, Rowan deals 2 damage to any target.",
    mana_cost="{1}{R}",
    cmc=2.0,
)

# Partner genérico: Thrasios y Tymna se pueden combinar con cualquier otro partner genérico
THRASIOS = make_card(
    "thrasios-id",
    "Thrasios, Triton Hero",
    "Legendary Creature — Merfolk Wizard",
    colors=frozenset({Color.BLUE, Color.GREEN}),
    color_identity=frozenset({Color.BLUE, Color.GREEN}),
    oracle_text="Partner (You can have two commanders if both have partner.)",
    mana_cost="{G/U}",
    cmc=1.0,
)

TYMNA = make_card(
    "tymna-id",
    "Tymna the Weaver",
    "Legendary Creature — Human Cleric",
    colors=frozenset({Color.WHITE, Color.BLACK}),
    color_identity=frozenset({Color.WHITE, Color.BLACK}),
    oracle_text="Partner (You can have two commanders if both have partner.)",
    mana_cost="{W}{B}",
    cmc=2.0,
)

# Choose a Background
LAE_ZEL = make_card(
    "lae-zel-id",
    "Lae'zel, Vlaakith's Champion",
    "Legendary Creature — Githyanki Warrior",
    colors=frozenset({Color.RED}),
    color_identity=frozenset({Color.RED}),
    oracle_text="Choose a Background (You can have a Background as a second commander.)",
    mana_cost="{1}{R}",
    cmc=2.0,
)

HALDAN_BACKGROUND = make_card(
    "haldan-background-id",
    "Soldier Background",
    "Legend — Background",
    colors=frozenset(),
    color_identity=frozenset({Color.WHITE}),
    oracle_text="Creatures you control get +1/+0.",
    mana_cost="{W}",
    cmc=1.0,
)

# Carta no legal como comandante
GRIZZLY_BEARS = make_card(
    "grizzly-bears-id",
    "Grizzly Bears",
    "Creature — Bear",
    colors=frozenset({Color.GREEN}),
    color_identity=frozenset({Color.GREEN}),
    oracle_text="",
    mana_cost="{1}{G}",
    cmc=2.0,
)

# Tierra básica: exenta de singleton, no cuenta como "carta de color"
FOREST = make_card(
    "forest-id",
    "Forest",
    "Basic Land — Forest",
    colors=frozenset(),
    color_identity=frozenset(),
    is_basic_land=True,
)

SWAMP = make_card(
    "swamp-id",
    "Swamp",
    "Basic Land — Swamp",
    colors=frozenset(),
    color_identity=frozenset(),
    is_basic_land=True,
)

# Tierra no básica, cuenta para check_land_count pero no está exenta de singleton
COMMAND_TOWER = make_card(
    "command-tower-id",
    "Command Tower",
    "Land",
    colors=frozenset(),
    color_identity=frozenset(),
    oracle_text="{T}: Add a mana of any color in your commander's color identity.",
    is_basic_land=False,
)

# Carta roja: fuera de la identidad de color de Wilhelt (B/G)
LIGHTNING_BOLT = make_card(
    "lightning-bolt-id",
    "Lightning Bolt",
    "Instant",
    colors=frozenset({Color.RED}),
    color_identity=frozenset({Color.RED}),
    oracle_text="Lightning Bolt deals 3 damage to any target.",
    mana_cost="{R}",
    cmc=1.0,
)

# Carta exenta de singleton por nombre (no por ser tierra básica)
RELENTLESS_RATS = make_card(
    "relentless-rats-id",
    "Relentless Rats",
    "Creature — Rat",
    colors=frozenset({Color.BLACK}),
    color_identity=frozenset({Color.BLACK}),
    oracle_text="You may have any number of cards named Relentless Rats in your deck.",
    mana_cost="{1}{B}",
    cmc=2.0,
)
