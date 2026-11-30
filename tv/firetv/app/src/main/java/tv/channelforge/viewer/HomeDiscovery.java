package tv.channelforge.viewer;
import java.util.*;

/** Stable session discovery. No personal histories leave this device. */
final class HomeDiscovery {
    interface Key<T> { String key(T row); }
    interface Score<T> { long score(T row); }
    static long weight(long active, long starts) {
        return Math.min(1000000, Math.max(0, active)) * 10 + Math.min(1000000, Math.max(0, starts));
    }
    static long hash(String key, String seed) {
        long hash = 2166136261L;
        String value = seed + ":" + key;
        for (int index = 0; index < value.length(); index++) hash = ((hash ^ value.charAt(index)) * 16777619L) & 0xffffffffL;
        return hash;
    }
    static <T> List<T> rank(Collection<T> input, Key<T> key, Score<T> score, String seed, Map<String,Integer> held) {
        List<T> rows = new ArrayList<>(input);
        Collections.sort(rows, (a,b) -> {
            int result = Long.compare(score.score(b), score.score(a));
            if (result == 0) result = Long.compare(hash(key.key(a),seed), hash(key.key(b),seed));
            return result == 0 ? key.key(a).compareTo(key.key(b)) : result;
        });
        for (T row : rows) if (!held.containsKey(key.key(row))) held.put(key.key(row),held.size());
        Collections.sort(rows, (a,b) -> Integer.compare(held.get(key.key(a)),held.get(key.key(b))));
        return rows;
    }
}
