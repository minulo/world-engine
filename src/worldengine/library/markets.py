"""The arithmetic of markets, for the fantasy layer "economy": supply, demand, the price that balances them, and trade
between market towns. Every rule here is made up [INVENTED]; the constants are the layer's (data/fantasy/economy.yaml).

One good at a time. All prices are relative to the good's reference price, and kept as their logarithm, pi = ln(price /
reference), so that a cost of carriage adds.

A cell (its people work its land):

    supply(pi) = S0 * exp(sigma * pi)          S0: what its land and people offer at the reference price
    demand(pi) = D0 * exp(-epsilon * pi)       D0: what its people want at the reference price

Alone, a cell's price would settle where the two are equal, at a = ln(D0 / S0) / (sigma + epsilon). It trades with one
market town, and carriage between the two costs c (in the logarithm of the price): a cell that sells gets the town's
price less the carriage, one that buys pays it more, and one in between does neither and keeps its own price:

    pi_cell = a, held within [pi_town - c, pi_town + c]

Towns trade with each other. From a cheaper town s to a dearer one t, carriage costs kappa[s, t]; merchants carry the
good while the gap in price is more than that, and more the larger the gap:

    flow[s, t] = eagerness * max(0, pi_t - pi_s - kappa[s, t])

A town's price is where what its cells bring, less what they take, less what leaves for other towns, plus what
arrives, is nothing. Every one of those terms rises (or stays) with the town's own price and falls (or stays) with the
others', so there is one answer, and Newton's method on the towns' prices finds it: a step is halved until the sum of
the squared imbalances falls, and where no share of Newton's step lowers it (the flows begin and end at a kink), each
town's price is moved as if the others stood still.
"""
import numpy as np

from .units import TINY

RIDGE = 1e-12              # of the largest slope: added to every town's own, so that a town nothing moves keeps its price
SMALLEST_SHARE = 1e-12     # a step is halved no further than to this share of itself


def autarky(s0, d0, sigma, epsilon):
    """ln of the price at which a cell's own supply meets its own demand: +inf where it offers nothing, -inf where it
    wants nothing, 0 where it does neither."""
    with np.errstate(divide="ignore", invalid="ignore"):
        a = (np.log(d0) - np.log(s0)) / (sigma + epsilon)
    return np.where((s0 <= 0) & (d0 <= 0), 0.0, a)


def cell_prices(pi_town, cost, a):
    """Each cell's ln price: its own (a), held within the carriage of its town's."""
    return np.clip(a, pi_town - cost, pi_town + cost)


def cell_amounts(pi_cell, s0, d0, sigma, epsilon):
    """What each cell offers and wants at its price."""
    return s0 * np.exp(sigma * pi_cell), d0 * np.exp(-epsilon * pi_cell)


def _imbalance(pi, town_of, cost, a, s0, d0, sigma, epsilon, kappa, eagerness):
    """For each town: what its cells bring less what they take, less what leaves, plus what arrives; and the slope of
    that in each town's ln price."""
    towns = pi.size
    pc = cell_prices(pi[town_of], cost, a)
    s, d = cell_amounts(pc, s0, d0, sigma, epsilon)
    net = np.bincount(town_of, weights=s - d, minlength=towns)
    follows = (pc != a) | ~np.isfinite(a)                    # the cell's price moves with its town's (it sells or buys)
    slope = np.bincount(town_of, weights=np.where(follows, sigma * s + epsilon * d, 0.0), minlength=towns)
    margin = pi[None, :] - pi[:, None] - kappa               # [s, t]: the gap from s up to t, less the carriage
    active = margin > 0
    flow = np.where(active, eagerness * margin, 0.0)
    f = net - flow.sum(axis=1) + flow.sum(axis=0)
    jac = -eagerness * (active | active.T).astype(np.float64)
    np.fill_diagonal(jac, slope + eagerness * (active.sum(axis=1) + active.sum(axis=0)))
    return f, jac, flow


def clear(town_of, cost, s0, d0, sigma, epsilon, kappa, eagerness, tolerance, most_steps, widest):
    """The towns' ln prices at which every town's market clears, for one good.

    town_of: each cell's town (a row of kappa); cost: its carriage to that town (ln price); s0, d0: what the cell
    offers and wants at the reference price; kappa[s, t]: the carriage from town s to town t; eagerness: what merchants
    carry between two towns for each unit of margin; tolerance: the largest imbalance of a town that counts as none;
    widest: no ln price is looked for beyond +-this. Returns (pi of the towns, flow[s, t], steps taken, the largest
    imbalance left). Where the good is offered nowhere, or wanted nowhere, there is no price: pi is None."""
    towns = kappa.shape[0]
    if not (s0.sum() > 0 and d0.sum() > 0):
        return None, np.zeros((towns, towns)), 0, 0.0
    a = autarky(s0, d0, sigma, epsilon)
    args = (town_of, cost, a, s0, d0, sigma, epsilon, kappa, eagerness)
    pi = np.zeros(towns)
    f, jac, flow = _imbalance(pi, *args)
    steps = 0
    while float(np.abs(f).max()) > tolerance and steps < most_steps:
        steps += 1
        ridge = TINY + RIDGE * float(np.abs(np.diag(jac)).max())
        newton = np.linalg.solve(jac + ridge * np.eye(towns), -f)
        own = -f / np.maximum(np.diag(jac), ridge)           # each town's price moved as if the others stood still
        size = float(f @ f)
        for step in (newton, own):                           # Newton's step; where no share of it helps, the towns' own steps
            step = np.clip(step, -1.0, 1.0)                  # no price more than e times, or less than 1/e of, what it was
            share, better = 1.0, None
            while share > SMALLEST_SHARE:
                trial = np.clip(pi + share * step, -widest, widest)
                found = _imbalance(trial, *args)
                if float(found[0] @ found[0]) < size:
                    better = (trial,) + found
                    break
                share *= 0.5
            if better is not None:
                break
        if better is None:                                   # no step however small improves it: this is as near as it comes
            break
        pi, f, jac, flow = better
    return pi, flow, steps, float(np.abs(f).max())
