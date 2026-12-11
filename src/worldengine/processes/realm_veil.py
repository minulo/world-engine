"""Realm, the fantasy layer "realm": a second land beyond the veil, shaped by the world's mana.

Model (Invented; data/fantasy/realm.yaml, which needs the layer magic). Every rule here is made up [INVENTED]: a rule
of the fantasy layer, not a claim about any real world.

The Realm lies on the same sphere as the world, beyond a veil, and is made of mana: it rises where mana gathers and
opens into the Void where there is too little.

    realm_height = H * ln(max(density, floor) / void_below)    (+ the spire's height at a wellspring)

so that the Realm's shore, height 0, is where the world's mana stands at the layer's least density for the Realm, and
it climbs by H for each e-folding of mana above it. Where the height is below 0 the cell is Void (realm_void).

Rivers of light: light runs downhill over the Realm as water runs over the world, each cell to its lowest neighbour
(the library's routing, library/drainage.py, receivers), into the Void or into a still pool at the bottom of a hollow;
each cell sheds the mana its own world cell makes each year, and realm_light is what passes through a cell, its own
and all that runs into it (thaum a year).

The land of the Realm by the first rule that holds: the Void where the Realm opens; a spire at a wellspring (the aura
wellspring of the layer magic); else the land of the aspect that leads the mana there (deep: crystal steppe, ember:
cinder waste, elder: standing stones, verdant: everwood, tempest: storm reach); ash plain where the mana has none.

The veil between the world and the Realm is thin where magic runs wild and along the ley lines, thinnest at a nexus
and torn at a wellspring:

    veil = max(wild_magic, the thinness of the ley line here, 1 at a wellspring)        (0: whole, 1: torn)

Ignores: everything: the layer is invented. Within its own rules: any way the Realm acts back on the world or on the
mana (the layer enchanted adds some), and any change of the Realm with the seasons.
Wrong where: everywhere, as a claim about any real world: it is not one. Within its own rules the Realm is as coarse
as the mesh: its coasts and rivers of light follow the world's cells.
"""
import numpy as np

from ..library import drainage as dr
from ..library.mana import ASPECTS
from ..library.units import M2_PER_KM2
from ..process import Process

VOID, ASH, SPIRE = "void", "ash_plain", "spire"
LAND_OF = {"deep": "crystal_steppe", "ember": "cinder_waste", "elder": "standing_stones", "verdant": "everwood", "tempest": "storm_reach"}
RULE_DOWNHILL, RULE_VOID, RULE_POOL = 0, 1, 2          # realm_receiver's rule: as the names of its explanation
VEIL_WHOLE, VEIL_WILD, VEIL_LINE, VEIL_SPRING = 0, 1, 2, 3


class RealmBeyondVeil(Process):
    stage = "climate"
    reads = ("mana_density", "mana_source", "wild_magic", "aura", "mana_aspect", "ley_line", "cell_area")
    writes = ("realm_height", "realm_void", "realm_biome", "realm_receiver", "realm_light", "veil")
    model = ("invented: a second land beyond the veil, rising where the world's mana gathers and opening into the Void "
             "where there is too little, with rivers of light running down it and lands by the aspect of the mana")
    drivers = {"realm_height": ("density", "spire", "at"), "realm_void": ("density",), "realm_biome": ("rule", "density"),
               "realm_receiver": ("rule",), "realm_light": ("own", "where"), "veil": ("rule", "wildness")}

    def run(self, ctx):
        c, mesh = ctx.const, ctx.mesh
        density = np.maximum(ctx.read("mana_density").astype(np.float64), 0.0)
        aura_names, aspect_names, line_names = (list(ctx.categories(f)) for f in ("aura", "mana_aspect", "ley_line"))
        aura, aspect, line = (np.asarray(ctx.read(f)).astype(np.int64) for f in ("aura", "mana_aspect", "ley_line"))
        spring = aura == aura_names.index("wellspring")
        # the Realm's height, and the Void below its shore
        spire = np.where(spring, c["spire_m"], 0.0)
        height = c["height_m_per_e_folding"] * np.log(np.maximum(density, c["floor_thaum_km2"]) / c["void_below_thaum_km2"]) + spire
        void = height < 0
        # its lands
        names = list(ctx.categories("realm_biome"))
        land_of = np.array([names.index(LAND_OF[a]) if a in LAND_OF else names.index(ASH) for a in aspect_names])
        biome = np.where(void, names.index(VOID), np.where(spring, names.index(SPIRE), land_of[aspect])).astype(np.int16)
        # rivers of light, downhill to the Void or to a still pool
        recv = dr.receivers(height, void, mesh.nbr)
        area = ctx.read("cell_area").astype(np.float64) / M2_PER_KM2                    # km²
        own = np.where(void, 0.0, np.maximum(ctx.read("mana_source").astype(np.float64), 0.0) * area)   # thaum/yr
        light = np.where(void, 0.0, dr.accumulate(dr.flow_stack(recv), recv, own))
        rule = np.where(void, RULE_VOID, np.where(recv >= 0, RULE_DOWNHILL, RULE_POOL)).astype(np.int32)
        # the veil
        thin = c["veil"]
        by_line = np.array([float(thin["line_thinness"].get(name, 0.0)) for name in line_names])[line]
        wild = np.clip(ctx.read("wild_magic").astype(np.float64), 0.0, 1.0)
        veil = np.maximum(wild, by_line)
        veil = np.where(spring, thin["at_wellspring"], veil)
        veil_rule = np.where(spring, VEIL_SPRING, np.where(veil <= 0, VEIL_WHOLE, np.where(by_line >= wild, VEIL_LINE, VEIL_WILD))).astype(np.int32)
        ctx.write("realm_height", height)
        ctx.write("realm_void", void)
        ctx.write("realm_biome", biome)
        ctx.write("realm_receiver", recv.astype(np.int32))
        ctx.write("realm_light", light)
        ctx.write("veil", veil)
        if ctx.recording:
            ctx.driver("realm_height", "density", density)
            ctx.driver("realm_height", "spire", spire)
            ctx.driver("realm_height", "at", spring.astype(np.int32))             # 0 plain ground, 1 a spire
            ctx.driver("realm_void", "density", density)
            ctx.driver("realm_biome", "rule", biome.astype(np.int32))
            ctx.driver("realm_biome", "density", density)
            ctx.driver("realm_receiver", "rule", rule)
            ctx.driver("realm_light", "own", own)
            ctx.driver("realm_light", "where", void.astype(np.int32))             # 0 the Realm, 1 the Void
            ctx.driver("veil", "rule", veil_rule)
            ctx.driver("veil", "wildness", wild)


assert set(LAND_OF) == set(ASPECTS)                       # every aspect of the layer magic has a land in the Realm
