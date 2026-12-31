package org.venuereader.pad;

import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;

import org.venuereader.pad.PadActivity.Button;

/** Static artwork in the same logical coordinates as the hit rectangles. */
final class PadSurface {
    static final int WIDTH=1280, HEIGHT=800, PAD_TOP=106;
    private static final float ICON_SCALE=.875f;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    private final Shader deck=gradient(PAD_TOP,HEIGHT,0xff17181b,0xff101114);
    private final Shader glass=new LinearGradient(456,129.5f,493.5f,776.5f,
            0xff56595f,0xff484b51,Shader.TileMode.CLAMP);
    private final Shader bevel=new LinearGradient(0,128,0,778,
            new int[]{0xffa4a7ae,0xff676a71,0xff303237,0xff676a71},
            new float[]{0,.18f,.94f,1},Shader.TileMode.CLAMP);
    private final Shader cap=gradient(18,90,0xff48484c,0xff38383b);
    private final Shader idleCap=gradient(18,90,0xff2b2b2e,0xff242426);
    private final Path play=new Path(), speaker=new Path(), muted=new Path(), waves=new Path();
    private final float escBaseline;

    PadSurface() {
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        paint.setTextSize(25);
        paint.setTextAlign(Paint.Align.CENTER);
        android.graphics.Rect bounds=new android.graphics.Rect();
        paint.getTextBounds("esc",0,3,bounds);
        escBaseline=-bounds.exactCenterY();

        play.moveTo(-15,-10); play.quadTo(-15,-12,-13,-11);
        play.lineTo(2,-1.5f); play.quadTo(4,0,2,1.5f);
        play.lineTo(-13,11); play.quadTo(-15,12,-15,10); play.close();
        speaker.moveTo(-16,-4); speaker.quadTo(-16,-6,-14,-6);
        speaker.lineTo(-10,-6); speaker.lineTo(-3,-12); speaker.quadTo(-1,-13.5f,-1,-11);
        speaker.lineTo(-1,11); speaker.quadTo(-1,13.5f,-3,12); speaker.lineTo(-10,6);
        speaker.lineTo(-14,6); speaker.quadTo(-16,6,-16,4); speaker.close();
        // Leave a clear gap under the slash, including on inverted keycaps.
        speaker.offset(3,0,muted);
        Path slash=new Path(), cutout=new Path();
        slash.moveTo(-11,-13); slash.lineTo(12,13);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(7);
        paint.getFillPath(slash,cutout);
        muted.op(cutout,Path.Op.DIFFERENCE);
        waves.moveTo(4,-4); waves.quadTo(7,0,4,4);
        waves.moveTo(8,-8); waves.quadTo(14,0,8,8);
        waves.moveTo(12,-12); waves.quadTo(21,0,12,12);
    }

