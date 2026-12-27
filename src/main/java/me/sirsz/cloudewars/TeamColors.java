package me.sirsz.cloudewars;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import net.kyori.adventure.text.format.NamedTextColor;
import org.jspecify.annotations.Nullable;

/**
 * Team colors. New Bedwars identifies them by vanilla text color names ({@code TeamView.getColorId()}, e.g. GOLD);
 * admins type block color names in /bw createTeam ("orange", "lime", "blue", ...), and so does cloudewars.yml.
 */
public final class TeamColors {

    /** The ids of the 14 team colors that have a dye color, by their block color name. */
    private static final Map<String, String> IDS = Map.ofEntries(
            Map.entry("white", "WHITE"), Map.entry("orange", "GOLD"), Map.entry("pink", "LIGHT_PURPLE"),
            Map.entry("light_blue", "AQUA"), Map.entry("yellow", "YELLOW"), Map.entry("lime", "GREEN"),
            Map.entry("gray", "DARK_GRAY"), Map.entry("light_gray", "GRAY"), Map.entry("cyan", "DARK_AQUA"),
            Map.entry("purple", "DARK_PURPLE"), Map.entry("blue", "DARK_BLUE"), Map.entry("green", "DARK_GREEN"),
            Map.entry("red", "RED"), Map.entry("black", "BLACK"));
    private static final Map<String, String> NAMES = new HashMap<>();

    static {
        IDS.forEach((name, id) -> NAMES.put(id, name));
    }

    private TeamColors() {
    }

    /** The id of a color name, translated the same way as New Bedwars' /bw createTeam; null if there is no such color. */
    public static @Nullable String id(String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        String id = IDS.get(lower);
        if (id != null) {
            return id;
        }
        return NamedTextColor.NAMES.value(lower) == null ? null : lower.toUpperCase(Locale.ROOT);
    }

    /** The block color name of a team color id ("orange" for GOLD), or null for colors without one (DARK_RED, BLUE). */
    public static @Nullable String name(String id) {
        return NAMES.get(id);
    }
}
