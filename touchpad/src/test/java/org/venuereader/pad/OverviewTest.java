package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import static org.junit.Assert.*;

public class OverviewTest {
    final List<Integer> op=new ArrayList<>(), p=new ArrayList<>(), v=new ArrayList<>();
    final Gestures g=new Gestures((id,x,y)->{op.add(id);p.add(x);v.add(y);});
    void start() { g.fluid=true; g.supportsOverview=true; move(0,0); }
    void move(long time,int delta) { g.sample(time,4,1180,900+delta,0); }
    void lift(long t) {
        g.sample(t,3,1200,1000,0); g.sample(t+8,1,1000,980,0); g.sample(t+15,0,0,0,0);
    }
    void expect(Integer... values) { assertEquals(Arrays.asList(values),op); }
    @Test public void upHoldsBeforeCommit() {
        start(); move(200,-100); move(450,-375); move(1000,-375);
        expect(27,24,24); assertTrue(p.get(2)>p.get(1)); lift(1010);
        expect(27,24,24,25); assertTrue(v.get(3)>0);
    }
    @Test public void downHoldsBeforeCommit() {
        start(); move(180,155); move(360,410); move(900,410);
        expect(27,24,24); assertTrue(p.get(2)<p.get(1)); lift(930);
        expect(27,24,24,25); assertTrue(v.get(3)<0);
    }
    @Test public void peekAndBack() {
        start(); move(35,100); move(200,335); move(265,110); lift(600);
        expect(27,24,24,24,26); assertTrue(p.get(3)>p.get(2));
    }
    @Test public void crossingOriginNeverOpensOppositeView() {
        start(); move(120,-400); move(200,130); move(290,320); lift(330);
        expect(27,24,24,26); assertFalse(p.stream().anyMatch(x->x<0));
    }
    @Test public void flickVersusSlowShortDrag() {
        start(); move(60,-170); lift(70); expect(27,24,25);
        op.clear(); move(500,0); move(710,-170); lift(1100); expect(27,24,26);
    }
    @Test public void retreatFromLargeDrag() {
        start(); move(300,-450); move(330,-350); lift(345); expect(27,24,24,26);
    }
    @Test public void cancelAndRetry() {
        start(); move(140,350); g.cancel(); g.cancel(); expect(27,24,26);
        move(180,0); move(290,-350); lift(400); expect(27,24,26,27,24,25);
    }
    @Test public void horizontalLockStaysHorizontal() {
        start(); g.sample(65,4,1350,910,0); g.sample(160,4,1510,1350,0); lift(400);
        expect(23,24,24,25);
    }
    @Test public void verticalLockStaysVertical() {
        start(); move(50,90); g.sample(240,4,730,1280,0); lift(380);
        expect(27,24,24,25);
    }
    @Test public void fallbackAndButtons() {
        start(); g.fluid=false; move(90,-160); move(110,-300); lift(150);
        move(310,0); move(490,240); lift(610); g.command(13); expect(13,14,13);
    }
    @Test public void previousReceiverStillUsesKeys() {
        start(); g.supportsOverview=false; move(120,210); lift(140);
        move(250,0); g.sample(330,4,710,900,0); lift(460);
        expect(14,23,24,25);
    }
}
