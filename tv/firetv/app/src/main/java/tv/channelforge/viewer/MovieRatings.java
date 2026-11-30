package tv.channelforge.viewer;

import java.util.Arrays;
import java.util.Locale;

final class MovieRatings {
    private MovieRatings() { }

    static boolean kidsOnly(String value) {
        String rating = (value == null ? "" : value).trim().toUpperCase(Locale.ROOT)
                .replaceFirst("^(?:US|USA|MPAA|GB|UK|AU|CA|NZ|DE|FR)[: -]+", "")
                .replaceAll("[\\s_-]+", "");
        return Arrays.asList("G", "PG", "PG13", "TVY", "TVY7", "TVY7FV", "TVG", "TVPG", "TV14",
                "U", "UC", "12A", "14A", "M", "M15+", "MA15+").contains(rating)
                || rating.matches("(?:FSK|R)?(?:[0-9]|1[0-6])\\+?");
    }
}
