"""The fantasy layer economy (data/fantasy/economy.yaml): people, goods and trade, laid over the world the physics made.

Every rule of the layer is invented [INVENTED]; these tests hold it to its own rules (what land and water yield, where
people live and towns stand, how a market's price balances supply and demand, when towns trade and what it costs), to
the engine's contract (off by default, adding only, changing nothing of the world) and to its labels (every constant
and answer says it is invented). The arithmetic of a market (library/markets.py) is held by itself first."""
import numpy as np
import pytest
import yaml

from conftest import DATA
from test_magic import unlabelled_constants
from worldengine.engine import Engine
from worldengine.library import economy as ec
from worldengine.library import markets as mk
from worldengine.params import Parameters
from worldengine.testing import Harness

LAYER = yaml.safe_load((DATA / "fantasy" / "economy.yaml").read_text(encoding="utf-8"))
GOODS = LAYER["adds"]["models"]["shared"]["economy_goods"]
SLOTS = LAYER["adds"]["models"]["slots"]


@pytest.fixture(scope="module")
def h():
    return Harness(level=3, fantasy=("economy",))


# ---------------------------------------------------------------------------------------------- the contract and the labels
def test_the_layer_is_off_by_default_adds_only_and_changes_nothing_of_the_world():
    plain, laid = Parameters(DATA), Parameters(DATA, fantasy=("economy",))
    assert not {"Harvest", "Settlement", "Trade"} & set(plain["models"]["slots"]) and "economy_goods" not in plain["models"]["shared"]
    assert {"Harvest", "Settlement", "Trade"} <= set(laid["models"]["slots"]) and laid.fantasy == ["economy"]
    assert "needs" not in LAYER                              # it stands on the physics alone
    # nothing of the world reads what the layer writes: its processes run once, after the climate has settled
    e = Engine(DATA, profile="preview", fantasy=("economy",))
    assert {"Harvest", "Settlement", "Trade"} <= e._tail("climate")
    for slot in ("Harvest", "Settlement", "Trade"):
        proc = e.procs[slot]
        assert not proc.modifies and not proc.adds_to and not proc.draws
    written = {f for slot in ("Harvest", "Settlement", "Trade") for f in e.procs[slot].writes}
    assert written == set(LAYER["adds"]["fields"]["fields"]) | {"table:" + t for t in LAYER["adds"]["tables"]["tables"]}
    others = [name for name, proc in e.procs.items() if name not in ("Harvest", "Settlement", "Trade")
              and written & (set(proc.reads) | set(proc.reads_lagged))]
    assert others == []


def test_the_layer_that_lays_magic_and_economy_together_adds_nothing_of_its_own():
    both = yaml.safe_load((DATA / "fantasy" / "enchanted-economy.yaml").read_text(encoding="utf-8"))
    assert both["needs"] == ["enchanted", "economy"] and both["adds"] == {} and "Invented" in both["about"]
    laid = Parameters(DATA, fantasy=("enchanted-economy",))
    assert laid.fantasy == ["magic", "magic-warming", "realm", "enchanted", "economy", "enchanted-economy"]
    assert Parameters(DATA, fantasy=("enchanted", "economy")).data["models"]["slots"] == laid.data["models"]["slots"]
    e = Engine(DATA, profile="preview", fantasy=("enchanted-economy",))
    assert {"Harvest", "Settlement", "Trade", "Realm", "Wonders"} <= e._tail("climate") and "Stormcalling" not in e._tail("climate")


def test_every_constant_and_answer_of_the_layer_is_labelled_invented():
    text = (DATA / "fantasy" / "economy.yaml").read_text(encoding="utf-8")
    assert unlabelled_constants(text) == []
    assert "Invented" in LAYER["about"]
    said = "By the invented rules of the layer economy"
    for slot in LAYER["adds"]["explanations"].values():
        for pattern in slot.values():
            assert all(pattern[k].startswith(said) for k in ("says", "says_zero", "says_missing") if k in pattern), pattern
            assert all(case["says"].startswith(said) for case in pattern.get("cases", []) if "says" in case)
    for spec in LAYER["adds"]["fields"]["fields"].values():
        assert spec["description"].startswith("Invented, the fantasy layer economy")
    for spec in LAYER["adds"]["tables"]["tables"].values():
        assert spec["description"].startswith("Invented, the fantasy layer economy")
    for slot in SLOTS.values():
        assert slot["standing"] == "Invented" and slot["model"].startswith("Invented")


def test_the_goods_are_the_layers_seven_and_every_field_and_column_names_them():
    assert tuple(GOODS) == ec.GOODS == ec.RAW + ec.MADE and set(ec.FOOD) <= set(ec.RAW)
    fields, markets = LAYER["adds"]["fields"]["fields"], LAYER["adds"]["tables"]["tables"]["markets"]["columns"]
    assert fields["chief_export"]["categories"] == ["none", *ec.GOODS] and len(fields["chief_export"]["colors"]) == len(ec.GOODS) + 1
    for g in ec.GOODS:
        assert {f"{g}_supply", f"{g}_demand", f"{g}_price"} <= set(fields)
        assert {f"{g}_price", f"{g}_supply", f"{g}_demand", f"{g}_sold"} <= set(markets)
        assert set(GOODS[g]) == {"need_per_person", "price", "supply_elasticity", "demand_elasticity", "bulk"}
    assert {f"{g}_yield" for g in ec.RAW} <= set(fields) and "wares_yield" not in fields
    ec.check_goods(GOODS, "the table")
    with pytest.raises(ValueError, match="lacks wares.*names spice"):
        ec.check_goods({**{g: 1 for g in ec.RAW}, "spice": 1}, "the table")
    with pytest.raises(ValueError, match="names nothing for tundra"):
        ec.need_every(["ice", "tundra"], {"ice": 1}, "the table of roughness")


