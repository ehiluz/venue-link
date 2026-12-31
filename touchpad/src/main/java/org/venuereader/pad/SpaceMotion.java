package org.venuereader.pad;

/** Signed displacement in panel pixels, time from MotionEvent (independent of USB jitter). */
final class SpaceMotion {
    static final int BEGIN=23, UPDATE=24, END=25, CANCEL=26, BEGIN_OVERVIEW=27;
    private static final double SPACE_TRAVEL=610, OVERVIEW_TRAVEL=530, DEAD=12;
    private double travel;
    private int direction;
    private final Gestures.Sink sink;
    private long last;
    private double position,velocity;
    private boolean active;
    SpaceMotion(Gestures.Sink sink) { this.sink=sink; }

    private int progress() {
        // Rightward content motion reveals the left Space. Android y increases downward.
        return (int)Math.round(-1_000_000*Math.max(-.99,Math.min(.99,position/travel)));
    }
    void move(long t,long start,double displacement,boolean vertical) {
        if (!active) {
            active=true;
            last=start;
            position=velocity=0;
            travel=vertical ? OVERVIEW_TRAVEL : SPACE_TRAVEL;
            direction=displacement>0 ? 1 : -1;
            sink.send(vertical ? BEGIN_OVERVIEW : BEGIN,vertical ? -direction*1000 : 0,0);
        }
        // Returning through the origin must not open the opposite overview.
        double now=vertical ? direction*Math.max(0,direction*displacement-DEAD)
                            : Math.copySign(Math.max(0,Math.abs(displacement)-DEAD),displacement);
        double delta=now-position;
        if (Math.abs(delta)<1 || (Math.abs(delta)<3 && now!=0 && delta*velocity<0)) return;
        long dt=Math.max(4,t-last);
        // Tiny corrections should not turn an otherwise settled swipe into a
        // cancellation. A clear pullback, on the other hand, must win at once.
        double weight=dt>80 || (delta*velocity<0 && Math.abs(delta)>=6) ? 1 : 1-Math.exp(-dt/32.0);
        velocity+=(delta/dt-velocity)*weight;
        last=t;
        position=now;
        sink.send(UPDATE,progress(),0);
    }
    void release(long t) {
        if (!active) return;
        // Do not carry momentum through a pause or an intentional pull-back.
        double v=velocity*Math.max(0,Math.min(1,(100-(t-last))/65.0));
        double along=Math.copySign(1,position)*v;
        double extent=Math.abs(position);
        boolean commit=extent>=65 && along>-.42 &&
                extent+Math.min(235,along*145)>=travel*.44;
        if (commit) {
            int speed=(int)Math.round(Math.min(12,Math.max(1.2,along*1000/travel))*1000);
            sink.send(END,progress(),position>0 ? -speed : speed);
        } else sink.send(CANCEL,progress(),0);
        active=false;
    }
    void cancel() {
        if (active) sink.send(CANCEL,progress(),0);
        active=false;
    }
}
