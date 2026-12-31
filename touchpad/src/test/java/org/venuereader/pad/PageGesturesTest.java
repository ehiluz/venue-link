package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class PageGesturesTest {
    private final List<Integer> events=new ArrayList<>();
    private int dx;
    private int momentumDistance;
    private final Gestures g=new Gestures((op,x,y)->{
        if (op==7) momentumDistance+=Math.abs(x)+Math.abs(y);
        events.add(op);dx=x;
    });
    public PageGesturesTest() {
        g.smartZoom=g.pageSwipe=g.contextTap=g.nativePinch=true;
        g.momentumEnabled=false;
    }
    private void touch(int ms,int count,int x,int y) {g.sample(ms,count,x,y,260);}
    private void two(int ms,int x) {
        touch(ms,1,x-130,0);touch(ms+14,2,x,0);
        touch(ms+65,1,x-130,0);touch(ms+78,0,0,0);
    }
    private void expect(Integer... codes) {assertEquals(Arrays.asList(codes),events);}
    @Test public void stationaryPairProducesOneRightClick() {
        two(0,0);g.expireRight(272);expect();
        g.expireRight(273);g.expireRight(500);expect(3);
    }
    @Test public void smartZoomSuppressesBothRightClicks() {
        two(0,0);two(220,60);g.expireRight(800);expect(37);
    }
    @Test public void secondDownReservesTheDoubleTap() {
        two(0,0);touch(255,1,-115,0);g.expireRight(310);
        touch(312,2,30,0);touch(385,0,0,0);g.expireRight(700);expect(37);
    }
    @Test public void separateTapsRemainSeparate() {
        two(0,0);two(500,0);g.expireRight(900);expect(3,3);
    }
    @Test public void distantPairNotZoom() {
        two(0,0);two(200,500);g.expireRight(600);expect(3);
    }
    @Test public void focusLossInvalidatesPendingMenu() {
        two(0,0);g.cancel();g.expireRight(300);expect();
    }
    @Test public void threeFingerTapOnlyOnce() {
        touch(0,1,0,0);touch(12,2,100,0);touch(23,3,200,0);touch(48,3,205,1);
        touch(64,2,190,0);touch(75,1,100,0);touch(84,0,0,0);expect(38);
    }
    @Test public void holdAndAmbiguousTremorAreSilent() {
        touch(0,3,0,0);touch(270,0,0,0);
        touch(500,3,0,0);touch(530,3,12,0);touch(575,0,0,0);expect();
    }
    @Test public void dragNeverLooksUp() {
        touch(0,3,0,0);touch(150,3,42,0);touch(170,0,0,0);expect(4,1,5);
    }
    @Test public void horizontalStreamTracksPullback() {
        touch(0,2,0,0);touch(60,2,90,6);assertTrue(dx>0);
        touch(100,2,10,6);assertTrue(dx<0);touch(200,0,0,0);expect(36,36,7,5);
    }
    @Test public void heldSwipeEndsWithoutMovingAndAllowsReverse() {
        g.momentumEnabled=true;
        touch(0,2,0,0);touch(100,2,180,0);touch(500,0,0,0);
        expect(36,7,5);assertFalse(g.coast(520));
        touch(600,2,0,0);touch(700,2,-180,0);touch(1100,0,0,0);
        expect(36,7,5,36,7,5);assertFalse(g.coast(1120));
        assertEquals(0,momentumDistance);
    }
    @Test public void flickPreservesRealMomentumAndDoesNotEndTwice() {
        g.momentumEnabled=true;
        touch(0,2,0,0);touch(60,2,130,0);touch(78,0,0,0);
        expect(36);
        assertTrue(g.coast(94));
        assertTrue(momentumDistance>0);
        g.cancel();g.cancel();expect(36,7,39);
    }
    @Test public void scrollThatStartedVerticalIsNeverUpgradedToHistory() {
        touch(0,2,0,0);touch(60,2,0,45);touch(90,2,75,45);touch(180,0,0,0);expect(6,6,5);
    }
    @Test public void systemCancellationIsNotACommit() {
        touch(0,2,0,0);touch(100,2,180,0);g.cancel();g.cancel();expect(36,39);
    }
    @Test public void interruptSecondTapWithPinch() {
        two(0,0);touch(140,2,0,0);g.sample(205,2,0,0,280);touch(220,0,0,0);
        g.expireRight(650);expect(32,33,34);
    }
    @Test public void legacyReceiverAndOptOut() {
        g.smartZoom=g.pageSwipe=g.contextTap=false;
        two(0,0);two(130,0);touch(300,3,0,0);touch(377,0,0,0);
        touch(450,2,0,0);touch(520,2,32,0);touch(640,0,0,0);expect(3,3,6,5);
    }
}
