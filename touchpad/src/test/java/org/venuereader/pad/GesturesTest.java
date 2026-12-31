package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class GesturesTest {
    final List<Integer> ops=new ArrayList<>();
    int x,y;
    final Gestures g=new Gestures((op,a,b)->{ops.add(op);x=a;y=b;});
    void touch(int ms,int count,int x,int y) { g.sample(ms,count,x,y,220); }
    void expect(Integer... expected) { assertEquals(Arrays.asList(expected),ops); }
    @Test public void tapAndStaggeredRightClick() {
        touch(0,1,1,2); touch(12,1,3,2); touch(110,0,0,0);
        touch(220,1,12,47); touch(239,2,205,70); touch(310,1,20,64); touch(340,0,0,0);
        expect(2,3);
    }
    @Test public void noClickAfterMoveOrHold() {
        touch(0,1,0,0); touch(400,0,0,0);
        touch(900,1,0,0); touch(916,1,30,40); touch(925,0,0,0);
        expect(1);
    }
    @Test public void accelerate() {
        touch(0,1,0,0); touch(40,1,20,0); int slow=x;
        g.cancel(); touch(50,1,0,0); touch(54,1,20,0); assertTrue(x>slow*2);
    }
    @Test public void endDragAndNoTail() {
        touch(0,3,0,0); touch(16,3,40,25); touch(21,2,60,40);
        touch(31,1,5,5); touch(42,1,600,20); touch(45,0,0,0); expect(4,1,5);
    }
    @Test public void cancelDrag() {
        touch(0,3,10,10); touch(95,3,10,38); g.cancel(); g.cancel(); expect(4,1,5);
    }
    @Test public void pinchAndScrollExclusive() {
        g.sample(0,2,400,500,100); g.sample(60,2,403,499,220);
        g.sample(80,2,403,499,105); touch(94,0,0,0); expect(8,9);
    }
    @Test public void brakeNoClick() {
        touch(0,2,50,50); touch(22,2,51,80); g.commitPending(); assertEquals(0,x); assertTrue(y>0);
        touch(55,0,0,0); assertTrue(g.coast(78)); touch(80,1,5,5); touch(100,0,0,0);
        assertFalse(g.coast(112)); expect(6,7,5);
    }
    @Test public void scrollFinishes() {
        g.natural=false; touch(0,2,50,50); touch(20,2,90,50); g.commitPending(); assertTrue(x<0);
        touch(50,0,0,0); for(int i=66;i<3000;i+=16) g.coast(i);
        assertEquals(Integer.valueOf(5),ops.get(ops.size()-1)); assertFalse(g.coast(3000));
    }
    @Test public void swipeOnlyOnce() {
        touch(0,4,700,100); touch(110,4,500,103); touch(220,4,200,92); touch(250,0,0,0);
        touch(300,4,100,100); touch(390,4,120,300); touch(500,0,0,0); expect(12,14);
    }
    @Test public void fourStaggeredFingersDoNotScrollOrGrab() {
        touch(0,1,20,20); touch(10,2,40,20); touch(25,2,63,20);
        touch(32,3,90,20); touch(55,3,145,20); touch(111,4,180,20);
        g.commitPending(); expect();
        touch(132,4,310,28); touch(140,3,380,28); touch(165,0,0,0);
        expect(11);
    }
    @Test public void fourthFingerAfterEstablishedDragCannotSwitch() {
        touch(0,3,0,0); touch(75,3,90,5); touch(100,4,160,0);
        touch(130,4,410,0); touch(160,0,0,0); expect(4,1,5);
    }
    @Test public void pendingDragCancelledBeforeTimeout() {
        touch(0,3,10,10); touch(25,3,65,9); assertEquals(92,g.pendingUntil());
        g.cancel(); g.commitPending(); expect();
    }
    @Test public void shortScrollIsFlushedWithoutClick() {
        touch(0,2,10,10); touch(20,2,10,34); touch(29,1,30,10); touch(110,0,0,0);
        expect(6,5);
    }
    @Test public void shortDiagonalDoesNotSwitch() {
        touch(0,4,700,100); touch(30,4,600,110); touch(65,4,580,220); touch(80,0,0,0);
        expect();
    }
}
