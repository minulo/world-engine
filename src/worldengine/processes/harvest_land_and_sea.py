"""Harvest, the fantasy layer "economy": what each place could yield of each raw good in a year.

Model (Invented; data/fantasy/economy.yaml). Every rule here is made up [INVENTED]: the engine's physics holds no
people, and this layer puts some on the world it made. The yields rest on that world's own fields, so a harvest has a
physical cause, but the numbers that turn climate into loads of grain are the layer's own.

Plants grow with the water they transpire. With E the evapotranspiration of a year,

    growth = 1 - exp(-E / E_ref)                                   (0 to 1)

and on land (a load is the layer's measure of goods, about a tonne):

    grain   = G * growth * soil_fertility * warm * flat * arable(biome)
              warm: the share of the months at or above the layer's least warmth for crops
              flat: 1 / (1 + slope / the layer's reference slope)
    herds   = H * growth * pasture(biome)
    timber  = T * growth * woods(biome)
    fish    = F_sea * (share of the cell's neighbours that are sea) * (richness of those seas)
              + F_lake * lake_fraction + F_river * Q / (Q + Q_half)
              richness of a sea cell: (1 + gain * upwelling / its reference, where water wells up) * the share of the
              months it is free of ice; Q: the river's discharge, the mean of the year
    salt    = S_coast * (share of the neighbours that are sea) * aridity
              + S_pan * aridity, where aridity is at least the layer's least for a salt pan
              aridity: 1 - rain / the air's demand for water, of the year, not below 0
    ore     = O(rock_type) * (1 + gain * volcanism) * (floor + (1 - floor) * slope / (slope + the reference slope))

each in loads per km² of the cell per year. The sea and land under ice all year yield nothing: the yields are those of
land that people could work.

Ignores: everything about how people farm (fallow, irrigation, terraces, what was bred where), the seasons of a
harvest, fish stocks that are fished out, ores as single lodes (rock of a kind yields the same everywhere), and soils
worn by use.
Wrong where: everywhere, as a claim about any real world: it is not one. Within its own rules a cell is one place: a
cell of the preview mesh is 220 km across, and its yield is the mean of all that land.
"""
import numpy as np

from ..library import economy as ec
from ..library.units import TINY, ZERO_CELSIUS_IN_K
from ..process import Process