# ---------------------------------------------------------------------------------------------- a market's arithmetic
def clear(town_of, cost, s0, d0, kappa, sigma=0.5, epsilon=0.5, eagerness=1.0e4, steps=200):
    a = [np.asarray(x, dtype=np.float64) for x in (cost, s0, d0, kappa)]
    return mk.clear(np.asarray(town_of), a[0], a[1], a[2], sigma, epsilon, a[3], eagerness, 1e-9, steps, 8.0)


def test_alone_a_towns_price_is_where_its_own_supply_meets_its_own_demand():
    """Two towns too far apart to trade: each keeps the price ln(D0 / S0) / (sigma + epsilon), and nothing moves."""
    pi, flow, steps, left = clear([0, 1], [0, 0], [400, 25], [100, 100], [[0, 9], [9, 0]])
    assert np.allclose(pi, np.log([100 / 400, 100 / 25]), atol=1e-8) and not flow.any() and left <= 1e-9
    s, d = mk.cell_amounts(pi, np.array([400.0, 25.0]), np.array([100.0, 100.0]), 0.5, 0.5)
    assert np.allclose(s, d)


def test_towns_trade_from_the_cheaper_to_the_dearer_while_the_gap_is_more_than_the_carriage():
    kappa = [[0, 0.1], [0.1, 0]]
    pi, flow, steps, left = clear([0, 1], [0, 0], [400, 25], [100, 100], kappa)
    assert left <= 1e-9 and flow[0, 1] > 0 and flow[1, 0] == 0             # town 0 has the glut: it sells
    gap = pi[1] - pi[0]
    assert gap > 0.1 and np.isclose(flow[0, 1], 1.0e4 * (gap - 0.1))       # what is carried grows with the margin
    s, d = mk.cell_amounts(pi, np.array([400.0, 25.0]), np.array([100.0, 100.0]), 0.5, 0.5)
    assert np.isclose(s[0] - d[0], flow[0, 1]) and np.isclose(d[1] - s[1], flow[0, 1])     # each town's market clears
    assert np.isclose(s.sum(), d.sum())                                    # and nothing is lost on the way
    # the more eager the merchants, the nearer the gap comes to the carriage, and never below it
    keen = clear([0, 1], [0, 0], [400, 25], [100, 100], kappa, eagerness=1.0e7)[0]
    assert 0.1 < keen[1] - keen[0] < gap
    # dearer carriage: less trade, and prices further apart
    far = clear([0, 1], [0, 0], [400, 25], [100, 100], [[0, 0.5], [0.5, 0]])
    assert far[1][0, 1] < flow[0, 1] and far[0][1] - far[0][0] > gap


def test_a_cell_sells_at_its_towns_price_less_the_carriage_buys_at_it_plus_the_carriage_or_keeps_its_own():
    """One town (cell 0) and three cells of its market, each a carriage of 0.2 away: one with a glut, one with a want,
    one that alone would stand close to the town's price."""
    s0, d0 = np.array([100.0, 900.0, 10.0, 100.0]), np.array([100.0, 100.0, 800.0, 95.0])
    cost = np.array([0.0, 0.2, 0.2, 0.2])
    pi, flow, steps, left = clear([0, 0, 0, 0], cost, s0, d0, [[0.0]])
    assert left <= 1e-9
    a = mk.autarky(s0, d0, 0.5, 0.5)
    pc = mk.cell_prices(np.full(4, pi[0]), cost, a)
    assert np.isclose(pc[1], pi[0] - 0.2) and pc[1] > a[1]                 # the glut sells: the seller bears the carriage
    assert np.isclose(pc[2], pi[0] + 0.2) and pc[2] < a[2]                 # the want buys: the buyer bears it
    assert np.isclose(pc[3], a[3]) and abs(a[3] - pi[0]) < 0.2             # in between: its own price, and no trade
    s, d = mk.cell_amounts(pc, s0, d0, 0.5, 0.5)
    assert np.isclose(s[3], d[3]) and s[1] > d[1] and s[2] < d[2] and np.isclose((s - d).sum(), 0.0, atol=1e-6)
    assert mk.autarky(np.array([0.0, 5.0, 0.0]), np.array([5.0, 0.0, 0.0]), 0.5, 0.5).tolist() == [np.inf, -np.inf, 0.0]


