"""Settlement, the fantasy layer "economy": how many people live where, and where their market towns stand.

Model (Invented; data/fantasy/economy.yaml). Every rule here is made up [INVENTED]: the engine's physics holds no
people, and this layer puts some on the world it made.

People live where the land and the water feed them. The food of a cell is its yields of grain, herds and fish, each
counted for what a load of it feeds (the layer's food values), and

    population_density = fill * food / (what one person eats in a year)        (people per km²)

with nobody where that is less than the layer's least for settled land.

A market town stands where many people are within reach of each other and of water to carry goods on. A cell's draw is

    draw = people of the cell * access,    access = 1 + coast gain (on a sea coast) + river gain * Q / (Q + Q_half)

(Q: the river's discharge, the mean of the year), and a town stands in each cell whose draw is the largest within the
layer's spacing of cells around it, if it would hold at least the layer's least townsfolk; the largest towns are kept
where there are more than the layer's most. Its townsfolk are a share of the people of its cell:

    town_population = people of the cell * min(the largest share, the base share * access)

They are counted in the cell's population_density too: the town lives on the cell's food.

The table of towns holds one row per town, the largest first.

Ignores: history (people are where the land would feed them now, not where they came from), cities fed from afar,
towns sited for defence, faith or a mine, and every people's own ways.
Wrong where: everywhere, as a claim about any real world: it is not one. Within its own rules a cell holds one town at
most, and on the preview mesh a cell is 220 km across: a town here is the chief town of a whole country.
"""
import numpy as np

from ..library import economy as ec
from ..library.units import M2_PER_KM2
from ..process import Process


class FoodSettlement(Process):
    stage = "climate"
    reads = tuple(f"{g}_yield" for g in ec.FOOD) + ("cell_area", "ocean_mask", "river_discharge")
    writes = ("population_density", "town_population", "table:towns")
    model = ("invented: people live where land and water feed them, and a market town stands where the most people "
             "are within reach of each other, of the sea and of a river")
    drivers = {"population_density": ec.FOOD + ("settled",), "town_population": ("people", "access", "share", "town")}

    def run(self, ctx):
        c, mesh = ctx.const, ctx.mesh
        sea = np.asarray(ctx.read("ocean_mask"), dtype=bool)
        area = ctx.read("cell_area").astype(np.float64) / M2_PER_KM2                      # km²
        fed = {g: c["food_value"][g] * np.maximum(ctx.read(f"{g}_yield").astype(np.float64), 0.0) / c["food_per_person"]
               for g in ec.FOOD}                             # people per km² that each food feeds
        density = c["fill"] * sum(fed.values())
        settled = ~sea & (density >= c["least_people_km2"])
        density = np.where(settled, density, 0.0)
        people = density * area
        # access to water that carries goods
        t = c["towns"]
        share, _ = ec.sea_share(mesh, sea)
        q = np.maximum(ctx.read("river_discharge").astype(np.float64).mean(axis=0), 0.0)
        access = 1.0 + t["coast_gain"] * (share > 0) + t["river_gain"] * q / (q + t["river_half_m3_s"])
        draw = people * access
        # a town where the draw is the largest within the spacing: by rank, so that equal draws do not both win
        order = np.lexsort((-np.arange(mesh.n), draw))       # the smallest draw first; of equals, the higher cell number first
        rank = np.empty(mesh.n, dtype=np.int64)
        rank[order] = np.arange(mesh.n)
        best = rank.copy()
        valid = mesh.nbr >= 0
        for _ in range(int(t["spacing_cells"])):
            best = np.maximum(best, np.where(valid, best[np.where(valid, mesh.nbr, 0)], -1).max(axis=1))
        town_share = np.minimum(t["largest_share"], t["base_share"] * access)
        townsfolk = people * town_share
        is_town = settled & (rank == best) & (townsfolk >= t["least_townsfolk"])
        cells = np.flatnonzero(is_town)
        cells = cells[np.lexsort((cells, -townsfolk[cells]))][: int(t["most"])]          # the largest first
        town_population = np.zeros(mesh.n)
        town_population[cells] = townsfolk[cells]
        ctx.write("population_density", density)
        ctx.write("town_population", town_population)
        ctx.write_table("table:towns", {"cell": cells.astype(np.int32), "latitude": mesh.lat[cells], "longitude": mesh.lon[cells],
                                        "townsfolk": townsfolk[cells], "people_of_cell": people[cells],
                                        "access": access[cells]})
        if ctx.recording:
            for g in ec.FOOD:
                ctx.driver("population_density", g, np.where(settled, c["fill"] * fed[g], 0.0))
            ctx.driver("population_density", "settled", np.where(sea, 2, np.where(settled, 0, 1)).astype(np.int32))
            ctx.driver("town_population", "people", people)
            ctx.driver("town_population", "access", access)
            ctx.driver("town_population", "share", town_share)
            ctx.driver("town_population", "town", (town_population > 0).astype(np.int32))
