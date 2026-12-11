"""The fantasy layers realm (data/fantasy/realm.yaml: the Realm, a second land beyond the veil made of the world's mana)
and enchanted (data/fantasy/enchanted.yaml: the whole magic system, in which magic changes the world: tempest mana calls
water into the air, and where mana gathers it works wonders).

Every rule of the layers is invented [INVENTED]; these tests hold them to their own rules (the Realm stands where the
mana is, light runs downhill and gathers, the veil thins where the rules say; each wonder appears by its rule and the
first rule wins; the water called is in proportion to tempest mana and only over land), to the engine's contract (off
by default, laid with the layers they need, adding only) and to their labels (every constant and answer says it is
invented)."""
import numpy as np
import pytest
import yaml

from conftest import DATA
from test_magic import unlabelled_constants
from worldengine.engine import Engine
from worldengine.library import drainage as dr
from worldengine.params import Parameters
from worldengine.testing import Harness

ASPECTS = ("deep", "ember", "elder", "verdant", "tempest")


@pytest.fixture(scope="module")
def h():
    return Harness(level=4, fantasy=("enchanted",))


def realm_reads(h, density, aspect=None, aura=None, line=None, wild=None, source=None):
    n = h.mesh.n
    return {"mana_density": np.asarray(density, dtype=np.float32),
            "mana_source": np.asarray(source if source is not None else np.ones(n), dtype=np.float32),
            "wild_magic": np.asarray(wild if wild is not None else np.zeros(n), dtype=np.float32),
            "aura": np.asarray(aura if aura is not None else np.zeros(n), dtype=np.int16),
            "mana_aspect": np.asarray(aspect if aspect is not None else np.full(n, 4), dtype=np.int16),
            "ley_line": np.asarray(line if line is not None else np.zeros(n), dtype=np.int16),
            "cell_area": (h.mesh.area * h.planet["radius_m"] ** 2).astype(np.float32)}


def test_the_layers_are_off_by_default_and_enchanted_lays_the_whole_system():
    plain, realm, full = Parameters(DATA), Parameters(DATA, fantasy=("realm",)), Parameters(DATA, fantasy=("enchanted",))
    assert "Realm" not in plain["models"]["slots"] and "Stormcalling" not in plain["models"]["slots"]
    assert {"Mana", "Aura", "Realm"} <= set(realm["models"]["slots"]) and "ManaWarmth" not in realm["models"]["slots"]
    assert {"Mana", "Aura", "ManaWarmth", "Realm", "Stormcalling", "Wonders"} <= set(full["models"]["slots"])
    assert Parameters(DATA, fantasy=("magic", "magic-warming", "realm", "enchanted")).data == full.data     # the same, named or laid for it
    # the Realm alone changes nothing of the world: it runs once, after the climate has settled, as Aura does
    alone = Engine(DATA, profile="preview", fantasy=("realm",))
    assert {"Mana", "Aura", "Realm"} <= alone._tail("climate")
    # with the whole system the world is changed: the water called joins what Moisture reads in the next round
    whole = Engine(DATA, profile="preview", fantasy=("enchanted",))
    assert "Stormcalling" not in whole._tail("climate") and {"Realm", "Wonders"} <= whole._tail("climate")


def test_every_constant_and_answer_of_the_layers_is_labelled_invented():
    for name in ("realm", "enchanted"):
        text = (DATA / "fantasy" / f"{name}.yaml").read_text(encoding="utf-8")
        layer = yaml.safe_load(text)
        assert unlabelled_constants(text) == [], name
        assert "Invented" in layer["about"]
        said = f"By the invented rules of the layer {name}"
        for slot in layer["adds"]["explanations"].values():
            for pattern in slot.values():
                assert all(pattern[k].startswith(said) for k in ("says", "says_zero") if k in pattern), (name, pattern)
        for spec in layer["adds"]["fields"]["fields"].values():
            assert spec["description"].startswith(f"Invented, the fantasy layer {name}")


