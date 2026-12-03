"""Wonders, the fantasy layer "enchanted": where the world's mana gathers, it works wonders on the world.

Model (Invented; data/fantasy/enchanted.yaml). Every rule here is made up [INVENTED]: a rule of the fantasy layer, not
a claim about any real world.

The wonder of a place, by the first rule that holds:

    sky isles        a wellspring on land: the ground there has risen into the air, islands afloat over it
    crystal wastes   land where wild magic runs at least the layer's least for them: the ground has turned to crystal
    ember fields     land with at least the layer's least ember mana: fire that does not burn out
    rime groves      land with at least the layer's least frozen mana: ice that does not melt, in which trees grow
    storm crowns     high land (at least the layer's least height) with at least the layer's least tempest mana:
                     standing storms on the peaks
    everbloom        land with at least the layer's least verdant mana: plants that bloom all year
    glimmer sea      sea with at least the layer's least tempest mana: the water shines at night
    none             elsewhere

A wonder is a reading of the mana: it changes nothing else of the world (the layer's Stormcalling does, through the
water the air takes up), and nothing else reads it.

Ignores: everything: the layer is invented. Within its own rules: the seasons, and how wonders would change the
climate, the soil or the plants around them.
Wrong where: everywhere, as a claim about any real world: it is not one.
"""
import numpy as np

from ..process import Process

ORDER = ("sky_isles", "crystal_wastes", "ember_fields", "rime_groves", "storm_crowns", "everbloom", "glimmer_sea")


class WorldWonders(Process):
    stage = "climate"
    reads = ("mana_ember", "mana_verdant", "mana_tempest", "frozen_mana", "wild_magic", "aura", "ocean_mask", "height_above_sea")
    writes = ("wonder",)
    model = "invented: where the mana gathers it works wonders: sky isles, crystal wastes, ember fields, rime groves, storm crowns, everbloom, glimmer sea"
    drivers = {"wonder": ("rule", "ember", "verdant", "tempest", "frozen", "wildness", "height")}

    def run(self, ctx):
        c = ctx.const
        sea = np.asarray(ctx.read("ocean_mask"), dtype=bool)
        land = ~sea
        ember, verdant, tempest, frozen, wild = (ctx.read(f).astype(np.float64) for f in
                                                ("mana_ember", "mana_verdant", "mana_tempest", "frozen_mana", "wild_magic"))
        height = np.maximum(ctx.read("height_above_sea").astype(np.float64), 0.0)
        aura_names = list(ctx.categories("aura"))
        spring = np.asarray(ctx.read("aura")).astype(np.int64) == aura_names.index("wellspring")
        holds = {
            "sky_isles": land & spring,
            "crystal_wastes": land & (wild >= c["crystal_wild_from"]),
            "ember_fields": land & (ember >= c["ember_from_thaum_km2"]),
            "rime_groves": land & (frozen >= c["rime_from_thaum_km2"]),
            "storm_crowns": land & (tempest >= c["storm_crown_from_thaum_km2"]) & (height >= c["storm_crown_from_m"]),
            "everbloom": land & (verdant >= c["bloom_from_thaum_km2"]),
            "glimmer_sea": sea & (tempest >= c["glimmer_from_thaum_km2"]),
        }
        names = list(ctx.categories("wonder"))
        wonder = np.full(ctx.mesh.n, names.index("none"), dtype=np.int16)
        for name in reversed(ORDER):                      # the first rule that holds wins: write the last first
            wonder[holds[name]] = names.index(name)
        ctx.write("wonder", wonder)
        if ctx.recording:
            ctx.driver("wonder", "rule", wonder.astype(np.int32))
            for term, value in (("ember", ember), ("verdant", verdant), ("tempest", tempest), ("frozen", frozen),
                                ("wildness", wild), ("height", height)):
                ctx.driver("wonder", term, value)
