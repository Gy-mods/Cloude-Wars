package me.sirsz.cloudewars.teams;

import com.l299l.newbedwars.api.events.ShopItemStackEvent;
import org.bukkit.Material;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;

/** Team wood: the shop shows and gives the buyer's team planks instead of oak planks (mangrove planks for red). */
public final class TeamWood implements Listener {

    private final TeamBlocks teamBlocks;

    public TeamWood(TeamBlocks teamBlocks) {
        this.teamBlocks = teamBlocks;
    }

    @EventHandler
    public void onShopItem(ShopItemStackEvent event) {
        if (event.getItem().getType() != Material.OAK_PLANKS || event.getTeam().isEmpty()) {
            return;
        }
        Material planks = teamBlocks.forTeam(Material.OAK_PLANKS, event.getTeam().get().getColorId());
        if (planks != Material.OAK_PLANKS) {
            event.setItem(event.getItem().withType(planks)); // withType keeps the meta New Bedwars recognises its items by
        }
    }
}
