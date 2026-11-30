package tv.channelforge.viewer;
import java.io.*;
import java.nio.file.Files;

public class ArtworkStoreTest {
    public static void main(String[] args) throws Exception {
        File root = Files.createTempDirectory("artwork-store-test").toFile();
        try {
            String url="https://relay.example/studio/a/api/plex/image?path=one&size=poster";
            ArtworkStore first = new ArtworkStore(root);
            first.put(url,new byte[]{1,2,3});
            ArtworkStore reopened = new ArtworkStore(root);
            if (reopened.read(url).length!=3) throw new AssertionError("Disk cache must survive Activity/app recreation");
            if (reopened.read(url.replace("/studio/a/","/studio/b/"))!=null) throw new AssertionError("Studio cache collision");
            if (reopened.read(url.replace("size=poster","size=backdrop"))!=null) throw new AssertionError("Artwork size collision");
            byte[] large=new byte[ArtworkStore.MAX_IMAGE];
            for(int n=0;n<20;n++) reopened.put(url+"&item="+n,large);
            long bytes=0;
            for(File image:new File(root,"artwork-v1").listFiles())bytes+=image.length();
            if(bytes>48L*1024*1024)throw new AssertionError("Artwork disk budget exceeded");
            boolean rejected=false;
            try{ArtworkStore.readBounded(new ByteArrayInputStream(new byte[ArtworkStore.MAX_IMAGE+1]));}
            catch(IOException expected){rejected=true;}
            if(!rejected)throw new AssertionError("Oversized download must be bounded");
            System.out.println("PASS Android/Fire TV persistent artwork cache, isolation and disk budget");
        } finally {remove(root);}
    }
    private static void remove(File file){
        File[] children=file.listFiles();
        if(children!=null)for(File child:children)remove(child);
        file.delete();
    }
}
