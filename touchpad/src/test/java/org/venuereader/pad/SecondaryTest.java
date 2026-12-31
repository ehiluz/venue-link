package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class SecondaryTest {
    final List<Integer> sent=new ArrayList<>();
    final Gestures g=new Gestures((op,x,y)->sent.add(op));
    void tap(int x,int y) {
        g.sample(0,1,x,y,0); g.sample(30,0,0,0,0);
    }
    void pair(int t) {
        g.sample(t,1,40,1490,0); g.sample(t+10,2,140,1490,200);
        g.sample(t+25,1,40,1490,0); g.sample(t+35,0,0,0,0);
    }
    void expect(Integer... ops) { assertEquals(Arrays.asList(ops),sent); sent.clear(); }

    @Test public void boundariesAndDefault() {
        tap(0,1599); pair(60); expect(2,3);
        g.secondary=Gestures.LEFT_CORNER;
        tap(0,1599); tap(191,1408); tap(192,1408); tap(191,1407); tap(2559,1599); expect(3,3,2,2,2);
        g.secondary=Gestures.RIGHT_CORNER;
        tap(2368,1408); tap(2367,1408); tap(2559,1599); tap(0,1599); expect(3,2,3,2);
        g.viewport(1280,800); tap(1184,704); tap(1183,704); expect(3,2);
    }
    @Test public void cornerDoesNotStealMotionOrDrag() {
        g.secondary=Gestures.LEFT_CORNER;
        g.setDrag(Gestures.HOLD,500);
        tap(50,1500); g.sample(120,1,50,1500,0); g.sample(145,1,70,1500,0);
        g.sample(200,0,0,0,0); expect(3,1);
        g.sample(230,1,50,1500,0); g.cancel(); expect();
    }
    @Test public void zoomStillWorksWithoutPairMenus() {
        for(int i=0;i<120;i++) {
            g.secondary=1+i%2; g.smartZoom=false; pair(0); expect();
            g.smartZoom=true; pair(300); g.expireRight(600); expect();
            pair(700); pair(820); g.expireRight(1300); expect(37);
            pair(1500); g.sample(1600,1,2500,1500,0); g.sample(1630,0,0,0,0); g.expireRight(2100); expect(i%2==0?2:3);
            g.cancel();
        }
    }
}