def test_a_good_that_nobody_offers_has_no_price_and_a_market_of_many_towns_clears():
    pi, flow, steps, left = clear([0, 1], [0, 0], [0, 0], [100, 100], [[0, 1], [1, 0]])
    assert pi is None and not flow.any()
    rng = np.random.default_rng(7)
    towns, cells = 40, 900
    town_of = np.r_[np.arange(towns), rng.integers(0, towns, cells - towns)]
    cost = np.r_[np.zeros(towns), rng.uniform(0, 0.4, cells - towns)]
    s0, d0 = rng.lognormal(3, 1.5, cells) * (rng.random(cells) > 0.3), rng.lognormal(3, 1, cells)
    xy = rng.random((towns, 2))
    kappa = np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1))
    tolerance = 1e-6 * d0.sum() / towns
    pi, flow, steps, left = mk.clear(town_of, cost, s0, d0, 0.5, 0.6, kappa, 20 * d0.sum() / towns, tolerance, 200, 8.0)
    assert left <= tolerance and steps < 200
    pc = mk.cell_prices(pi[town_of], cost, mk.autarky(s0, d0, 0.5, 0.6))
    s, d = mk.cell_amounts(pc, s0, d0, 0.5, 0.6)
    assert abs(s.sum() - d.sum()) <= towns * tolerance                     # the world's supply is the world's demand
    margin = pi[None, :] - pi[:, None] - kappa
    assert ((flow > 0) == (margin > 0)).all() and (flow[flow > 0] > 0).all()


# ---------------------------------------------------------------------------------------------- Harvest
def harvest_reads(h, **changes):
    """A warm, wet, fertile, level land of temperate forest with no sea, lake or river, changed as asked."""
    n, months = h.mesh.n, h.months
    year = lambda v: np.full((months, n), v, dtype=np.float32)             # noqa: E731
    biomes, rocks = h.registry.fields["biome"].categories, h.registry.fields["rock_type"].categories
    reads = {"evapotranspiration": year(700.0 / months), "potential_evapotranspiration": year(900.0 / months), "precipitation": year(900.0 / months),
             "surface_temperature": year(288.15), "soil_fertility": np.full(n, 0.8, dtype=np.float32), "slope": np.zeros(n, dtype=np.float32),
             "biome": np.full(n, biomes.index("temperate_deciduous_forest"), dtype=np.int16),
             "rock_type": np.full(n, rocks.index("old_mountain_roots"), dtype=np.int16), "volcanism": np.zeros(n, dtype=np.float32),
             "ocean_mask": np.zeros(n, dtype=bool), "upwelling": year(0.0), "snow_ice_cover": year(0.0),
             "lake_fraction": np.zeros(n, dtype=np.float32), "river_discharge": year(0.0)}
    reads.update(changes)
    return reads