def test_the_realm_stands_where_the_mana_is_and_opens_into_the_void_below(h):
    c = h.params["models"]["slots"]["Realm"]["constants"]
    n = h.mesh.n
    density = np.full(n, 5.0)
    density[h.mesh.lat > 20] = c["void_below_thaum_km2"] * np.e ** 2                        # two e-foldings above the shore
    density[h.mesh.lat < -60] = 0.0
    out = h.run("Realm", reads=realm_reads(h, density))
    height, void = out.fields["realm_height"].astype(np.float64), out.fields["realm_void"].astype(bool)
    north = h.mesh.lat > 20
    assert np.allclose(height[north], 2 * c["height_m_per_e_folding"], rtol=1e-4) and not void[north].any()
    assert void[~north].all() and np.all(height[~north] < 0)
    floor = c["height_m_per_e_folding"] * np.log(c["floor_thaum_km2"] / c["void_below_thaum_km2"])
    assert np.allclose(height[h.mesh.lat < -60], floor, rtol=1e-4)                           # the Void has a floor
    names = h.params["fields"]["fields"]["realm_biome"]["categories"]
    assert set(out.fields["realm_biome"][void].tolist()) == {names.index("void")}


def test_the_realms_lands_follow_the_aspect_and_a_spire_stands_at_a_wellspring(h):
    c = h.params["models"]["slots"]["Realm"]["constants"]
    n = h.mesh.n
    aspect_names = h.params["fields"]["fields"]["mana_aspect"]["categories"]
    aura_names = h.params["fields"]["fields"]["aura"]["categories"]
    names = h.params["fields"]["fields"]["realm_biome"]["categories"]
    aspect = np.arange(n) % len(aspect_names)
    aura = np.zeros(n, dtype=int)
    spring = 7
    aura[spring] = aura_names.index("wellspring")
    out = h.run("Realm", reads=realm_reads(h, np.full(n, 100.0), aspect=aspect, aura=aura))
    biome = out.fields["realm_biome"]
    land_of = {"none": "ash_plain", "deep": "crystal_steppe", "ember": "cinder_waste", "elder": "standing_stones", "verdant": "everwood", "tempest": "storm_reach"}
    for i in range(n):
        want = "spire" if i == spring else land_of[aspect_names[aspect[i]]]
        assert names[biome[i]] == want
    plain = c["height_m_per_e_folding"] * np.log(100.0 / c["void_below_thaum_km2"])
    assert np.isclose(out.fields["realm_height"][spring], plain + c["spire_m"], rtol=1e-4)
    assert np.array_equal(out.drivers["realm_biome"]["rule"], biome)


def test_light_runs_downhill_and_gathers_what_each_cell_sheds(h):
    n = h.mesh.n
    density = 30.0 * np.exp(2.0 + 1.5 * np.cos(np.radians(h.mesh.lat)) * np.cos(np.radians(h.mesh.lon)))   # a hill of mana, its top at (0, 0)
    density[h.mesh.lon > 100] = 5.0                                                         # and a Void beyond
    source = np.linspace(1.0, 2.0, n)
    out = h.run("Realm", reads=realm_reads(h, density, source=source))
    recv, light, height = out.fields["realm_receiver"].astype(int), out.fields["realm_light"].astype(np.float64), out.fields["realm_height"].astype(np.float64)
    void = out.fields["realm_void"].astype(bool)
    flows = recv >= 0
    assert flows.any() and np.all(height[recv[flows]] <= height[flows])                     # downhill, or level, never up
    assert np.all(recv[void] == -1) and np.all(light[void] == 0)
    area = h.mesh.area * (h.planet["radius_m"] / 1000.0) ** 2
    own = np.where(void, 0.0, source * area)
    want = dr.accumulate(dr.flow_stack(recv), recv, own)
    assert np.allclose(light[~void], want[~void], rtol=1e-4)
    into_void = flows & void[np.maximum(recv, 0)]
    assert into_void.any()                                                                   # light reaches the Void
    rule = out.drivers["realm_receiver"]["rule"]
    assert np.all(rule[void] == 1) and np.all(rule[flows] == 0)


