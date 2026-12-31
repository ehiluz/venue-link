package org.venuereader.pad;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;

/** A local-only preview. No Gesture or Link reference, no animation loop. */
final class TouchPreview {
    private final Contacts contacts=new Contacts();
    private final float[] xs=new float[32],ys=new float[32];
    private int count;

    void sample(MotionEvent e,float scale,int width,int height) {
        int action=e.getActionMasked();
        boolean up=action==MotionEvent.ACTION_UP || action==MotionEvent.ACTION_POINTER_UP;
        int index=e.getActionIndex();
        if (action==MotionEvent.ACTION_DOWN) contacts.clear();
        if (action==MotionEvent.ACTION_DOWN || action==MotionEvent.ACTION_POINTER_DOWN)
            contacts.lift(e.getPointerId(index));
        count=0;
        for (int i=0;i<e.getPointerCount();i++) {
            int id=e.getPointerId(i);
            if (up && i==index) { contacts.lift(id); continue; }
            contacts.quarantine(id,e.getX(i),e.getY(i),width,height,e.getTouchMajor(i),e.getTouchMinor(i));
            if (contacts.ignored(id)) continue;
            xs[count]=e.getX(i)/scale;
            ys[count++]=e.getY(i)/scale;
        }
    }

    void draw(Canvas canvas,Paint paint) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0xff17191e);
        canvas.drawRoundRect(425,24,855,84,22,22,paint);
        paint.setColor(0xffe9edf3);
        paint.setTextSize(23);
        paint.setTextAlign(Paint.Align.CENTER);
        canvas.drawText("试触    ·    "+count+" 指    ·    不发送到 Mac",640,62,paint);
        for (int i=0;i<count;i++) {
            paint.setColor(0x66254863);
            canvas.drawCircle(xs[i],ys[i],32,paint);
            paint.setColor(0xff91ceff);
            canvas.drawCircle(xs[i],ys[i],11,paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(2);
            canvas.drawCircle(xs[i],ys[i],32,paint);
            paint.setStyle(Paint.Style.FILL);
        }
    }
}
