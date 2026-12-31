package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class PinchMotionTest {
    final List<Integer> ops=new ArrayList<>();
    double factor=1;
    final Gestures g=new Gestures((op,x,y)->{
        ops.add(op);
        if (op==33) {
            assertTrue(Math.abs(x)<90000);
            factor*=1+x/1_000_000.0;
        }
    });
    void start() {
        g.nativePinch=true;
        g.sample(0,1,0,0,0);
        g.sample(10,2,180,0,360);
    }
    void move(long t,int x,int span) { g.sample(t,2,x,0,span); }
    void end() {
        g.sample(800,1,0,0,0); g.sample(810,1,90,0,0); g.sample(820,0,0,0,0);
        assertFalse(g.coast(840));
    }
    void expect(Integer... sequence) { assertEquals(Arrays.asList(sequence),ops); }
    @Test public void closedPathAndNoMomentum() {
        start(); move(50,180,560); assertEquals(690.0/490,factor,.00001);
        move(80,180,260); assertEquals(390.0/490,factor,.00001);
        move(100,180,360); end(); assertEquals(1,factor,.00001);
        assertEquals(Integer.valueOf(32),ops.get(0));
        assertEquals(Integer.valueOf(34),ops.get(ops.size()-1));
        assertTrue(ops.subList(1,ops.size()-1).stream().allMatch(n->n==33));
    }
    @Test public void asymmetricAndJitter() {
        start(); move(50,187,374); expect();
        move(60,190,380); move(70,190,381); move(80,190,379);
        move(95,190,380); expect(32,33);
        move(110,191,382); end(); expect(32,33,33,34);
    }
    @Test public void includesLastSpanOnce() {
        start(); move(50,180,340); g.lastPinchSpan(330); end();
        g.lastPinchSpan(310); g.cancel(); expect(32,33,33,34);
        assertEquals(460.0/490,factor,.00001);
    }
    @Test public void cancelAndRecover() {
        start(); move(50,180,380); g.cancel(); g.cancel();
        start(); move(50,180,340); end(); expect(32,33,35,32,33,34);
    }
    @Test public void extraFingerCancelsWithoutDragging() {
        start(); move(50,180,340); g.sample(90,3,190,0,0);
        g.sample(230,3,300,0,0); end(); expect(32,33,35);
    }
    @Test public void chordBeforeSettleDoesNotZoom() {
        start(); move(22,180,400); g.sample(32,3,180,0,0);
        g.sample(45,4,180,0,0); g.sample(80,4,380,0,0); end(); expect(11);
    }
    @Test public void parallelScrollWithSpanNoise() {
        start(); move(50,204,367); move(80,220,346); move(120,260,420); end();
        expect(6,6,6,5);
    }
    @Test public void rightClickStillWorks() {
        start(); move(60,182,361); g.sample(105,1,0,0,0);
        g.sample(145,0,0,0,0); expect(3);
    }
    @Test public void fallback() {
        start(); g.nativePinch=false;
        move(50,180,460); move(80,180,354); end(); expect(8,9);
    }
}
