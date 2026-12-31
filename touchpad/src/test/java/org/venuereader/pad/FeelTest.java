package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class FeelTest {
    final List<Integer> ops=new ArrayList<>();
    int x,y,coastX,coastY;
    final Gestures g=new Gestures((op,a,b)->{
        ops.add(op); x=a; y=b;
        if(op==7) { coastX+=a; coastY+=b; }
    });
    void t(int ms,int n,int x,int y) { g.sample(ms,n,x,y,360); }
    void expect(Integer... seq) { assertEquals(Arrays.asList(seq),ops); }

    @Test public void deliberateFivePixelCorrection() {
        t(0,1,0,0); t(16,1,3,0); t(32,1,5,0); t(45,0,0,0);
        expect(1); assertTrue(x>=950 && x<1400);
    }
    @Test public void smallWobbleIsTap() {
        t(0,1,0,0); t(10,1,3,0); t(25,1,-5,0); t(32,1,1,2); t(45,0,0,0);
        expect(2);
    }
    @Test public void reverseAfterFlingIsPrecise() {
        t(0,1,0,0); t(12,1,80,0); t(28,1,75,0);
        assertTrue(x<0 && x>-1500);
    }
    @Test public void turnWithoutLifting() {
        t(0,2,0,0); t(50,2,0,-180); t(65,2,13,-180);
        assertTrue(x>0); assertEquals(0,y);
        t(82,2,24,-169); assertTrue(x>0 && y>0);
    }
    @Test public void scrollReversesImmediately() {
        t(0,2,0,0); t(55,2,120,0); t(72,2,108,0); t(92,0,0,0);
        assertTrue(g.coast(108)); assertTrue(coastX<0);
    }
    @Test public void noFlingAfterLongPauseOrLateFrame() {
        t(0,2,0,0); t(45,2,0,130); t(140,0,0,0); assertFalse(g.coast(160));
        t(170,2,0,0); t(220,2,0,130); t(235,0,0,0); assertFalse(g.coast(430));
        expect(6,5,6,5);
    }
    @Test public void noMomentumWhenDisabledOrInterrupted() {
        g.momentumEnabled=false;
        t(0,2,0,0); t(42,2,150,0); t(60,0,0,0); assertFalse(g.coast(80));
        g.momentumEnabled=true;
        t(90,2,0,0); t(145,2,120,0); t(152,3,0,0); t(170,0,0,0);
        assertFalse(g.coast(185)); expect(6,5,6,5);
    }
    @Test public void twoFingerBrakeDoesNotOpenMenu() {
        t(0,2,0,0); t(52,2,0,90); t(67,0,0,0); g.coast(83);
        t(99,1,0,0); t(111,2,0,0); t(140,0,0,0); t(210,1,0,0); t(245,0,0,0);
        expect(6,7,5,2);
    }
    @Test public void integratedMomentumIndependentOfFrameRate() {
        int[] total=new int[2];
        for(int k=0;k<2;k++) {
            g.cancel(); coastY=0; t(0,2,0,0); t(48,2,0,100); t(70,0,0,0);
            int dt=k==0 ? 8:16;
            for(int ms=70+dt;ms<=390;ms+=dt) g.coast(ms);
            total[k]=coastY;
        }
        assertTrue(total[0]>50); assertEquals(total[0],total[1],1);
    }
    @Test public void edgePalmQuarantinedUntilLift() {
        Contacts c=new Contacts();
        assertFalse(c.add(7,12,900,2560,1600,165,96));
        assertTrue(c.add(2,18,650,2560,1600,64,50));
        assertTrue(c.ignored(7)); assertFalse(c.ignored(2));
        c.lift(7); assertTrue(c.add(7,350,550,2560,1600,92,70));
        assertFalse(c.ignored(7));
        assertFalse(c.add(31,1300,750,2560,1600,240,0)); c.clear();
        assertFalse(c.ignored(31));
    }
    @Test public void stableDragStartsBeforeTimeoutAndStopsAtFirstLift() {
        t(0,3,0,0); t(20,3,17,0); t(54,3,36,0);
        expect(4,1); g.lastDragPoint(70,40,0);
        t(70,2,180,180); t(104,2,300,230); t(115,0,0,0);
        expect(4,1,1,5);
    }
    @Test public void avoidStaggeredDragWhenChangingDirection() {
        t(0,3,0,0); t(20,3,25,0); t(54,3,0,40);
        t(75,4,90,90); t(120,4,92,240); t(150,0,0,0); expect(14);
    }
    @Test public void stopPinchJitterButPassReversal() {
        g.nativePinch=true;
        t(0,2,0,0); g.sample(50,2,0,0,380);
        g.sample(60,2,0,0,378); g.sample(71,2,0,0,380);
        expect(32,33);
        g.sample(80,2,0,0,376); assertTrue(x<0);
        t(95,0,0,0); expect(32,33,33,34);
    }
    @Test public void correctionAtReleaseDoesNotAbortLongSwipe() {
        g.fluid=true; t(0,4,0,0); t(125,4,350,0); t(129,4,348,0); t(133,0,0,0);
        expect(23,24,25);
    }
    @Test public void earlierPreviewNoAccidentalCommit() {
        g.fluid=true; g.supportsOverview=true;
        t(0,4,0,0); t(32,4,22,0); t(85,0,0,0);
        t(140,4,0,0); t(173,4,0,-28); t(195,0,0,0);
        expect(23,24,26,27,24,26);
    }
    @Test public void mixedChordsHaveNoStrayActions() {
        // Replay 100 independent contacts on the same recognizer. Extending a
        // sequence must not resurrect a pending action from a previous chord.
        g.nativePinch=g.supportsOverview=g.fluid=true;
        for (int i=0; i<100; i++) {
            int start=500*i;
            ops.clear();
            t(start,1,0,0);
            t(start+12,2,50,0);
            t(start+24,2,53,0);
            switch ((i*7)%5) {
                case 0:
                    t(start+42,1,0,0); t(start+65,0,0,0); expect(3); break;
                case 1:
                    t(start+60,2,50,15); t(start+200,0,0,0); expect(6,5); break;
                case 2:
                    g.sample(start+75,2,50,0,380); t(start+90,0,0,0); expect(32,33,34); break;
                case 3:
                    t(start+35,3,100,0); t(start+156,3,120,0);
                    t(start+200,0,0,0); expect(4,1,5); break;
                default:
                    t(start+35,3,100,0); t(start+51,3,121,0);
                    t(start+75,4,160,0); t(start+92,4,184,0);
                    t(start+170,0,0,0); expect(23,24,26);
            }
            assertFalse(g.coast(start+215));
        }
    }
    @Test public void pinchReturnsToOriginAtThreeSpans() {
        for (int span:new int[]{100,360,850}) {
            double[] gain={1};
            PinchMotion p=new PinchMotion((op,delta,b)->{
                if (op==33) gain[0]*=1+delta/1000000.0;
            });
            p.start(span); p.move(span+85); p.move(span-50); p.move(span); p.finish(false);
            assertEquals(1,gain[0],.000025);
        }
    }
}