    private static Shader gradient(float top,float bottom,int start,int end) {
        return new LinearGradient(0,top,0,bottom,start,end,Shader.TileMode.CLAMP);
    }
    static Path keycap(RectF bounds,int id,boolean first,boolean last) {
        float inner=(id>=16 && id<=18 || id==20 || id==21) ? 0 : 5;
        float l=first?12:inner, r=last?12:inner;
        Path shape=new Path();
        shape.addRoundRect(bounds,new float[]{l,l,r,r,r,r,l,l},Path.Direction.CW);
        return shape;
    }
    private Paint fill(int color) {
        paint.setShader(null);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(color);
        return paint;
    }
    private Paint fill(Shader shader) {
        fill(0xffffffff);
        paint.setShader(shader);
        return paint;
    }
    void drawBackground(Canvas c,boolean dim) {
        c.drawRect(0,0,WIDTH,PAD_TOP-2,fill(dim?0xff121214:0xff1c1c1e));
        c.drawRect(0,PAD_TOP-2,WIDTH,PAD_TOP,fill(0xff79797e));
        c.drawRect(0,PAD_TOP,WIDTH,HEIGHT,fill(deck));
        c.drawRoundRect(21,125,1259,783,35,35,fill(0xff35363a));
        c.drawRoundRect(21,125,1259,782,35,35,fill(0xff060709));
        c.drawRoundRect(24,128,1256,778,32,32,fill(bevel));
        c.drawRoundRect(25.5f,129.5f,1254.5f,776.5f,30.5f,30.5f,fill(glass));
        fill(0x50000000);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1);
        c.drawRoundRect(26,130,1254,776,30,30,paint);
    }
    void drawKey(Canvas c,Button key,boolean down,boolean settings,boolean dim) {
        boolean selected=key.id==40 && settings;
        // Bridge only the artwork. The four-unit seam has no hit target.
        if (key.id==21 || key.id==17 || key.id==18) {
            float x=key.r.left;
            c.drawRect(x-4,18,x,90,fill(dim?idleCap:cap));
            c.drawRect(x-2.75f,30,x-1.25f,78,fill(dim?0xff505054:0xff707075));
        }
        c.drawPath(key.cap,down?fill(0xffb9bcc2):selected?fill(0xff254863):fill(dim?idleCap:cap));
        fill(down?0xff161618:selected?0xff91ceff:dim?0xffb8b8bd:0xfff8f8fa);
        c.save();
        c.translate(key.r.centerX(),key.r.centerY());
        c.scale(ICON_SCALE,ICON_SCALE);
        if (key.id==10) c.drawText("esc",0,escBaseline,paint);
        else icon(c,key.id);
        c.restore();
    }

    private void line(Canvas c,float x,float y,float u,float v) { c.drawLine(x,y,u,v,paint); }

    private void icon(Canvas c,int id) {
        paint.setStrokeWidth(2.6f);
        paint.setStyle(Paint.Style.STROKE);
        switch (id) {
            case 13:
                c.drawRoundRect(-16,-12,16,12,3.5f,3.5f,paint);
                paint.setStyle(Paint.Style.FILL);
                c.drawRoundRect(-12,-8,-2,-1,1.4f,1.4f,paint);
                c.drawRoundRect(-12,1,-2,8,1.4f,1.4f,paint);
                c.drawRoundRect(.5f,-8,12,8,1.4f,1.4f,paint);
                break;
            case 22:
                c.drawCircle(-2.8f,-2.8f,10.8f,paint);
                paint.setStrokeWidth(3.4f); line(c,5.1f,5.1f,14,14);
                break;
            case 11: case 12:
                if (id==11) c.scale(-1,1);
                line(c,-13,0,13,0); line(c,3,-10,13,0); line(c,3,10,13,0);
                break;
            case 20: case 21:
                c.drawCircle(0,0,id==20?5.5f:8,paint);
                for(int k=0;k<8;k++) { line(c,0,id==20?10:13,0,id==20?12:17); c.rotate(45); }
                break;
            case 19:
                paint.setStyle(Paint.Style.FILL);
                c.drawPath(play,paint);
                c.drawRoundRect(5,-11,9,11,1.4f,1.4f,paint);
                c.drawRoundRect(12,-11,16,11,1.4f,1.4f,paint);
                break;
            case 16: case 17: case 18:
                paint.setStyle(Paint.Style.FILL);
                if (id==17) c.translate(4,0);
                c.drawPath(id==16?muted:speaker,paint);
                paint.setStyle(Paint.Style.STROKE);
                if (id==16) { paint.setStrokeWidth(2.8f); line(c,-11,-13,12,13); }
                else if (id==17) c.drawArc(-9,-7,7,7,-45,90,false,paint);
                else { paint.setStrokeWidth(2.2f); c.drawPath(waves,paint); }
                break;
            case 15:
                for(int i=0;i<2;i++) {
                    line(c,-5,-11,-14,-11); line(c,-14,-11,-14,-3);
                    line(c,5,-11,14,-11); line(c,14,-11,14,-3);
                    c.rotate(180);
                }
                line(c,0,-5,0,5); line(c,-5,0,5,0);
                break;
            case 40:
                for(int k=-1;k<=1;k++) {
                    int x=k==0?6:-5, y=k*10;
                    line(c,-14,y,x-4,y); line(c,x+4,y,14,y); c.drawCircle(x,y,3.5f,paint);
                }
                break;
        }
    }
}