def test_grain_herds_and_timber_grow_with_water_and_by_the_lands_use(h):
    c = SLOTS["Harvest"]["constants"]
    out = h.run("Harvest", reads=harvest_reads(h)).fields
    growth = 1 - np.exp(-700.0 / c["growth_reference_mm"])
    arable, pasture, woods = c["land_use"]["temperate_deciduous_forest"]
    assert np.allclose(out["grain_yield"], c["grain"]["full_loads_km2"] * growth * 0.8 * arable, rtol=1e-5)
    assert np.allclose(out["herds_yield"], c["herds"]["full_loads_km2"] * growth * pasture, rtol=1e-5)
    assert np.allclose(out["timber_yield"], c["timber"]["full_loads_km2"] * growth * woods, rtol=1e-5)
    n, months = h.mesh.n, h.months
    # half the year too cold for crops: half the grain; a slope of the reference: half again; no fertile soil: none
    cold = np.full((months, n), 288.15, dtype=np.float32)
    cold[: months // 2] = 273.15 + c["grain"]["warm_from_c"] - 1.0
    half = h.run("Harvest", reads=harvest_reads(h, surface_temperature=cold)).fields["grain_yield"]
    assert np.allclose(half, out["grain_yield"] / 2, rtol=1e-5)
    steep = h.run("Harvest", reads=harvest_reads(h, slope=np.full(n, c["grain"]["slope_reference"], dtype=np.float32))).fields
    assert np.allclose(steep["grain_yield"], out["grain_yield"] / 2, rtol=1e-5) and np.allclose(steep["herds_yield"], out["herds_yield"])
    bare = h.run("Harvest", reads=harvest_reads(h, soil_fertility=np.zeros(n, dtype=np.float32))).fields
    assert not bare["grain_yield"].any() and bare["timber_yield"].all()
    # no water transpired: nothing grows; the sea and land under ice all year yield nothing at all
    dry = h.run("Harvest", reads=harvest_reads(h, evapotranspiration=np.zeros((months, n), dtype=np.float32))).fields
    assert not dry["grain_yield"].any() and not dry["herds_yield"].any() and not dry["timber_yield"].any()
    sea = np.zeros(n, dtype=bool)
    sea[: n // 2] = True
    ice = np.zeros((months, n), dtype=np.float32)
    ice[:, n // 2: n // 2 + 50] = 1.0
    out = h.run("Harvest", reads=harvest_reads(h, ocean_mask=sea, snow_ice_cover=ice)).fields
    for g in ec.RAW:
        assert not out[f"{g}_yield"][: n // 2 + 50].any(), g
    assert out["grain_yield"][n // 2 + 50:].all()


def test_fish_come_from_the_seas_beside_a_cell_its_lakes_and_its_river(h):
    c, n, months = SLOTS["Harvest"]["constants"]["fish"], h.mesh.n, h.months
    assert not h.run("Harvest", reads=harvest_reads(h)).fields["fish_yield"].any()         # no water, no fish
    sea = h.mesh.lat < 0
    share, _ = ec.sea_share(h.mesh, sea)
    out = h.run("Harvest", reads=harvest_reads(h, ocean_mask=sea)).fields["fish_yield"]
    assert np.allclose(out, np.where(sea, 0.0, c["sea_loads_km2"] * share), rtol=1e-5) and out[~sea & (share > 0)].all()
    assert not out[~sea & (share == 0)].any()                                               # inland: none
    # water welling up at the reference doubles a sea's richness (gain 1); a sea under ice half the year gives half
    rich = h.run("Harvest", reads=harvest_reads(h, ocean_mask=sea, upwelling=np.full((months, n), c["upwelling_reference_m_day"], dtype=np.float32)))
    assert np.allclose(rich.fields["fish_yield"], out * (1 + c["upwelling_gain"]), rtol=1e-5)
    ice = np.zeros((months, n), dtype=np.float32)
    ice[: months // 2, sea] = 1.0
    assert np.allclose(h.run("Harvest", reads=harvest_reads(h, ocean_mask=sea, snow_ice_cover=ice)).fields["fish_yield"], out / 2, rtol=1e-5)
    # a lake, and a river that carries the layer's half discharge
    lake = h.run("Harvest", reads=harvest_reads(h, lake_fraction=np.full(n, 0.5, dtype=np.float32))).fields["fish_yield"]
    assert np.allclose(lake, 0.5 * c["lake_loads_km2"], rtol=1e-5)
    river = h.run("Harvest", reads=harvest_reads(h, river_discharge=np.full((months, n), c["river_half_m3_s"], dtype=np.float32)))
    assert np.allclose(river.fields["fish_yield"], 0.5 * c["river_loads_km2"], rtol=1e-5)
    d = river.drivers["fish_yield"]
    assert np.allclose(d["sea"] + d["lake"] + d["river"], river.fields["fish_yield"])


def test_salt_needs_dry_air_and_ore_follows_the_rock(h):
    c, n, months = SLOTS["Harvest"]["constants"], h.mesh.n, h.months
    assert not h.run("Harvest", reads=harvest_reads(h)).fields["salt_yield"].any()         # rain meets the air's demand: no salt
    sea = h.mesh.lat < 0
    share, _ = ec.sea_share(h.mesh, sea)
    dry = harvest_reads(h, ocean_mask=sea, precipitation=np.full((months, n), 180.0 / months, dtype=np.float32))   # aridity 0.8
    salt = h.run("Harvest", reads=dry).fields["salt_yield"]
    s = c["salt"]
    assert np.allclose(salt, np.where(sea, 0.0, 0.8 * (s["coast_loads_km2"] * share + s["pan_loads_km2"])), rtol=1e-4)
    damp = harvest_reads(h, ocean_mask=sea, precipitation=np.full((months, n), 450.0 / months, dtype=np.float32))  # aridity 0.5: no pans
    assert np.allclose(h.run("Harvest", reads=damp).fields["salt_yield"], np.where(sea, 0.0, 0.5 * s["coast_loads_km2"] * share), rtol=1e-4)
    rocks = h.registry.fields["rock_type"].categories
    o = c["ore"]
    for rock in rocks:
        ore = h.run("Harvest", reads=harvest_reads(h, rock_type=np.full(n, rocks.index(rock), dtype=np.int16))).fields["ore_yield"]
        assert np.allclose(ore, o["loads_km2_by_rock"][rock] * o["rugged_floor"], rtol=1e-5), rock
    fiery = h.run("Harvest", reads=harvest_reads(h, volcanism=np.ones(n, dtype=np.float32), slope=np.full(n, o["slope_reference"], dtype=np.float32)))
    floor = o["rugged_floor"]
    assert np.allclose(fiery.fields["ore_yield"], o["loads_km2_by_rock"]["old_mountain_roots"] * (1 + o["volcanism_gain"]) * (floor + (1 - floor) / 2), rtol=1e-5)


# ---------------------------------------------------------------------------------------------- Settlement
def settlement_reads(h, grain, herds=0.0, fish=0.0, sea=None, river=0.0):
    n = h.mesh.n
    full = lambda v: np.broadcast_to(np.asarray(v, dtype=np.float32), (n,)).copy()             # noqa: E731
    return {"grain_yield": full(grain), "herds_yield": full(herds), "fish_yield": full(fish),
            "cell_area": (h.mesh.area * h.planet["radius_m"] ** 2).astype(np.float32),
            "ocean_mask": np.zeros(n, dtype=bool) if sea is None else sea,
            "river_discharge": np.broadcast_to(np.asarray(river, dtype=np.float32), (h.months, n)).copy()}


def test_people_live_where_food_is_and_nobody_where_it_is_too_little(h):
    c, n = SLOTS["Settlement"]["constants"], h.mesh.n
    out = h.run("Settlement", reads=settlement_reads(h, grain=3.0, herds=1.0, fish=0.5))
    fed = (3.0 * c["food_value"]["grain"] + 1.0 * c["food_value"]["herds"] + 0.5 * c["food_value"]["fish"]) / c["food_per_person"]
    assert np.allclose(out.fields["population_density"], c["fill"] * fed, rtol=1e-5)
    d = out.drivers["population_density"]
    assert np.allclose(d["grain"] + d["herds"] + d["fish"], out.fields["population_density"], rtol=1e-5)
    thin = c["least_people_km2"] * c["food_per_person"] / c["fill"]         # the grain that feeds exactly the least
    grain = np.full(n, thin * 0.9, dtype=np.float32)
    grain[: n // 2] = thin * 1.1
    sea = np.zeros(n, dtype=bool)
    sea[:10] = True
    out = h.run("Settlement", reads=settlement_reads(h, grain=grain, sea=sea), constants={"towns": {"least_townsfolk": 1.0e12}})
    density = out.fields["population_density"]
    assert density[10: n // 2].all() and not density[n // 2:].any() and not density[:10].any()
    assert not out.fields["town_population"].any() and out.tables["towns"]["cell"].size == 0     # too few people for a town


def test_a_town_stands_where_the_draw_is_largest_within_the_spacing(h):
    c, mesh = SLOTS["Settlement"]["constants"], h.mesh
    t = c["towns"]
    assert t["spacing_cells"] == 2
    grain = np.full(mesh.n, 1.0, dtype=np.float32)
    a, b = 100, int(mesh.nbr[100][0])                        # two neighbours, both the richest land of the world
    grain[[a, b]] = 6.0
    far = int(np.argmin(mesh.xyz @ mesh.xyz[a]))             # and the cell farthest from them
    grain[far] = 5.0
    out = h.run("Settlement", reads=settlement_reads(h, grain=grain))
    towns, folk = out.tables["towns"], out.fields["town_population"]
    assert (folk[a] > 0) != (folk[b] > 0) and folk[far] > 0  # of two rich neighbours one is the town; far away, another
    winner = a if folk[a] > 0 else b
    assert mesh.area[winner] == max(mesh.area[a], mesh.area[b])     # the one whose cell, the larger, holds more people
    cells = towns["cell"].tolist()
    assert cells[0] == winner and far in cells and len(set(cells)) == len(cells)
    assert np.all(np.diff(towns["townsfolk"]) <= 0)          # the largest first
    # no two towns within the spacing of each other
    near = set(mesh.nbr[winner][mesh.nbr[winner] >= 0].tolist())
    near |= {int(y) for x in list(near) for y in mesh.nbr[x] if y >= 0}
    assert not (near - {winner}) & set(cells)
    area = mesh.area[winner] * h.planet["radius_m"] ** 2 / 1e6
    people = c["fill"] * 6.0 / c["food_per_person"] * area
    assert np.isclose(folk[winner], people * t["base_share"], rtol=1e-4)       # inland, no river: access 1
    assert np.allclose(towns["access"], 1.0)


def test_a_coast_and_a_river_draw_a_town_and_its_share_of_townsfolk_has_a_ceiling(h):
    c, mesh = SLOTS["Settlement"]["constants"], h.mesh
    t = c["towns"]
    sea = mesh.lat < 0
    share, _ = ec.sea_share(mesh, sea)
    out = h.run("Settlement", reads=settlement_reads(h, grain=3.0, sea=sea))
    cells = out.tables["towns"]["cell"]
    assert cells.size and (share[cells] > 0).mean() > 0.6    # the same land everywhere: the towns stand on the coast
    assert np.allclose(out.tables["towns"]["access"][share[cells] > 0], 1 + t["coast_gain"])
    out = h.run("Settlement", reads=settlement_reads(h, grain=3.0, river=1.0e9))             # a boundless river everywhere
    towns = out.tables["towns"]
    assert np.allclose(towns["access"], 1 + t["river_gain"], rtol=1e-4)
    assert np.allclose(towns["townsfolk"], towns["people_of_cell"] * min(t["largest_share"], t["base_share"] * (1 + t["river_gain"])), rtol=1e-4)
    huge = h.run("Settlement", reads=settlement_reads(h, grain=3.0, river=1.0e9), constants={"towns": {"base_share": 0.9}}).tables["towns"]
    assert np.allclose(huge["townsfolk"], huge["people_of_cell"] * t["largest_share"], rtol=1e-4)
    few = h.run("Settlement", reads=settlement_reads(h, grain=3.0), constants={"towns": {"most": 3}}).tables["towns"]
    assert few["cell"].size == 3


# ---------------------------------------------------------------------------------------------- Trade
CHEAP = {"carriage": {"land_per_1000_km": 0.05}}             # the test mesh's cells are 900 km apart: at the layer's own cost of
                                                             # land carriage its towns would be too far apart to trade at all


def a_world(h, grain=None, sea=None, yields=None):
    """A small world for Trade: land north of 20 degrees south, sea beyond (or the sea given); grain-rich in the east
    and poor in the west, timber the other way round; settled and given towns by the layer's own Settlement."""
    mesh, n, months = h.mesh, h.mesh.n, h.months
    sea = mesh.lat < -20 if sea is None else sea
    east = mesh.lon > 0
    share, _ = ec.sea_share(mesh, sea)
    made = {"grain": np.where(east, 4.0, 0.6) if grain is None else grain, "herds": np.full(n, 0.3), "fish": 0.4 * share,
            "timber": np.where(east, 1.0, 9.0), "salt": np.where(mesh.lat > 60, 0.02, 0.0), "ore": np.where(mesh.lon < -90, 0.05, 0.0)}
    made.update(yields or {})
    made = {g: np.where(sea, 0.0, v).astype(np.float32) for g, v in made.items()}
    area = (mesh.area * h.planet["radius_m"] ** 2).astype(np.float32)
    settled = h.run("Settlement", reads={**{f"{g}_yield": made[g] for g in ec.FOOD}, "cell_area": area, "ocean_mask": sea,
                                         "river_discharge": np.zeros((months, n), dtype=np.float32)})
    biomes = h.registry.fields["biome"].categories
    reads = {**{f"{g}_yield": made[g] for g in ec.RAW}, "population_density": settled.fields["population_density"],
             "town_population": settled.fields["town_population"], "cell_area": area,
             "ocean_mask": sea, "slope": np.zeros(n, dtype=np.float32),
             "biome": np.where(sea, biomes.index("ocean"), biomes.index("warm_grass_shrub")).astype(np.int16),
             "river_discharge": np.zeros((months, n), dtype=np.float32), "flow_receiver": np.full(n, -1, dtype=np.int32),
             "snow_ice_cover": np.zeros((months, n), dtype=np.float32)}
    return reads, {"towns": settled.tables["towns"]}, sea


def test_every_market_clears_and_the_worlds_supply_is_its_demand(h):
    reads, tables, sea = a_world(h)
    out = h.run("Trade", reads=reads, tables=tables, constants=CHEAP)
    f, markets, towns = out.fields, out.tables["markets"], tables["towns"]
    assert out.notices == [] and towns["cell"].size > 5
    area = reads["cell_area"].astype(np.float64) / 1e6
    settled = reads["population_density"] > 0
    assert (f["market"][settled] >= 0).all() and (f["market"][~settled] == -1).all()
    assert set(f["market"][settled].tolist()) <= set(towns["cell"].tolist())
    assert (f["market"][towns["cell"]] == towns["cell"]).all() and np.allclose(f["market_markup"][towns["cell"]], 0.0)
    assert np.isnan(f["market_markup"][~settled]).all() and (f["market_markup"][settled] >= 0).all()
    assert np.array_equal(markets["cell"], towns["cell"]) and markets["cells"].sum() == settled.sum()
    for g in ec.GOODS:
        supply, demand, price = (f[f"{g}_{w}"].astype(np.float64) for w in ("supply", "demand", "price"))
        world = (demand * area).sum()
        assert world > 0 and abs(((supply - demand) * area).sum()) < 1e-4 * world, g       # the world's supply is its demand
        assert np.isfinite(price[settled]).all() and np.isnan(price[~settled]).all() and (price[settled] > 0).all()
        assert not supply[~settled].any() and not demand[~settled].any() and (demand[settled] > 0).all()
        # in each town: what its cells bring less what they take is what it sells to other towns
        net = np.zeros(towns["cell"].size)
        index = {int(c): k for k, c in enumerate(towns["cell"])}
        np.add.at(net, [index[int(m)] for m in f["market"][settled]], ((supply - demand) * area)[settled])
        assert np.allclose(net, markets[f"{g}_sold"], atol=1e-4 * world / towns["cell"].size), g
        assert np.allclose(markets[f"{g}_supply"] - markets[f"{g}_demand"], markets[f"{g}_sold"], atol=1e-3 * world / towns["cell"].size)
        assert abs(markets[f"{g}_sold"].sum()) < 1e-6 * world                               # what one town sells another buys
        # a cell's price lies within the carriage of its town's
        town_price = dict(zip(towns["cell"].tolist(), markets[f"{g}_price"].tolist()))
        at_town = np.array([town_price[int(m)] for m in f["market"][settled]])
        band = (1 + f["market_markup"][settled].astype(np.float64)) ** GOODS[g]["bulk"]
        assert (price[settled] <= at_town * band * (1 + 1e-5)).all() and (price[settled] >= at_town / band * (1 - 1e-5)).all()


def test_goods_go_from_where_they_are_cheap_to_where_they_are_dear(h):
    reads, tables, sea = a_world(h)
    out = h.run("Trade", reads=reads, tables=tables, constants=CHEAP)
    f, markets, routes, towns = out.fields, out.tables["markets"], out.tables["trade_routes"], tables["towns"]
    east = h.mesh.lon[towns["cell"]] > 0
    assert markets["grain_price"][east].mean() < markets["grain_price"][~east].mean()      # grain is cheap where it grows
    assert markets["timber_price"][east].mean() > markets["timber_price"][~east].mean()
    assert markets["grain_sold"][east].sum() > 0 > markets["grain_sold"][~east].sum()      # and the east sells it to the west
    assert markets["timber_sold"][east].sum() < 0 < markets["timber_sold"][~east].sum()
    assert routes["loads"].size and (routes["loads"] > 0).all() and (routes["from_town"] != routes["to_town"]).all()
    for k, g in enumerate(ec.GOODS):
        rows = routes["good"] == k
        p = markets[f"{g}_price"]
        dearer = p[routes["to_town"][rows]] / p[routes["from_town"][rows]]
        assert (dearer > 1 + routes["markup"][rows] * (1 - 1e-9)).all(), g                 # only where the gap is more than the carriage
        sold = np.zeros(towns["cell"].size)
        np.add.at(sold, routes["from_town"][rows], routes["loads"][rows])
        np.subtract.at(sold, routes["to_town"][rows], routes["loads"][rows])
        assert np.allclose(sold, markets[f"{g}_sold"], atol=1e-6 * max(1.0, np.abs(sold).max())), g
    # wares are made in the towns and nowhere else; each cell's chief export is what it has to spare
    assert (f["wares_supply"][towns["cell"]] > 0).all() and np.count_nonzero(f["wares_supply"]) == towns["cell"].size
    names = h.registry.fields["chief_export"].categories
    assert set(np.unique(f["chief_export"][sea]).tolist()) == {names.index("none")}
    spare = {g: (f[f"{g}_supply"] - f[f"{g}_demand"]) for g in ec.GOODS}
    for cell in np.flatnonzero(~sea)[::17]:
        chief = names[int(f["chief_export"][cell])]
        if chief == "none":
            assert all(spare[g][cell] <= 1e-9 for g in ec.GOODS)
        else:
            assert spare[chief][cell] > 0


def test_the_ways_of_trade_run_cell_to_cell_from_town_to_town_and_the_traffic_counts_them(h):
    reads, tables, sea = a_world(h)
    out = h.run("Trade", reads=reads, tables=tables, constants=CHEAP)
    steps, routes, towns, mesh = out.tables["route_steps"], out.tables["trade_routes"], tables["towns"], h.mesh
    assert steps["route"].size and steps["route"].max() + 1 == len(set(zip(steps["from_town"].tolist(), steps["to_town"].tolist())))
    carried = {}
    for s, t, loads in zip(routes["from_town"].tolist(), routes["to_town"].tolist(), routes["loads"].tolist()):
        carried[(s, t)] = carried.get((s, t), 0.0) + loads
    least = SLOTS["Trade"]["constants"]["routes"]["least_share_of_largest"] * max(carried.values())
    assert {(s, t) for (s, t), loads in carried.items() if loads >= least} == set(zip(steps["from_town"].tolist(), steps["to_town"].tolist()))
    for r in range(int(steps["route"].max()) + 1):
        rows = np.flatnonzero(steps["route"] == r)
        way, s, t = steps["cell"][rows], int(steps["from_town"][rows[0]]), int(steps["to_town"][rows[0]])
        assert steps["step"][rows].tolist() == list(range(rows.size))
        assert way[0] == towns["cell"][s] and way[-1] == towns["cell"][t]
        assert all(b in mesh.nbr[a] for a, b in zip(way[:-1].tolist(), way[1:].tolist()))    # each step to a neighbour
        assert np.allclose(steps["loads"][rows], carried[(s, t)])
    traffic = out.fields["trade_traffic"].astype(np.float64)
    d = out.drivers["trade_traffic"]
    assert np.allclose(d["towns"] + d["own"], traffic, rtol=1e-5)
    through = np.zeros(mesh.n)
    for (s, t), loads in carried.items():
        if loads >= least:
            rows = np.flatnonzero((steps["from_town"] == s) & (steps["to_town"] == t))
            through[steps["cell"][rows]] += loads
    assert (d["towns"] >= through * (1 - 1e-6)).all()        # every listed way is counted (the smaller ones too)
    assert traffic[towns["cell"]].min() > 0


def test_the_sea_is_the_cheap_way_and_rough_or_steep_country_the_dear_one(h):
    """Carriage to market: the same world with dearer land, with a slope, and with a river."""
    reads, tables, sea = a_world(h)
    c = SLOTS["Trade"]["constants"]["carriage"]
    base = h.run("Trade", reads=reads, tables=tables).fields["market_markup"].astype(np.float64)
    settled = np.isfinite(base)
    away = settled & (base > 0)
    steep = h.run("Trade", reads={**reads, "slope": np.full(h.mesh.n, c["slope_reference"], dtype=np.float32)}, tables=tables).fields["market_markup"]
    assert (steep[away] > base[away]).all()
    market = h.run("Trade", reads=reads, tables=tables).fields["market"]
    inland = ec.sea_share(h.mesh, sea)[0] == 0
    beside = np.array([m in h.mesh.nbr[k] for k, m in enumerate(market.tolist())])
    one_hop = away & inland & beside & inland[np.maximum(market, 0)]      # cells a single stretch of land from their town
    assert one_hop.any() and np.allclose(np.log1p(steep[one_hop]), 2 * np.log1p(base[one_hop]), rtol=1e-3)     # the reference slope doubles it
    biomes = h.registry.fields["biome"].categories
    rough = np.where(sea, biomes.index("ocean"), biomes.index("tropical_rain_forest")).astype(np.int16)
    forest = h.run("Trade", reads={**reads, "biome": rough}, tables=tables).fields["market_markup"]
    ratio = c["rough_by_biome"]["tropical_rain_forest"] / c["rough_by_biome"]["warm_grass_shrub"]
    assert np.allclose(np.log1p(forest[one_hop]), ratio * np.log1p(base[one_hop]), rtol=1e-3)
    # by sea the same distance costs less than over smooth land, and a great river less than the land beside it
    assert c["sea_per_1000_km"] < c["river_per_1000_km"] < c["land_per_1000_km"]
    recv = np.full(h.mesh.n, -1, dtype=np.int32)
    towns = tables["towns"]["cell"]
    cell = int(np.flatnonzero(one_hop)[0])
    recv[cell] = int(next(t for t in h.mesh.nbr[cell] if t in set(towns.tolist())))
    river = np.zeros((h.months, h.mesh.n), dtype=np.float32)
    river[:, cell] = c["river_from_m3_s"] * 2
    by_river = h.run("Trade", reads={**reads, "flow_receiver": recv, "river_discharge": river}, tables=tables).fields["market_markup"]
    assert np.isclose(np.log1p(by_river[cell]) / np.log1p(base[cell]), c["river_per_1000_km"] / c["land_per_1000_km"], rtol=1e-3)


def test_a_good_nobody_offers_a_world_without_towns_and_a_market_that_does_not_clear_are_said(h):
    reads, tables, sea = a_world(h, yields={"salt": np.zeros(h.mesh.n)})
    out = h.run("Trade", reads=reads, tables=tables, constants=CHEAP)
    settled = reads["population_density"] > 0
    assert [n["what"] for n in out.notices] == ["No settled cell of this world offers salt: the layer economy gives it no price, and its demand goes unmet."]
    assert np.isnan(out.fields["salt_price"]).all() and not out.fields["salt_supply"].any() and not out.fields["salt_demand"].any()
    assert np.isnan(out.tables["markets"]["salt_price"]).all() and np.isfinite(out.fields["grain_price"][settled]).all()
    assert (out.drivers["salt_price"]["part"][settled] == 4).all()         # "not traded", as its explanation names it
    # no town at all: no market, no price, no trade, and the world says so
    n = h.mesh.n
    empty = {"cell": np.zeros(0, dtype=np.int32), "latitude": np.zeros(0), "longitude": np.zeros(0), "townsfolk": np.zeros(0),
             "people_of_cell": np.zeros(0), "access": np.zeros(0)}
    out = h.run("Trade", reads={**reads, "town_population": np.zeros(n, dtype=np.float32)}, tables={"towns": empty})
    assert len(out.notices) == 1 and "no market, no price and no trade" in out.notices[0]["what"]
    assert (out.fields["market"] == -1).all() and np.isnan(out.fields["grain_price"]).all() and not out.fields["trade_traffic"].any()
    assert all(v.size == 0 for v in out.tables["trade_routes"].values()) and out.tables["markets"]["cell"].size == 0
    # a solver stopped after one step says which market it left uncleared
    reads, tables, sea = a_world(h)
    out = h.run("Trade", reads=reads, tables=tables, constants={**CHEAP, "solver": {"most_steps": 1}})
    assert out.notices and all("did not clear within the solver's steps" in n["what"] for n in out.notices)
    assert {n["good"] for n in out.notices} <= set(ec.GOODS)


def test_a_sea_under_ice_all_year_is_closed_and_an_island_behind_it_is_cut_off(h):
    """Two lands with sea between: the north (with the towns) and a southern land whose people are too few for a town
    of their own. With open sea they trade at a northern town; with the sea under ice all year no way leads there."""
    mesh, n, months = h.mesh, h.mesh.n, h.months
    north, south = mesh.lat > 20, mesh.lat < -40
    sea = ~north & ~south
    reads, tables, _ = a_world(h, grain=np.where(north, 4.0, 0.3), sea=sea)
    towns = tables["towns"]
    keep = north[towns["cell"]]                              # the south's own towns are taken away
    tables = {"towns": {k: v[keep] for k, v in towns.items()}}
    reads["town_population"] = np.where(north, reads["town_population"], 0.0).astype(np.float32)
    settled_south = south & (reads["population_density"] > 0)
    assert settled_south.any() and keep.any()
    open_sea = h.run("Trade", reads=reads, tables=tables)
    assert (open_sea.fields["market"][settled_south] >= 0).all() and np.isfinite(open_sea.fields["grain_price"][settled_south]).all()
    ice = np.zeros((months, n), dtype=np.float32)
    ice[:, sea] = 1.0
    frozen = h.run("Trade", reads={**reads, "snow_ice_cover": ice}, tables=tables)
    assert (frozen.fields["market"][settled_south] == -1).all() and np.isnan(frozen.fields["grain_price"][settled_south]).all()
    assert (frozen.drivers["market"]["rule"][settled_south] == 3).all()    # "cut off", as its explanation names it
    assert not frozen.fields["grain_supply"][settled_south].any() and not frozen.fields["trade_traffic"][sea].any()
    half = np.zeros((months, n), dtype=np.float32)
    half[: months // 2, sea] = 1.0                           # ice half the year: the sea is open, and twice as dear
    dearer = h.run("Trade", reads={**reads, "snow_ice_cover": half}, tables=tables).fields["market_markup"]
    assert (dearer[settled_south] > open_sea.fields["market_markup"][settled_south]).all()
