package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class DragTest {
    final List<Integer> ops=new ArrayList<>();
    final Gestures g=new Gestures((op,x,y)->ops.add(op));
    void s(int ms,int count,int x) { g.sample(ms,count,x,900,count==2?260:0); }
    void expect(Integer... list) { assertEquals(Arrays.asList(list),ops); }
    void tap(int t) { s(t,1,800); s(t+35,0,0); }
    void stroke(int t) { s(t,1,800); s(t+30,1,840); s(t+55,0,0); }
    void locked() {
        g.setDrag(Gestures.LOCK,350);
        tap(0); stroke(100);
        expect(2,4,1);
        assertTrue(g.locked()); assertEquals(10155,g.lockUntil());
    }
    @Test public void defaultAndFallback() {
        assertEquals(Gestures.THREE,g.dragStyle());
        g.setDrag(Gestures.LOCK,0);
        assertEquals(Gestures.THREE,g.dragStyle());
        tap(0); stroke(100); expect(2,1);
        s(240,3,800);s(350,3,860);s(400,0,0);expect(2,1,4,1,5);
    }
    @Test public void ordinaryDoubleClickAndHold() {
        for (int style=0;style<=3;style++) {
            ops.clear();g.setDrag(style,350);
            tap(0);s(105,1,800);s(115,1,804);s(150,0,0);
            expect(2,2);
        }
    }
    @Test public void holdAndTimeBoundary() {
        g.setDrag(Gestures.HOLD,360);
        tap(0); stroke(395);expect(2,4,1,5);
        tap(650);stroke(1046);expect(2,4,1,5,2,1);
        assertFalse(g.locked());
    }
    @Test public void onlyOneStarter() {
        for (int style=1;style<=3;style++) {
            ops.clear();g.setDrag(style,400);g.contextTap=true;
            s(0,3,800);s(150,3,900);s(180,0,0);expect();
            s(250,3,800);s(300,0,0);expect(38);
            tap(400); expect(38,2);
        }
    }
    @Test public void noDragAfterMultiFingerOrCancellation() {
        g.setDrag(Gestures.HOLD,400);
        tap(0);s(60,1,800);s(80,2,930);s(130,0,0);stroke(150);
        expect(2,3,1);
        tap(260);g.cancel();stroke(370);expect(2,3,1,2,1);
    }
    @Test public void threeHandoffsAndDrop() {
        locked();
        for(int i=0;i<3;i++) stroke(250+i*100);
        tap(600);g.cancel();g.expireLock(50000);
        expect(2,4,1,1,1,1,5);
        assertFalse(g.locked());assertEquals(-1,g.lockUntil());
    }
    @Test public void continueAtNineSecondsAndRenewTimeout() {
        locked();g.expireLock(9155);assertTrue(g.locked());
        s(9155,1,400);g.expireLock(10155);assertTrue(g.locked());
        s(10600,1,450);s(10630,0,0);g.expireLock(20629);
        expect(2,4,1,1);g.expireLock(20630);g.cancel();expect(2,4,1,1,5);
    }
    @Test public void delayedTimerCannotReviveExpiredDrag() {
        locked();stroke(10155);expect(2,4,1,5,1);
    }
    @Test public void cancelDuringContinuationOnlyReleasesOnce() {
        locked();s(300,1,800);s(350,1,830);g.cancel();g.cancel();
        expect(2,4,1,1,5);
    }
    @Test public void modeChangeAndBarReleaseFirst() {
        locked();g.setDrag(Gestures.OFF,300);g.command(11);g.cancel();
        expect(2,4,1,5,11); assertFalse(g.locked());
    }
    @Test public void extraFingerCancelsLock() {
        locked();s(300,1,800);s(330,2,930);s(360,1,700);s(400,0,0);expect(2,4,1,5);
    }
    @Test public void growingContactKeepsIdUntilLift() {
        Contacts c=new Contacts();
        assertTrue(c.add(31,34,800,2560,1600,65,35));
        assertTrue(c.add(6,32,900,2560,1600,68,40));
        assertFalse(c.quarantine(31,35,800,2560,1600,144,90));
        assertTrue(c.quarantine(31,35,800,2560,1600,145,85));
        assertFalse(c.quarantine(31,900,800,2560,1600,45,20));
        assertTrue(c.ignored(31)); assertFalse(c.ignored(6));
        c.lift(31); assertTrue(c.add(31,13,800,2560,1600,50,35));
        assertTrue(c.quarantine(6,800,800,2560,1600,236,50));
    }
    @Test public void isolatedFingerRebasesWithoutTap() {
        s(0,1,800);s(16,2,540);s(30,2,580);
        assertTrue(g.isolatePalm(34,1,800,900));
        g.commitPending();s(90,0,0);expect();
        s(120,2,700);assertTrue(g.isolatePalm(135,1,800,900));
        s(150,1,820);s(180,0,0);expect(1);
    }
    @Test public void firstPalmCanGrowBeforeRealFingerArrives() {
        s(0,1,28);assertTrue(g.isolatePalm(15,0,0,0));expect();
        stroke(90);expect(1);
    }
    @Test public void mixedInterruptionsDoNotLeakButtonState() {
        Random random=new Random(17);
        for(int i=0;i<240;i++) {
            ops.clear(); locked();
            int action=i<140?i%7:random.nextInt(7);
            switch(action) {
                case 0: g.cancel();break;
                case 1: g.setDrag(Gestures.HOLD,400);break;
                case 2: g.expireLock(10155);break;
                case 3: tap(220);break;
                case 4: g.isolatePalm(400,0,0,0);break;
                case 5: s(260,1,850);s(280,2,920);s(350,0,0);break;
                case 6: g.cancel();g.command(11);break;
            }
            assertFalse(g.locked());assertEquals(-1,g.lockUntil());
            g.cancel();g.expireLock(22000);
            if (action==6) expect(2,4,1,5,11);
            else expect(2,4,1,5);
        }
    }
    @Test public void unsafeGroupAndLockedPalmRelease() {
        locked();assertFalse(g.isolatePalm(300,1,800,900));expect(2,4,1,5);
        s(350,2,930);s(410,2,1030);
        assertFalse(g.isolatePalm(435,1,950,900));g.cancel();expect(2,4,1,5,6,5);
    }
}
