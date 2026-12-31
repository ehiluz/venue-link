package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class SpaceMotionTest {
    private final List<Integer> ops=new ArrayList<>(), positions=new ArrayList<>(), speeds=new ArrayList<>();
    private final Gestures g=new Gestures((op,a,b)->{ops.add(op); positions.add(a); speeds.add(b);});
    private void touch(int t,int n,int x,int y) { g.sample(t,n,x+1000,y+900,240); }
    private void start() { g.fluid=true; touch(0,4,0,0); }
    private void move(int t,int x) { touch(t,4,x,0); }
    private void lift(int t) { touch(t,3,0,0); touch(t+12,2,0,0); touch(t+24,0,0,0); }
    private void expect(Integer... want) { assertEquals(Arrays.asList(want),ops); }
    @Test public void holdsAndReverses() {
        start(); move(20,150); move(650,150); move(760,335); move(890,90); lift(1180);
        expect(23,24,24,24,26);
        assertTrue(positions.get(2)<positions.get(1)); assertTrue(positions.get(3)>positions.get(1));
    }
    @Test public void pauseBeforeReleaseKillsFlick() {
        start(); move(20,105); move(42,200); move(350,200); lift(351); expect(23,24,24,26);
    }
    @Test public void quickFlick() {
        start(); move(24,80); move(60,160); lift(86); expect(23,24,24,25);
        assertTrue(speeds.get(3)<0);
    }
    @Test public void slowLeftCompletesOnFirstLiftOnly() {
        start(); move(300,-150); move(600,-370); expect(23,24,24);
        lift(1400); g.cancel(); expect(23,24,24,25);
        assertTrue(positions.get(3)>0); assertTrue(speeds.get(3)>0);
    }
    @Test public void pullBackAtEnd() {
        start(); move(250,440); move(310,321); lift(330); expect(23,24,24,26);
    }
    @Test public void neverFlickFromJitter() {
        start(); move(8,48); lift(10); expect(23,24,26);
    }
    @Test public void cancelledDragTwice() {
        start(); move(50,-200); g.cancel(); g.cancel(); lift(210); expect(23,24,26);
    }
    @Test public void lockAxes() {
        start(); touch(30,4,10,75); touch(70,4,200,160); lift(80); expect(14);
        touch(150,4,0,0); touch(165,4,50,5); touch(240,4,60,290); lift(320); expect(14,23,24,24,26);
    }
    @Test public void fallbackAndTouchBar() {
        touch(0,4,0,0); move(100,-180); lift(125); g.fluid=true; g.command(11); expect(12,11);
    }
    @Test public void boundLongTravel() {
        start(); move(200,1350); lift(250); expect(23,24,25);
        assertEquals(-990000,(int)positions.get(2));
    }
}
