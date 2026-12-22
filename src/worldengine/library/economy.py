"""What the processes of the fantasy layer "economy" share: the goods, in their order, and the names of their fields.
Every rule of the layer is made up [INVENTED] (data/fantasy/economy.yaml)."""
import numpy as np

RAW = ("grain", "herds", "fish", "timber", "salt", "ore")    # what land and water yield: each has a field <good>_yield
MADE = ("wares",)                                             # what townsfolk make
GOODS = RAW + MADE                                            # the order of every table's column of goods, and of chief_export
FOOD = ("grain", "herds", "fish")                             # what feeds people: Settlement counts these


def check_goods(table: dict, where: str):
    """Refuse a table of goods that does not name exactly the layer's goods."""
    if set(table) != set(GOODS):
        missing, extra = sorted(set(GOODS) - set(table)), sorted(set(table) - set(GOODS))
        raise ValueError(f"{where} must name exactly the goods {', '.join(GOODS)}"
                         + (f"; it lacks {', '.join(missing)}" if missing else "")
                         + (f"; it names {', '.join(extra)}, which the layer does not have" if extra else ""))


def need_every(names, table: dict, what: str):
    """Refuse a table that is keyed by a world's classes (its biomes, its rocks) and lacks one of them."""
    lacking = sorted(set(names) - set(table))
    if lacking:
        raise ValueError(f"{what} names nothing for {', '.join(lacking)}; it must name every one of {', '.join(names)}")


def sea_share(mesh, sea):
    """For each cell, the share of its neighbours that are sea, and a function that averages a value of the sea cells
    over each cell's sea neighbours (nothing where it has none)."""
    nbr = mesh.nbr
    valid = nbr >= 0
    wet = valid & sea[np.where(valid, nbr, 0)]
    count = wet.sum(axis=1)
    share = count / np.maximum(valid.sum(axis=1), 1)

    def over_sea_neighbours(value):
        v = np.where(wet, value[np.where(valid, nbr, 0)], 0.0)
        return np.where(count > 0, v.sum(axis=1) / np.maximum(count, 1), 0.0)
    return share, over_sea_neighbours