class LandAndSeaHarvest(Process):
    stage = "climate"
    reads = ("evapotranspiration", "potential_evapotranspiration", "precipitation", "surface_temperature", "soil_fertility",
             "slope", "biome", "rock_type", "volcanism", "ocean_mask", "upwelling", "snow_ice_cover", "lake_fraction",
             "river_discharge")
    writes = tuple(f"{g}_yield" for g in ec.RAW)
    model = ("invented: what land and water could yield a year of grain, herds, fish, timber, salt and ore, from the "
             "world's own climate, soil, rock, rivers and seas")
    drivers = {"grain_yield": ("growth", "fertility", "warm", "flat", "arable", "land"),
               "herds_yield": ("growth", "pasture", "land"),
               "timber_yield": ("growth", "woods", "land"),
               "fish_yield": ("sea", "lake", "river", "sea_share", "richness"),
               "salt_yield": ("coast", "pan", "aridity", "sea_share"),
               "ore_yield": ("rock", "volcanism", "rugged")}
    additive = ("fish_yield", "salt_yield")

    def run(self, ctx):
        c = ctx.const
        sea = np.asarray(ctx.read("ocean_mask"), dtype=bool)
        year = lambda name: ctx.read(name).astype(np.float64).sum(axis=0)                   # noqa: E731
        ice = ctx.read("snow_ice_cover").astype(np.float64)
        workable = ~sea & (ice.min(axis=0) < 1.0)            # land that is not under ice all year
        biome_names, rock_names = list(ctx.categories("biome")), list(ctx.categories("rock_type"))
        use = c["land_use"]
        ec.need_every(biome_names, use, "Harvest's table land_use (by biome)")
        ec.need_every(rock_names, c["ore"]["loads_km2_by_rock"], "Harvest's table ore.loads_km2_by_rock")
        biome = np.asarray(ctx.read("biome")).astype(np.int64)
        arable, pasture, woods = (np.array([float(use[b][k]) for b in biome_names])[biome] for k in range(3))
        growth = 1.0 - np.exp(-year("evapotranspiration") / c["growth_reference_mm"])
        slope = np.maximum(ctx.read("slope").astype(np.float64), 0.0)
        # grain, herds, timber
        g = c["grain"]
        warm = (ctx.read("surface_temperature").astype(np.float64) - ZERO_CELSIUS_IN_K >= g["warm_from_c"]).mean(axis=0)
        fertility = np.clip(ctx.read("soil_fertility").astype(np.float64), 0.0, 1.0)
        flat = 1.0 / (1.0 + slope / g["slope_reference"])
        grain = np.where(workable, g["full_loads_km2"] * growth * fertility * warm * flat * arable, 0.0)
        herds = np.where(workable, c["herds"]["full_loads_km2"] * growth * pasture, 0.0)
        timber = np.where(workable, c["timber"]["full_loads_km2"] * growth * woods, 0.0)
        # fish: the seas beside the cell, its lakes and its river
        f = c["fish"]
        share, over_sea = ec.sea_share(ctx.mesh, sea)
        up = np.maximum(ctx.read("upwelling").astype(np.float64).mean(axis=0), 0.0)
        open_water = 1.0 - np.clip(ice, 0.0, 1.0).mean(axis=0)
        richness = over_sea((1.0 + f["upwelling_gain"] * up / f["upwelling_reference_m_day"]) * open_water)
        q = np.maximum(ctx.read("river_discharge").astype(np.float64).mean(axis=0), 0.0)
        fish_sea = np.where(workable, f["sea_loads_km2"] * share * richness, 0.0)
        fish_lake = np.where(workable, f["lake_loads_km2"] * np.clip(ctx.read("lake_fraction").astype(np.float64), 0.0, 1.0), 0.0)
        fish_river = np.where(workable, f["river_loads_km2"] * q / (q + f["river_half_m3_s"]), 0.0)
        # salt: boiled from the sea on dry coasts, and dug from the pans of dry land
        s = c["salt"]
        aridity = np.clip(1.0 - year("precipitation") / np.maximum(year("potential_evapotranspiration"), TINY), 0.0, 1.0)
        salt_coast = np.where(workable, s["coast_loads_km2"] * share * aridity, 0.0)
        salt_pan = np.where(workable & (aridity >= s["pan_from_aridity"]), s["pan_loads_km2"] * aridity, 0.0)
        # ore: by the kind of rock, more where fire has brought it up and where the ground is cut open
        o = c["ore"]
        rock = np.asarray(ctx.read("rock_type")).astype(np.int64)
        by_rock = np.array([float(o["loads_km2_by_rock"][r]) for r in rock_names])[rock]
        volcanism = np.clip(ctx.read("volcanism").astype(np.float64), 0.0, 1.0)
        rugged = o["rugged_floor"] + (1.0 - o["rugged_floor"]) * slope / (slope + o["slope_reference"])
        ore = np.where(workable, by_rock * (1.0 + o["volcanism_gain"] * volcanism) * rugged, 0.0)
        out = {"grain": grain, "herds": herds, "timber": timber, "fish": fish_sea + fish_lake + fish_river,
               "salt": salt_coast + salt_pan, "ore": ore}
        for good in ec.RAW:
            ctx.write(f"{good}_yield", out[good])
        if ctx.recording:
            land = (~workable).astype(np.int32)              # 0 land that can be worked, 1 sea or ice
            for term, value in (("growth", growth), ("fertility", fertility), ("warm", warm), ("flat", flat), ("arable", arable), ("land", land)):
                ctx.driver("grain_yield", term, value)
            for field, term, value in (("herds_yield", "pasture", pasture), ("timber_yield", "woods", woods)):
                ctx.driver(field, "growth", growth)
                ctx.driver(field, term, value)
                ctx.driver(field, "land", land)
            for term, value in (("sea", fish_sea), ("lake", fish_lake), ("river", fish_river), ("sea_share", share), ("richness", richness)):
                ctx.driver("fish_yield", term, value)
            for term, value in (("coast", salt_coast), ("pan", salt_pan), ("aridity", aridity), ("sea_share", share)):
                ctx.driver("salt_yield", term, value)
            for term, value in (("rock", rock.astype(np.int32)), ("volcanism", volcanism), ("rugged", rugged)):
                ctx.driver("ore_yield", term, value)
