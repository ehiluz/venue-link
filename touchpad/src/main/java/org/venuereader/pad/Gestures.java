package org.venuereader.pad;

/** Geometry is in Venue panel pixels (about 14 px/mm), time in uptime ms. */
final class Gestures {
    interface Sink { void send(int op, int x, int y); }
    private final Sink sink;
    private static final int POINTER=1, SCROLL=2, DRAG=3, SWIPE=4, PINCH=5, DONE=6, SPACE=7, VERTICAL=8;
    // Fingers often arrive one or two frames apart. Keep the initial displacement
    // until the chord settles, without sending a stray down or scroll to the Mac.
    private static final long SCROLL_SETTLE_MS=38, DRAG_SETTLE_MS=92;
    private long settleMs() { return fingers==3 ? DRAG_SETTLE_MS : SCROLL_SETTLE_MS; }
    private long pendingAt=-1;
    private double pendingX,pendingY,pendingDistance;
    private int fingers, peak, mode;
    private long start, previous, lastScroll, tick;
    private double ox,oy,x,y,span,speed,vx,vy,remX,remY,axisX,axisY,coastTime;
    private int coherent;
    private double lastDx,lastDy;
    private boolean lifted, inertia, tap;
    static final int TWO_FINGER=0, LEFT_CORNER=1, RIGHT_CORNER=2;
    int secondary=TWO_FINGER;
    private boolean cornerTap;
    private double width=2560,height=1600,cornerSize=192;
    void viewport(int w,int h) { width=w; height=h; cornerSize=96*w/1280.0; }
    private boolean inCorner(double px,double py) {
        return py>=height-cornerSize && py<height && px>=0 && px<width &&
                (secondary==LEFT_CORNER && px<cornerSize || secondary==RIGHT_CORNER && px>=width-cornerSize);
    }
    double sensitivity=2, scrollSpeed=2;
    boolean natural=true, momentumEnabled=true;
    static final int THREE=0, HOLD=1, LOCK=2, OFF=3;
    private int dragStyle=THREE, doubleClickMs;
    private long lastLeft=-1, lockUntil=-1;
    private boolean armed, locked;
    int dragStyle() { return dragStyle; }
    boolean locked() { return locked; }
    long lockUntil() { return lockUntil; }
    void setDrag(int requested,int interval) {
        cancel();
        doubleClickMs=interval;
        dragStyle=(requested==OFF || (interval>0 && (requested==HOLD || requested==LOCK)))
                ? requested : THREE;
    }
    void expireLock(long now) {
        if (lockUntil>=0 && now>=lockUntil) cancel();
    }
    // An expanding contact makes the old centroid unreliable. Only resume
    // pointer motion when exactly one unambiguous finger remains.
    boolean isolatePalm(long t,int remaining,double px,double py) {
        boolean resume=remaining==1 && !locked && !lifted && (mode==0 || mode==POINTER);
        cancel();
        if (resume) {
            sample(t,1,px,py,0);
            tap=false;
        }
        // With only ignored IDs left, allow the next real finger to start fresh.
        return remaining==0 || resume;
    }
    boolean fluid, supportsOverview, nativePinch;
    boolean pageSwipe,smartZoom,contextTap;
    private boolean pageStream,secondTap;
    private static final long DOUBLE_GAP_MS=195;
    private long rightDeadline=-1;
    private double tapX,tapY,firstX,firstY;
    private final PinchMotion pinch;
    private final SpaceMotion spaces;
    private long chordTime;
    Gestures(Sink sink) { this.sink=sink; spaces=new SpaceMotion(sink); pinch=new PinchMotion(sink); }
    void lastPinchSpan(double distance) {
        if (mode==PINCH && nativePinch) pinch.move(distance);
    }
    void lastDragPoint(long t,double px,double py) {
        if (mode==DRAG && !lifted && (px!=x || py!=y)) move(t,3,px,py,0);
    }
    void command(int op) { sink.send(op,0,0); }
    long rightUntil() { return rightDeadline; }
    void suppressTap() { tap=false; }
    private void sendRight() {
        if (rightDeadline<0) return;
        rightDeadline=-1;
        secondTap=false;
        if (secondary==TWO_FINGER) command(3);
    }
    void expireRight(long now) {
        if (rightDeadline>=0 && now>=rightDeadline) sendRight();
    }
    private void finishTap(long t) {
        if (peak==1 && cornerTap) command(3);
        else if (peak==1) { command(2); lastLeft=t; }
        else if (peak==3 && contextTap) command(38);
        else if (peak==2) {
            if (!smartZoom) { if (secondary==TWO_FINGER) command(3); }
            else if (secondTap && Math.hypot(tapX-firstX,tapY-firstY)<210) command(37);
            else {
                firstX=tapX; firstY=tapY;
                rightDeadline=t+DOUBLE_GAP_MS;
            }
        }
    }
    void cancel() {
        rightDeadline=lastLeft=lockUntil=-1;
        if (locked && mode!=DRAG) command(5);
        locked=armed=false;
        reset(true);
    }
    private void reset(boolean cancelled) {
        pinch.finish(true);
        spaces.cancel();
        if (mode==DRAG || mode==SCROLL || inertia)
            command(pageStream && (cancelled || aborted) ? 39:5);
        secondTap=pageStream=false;
        inertia=false; fingers=peak=mode=0; vx=vy=remX=remY=speed=0;
        lifted=tap=false; pendingAt=-1; axisX=axisY=0; lastScroll=-1;
    }
    private void origin(long t,double px,double py,double distance) {
        previous=chordTime=t; x=ox=px; y=oy=py; span=distance;
        speed=lastDx=lastDy=0; coherent=0;
    }
    long pendingUntil() { return pendingAt<0 ? -1 : previous+settleMs(); }
    void commitPending() {
        if (pendingAt<0) return;
        long at=pendingAt;
        pendingAt=-1;
        move(at,fingers,pendingX,pendingY,pendingDistance);
    }
    void sample(long t, int count, double px, double py, double distance) {
        expireLock(t);
        if (locked && count>1) {
            cancel();
            mode=DONE; fingers=count; lifted=true;
            return;
        }
        if ((mode==SPACE || mode==VERTICAL) && count!=4) {
            if (count<4) spaces.release(t); else spaces.cancel();
            mode=DONE;
        }
        if (fingers==1 && secondTap && rightDeadline>=0) {
            // Reserve a potential second chord, but never drop the first menu
            // when the new input turns out to be an independent single finger.
            expireRight(t);
            if (count==0) sendRight();
            else if (count>1) rightDeadline=-1;
        }
        if (count<fingers) commitPending();
        if (mode==PINCH && count!=2) {
            pinch.finish(count>2);
            mode=DONE;
        }
        if (count!=fingers) pendingAt=-1;
        if (count==0) {
            if (fingers==0) return;
            if (mode==DRAG && dragStyle==LOCK && !aborted) {
                locked=true;
                mode=DONE; // preserve the existing button down across a lift
            } else if (locked && (aborted || (mode==0 && tap && t-start<=245))) {
                cancel();
                return;
            }
            if (locked) lockUntil=t+10000;
            if (mode==SCROLL && momentumEnabled && lastScroll>=0 && !aborted) {
                // A release after a pause shouldn't resurrect a previous flick.
                double fade=Math.min(1,Math.max(0,(75-(t-lastScroll))/33.0));
                vx*=fade; vy*=fade;
                double v=Math.hypot(vx,vy);
                if (v>.24) {
                    inertia=true; tick=t; fingers=0;
                    coastTime=145+84*Math.min(1,v/.95);
                    return;
                }
            }
            // End a stationary horizontal swipe with a zero-distance momentum
            // phase. PDFKit otherwise consumes the next swipe as a continuation.
            if (mode==SCROLL && pageStream && !aborted && lastScroll>=0) command(7);
            if (!locked && mode==0 && tap && t-start<=245) finishTap(t);
            reset(false);
            return;
        }
        if (count!=fingers) {
            if (fingers==0) {
                cornerTap=count==1 && inCorner(px,py);
                boolean brake=inertia;
                armed=count==1 && (dragStyle==HOLD || dragStyle==LOCK) &&
                        lastLeft>=0 && t>=lastLeft && t-lastLeft<=doubleClickMs;
                lastLeft=lockUntil=-1;
                expireRight(t);
                boolean waiting=rightDeadline>=0;
                rightDeadline=-1;
                reset(false); start=t; tap=!brake; aborted=false;
                secondTap=waiting && !brake;
                if (secondTap && count==1) rightDeadline=t+245;
            } else if (count<fingers) {
                lifted=true;
            } else if (lifted) {
                tap=false;
                aborted=true;
            } else if (mode==DRAG || mode==SCROLL || mode==PINCH || mode==DONE) {
                // A committed gesture cannot become a different action mid-flight.
                lifted=aborted=true;
            } else if (mode==POINTER) {
                tap=false; mode=0;
            }
            if (count!=1) armed=false;
            if (count==2 && !lifted) { tapX=px; tapY=py; }
            fingers=count; peak=Math.max(peak,count);
            origin(t,px,py,distance);
            return;
        }
        if (cornerTap && !inCorner(px,py)) cornerTap=false;
        if (lifted) {
            if (Math.hypot(px-ox,py-oy)>=10) suppressTap();
            return;
        }
        if (mode==DONE || count>4) return;
        if ((count==3 && Math.hypot(px-ox,py-oy)>9) ||
                (count==2 && Math.abs(distance-span)>10)) tap=false;
        if (mode==0 && (count==2 || count==3) && t-previous<settleMs()) {
            double tx=px-ox,ty=py-oy;
            // Require two consistent frames for an early drag. A single jump
            // while a fourth finger is arriving must not grab a window.
            double dist=Math.hypot(tx,ty);
            double prior=Math.hypot(pendingX-ox,pendingY-oy);
            boolean aligned=pendingAt>=0 && prior>=6 && dist>prior &&
                    tx*(pendingX-ox)+ty*(pendingY-oy)>.92*dist*prior;
            boolean clear=count==3 ? t-previous>=48 && (dist>=68 || (aligned && dist>=32))
                    : t-previous>=26 && aligned && dist>=32 && Math.abs(distance-span)<dist*.45;
            if (!clear) {
                pendingAt=t; pendingX=px; pendingY=py; pendingDistance=distance;
                return;
            }
        }
        pendingAt=-1;
        move(t,count,px,py,distance);
    }
    private void move(long t,int count,double px,double py,double distance) {
        double dx=px-x,dy=py-y,tx=px-ox,ty=py-oy;
        double total=Math.hypot(tx,ty);
        if (mode==0) {
            double spread=Math.abs(distance-span);
            // A one-finger anchor moves the centroid by half the change in span.
            // Wait for enough evidence before locking a slow asymmetric pinch to scroll.
            if (count==2 && nativePinch && span>0 && distance>0 &&
                    spread>=15 && spread>=total*1.38) {
                mode=PINCH;
                pinch.start(span);
            } else if (count==2 && nativePinch && spread>=total*1.15 && total<24) {
                return;
            } else if (count==2 && !nativePinch && spread>38 && spread>total*1.6) {
                mode=PINCH;
            } else if (total < (count==1 ? 6 : count==2 ? 8 : count==3 ? 14 : 18)) {
                // Keep a stationary tap tolerant of noise, but retain a slow,
                // intentional 5 px correction when motion is coherent.
                if (count!=1) return;
                if (total>=2 && total>Math.hypot(lastDx,lastDy) &&
                        tx*lastDx+ty*lastDy>=.93*total*Math.hypot(lastDx,lastDy)) coherent++;
                else coherent=0;
                lastDx=tx; lastDy=ty;
                if (total<4.75 || coherent<2) return;
                mode=POINTER;
            }
            else mode=count;
            tap=false;
            if (mode==SCROLL) pageStream=pageSwipe && Math.abs(tx)>Math.abs(ty)*1.6;
            if (mode==POINTER) sendRight();
            if (mode==DRAG && dragStyle!=THREE) {
                mode=DONE;
                return;
            }
            if (mode==POINTER && (armed || locked)) mode=DRAG;
            if (mode==DRAG && !locked) command(4);
        }
        long elapsed=t-previous;
        long dt=Math.max(3,Math.min(64,elapsed));
        previous=t; x=px; y=py;
        if (mode==POINTER || mode==DRAG) {
            if (dx==0 && dy==0) return;
            double v=Math.hypot(dx,dy)/dt;
            // Speed smoothing is time-based, with fast deceleration when
            // homing in on a target or reversing immediately after a sweep.
            double weight=1-Math.exp(-dt/(v<speed ? 7.0 : 21.0));
            if (speed==0 || elapsed>65 || dx*lastDx+dy*lastDy<0) speed=v;
            else speed+=(v-speed)*weight;
            lastDx=dx; lastDy=dy;
            double gain=(.20+1.43*speed*speed/(speed*speed+6.25))*(.5+.25*sensitivity);
            sink.send(1,(int)Math.round(dx*gain*1000),(int)Math.round(dy*gain*1000));
        } else if (mode==SCROLL) {
            double scale=(natural ? 1 : -1)*(.27+.15*scrollSpeed);
            // Use recent direction, not displacement from touch-down. A turn
            // at the end of a long vertical stroke must scroll horizontally.
            double retain=Math.exp(-elapsed/25.0);
            axisX=axisX*retain+Math.abs(dx); axisY=axisY*retain+Math.abs(dy);
            if (axisY>axisX*3 && Math.abs(dx)<Math.max(2,Math.abs(dy)*.6)) dx=0;
            if (axisX>axisY*3 && Math.abs(dy)<Math.max(2,Math.abs(dx)*.6)) dy=0;
            dx*=scale; dy*=scale;
            double w=lastScroll<0 || t-lastScroll>65 ? 1 : 1-Math.exp(-dt/24.0);
            vx=velocity(vx,dx,dt,w); vy=velocity(vy,dy,dt,w);
            lastScroll=t; wheel(pageStream ? 36:6,dx,dy);
        } else if (mode==PINCH) {
            if (nativePinch) pinch.move(distance);
            else if (Math.abs(distance-span)>82) { command(distance>span ? 8 : 9); span=distance; }
        } else if (mode==SPACE || (mode==SWIPE && fluid && Math.abs(tx)>=20
                && Math.abs(tx)>Math.abs(ty)*1.3)) {
            mode=SPACE;
            spaces.move(t,chordTime,tx,false);
        } else if (mode==VERTICAL || (mode==SWIPE && fluid && Math.abs(ty)>=26
                && Math.abs(ty)>Math.abs(tx)*1.3)) {
            mode=VERTICAL;
            if (supportsOverview) spaces.move(t,chordTime,ty,true);
            else if (Math.abs(ty)>=120) { command(ty<0 ? 13 : 14); mode=DONE; }
        } else if (mode==SWIPE && !fluid && total>=120) {
            if (Math.abs(tx)>Math.abs(ty)*1.3) command(tx>0 ? 11 : 12);
            else if (Math.abs(ty)>Math.abs(tx)*1.3) command(ty<0 ? 13 : 14);
            else return;
            mode=DONE;
        }
    }
    private boolean aborted;
    private static double velocity(double prior,double delta,long dt,double w) {
        if (delta*prior<0) return delta/dt;
        return prior*(1-w)+w*delta/dt;
    }
    private void wheel(int op,double dx,double dy) {
        remX+=dx; remY+=dy;
        int a=(int)Math.round(remX), b=(int)Math.round(remY);
        remX-=a; remY-=b;
        if (a!=0 || b!=0) sink.send(op,a,b);
    }
    boolean coast(long t) {
        if (!inertia) return false;
        if (t-tick>100) { cancel(); return false; }
        long dt=Math.max(0,t-tick); tick=t;
        double decay=Math.exp(-dt/coastTime);
        double travel=coastTime*(1-decay);
        wheel(7,travel*vx,travel*vy);
        vx*=decay; vy*=decay;
        if (Math.hypot(vx,vy)<.024) { cancel(); return false; }
        return true;
    }
}
