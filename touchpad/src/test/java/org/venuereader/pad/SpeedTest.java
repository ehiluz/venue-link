package org.venuereader.pad;

import org.junit.Test;
import static org.junit.Assert.*;

public class SpeedTest {
    private int output(boolean scroll,double level) {
        int[] result={0};
        Gestures g=new Gestures((op,x,y)->result[0]+=scroll?y:x);
        g.sensitivity=g.scrollSpeed=level;
        g.sample(0,scroll?2:1,500,500,300);
        g.sample(60,scroll?2:1,scroll?500:1500,scroll?1500:500,300);
        return result[0];
    }
    @Test public void migrationAndRollback() {
        for(int i=0;i<=4;i++) assertEquals(i*250,Speed.restore(i,-1));
        for(int i=0;i<=1000;i++) assertEquals(i,Speed.restore(Speed.legacy(i),i));
        assertEquals(250,Speed.restore(1,750));
        assertEquals(500,Speed.restore(2,1001));
        assertEquals(0,Speed.position(-100,10,336));
        assertEquals(1000,Speed.position(400,10,336));
        assertEquals("12.5%",Speed.label(125));
    }
    @Test public void bothCurvesMatchLegacyAndRemainMonotonic() {
        for(boolean scroll:new boolean[]{false,true}) {
            int previous=-1;
            for(int i=0;i<=1000;i++) {
                int actual=output(scroll,Speed.level(i));
                assertTrue(actual>=previous); previous=actual;
                if (i%250==0) assertEquals(output(scroll,i/250),actual);
                if (i%250==125) {
                    int low=output(scroll,i/250),high=output(scroll,i/250+1);
                    assertTrue(low<actual && actual<high);
                    assertEquals((low+high)/2.0,actual,1);
                }
            }
        }
    }
}
