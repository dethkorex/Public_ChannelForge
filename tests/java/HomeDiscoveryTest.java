package tv.channelforge.viewer;
import java.util.*;

public class HomeDiscoveryTest {
    public static void main(String[] args) {
        Map<String,Integer> held = new HashMap<>();
        List<String> source = Arrays.asList("quiet","popular","other");
        List<String> first = HomeDiscovery.rank(source,s->s,s->s.equals("popular")?7:0,"session",held);
        if (!first.get(0).equals("popular")) throw new AssertionError("Measured playback must lead initial picks");
        List<String> refresh = HomeDiscovery.rank(source,s->s,s->s.equals("other")?999:0,"session",held);
        if (!refresh.equals(first)) throw new AssertionError("Refreshing data moved focused cards");
        if (HomeDiscovery.weight(-1,-1)!=0) throw new AssertionError("Invalid counters became popularity");
        if (HomeDiscovery.hash("film","one")==HomeDiscovery.hash("film","two")) throw new AssertionError("No session variety");
        System.out.println("PASS native Home discovery ranking and stable focus order");
    }
}
