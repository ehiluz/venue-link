package org.venuereader.pad;

/** Thousandths of the slider travel. Legacy levels are equally spaced. */
final class Speed {
    static int clamp(int value) { return Math.min(1000,Math.max(0,value)); }
    static int legacy(int value) { return (clamp(value)+125)/250; }
    static int restore(int old,int fine) {
        // A downgrade may have changed just the old five-step key.
        if (fine>=0 && fine<=1000 && legacy(fine)==old) return fine;
        return Math.min(4,Math.max(0,old))*250;
    }
    static double level(int value) { return clamp(value)/250.0; }
    static String label(int value) {
        return value/10+(value%10==0?"":"."+value%10)+"%";
    }
    static int position(float x,float left,float width) {
        return clamp(Math.round(1000*(x-left)/width));
    }
}
