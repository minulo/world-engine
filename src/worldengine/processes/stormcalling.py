"""Stormcalling, the fantasy layer "enchanted": tempest mana draws water into the air.

Model (Invented; data/fantasy/enchanted.yaml). Every rule here is made up [INVENTED]: a rule of the fantasy layer, not
a claim about any real world.

Over land, tempest mana (the part of the mana that storms sparked, a field of the layer magic) calls water out of the
ground and the plants into the air, in proportion, the same in every month:

    called_water = w * mana_tempest        (mm/month, on land; none at sea)

a member of the group moisture_source, which Moisture adds to the vapour the air carries in the next round. The water
then falls as rain where the air takes it, so the land downwind of tempest mana is wetter: magic changes the world's
weather, and through it its rivers, soils and plants. The water called is not taken from the soil's own budget.

Ignores: everything: the layer is invented. Within its own rules: where the water called comes from (it is added, not
moved), the seasons, and any limit to how much the air can take up.
Wrong where: everywhere, as a claim about any real world: it is not one.
"""
import numpy as np

from ..process import Process


class Stormcalling(Process):
    stage = "climate"
    reads = ("mana_tempest", "ocean_mask")
    adds_to = {"moisture_source": "called_water"}
    model = "invented: tempest mana calls water into the air over land, in proportion, which falls as rain downwind"
    drivers = {"called_water": ("tempest", "where")}

    def run(self, ctx):
        tempest = np.maximum(ctx.read("mana_tempest").astype(np.float64), 0.0)            # thaum/km²
        land = ~np.asarray(ctx.read("ocean_mask"), dtype=bool)
        water = np.where(land, ctx.const["water_mm_month_per_thaum_km2"] * tempest, 0.0)
        ctx.add_to_group("moisture_source", np.broadcast_to(water, (ctx.months, ctx.mesh.n)))
        if ctx.recording:
            ctx.driver("called_water", "tempest", tempest)
            ctx.driver("called_water", "where", (~land).astype(np.int32))         # 0 land, 1 sea
