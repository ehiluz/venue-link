package org.venuereader.pad;

import android.app.Activity;
import android.content.SharedPreferences;
import android.graphics.*;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.*;
import java.util.ArrayList;

public final class PadActivity extends Activity implements Link.Listener {
    private Link link;
    private Pad view;
    private boolean live;
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        String token=getIntent().getStringExtra("ticket");
        if (token==null || !token.matches("[a-f0-9]{32}") || state!=null) { finish(); return; }
        // Request the lowest nonzero level for this window only. Android clamps
        // it to the panel's allowed minimum and restores normal policy on exit.
        WindowManager.LayoutParams window=getWindow().getAttributes();
        window.flags|=WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;
        window.screenBrightness=1f/255f;
        getWindow().setAttributes(window);
        link=new Link(this);
        view=new Pad();
        setContentView(view);
        hideBars();
        view.postDelayed(()->{ if (!live) finish(); },14000);
        link.start(token);
    }
    private void hideBars() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
            View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION |
            View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }
    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) hideBars(); else if (view!=null) view.reset();
    }
    @Override protected void onPause() {
        if (view!=null) view.reset();
        if (link!=null) link.close();
        if (!isFinishing()) finish();
        super.onPause();
    }
    @Override public void connected() {
        runOnUiThread(()->{
            if (isFinishing()) return;
            live=true; view.panel.load(); view.arrange();
            view.welcome=true; view.wake();
            view.postDelayed(view.dismissWelcome,2000); });
    }
    @Override public void disconnected() { runOnUiThread(this::finish); }
    @Override public void onBackPressed() {
        if (view!=null && view.preview!=null) view.stopPreview();
        else if (view!=null && view.settings) view.showSettings(false); else super.onBackPressed();
    }
    static final class Button {
        final int id;
        final RectF r;
        final String text;
        String name;
        int value;
        boolean enabled=true,selected,toggle;
        final Path cap; // Only the top row has grouped keycaps.
        Button(int id,float l,float t,float w,float h,String text) {
            this.id=id; r=new RectF(l,t,l+w,t+h); this.text=name=text; cap=null;
        }
        Button(int id,int left,int width,boolean first,boolean last) {
            this.id=id; r=new RectF(left,18,left+width,90); text=null;
            cap=PadSurface.keycap(r,id,first,last);
        }
        boolean repeats() { return id==17 || id==18 || id==20 || id==21; }
    }
    final class Pad extends View {
        final Gestures g=new Gestures(link);
        final Contacts contacts=new Contacts();
        final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        final SharedPreferences prefs=getSharedPreferences("touch",MODE_PRIVATE);
        final ArrayList<Button> buttons=new ArrayList<>();
        final int white=0xffe9edf3, gray=0xff9aa4b4, mint=0xff7ee8c4;
        final Typeface medium=Typeface.create("sans-serif-medium",Typeface.NORMAL);
        boolean settings,welcome,dim,blocked,pad;
        final SettingsPanel panel=new SettingsPanel(g,link,prefs,buttons);
        final PadAccessibility accessibility=new PadAccessibility(this);
        final PadSurface surface=new PadSurface();
        Button pressed;
        TouchPreview preview;
        boolean exitingPreview;
        final RectF exitPreview=new RectF(1060,18,1254,90);
        float scale=2;
        final String[] keyNames={"退出","调度中心","聚焦","左移桌面","右移桌面","降低亮度","提高亮度",
                "播放或暂停","静音","降低音量","提高音量","选区截图","设置"};
        final RectF release=new RectF(792,141,916,201);
        final Runnable unlock=()->{ g.expireLock(SystemClock.uptimeMillis()); arrange(); invalidate(); };
        final Runnable settle=g::commitPending;
        final Runnable right=()->g.expireRight(SystemClock.uptimeMillis());
        final Runnable coast=new Runnable() {
            public void run() { if (g.coast(SystemClock.uptimeMillis())) postOnAnimation(this); }
        };
        final Runnable dismissWelcome=()->{ welcome=false; invalidate(); };
        final Runnable fade=()->{ if (!settings && pressed==null) { dim=true; invalidate(); } };
        final Runnable repeat=new Runnable() {
            public void run() {
                if (pressed!=null && pressed.repeats()) {
                    g.command(pressed.id); postDelayed(this,105);
                }
            }
        };
        Pad() {
            super(PadActivity.this);
            setBackgroundColor(Color.BLACK);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
        }
        @Override protected void onSizeChanged(int w,int h,int oldW,int oldH) {
            scale=(float)w/PadSurface.WIDTH;
            g.viewport(w,h);
        }
        @Override public PadAccessibility getAccessibilityNodeProvider() { return accessibility; }
        @Override protected boolean dispatchHoverEvent(MotionEvent e) {
            return accessibility.hover(e) || super.dispatchHoverEvent(e);
        }
        void arrange() {
            buttons.clear();
            if (preview!=null) {
                buttons.add(new Button(SettingsPanel.EXIT_PREVIEW,1060,18,194,72,"结束试触"));
                accessibility.changed(); return;
            }
            int[][] groups={{10},{13,22},{11,12},{20,21},{19},{16,17,18},{15},{40}};
            int left=22;
            for (int[] group:groups) {
                for (int i=0;i<group.length;i++) {
                    int id=group[i], width=(id==10 || id==40)?98:86;
                    Button key=new Button(id,left,width,i==0,i==group.length-1);
                    key.name=keyNames[buttons.size()];
                    key.selected=id==40 && settings;
                    buttons.add(key);
                    left+=width+4;
                }
                left+=6;
            }
            if (settings) panel.arrange();
            else if (g.locked()) buttons.add(new Button(SettingsPanel.RELEASE,792,141,124,60,"释放拖移锁定"));
            accessibility.changed();
        }
        void showSettings(boolean show) {
            reset();
            settings=show;
            if (!show) panel.close();
            arrange(); wake();
        }
        void wake() {
            dim=false;
            removeCallbacks(fade);
            if (!settings && pressed==null && panel.idle>0) postDelayed(fade,panel.idle*1000L);
            invalidate();
        }
        void cancelGesture() {
            boolean locked=g.locked();
            g.cancel();
            if (locked) arrange();
            removeCallbacks(unlock); removeCallbacks(right); removeCallbacks(settle); removeCallbacks(coast);
            invalidate();
        }
        void stopPreview() {
            preview=null; exitingPreview=false;
            arrange(); invalidate();
        }
        void reset() {
            panel.cancelTrack();
            if (preview!=null) stopPreview();
            cancelGesture(); contacts.clear(); pressed=null; pad=false; blocked=false;
            removeCallbacks(repeat);
            wake();
        }
        void action(int id) {
            if (id==40 || id==SettingsPanel.DONE) showSettings(!settings);
            else if (id==SettingsPanel.PREVIEW) {
                cancelGesture(); preview=new TouchPreview(); arrange();
            } else if (id==SettingsPanel.EXIT_PREVIEW) stopPreview();
            else if (id==SettingsPanel.RELEASE) cancelGesture();
            else if (id>=50) { panel.change(id); arrange(); }
            else g.command(id);
            wake();
        }
        boolean activate(Button button) {
            if (!live || !button.enabled || !buttons.contains(button)) return false;
            if (welcome) { removeCallbacks(dismissWelcome); dismissWelcome.run(); }
            reset();
            action(button.id);
            return true;
        }
        Button hit(float x,float y) {
            for(Button b:buttons) if (b.r.contains(x/scale,y/scale)) return b;
            return null;
        }
        @Override public boolean onTouchEvent(MotionEvent e) {
            if (!live) return true;
            int a=e.getActionMasked(), n=e.getPointerCount();
            if (a==MotionEvent.ACTION_CANCEL) { reset(); return true; }
            if (preview!=null) {
                if (a==MotionEvent.ACTION_DOWN) exitingPreview=exitPreview.contains(e.getX()/scale,e.getY()/scale);
                if (n!=1 || !exitPreview.contains(e.getX()/scale,e.getY()/scale)) exitingPreview=false;
                if (exitingPreview && a==MotionEvent.ACTION_UP) stopPreview();
                else preview.sample(e,scale,getWidth(),getHeight());
                invalidate(); return true;
            }
            if (a==MotionEvent.ACTION_DOWN) contacts.clear();
            int index=e.getActionIndex();
            boolean down=a==MotionEvent.ACTION_DOWN || a==MotionEvent.ACTION_POINTER_DOWN;
            boolean accepted=!down || contacts.add(e.getPointerId(index),e.getX(index),e.getY(index),
                    getWidth(),getHeight(),e.getTouchMajor(index),e.getTouchMinor(index));
            if (a==MotionEvent.ACTION_DOWN) {
                removeCallbacks(coast);
                removeCallbacks(right);
                blocked=false;
                if (welcome) { removeCallbacks(dismissWelcome); dismissWelcome.run(); }
                pad=!settings && (!accepted || e.getY()>=PadSurface.PAD_TOP*scale);
                if (!accepted) {
                    // An already classified palm is not a drop or a timer renewal.
                    if (!g.locked()) cancelGesture();
                    pressed=null; removeCallbacks(repeat);
                    return true;
                }
                if (pad && g.locked() && release.contains(e.getX()/scale,e.getY()/scale)) {
                    cancelGesture(); blocked=true; return true;
                }
                if (pad) requestUnbufferedDispatch(e);
                if (!pad) {
                    cancelGesture(); pressed=hit(e.getX(),e.getY());
                    if (pressed!=null && !pressed.enabled) pressed=null;
                    wake();
                    if (pressed!=null && pressed.repeats()) {
                        action(pressed.id); postDelayed(repeat,420);
                    }
                }
            }
            boolean contaminated=false;
            for (int i=0;i<n;i++) {
                contaminated|=contacts.quarantine(e.getPointerId(i),e.getX(i),e.getY(i),
                        getWidth(),getHeight(),e.getTouchMajor(i),e.getTouchMinor(i));
            }
            if (!pad) {
                if (pressed!=null && pressed.id==SettingsPanel.SLIDER) {
                    if (contaminated || n!=1) {
                        panel.cancelTrack(); pressed=null;
                    } else {
                        panel.track(e.getX()/scale);
                        if (a==MotionEvent.ACTION_UP) {
                            pressed=null;
                            panel.commitTrack(); arrange();
                        }
                    }
                    invalidate(); return true;
                }
                // A batched MOVE can leave a key and return before the next frame.
                for (int i=0;pressed!=null && i<e.getHistorySize();i++)
                    if (hit(e.getHistoricalX(i),e.getHistoricalY(i))!=pressed) contaminated=true;
                if (contaminated || n!=1 || hit(e.getX(),e.getY())!=pressed) {
                    pressed=null; removeCallbacks(repeat); wake();
                }
                if (a==MotionEvent.ACTION_UP) {
                    Button key=pressed; pressed=null; removeCallbacks(repeat);
                    if (key!=null && !key.repeats()) action(key.id);
                    wake();
                    invalidate();
                }
                return true;
            }
            if (blocked) return true;
            boolean up=a==MotionEvent.ACTION_UP || a==MotionEvent.ACTION_POINTER_UP;
            int skip=up ? index : -1;
            if (!contaminated && (down || up) && contacts.ignored(e.getPointerId(index))) {
                if (up) contacts.lift(e.getPointerId(index));
                return true;
            }
            if (a==MotionEvent.ACTION_POINTER_DOWN && e.getY(index)<PadSurface.PAD_TOP*scale) {
                cancelGesture(); blocked=true; return true;
            }
            int active=0,first=-1,second=-1;
            boolean changed=false;
            float x=0,y=0;
            for (int i=0;i<n;i++) {
                if (contacts.ignored(e.getPointerId(i))) continue;
                if (++active>4) {
                    cancelGesture(); blocked=true; return true;
                }
                int id=e.getPointerId(i);
                float px=e.getX(i),py=e.getY(i);
                changed|=contacts.updatePosition(id,px,py);
                if (contacts.movedAfterLift(id,px,py)) g.suppressTap();
                if (up && i!=skip) contacts.anchor(id,px,py);
                if (active==1) first=i;
                if (active==2) second=i;
                if (i!=skip) { x+=e.getX(i); y+=e.getY(i); }
            }
            if (contaminated) {
                removeCallbacks(settle); removeCallbacks(right); removeCallbacks(unlock);
                int left=active-((up && !contacts.ignored(e.getPointerId(index))) ? 1:0);
                if (up) contacts.lift(e.getPointerId(index));
                blocked=!g.isolatePalm(e.getEventTime(),left,x,y);
                invalidate();
                return true;
            }
            if (active==0) return true;
            if (active==1 && down) removeCallbacks(coast);
            int count=active-(up ? 1 : 0);
            double distance=active==2 ? Math.hypot(e.getX(first)-e.getX(second),e.getY(first)-e.getY(second)) : 0;
            long before=g.pendingUntil(), deadline=g.lockUntil();
            boolean wasLocked=g.locked();
            // UP may carry the only movement. Process it with the original
            // fingers before removing the lifted ID; don't restart stationary inertia.
            if (up) {
                if (changed) g.sample(e.getEventTime(),active,
                        (x+e.getX(skip))/active,(y+e.getY(skip))/active,distance);
                contacts.lift(e.getPointerId(skip));
            }
            g.sample(e.getEventTime(),count,x/Math.max(1,count),y/Math.max(1,count),distance);
            if (wasLocked!=g.locked()) { arrange(); invalidate(); }
            if (deadline!=g.lockUntil()) {
                removeCallbacks(unlock);
                if (g.lockUntil()>=0) postDelayed(unlock,Math.max(0,g.lockUntil()-SystemClock.uptimeMillis()));
            }
            long after=g.pendingUntil();
            if (after!=before) {
                removeCallbacks(settle);
                if (after>=0) postDelayed(settle,Math.max(0,after-SystemClock.uptimeMillis()));
            }
            if (g.rightUntil()>=0) {
                removeCallbacks(right);
                postDelayed(right,Math.max(0,g.rightUntil()-SystemClock.uptimeMillis()));
            }
            if (count==0) postOnAnimation(coast);
            return true;
        }
        void color(int c) { paint.setColor(c); paint.setStyle(Paint.Style.FILL); }
        void text(Canvas c,String s,float x,float y,int size,int col) {
            color(col); paint.setTypeface(medium); paint.setTextSize(size);
            paint.setTextAlign(Paint.Align.CENTER);
            c.drawText(s,x,y-(paint.ascent()+paint.descent())/2,paint);
        }
        @Override protected void onDraw(Canvas c) {
            super.onDraw(c);
            scale=(float)getWidth()/PadSurface.WIDTH;
            c.scale(scale,scale);
            if (!live) { text(c,"正在连接 Mac…",640,400,25,gray); return; }
            surface.drawBackground(c,dim && pressed==null);
            if (preview!=null) {
                preview.draw(c,paint);
                color(exitingPreview ? 0xff445360 : 0xff254863);
                c.drawRoundRect(exitPreview,14,14,paint);
                text(c,"结束试触",1157,54,23,0xff91ceff);
                return;
            }
            if (settings) {
                panel.draw(c,pressed);
            } else if (g.locked()) {
                color(0xff20252c); c.drawRoundRect(364,135,922,207,22,22,paint);
                text(c,"拖移已锁定 · 轻点放下",578,171,24,white);
                color(0xff20453f); c.drawRoundRect(release,16,16,paint);
                text(c,"释放",release.centerX(),release.centerY(),23,mint);
            } else if (welcome) {
                color(0xff22252a);
                c.drawRoundRect(412,380,868,520,26,26,paint);
                text(c,"USB 已连接",640,425,29,white);
                text(c,"轻点右上角的滑杆图标打开设置",640,476,21,0xffbcd4e7);
            }
            for (Button b:buttons) if (b.cap!=null)
                surface.drawKey(c,b,b==pressed,settings,dim && pressed==null);
        }
    }
}
