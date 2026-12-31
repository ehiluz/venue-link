package org.venuereader.pad;

/** Recheck contact area on every frame and remember ignored IDs, even if Android reorders slots. */
final class Contacts {
    private int ignored;
    private int tail;
    private final float[] startX=new float[32],startY=new float[32];
    private final float[] lastX=new float[32],lastY=new float[32];
    void clear() { ignored=tail=0; }
    // A centroid alone misses opposite movements of two remaining contacts.
    void anchor(int id,float x,float y) {
        if ((tail & (1<<id))!=0) return;
        tail|=1<<id; startX[id]=x; startY[id]=y;
    }
    boolean movedAfterLift(int id,float x,float y) {
        return (tail & (1<<id))!=0 && Math.hypot(x-startX[id],y-startY[id])>=10;
    }
    boolean updatePosition(int id,float x,float y) {
        boolean changed=lastX[id]!=x || lastY[id]!=y;
        lastX[id]=x; lastY[id]=y;
        return changed;
    }
    boolean ignored(int id) { return (ignored & (1<<id))!=0; }
    void lift(int id) { ignored &= ~(1<<id); tail &= ~(1<<id); }

    boolean add(int id,float x,float y,float width,float height,float major,float minor) {
        lift(id);
        return !quarantine(id,x,y,width,height,major,minor);
    }
    boolean quarantine(int id,float x,float y,float width,float height,float major,float minor) {
        if (ignored(id)) return false;
        // The Venue reports both diameters on a 0..255 scale. Never reject by
        // position alone: the edge is usable even for a small first contact.
        boolean rim=Math.min(Math.min(x,width-x),Math.min(y,height-y))<65;
        if (major>235 || (rim && major>=145 && minor>=85)) ignored |= 1<<id;
        return ignored(id);
    }
}
