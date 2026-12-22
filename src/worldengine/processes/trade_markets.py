"""Trade, the fantasy layer "economy": supply and demand for each good, the prices that balance them, and the trade
between market towns.

Model (Invented; data/fantasy/economy.yaml). Every rule here is made up [INVENTED]: the engine's physics holds no
people, and this layer puts some on the world it made. The arithmetic of a market is in library/markets.py.

Carriage. Carrying a good costs a share of its value for every kilometre, least by sea, more on a river, most over
land, and more again over rough country and steep ground; loading at a coast costs once. In the logarithm of the price
the cost of a way is the sum of its parts, and goods go the cheapest way (Dijkstra's shortest paths over the mesh):

    land    L * rough(biome) * (1 + slope / the reference slope)      per 1,000 km
    river   R, between a cell and the cell its water runs to, where the river carries at least the layer's least
    sea     S / (the share of the months the cell is free of ice); a sea under ice all year is closed
    coast   the port's cost, once, between a land cell and a sea cell

A bulky good pays more: each good multiplies the cost of every way by its own bulk.

Markets. Each settled cell trades at the market town that is cheapest to reach. What a cell offers and wants of a good
at the good's reference price is

    offer  = yield * area * worked,    worked = d / (d + d_half)      (d: people per km²; wares: what its townsfolk make)
    want   = people * the good's need per person

and both answer to the price (library/markets.py): supply rises with it, demand falls. A cell that sells gets its
town's price less the carriage to town, one that buys pays it more, one that does neither keeps its own price.

Trade. Between two towns merchants carry a good from the cheaper to the dearer while the gap in price is more than the
carriage, and more the larger the gap. Each town's price is the one at which its market clears: what its cells bring,
less what they take, less what leaves for other towns, plus what arrives, is nothing.

What is written: for each good its supply, demand and price in every cell; each cell's market town and what carriage
to it adds to a price; the good each cell sells most of, by value; the loads that pass through each cell in a year;
and three tables: the towns' markets, the trade between towns, and the cells each trade route passes.

Ignores: money, credit, tolls, wars, guilds and rulers; that going upstream is harder than down; winds and currents at
sea; seasons (one year is one market); stocks; work as a thing with its own price (people work their own cell's land
and nothing else); and every good beyond the layer's seven.
Wrong where: everywhere, as a claim about any real world: it is not one. Within its own rules a cell is one place 220
km across on the preview mesh, a market area is a handful of cells, and a price is flat inside a cell.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

from ..library import economy as ec
from ..library import markets as mk
from ..library.units import M2_PER_KM2, M_PER_KM, TINY
from ..process import Process

SELLS, BUYS, KEEPS, NO_MARKET, NOT_TRADED = 0, 1, 2, 3, 4      # a cell's part in a good's market: as the names of its explanation
OWN_TOWN, NEAREST_TOWN, NO_PEOPLE, CUT_OFF = 0, 1, 2, 3       # how a cell came by its market
PER_1000_KM = 1000.0


class MarketTrade(Process):
    stage = "climate"
    shared = ("economy_goods",)
    reads = tuple(f"{g}_yield" for g in ec.RAW) + ("population_density", "town_population", "table:towns", "cell_area",
                                                   "ocean_mask", "slope", "biome", "river_discharge", "flow_receiver",
                                                   "snow_ice_cover")
    writes = (("market", "market_markup", "chief_export", "trade_traffic")
              + tuple(f"{g}_{what}" for g in ec.GOODS for what in ("supply", "demand", "price"))
              + ("table:markets", "table:trade_routes", "table:route_steps"))
    model = ("invented: each cell trades at the market town cheapest to reach; supply rises and demand falls with the "
             "price; merchants carry goods between towns while the gap in price is more than the carriage; every town's "
             "price clears its market")
    drivers = {"market": ("rule", "town"), "market_markup": ("rule", "town"), "chief_export": ("rule",), "trade_traffic": ("towns", "own"),
               **{f"{g}_supply": ("offer", "price", "part") for g in ec.GOODS},
               **{f"{g}_demand": ("people", "price", "part") for g in ec.GOODS},
               **{f"{g}_price": ("town_price", "markup", "part") for g in ec.GOODS}}
    additive = ("trade_traffic",)

    def run(self, ctx):
        c, mesh, goods = ctx.const, ctx.mesh, ctx.shared["economy_goods"]
        ec.check_goods(goods, "the shared table economy_goods")
        n = mesh.n
        sea = np.asarray(ctx.read("ocean_mask"), dtype=bool)
        area = ctx.read("cell_area").astype(np.float64) / M2_PER_KM2
        density = np.maximum(ctx.read("population_density").astype(np.float64), 0.0)
        people = density * area
        townsfolk = np.maximum(ctx.read("town_population").astype(np.float64), 0.0)
        town_cells = np.asarray(ctx.read("table:towns")["cell"]).astype(np.int64)
        towns = town_cells.size
        missing = np.full(n, np.nan)
        if towns == 0:                                       # a world without a town has no market
            ctx.note("No cell of this world holds enough people for a market town: the layer economy finds no market, no price and no trade.")
            self._write_nothing(ctx, n, sea, density)
            return

        # ---- carriage along every edge of the mesh, and the cheapest ways from every town
        w = c["carriage"]
        biome_names = list(ctx.categories("biome"))
        ec.need_every(biome_names, w["rough_by_biome"], "Trade's table carriage.rough_by_biome")
        rough = np.array([float(w["rough_by_biome"][b]) for b in biome_names])[np.asarray(ctx.read("biome")).astype(np.int64)]
        slope = np.maximum(ctx.read("slope").astype(np.float64), 0.0)
        open_share = 1.0 - np.clip(ctx.read("snow_ice_cover").astype(np.float64), 0.0, 1.0).mean(axis=0)
        land_rate = w["land_per_1000_km"] * rough * (1.0 + slope / w["slope_reference"])
        with np.errstate(divide="ignore"):
            sea_rate = np.where(open_share > 0, w["sea_per_1000_km"] / np.where(open_share > 0, open_share, 1.0), np.inf)
        rate = np.where(sea, sea_rate, land_rate)
        i, j = mesh.edge_cells[:, 0].astype(np.int64), mesh.edge_cells[:, 1].astype(np.int64)
        km = mesh.edge_dist * ctx.planet["radius_m"] / M_PER_KM
        recv = np.asarray(ctx.read("flow_receiver")).astype(np.int64)
        q = np.maximum(ctx.read("river_discharge").astype(np.float64).mean(axis=0), 0.0)
        navigable = ~sea & (q >= w["river_from_m3_s"])
        by_river = ~sea[i] & ~sea[j] & ((navigable[i] & (recv[i] == j)) | (navigable[j] & (recv[j] == i)))
        coast = sea[i] != sea[j]
        cost = km / PER_1000_KM * np.where(by_river, w["river_per_1000_km"], 0.5 * (rate[i] + rate[j])) + np.where(coast, w["port"], 0.0)
        open_way = np.isfinite(cost)
        graph = coo_matrix((cost[open_way], (i[open_way], j[open_way])), shape=(n, n)).tocsr()
        dist, pred = dijkstra(graph, directed=False, indices=town_cells, return_predecessors=True)

        # ---- each settled cell's market town
        settled = density > 0
        nearest = np.argmin(dist, axis=0)
        to_town = dist[nearest, np.arange(n)]
        in_market = settled & np.isfinite(to_town)
        town_of = np.where(in_market, nearest, -1)
        how = np.where(~settled, NO_PEOPLE, np.where(~in_market, CUT_OFF, np.where(town_cells[nearest] == np.arange(n), OWN_TOWN, NEAREST_TOWN)))
        cells = np.flatnonzero(in_market)
        t_of, c_cost = town_of[cells], to_town[cells]
        kappa = dist[:, town_cells]                          # [s, t]: from town s to town t
        kappa = np.where(np.isfinite(kappa), kappa, w["no_way"])

        # ---- each good's market
        price = {g: missing.copy() for g in ec.GOODS}
        supply = {g: np.zeros(n) for g in ec.GOODS}
        demand = {g: np.zeros(n) for g in ec.GOODS}
        part = {g: np.full(n, NO_MARKET, dtype=np.int32) for g in ec.GOODS}
        offer_km2, town_price, markup = {}, {}, {}
        market_cols = {"cell": town_cells.astype(np.int32), "cells": np.bincount(t_of, minlength=towns).astype(np.int32),
                       "people": np.bincount(t_of, weights=people[cells], minlength=towns)}
        flows, value_out = {}, np.zeros((len(ec.GOODS), n))
        for k, g in enumerate(ec.GOODS):
            spec = goods[g]
            if g in ec.RAW:
                offer = np.maximum(ctx.read(f"{g}_yield").astype(np.float64), 0.0) * area * np.where(in_market, density / (density + c["worked_half_people_km2"]), 0.0)
            else:
                offer = c["wares_per_townsperson"] * np.where(in_market, townsfolk, 0.0)
            offer_km2[g] = offer / area
            s0, d0 = offer[cells], people[cells] * spec["need_per_person"]
            bulk = spec["bulk"]
            eagerness = c["eagerness"] * d0.sum() / towns
            tolerance = c["solver"]["tolerance"] * d0.sum() / towns
            pi, flow, steps, left = mk.clear(t_of, bulk * c_cost, s0, d0, spec["supply_elasticity"], spec["demand_elasticity"],
                                             bulk * kappa, eagerness, tolerance, int(c["solver"]["most_steps"]), c["solver"]["widest_ln_price"])
            town_price[g], markup[g] = missing.copy(), missing.copy()
            if pi is None:                                   # offered nowhere (or wanted nowhere): no market for it on this world
                ctx.note(f"No settled cell of this world offers {g}: the layer economy gives it no price, and its demand goes unmet.", good=g)
                part[g][cells] = NOT_TRADED
                flows[g] = np.zeros((towns, towns))
                for what in ("price", "supply", "demand", "sold"):
                    market_cols[f"{g}_{what}"] = np.full(towns, np.nan) if what == "price" else np.zeros(towns)
                continue
            if left > tolerance:
                ctx.note(f"The market for {g} did not clear within the solver's steps: the largest imbalance left in a town is "
                         f"{left / max(d0.sum() / towns, TINY):.2g} of an average town's demand.", good=g, steps=int(steps))
            a = mk.autarky(s0, d0, spec["supply_elasticity"], spec["demand_elasticity"])
            pc = mk.cell_prices(pi[t_of], bulk * c_cost, a)
            s, d = mk.cell_amounts(pc, s0, d0, spec["supply_elasticity"], spec["demand_elasticity"])
            price[g][cells] = spec["price"] * np.exp(pc)
            supply[g][cells], demand[g][cells] = s / area[cells], d / area[cells]
            part[g][cells] = np.where(pc > a, SELLS, np.where(pc < a, BUYS, KEEPS))      # dearer than it would be alone: it sells
            town_price[g][cells] = spec["price"] * np.exp(pi[t_of])
            markup[g][cells] = np.expm1(bulk * c_cost)
            value_out[k, cells] = np.where(pc > a, np.maximum(s - d, 0.0) * price[g][cells], 0.0)     # only a cell that sells has any to spare
            flows[g] = flow
            market_cols[f"{g}_price"] = spec["price"] * np.exp(pi)
            market_cols[f"{g}_supply"] = np.bincount(t_of, weights=s, minlength=towns)
            market_cols[f"{g}_demand"] = np.bincount(t_of, weights=d, minlength=towns)
            market_cols[f"{g}_sold"] = flow.sum(axis=1) - flow.sum(axis=0)                # what leaves for other towns, less what arrives

        # ---- what each cell sells most of
        names = list(ctx.categories("chief_export"))
        code = np.array([names.index(g) for g in ec.GOODS])
        best = value_out.argmax(axis=0)
        chief = np.where(value_out.max(axis=0) > 0, code[best], names.index("none")).astype(np.int16)

        # ---- the trade between towns, the ways it takes, and what passes through each cell
        total = sum(flows.values())                          # [s, t]: loads a year of every good
        least = c["routes"]["least_share_of_largest"] * float(total.max()) if total.size else 0.0
        through_towns = np.zeros(n)
        r_from, r_to, r_good, r_loads, r_markup = [], [], [], [], []
        st_route, st_from, st_to, st_step, st_cell, st_loads = [], [], [], [], [], []
        route = 0
        for s_town, t_town in zip(*np.nonzero(total > 0)):
            path = [town_cells[t_town]]
            while path[-1] != town_cells[s_town]:
                path.append(pred[s_town, path[-1]])
            path = np.array(path[::-1], dtype=np.int64)      # from s to t
            through_towns[path] += total[s_town, t_town]
            for k, g in enumerate(ec.GOODS):
                if flows[g][s_town, t_town] > 0:
                    r_from.append(s_town), r_to.append(t_town), r_good.append(k), r_loads.append(flows[g][s_town, t_town])
                    r_markup.append(np.expm1(goods[g]["bulk"] * kappa[s_town, t_town]))
            if total[s_town, t_town] >= least:
                st_route += [route] * path.size
                st_from += [s_town] * path.size
                st_to += [t_town] * path.size
                st_step += list(range(path.size))
                st_cell += path.tolist()
                st_loads += [total[s_town, t_town]] * path.size
                route += 1
        # between each cell and its town: what the cell sells and buys goes along its way to town
        own = np.zeros(n)
        moved = sum(np.abs(supply[g][cells] - demand[g][cells]) * area[cells] for g in ec.GOODS)
        for cell, town, loads in zip(cells.tolist(), t_of.tolist(), moved.tolist()):
            at, end = cell, town_cells[town]
            own[at] += loads
            while at != end:
                at = pred[town, at]
                own[at] += loads

        ctx.write("market", np.where(in_market, town_cells[np.maximum(town_of, 0)], -1).astype(np.int32))
        ctx.write("market_markup", np.where(in_market, np.expm1(to_town), np.nan))
        ctx.write("chief_export", chief)
        ctx.write("trade_traffic", through_towns + own)
        for g in ec.GOODS:
            ctx.write(f"{g}_supply", supply[g])
            ctx.write(f"{g}_demand", demand[g])
            ctx.write(f"{g}_price", price[g])
        ctx.write_table("table:markets", market_cols)
        ctx.write_table("table:trade_routes", {"from_town": np.array(r_from, dtype=np.int32), "to_town": np.array(r_to, dtype=np.int32),
                                               "good": np.array(r_good, dtype=np.int16), "loads": np.array(r_loads, dtype=np.float64),
                                               "markup": np.array(r_markup, dtype=np.float64)})
        ctx.write_table("table:route_steps", {"route": np.array(st_route, dtype=np.int32), "from_town": np.array(st_from, dtype=np.int32),
                                              "to_town": np.array(st_to, dtype=np.int32), "step": np.array(st_step, dtype=np.int32),
                                              "cell": np.array(st_cell, dtype=np.int32), "loads": np.array(st_loads, dtype=np.float64)})
        if ctx.recording:
            town_cell = np.where(in_market, town_cells[np.maximum(town_of, 0)], -1).astype(np.int32)
            for field in ("market", "market_markup"):
                ctx.driver(field, "rule", how.astype(np.int32))
                ctx.driver(field, "town", town_cell)
            ctx.driver("chief_export", "rule", chief.astype(np.int32))
            ctx.driver("trade_traffic", "towns", through_towns)
            ctx.driver("trade_traffic", "own", own)
            for g in ec.GOODS:
                ctx.driver(f"{g}_supply", "offer", offer_km2[g])
                ctx.driver(f"{g}_demand", "people", density)
                for what in ("supply", "demand"):
                    ctx.driver(f"{g}_{what}", "price", price[g])
                    ctx.driver(f"{g}_{what}", "part", part[g])
                ctx.driver(f"{g}_price", "town_price", town_price[g])
                ctx.driver(f"{g}_price", "markup", markup[g])
                ctx.driver(f"{g}_price", "part", part[g])

    def _write_nothing(self, ctx, n, sea, density):
        names = list(ctx.categories("chief_export"))
        empty = {"market": np.full(n, -1, dtype=np.int32), "market_markup": np.full(n, np.nan),
                 "chief_export": np.full(n, names.index("none"), dtype=np.int16), "trade_traffic": np.zeros(n)}
        for g in ec.GOODS:
            empty.update({f"{g}_supply": np.zeros(n), f"{g}_demand": np.zeros(n), f"{g}_price": np.full(n, np.nan)})
        for name, value in empty.items():
            ctx.write(name, value)
        cols = {"cell": np.zeros(0, dtype=np.int32), "cells": np.zeros(0, dtype=np.int32), "people": np.zeros(0)}
        for g in ec.GOODS:
            cols.update({f"{g}_{what}": np.zeros(0) for what in ("price", "supply", "demand", "sold")})
        ctx.write_table("table:markets", cols)
        ctx.write_table("table:trade_routes", {"from_town": np.zeros(0, dtype=np.int32), "to_town": np.zeros(0, dtype=np.int32),
                                               "good": np.zeros(0, dtype=np.int16), "loads": np.zeros(0), "markup": np.zeros(0)})
        ctx.write_table("table:route_steps", {k: np.zeros(0, dtype=np.int32) for k in ("route", "from_town", "to_town", "step", "cell")} | {"loads": np.zeros(0)})
        if ctx.recording:
            how = np.where(density > 0, CUT_OFF, NO_PEOPLE).astype(np.int32)
            for field in ("market", "market_markup"):
                ctx.driver(field, "rule", how)
                ctx.driver(field, "town", np.full(n, -1, dtype=np.int32))
            ctx.driver("chief_export", "rule", empty["chief_export"].astype(np.int32))
            ctx.driver("trade_traffic", "towns", np.zeros(n))
            ctx.driver("trade_traffic", "own", np.zeros(n))
            for g in ec.GOODS:
                for field, terms in ((f"{g}_supply", ("offer",)), (f"{g}_demand", ("people",))):
                    ctx.driver(field, terms[0], np.zeros(n) if terms[0] == "offer" else density)
                    ctx.driver(field, "price", np.full(n, np.nan))
                    ctx.driver(field, "part", np.full(n, NO_MARKET, dtype=np.int32))
                ctx.driver(f"{g}_price", "town_price", np.full(n, np.nan))
                ctx.driver(f"{g}_price", "markup", np.full(n, np.nan))
                ctx.driver(f"{g}_price", "part", np.full(n, NO_MARKET, dtype=np.int32))
