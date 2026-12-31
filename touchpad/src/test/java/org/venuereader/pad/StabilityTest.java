package org.venuereader.pad;

import java.util.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.junit.runners.Parameterized;
import static org.junit.Assert.*;

@RunWith(Parameterized.class)
public class StabilityTest {
    @Parameterized.Parameters(name="gap {0}, separation {1}")
    public static Object[][] cases() {
        return new Object[][]{{194,209},{194,210},{195,209},{195,210},{196,209},{196,210}};
    }
    private final int gap, separation;
    private final List<Integer> ops=new ArrayList<>();
    private final Gestures g=new Gestures((op,x,y)->ops.add(op));
    public StabilityTest(int gap,int separation) {
        this.gap=gap; this.separation=separation;
        g.smartZoom=g.nativePinch=g.contextTap=true;
    }
    void s(long t,int n,int x) { g.sample(t,n,x,900,n==2?260:0); }
    void pair(int at,int x) {
        s(at,1,x-130); s(at+14,2,x); s(at+65,1,x-130); s(at+78,0,0);
    }
    @Test public void exactRightBoundaries() {
        pair(0,930);pair(78+gap,930+separation);g.expireRight(1000);
        assertEquals(gap>=195 ? Arrays.asList(3,3) : Arrays.asList(separation<210?37:3),ops);
    }
    @Test public void rightBeforeIndependentAction() {
        pair(0,930);s(190,1,800);
        if(separation==209)s(222,1,850);
        s(250,0,0);g.expireRight(600);
        assertEquals(Arrays.asList(3,separation==209?1:2),ops);
    }
    @Test public void reserveSingleOnlyUntilHoldExpires() {
        pair(0,930);s(190,1,800);g.expireRight(434);assertTrue(ops.isEmpty());
        g.expireRight(435);assertEquals(Arrays.asList(3),ops);
        s(470,0,0);g.expireRight(700);assertEquals(Arrays.asList(3),ops);
    }
    @Test public void noTapAfterTailMovesOrRejoins() {
        int d=gap-185;
        s(0,1,800);s(12,2,930);s(44,1,800);s(90,1,800+d);s(110,0,0);g.expireRight(500);
        assertEquals(d>=10?Collections.emptyList():Arrays.asList(3),ops);
        ops.clear();
        s(600,1,800);s(610,2,930);s(655,1,800);s(670,2,930);s(700,3,1060);
        s(725,2,930);s(755,1,800);s(780,0,0);g.expireRight(1100);
        assertTrue(ops.isEmpty());
    }
}
