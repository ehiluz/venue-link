package org.venuereader.pad;

/** Stream incremental magnifications. The offset limits gain at small finger spans. */
final class PinchMotion {
    private static final int BEGIN=32, UPDATE=33, END=34, CANCEL=35;
    private static final double OFFSET=130, NOISE=1.7;
    private final Gestures.Sink sink;
    private double emittedSpan;
    private int direction;
    private boolean active;

    PinchMotion(Gestures.Sink sink) { this.sink=sink; }
    void start(double span) {
        emittedSpan=span;
        direction=0;
        active=true;
        sink.send(BEGIN,0,0);
    }
    void move(double span) {
        if (!active || span<=0) return;
        double difference=span-emittedSpan;
        // Suppress small alternating jumps on a stationary pair. Retain the
        // last emitted reference so slow deliberate reversals still accumulate.
        if (Math.abs(difference)<(direction*difference<0 ? 2.7:NOISE)) return;
        direction=difference>0 ? 1:-1;
        // Accumulate tiny movements against the last emitted span. The product
        // of the increments returns to one on a complete out-and-back gesture.
        double ratio=(span+OFFSET)/(emittedSpan+OFFSET);
        int parts=Math.max(1,(int)Math.ceil(Math.abs(Math.log(ratio))/.060));
        int delta=(int)Math.round(1_000_000*(Math.pow(ratio,1.0/parts)-1));
        for (int i=0;i<parts;i++) sink.send(UPDATE,delta,0);
        emittedSpan=span;
    }
    void finish(boolean cancelled) {
        if (!active) return;
        active=false;
        sink.send(cancelled ? CANCEL : END,0,0);
    }
}