def test_the_veil_thins_with_wild_magic_and_along_the_ley_lines_and_tears_at_a_wellspring(h):
    c = h.params["models"]["slots"]["Realm"]["constants"]["veil"]
    n = h.mesh.n
    line_names = h.params["fields"]["fields"]["ley_line"]["categories"]
    aura_names = h.params["fields"]["fields"]["aura"]["categories"]
    line, aura, wild = np.zeros(n, dtype=int), np.zeros(n, dtype=int), np.zeros(n)
    line[1], line[2], line[3] = (line_names.index(k) for k in ("plate_line", "river_line", "nexus"))
    wild[4], wild[3] = 0.7, 0.2
    aura[5] = aura_names.index("wellspring")
    out = h.run("Realm", reads=realm_reads(h, np.full(n, 100.0), aura=aura, line=line, wild=wild))
    veil = out.fields["veil"].astype(np.float64)
    assert veil[0] == 0 and np.isclose(veil[1], c["line_thinness"]["plate_line"]) and np.isclose(veil[2], c["line_thinness"]["river_line"])
    assert np.isclose(veil[3], c["line_thinness"]["nexus"]) and np.isclose(veil[4], 0.7) and veil[5] == c["at_wellspring"]
    assert list(out.drivers["veil"]["rule"][:6]) == [0, 2, 2, 2, 1, 3]


def wonder_reads(h, **given):
    n = h.mesh.n
    base = {"mana_ember": np.zeros(n), "mana_verdant": np.zeros(n), "mana_tempest": np.zeros(n), "frozen_mana": np.zeros(n),
            "wild_magic": np.zeros(n), "aura": np.zeros(n, dtype=np.int16), "ocean_mask": np.zeros(n, dtype=bool),
            "height_above_sea": np.full(n, 100.0)}
    base.update(given)
    return {k: (v.astype(np.float32) if v.dtype.kind == "f" else v) for k, v in base.items()}


def test_each_wonder_appears_by_its_rule_and_the_first_rule_wins(h):
    c = h.params["models"]["slots"]["Wonders"]["constants"]
    names = h.params["fields"]["fields"]["wonder"]["categories"]
    aura_names = h.params["fields"]["fields"]["aura"]["categories"]
    n = h.mesh.n
    ember, verdant, tempest, frozen, wild = (np.zeros(n) for _ in range(5))
    aura, sea, height = np.zeros(n, dtype=np.int16), np.zeros(n, dtype=bool), np.full(n, 100.0)
    aura[1] = aura_names.index("wellspring")
    wild[1] = 0.9                                                       # a wellspring where magic runs wild too: sky isles first
    wild[2] = c["crystal_wild_from"]
    ember[3] = c["ember_from_thaum_km2"]
    frozen[4] = c["rime_from_thaum_km2"]
    tempest[5], height[5] = c["storm_crown_from_thaum_km2"], c["storm_crown_from_m"]
    tempest[6] = c["storm_crown_from_thaum_km2"]                         # storm mana on low land: no crown
    verdant[7] = c["bloom_from_thaum_km2"]
    verdant[8], ember[8] = c["bloom_from_thaum_km2"], c["ember_from_thaum_km2"]   # both: the ember fields, which come first
    sea[9], tempest[9] = True, c["glimmer_from_thaum_km2"]
    sea[10], verdant[10] = True, 1e6                                    # verdant mana over the sea: no wonder
    ember[11] = c["ember_from_thaum_km2"] * 0.99                        # just short of the least
    out = h.run("Wonders", reads=wonder_reads(h, mana_ember=ember, mana_verdant=verdant, mana_tempest=tempest, frozen_mana=frozen,
                                              wild_magic=wild, aura=aura, ocean_mask=sea, height_above_sea=height))
    got = [names[k] for k in out.fields["wonder"][:12]]
    assert got == ["none", "sky_isles", "crystal_wastes", "ember_fields", "rime_groves", "storm_crowns", "none", "everbloom",
                   "ember_fields", "glimmer_sea", "none", "none"]
    assert np.array_equal(out.drivers["wonder"]["rule"], out.fields["wonder"])


def test_tempest_mana_calls_water_into_the_air_over_land_only(h):
    c = h.params["models"]["slots"]["Stormcalling"]["constants"]
    n = h.mesh.n
    tempest = np.linspace(0.0, 10.0, n)
    sea = h.mesh.lat < 0
    out = h.run("Stormcalling", reads={"mana_tempest": tempest.astype(np.float32), "ocean_mask": sea})
    called = out.fields["called_water"]
    assert called.shape == (h.months, n)
    want = np.where(sea, 0.0, c["water_mm_month_per_thaum_km2"] * tempest.astype(np.float32))
    assert np.allclose(called, want[None, :], rtol=1e-5)
