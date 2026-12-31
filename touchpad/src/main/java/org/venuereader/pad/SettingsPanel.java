package org.venuereader.pad;

import android.content.SharedPreferences;
import android.graphics.*;
import java.util.ArrayList;
import org.venuereader.pad.PadActivity.Button;

/** The visible controls are also the hit targets and accessibility model. */
final class SettingsPanel {
    static final int DONE=41, PREVIEW=84, EXIT_PREVIEW=85, RELEASE=86, RESET=87;
    static final int BLUE=0xff91ceff, SELECTED=0xff254863, WHITE=0xffeff1f5, MUTED=0xffb3bdca;
    private static final String[] GROUPS={"指针与点按","滚动与缩放","更多手势","显示与触控栏","连接与模式"};
    private static final int[] IDLE={10,18,30,0};
    private static final String[] TOGGLES={"natural","momentum","pageSwipe","smartZoom","contextTap"};
    private final Gestures g;
    private final Link link;
    private final SharedPreferences prefs;
    private final ArrayList<Button> buttons;
    private final ArrayList<Label> labels=new ArrayList<>();
    private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    static final int SLIDER=50, MINUS=51, PLUS=52;
    private static final String[] SPEEDS={"gain","scroll"};
    private static final int TRACK_LEFT=664, TRACK_WIDTH=336;
    int group,idle;
    private int preview=-1;
    private int speedValue(int index) {
        String key=SPEEDS[index];
        int old=prefs.getInt(key,2);
        return Speed.restore(old,prefs.getInt(key+"Fine",-1));
    }
    private int current() { return preview>=0?preview:speedValue(group); }
    void track(float x) { preview=Speed.position(x,TRACK_LEFT,TRACK_WIDTH); }
    void cancelTrack() { preview=-1; }
    void commitTrack() {
        if (preview<0) return;
        String key=SPEEDS[group];
        prefs.edit().putInt(key+"Fine",preview).putInt(key,Speed.legacy(preview)).apply();
        cancelTrack();
        load();
    }
    private boolean confirm;

    SettingsPanel(Gestures g,Link link,SharedPreferences prefs,ArrayList<Button> buttons) {
        this.g=g; this.link=link; this.prefs=prefs; this.buttons=buttons;
        p.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
    }

    void load() {
        idle=prefs.getInt("idleSeconds",18);
        g.sensitivity=Speed.level(speedValue(0));
        g.scrollSpeed=Speed.level(speedValue(1));
        g.natural=prefs.getBoolean("natural",true);
        g.momentumEnabled=prefs.getBoolean("momentum",true);
        g.secondary=prefs.getInt("secondary",0);
        g.supportsOverview=link.supportsOverview;
        g.nativePinch=link.supportsPinch && prefs.getBoolean("nativePinch",true);
        g.pageSwipe=link.supportsPages && prefs.getBoolean("pageSwipe",true);
        g.smartZoom=link.supportsPages && prefs.getBoolean("smartZoom",true);
        g.contextTap=link.supportsPages && prefs.getBoolean("contextTap",true);
        g.setDrag(prefs.getInt("dragStyle",Gestures.THREE),link.doubleClickMs);
        g.fluid=link.supportsSpaces && prefs.getBoolean("fluid",true);
    }

    void close() { confirm=false; group=0; }
    void change(int id) {
        if (id==MINUS || id==PLUS) {
            preview=Speed.clamp(speedValue(group)+(id==PLUS?10:-10));
            commitTrack(); return;
        }
        if (id==RESET && !confirm) { confirm=true; return; }
        confirm=false;
        if (id>=90 && id<=94) { group=id-90; return; }
        SharedPreferences.Editor edit=prefs.edit();
        if (id==RESET) {
            for (String key:TOGGLES) edit.remove(key);
            for (String key:new String[]{"gain","scroll","gainFine","scrollFine","secondary","dragStyle","idleSeconds","nativePinch","fluid"})
                edit.remove(key);
        } else if (id>=80 && id<=83) edit.putInt("idleSeconds",IDLE[id-80]);
        else if (id>=75 && id<=77) edit.putInt("secondary",id-75);
        else if (id>=70 && id<=73) edit.putInt("dragStyle",id-70);
        else if (id==61 || id==62) edit.putBoolean("fluid",id==61);
        else if (id==63 || id==64) edit.putBoolean("nativePinch",id==63);
        else if (id==60 || id>=65 && id<=68) {
            String key=TOGGLES[id==60?0:id-64];
            edit.putBoolean(key,!prefs.getBoolean(key,true));
        } else return;
        edit.apply();
        load();
    }

    private static final class Label {
        String text; int x,y,size,color;
        Label(String text,int x,int y,int size,int color) {
            this.text=text; this.x=x; this.y=y; this.size=size; this.color=color;
        }
    }
    private Button add(int id,int x,int y,int w,String text) {
        Button b=new Button(id,x,y-28,w,56,text);
        buttons.add(b);
        return b;
    }
    private void row(int y,String title,String hint) {
        labels.add(new Label(title,386,y,23,WHITE));
        labels.add(new Label(hint,386,y+49,18,MUTED));
    }
    private void options(int id,int y,String title,int selected,String... values) {
        int step=592/values.length;
        for (int i=0;i<values.length;i++) {
            Button b=add(id+i,590+i*step,y,step-8,values[i]);
            b.name=title+"，"+b.text;
            b.selected=selected==i;
            b.enabled=!((b.id==71 || b.id==72) && link.doubleClickMs<=0 ||
                    b.id==63 && !link.supportsPinch || b.id==61 && !link.supportsSpaces);
        }
    }
    private void toggle(int id,int y,String title,String hint,boolean on,boolean enabled) {
        row(y,title,hint);
        Button b=add(id,1010,y,164,on?"开":enabled?"关":"本次不可用");
        b.name=title+"，"+b.text;
        b.selected=on; b.enabled=enabled; b.toggle=true;
        if (!enabled) b.name=title+"，"+(on?"开，":"")+hint;
    }
    private void speed(boolean scroll) {
        String name=scroll?"滚动速度":"跟踪速度";
        row(286,name,scroll?"双指上下或左右滑动来滚动。":"单指滑动来移动指针。");
        Button minus=add(MINUS,584,286,54,"−");
        minus.name=name+"，降低 1%"; minus.enabled=current()>0;
        Button slider=add(SLIDER,646,286,372,name);
        slider.value=current();
        slider.name=name+"，"+Speed.label(slider.value);
        Button plus=add(PLUS,1026,286,54,"+");
        plus.name=name+"，提高 1%"; plus.enabled=current()<1000;
    }

    void arrange() {
        labels.clear();
        labels.add(new Label("触控板设置",115,191,26,WHITE));
        labels.add(new Label(GROUPS[group],386,191,28,WHITE));
        for (int i=0;i<GROUPS.length;i++) add(90+i,94,278+i*77,236,GROUPS[i]).selected=i==group;
        add(RESET,94,709,236,confirm?"确认恢复默认":"恢复默认设置");
        add(DONE,1040,191,134,"完成").selected=true;
        String old="本次不可用，请连接支持此手势的 Mac 端。";
        switch(group) {
            case 0:
                speed(false);
                toggle(74,406,"轻点点按","单指轻点是当前唯一的主键点按方式，始终开启。",true,false);
                row(526,"辅助点按","选角落后，仅在对应底角单指轻点触发右键，滑动仍移动指针。");
                options(75,526,"辅助点按",g.secondary,"双指轻点","左下角","右下角");
                row(646,"拖移方式",link.doubleClickMs>0?"双击锁定后可抬手换位，轻点放下，闲置 10 秒自动释放。":
                        "双击方式本次不可用，需 Mac 1.7。原选择保留。");
                options(70,646,"拖移方式",g.dragStyle(),"三指","双击按住","双击锁定","关闭");
                break;
            case 1:
                speed(true);
                toggle(60,389,"自然滚动","开启后，内容随手指方向移动。",g.natural,true);
                toggle(65,490,"惯性滚动","抬手后继续滚动，轻触可停止。",g.momentumEnabled,true);
                row(591,"双指捏合",link.supportsPinch?"双指张开或合拢可缩放内容。":"连续缩放本次不可用，已改用快捷键。");
                options(63,591,"双指捏合",g.nativePinch?0:1,"连续缩放","快捷键缩放");
                toggle(67,692,"智能缩放",!link.supportsPages?old:g.secondary==0?
                        "双指连续轻点两次缩放，单次双指右键最多等待 195 ms。":"双指连续轻点两次缩放，角落右键无需等待。",
                        g.smartZoom,link.supportsPages);
                break;
            case 2:
                toggle(68,286,"三指查询",link.supportsPages?"三指轻点查词或预览，移动则按拖移方式处理。":old,g.contextTap,link.supportsPages);
                row(406,"四指切换",!link.supportsSpaces?"跟手本次不可用，已改用快捷切换。":
                        !link.supportsOverview?"左右切换桌面，上下概览本次仅支持快捷键。":"左右滑动切换桌面，上滑打开调度中心，下滑查看应用窗口。");
                options(61,406,"四指切换",g.fluid?0:1,"跟手滑动","快捷切换");
                toggle(66,526,"双指翻页",link.supportsPages?"双指横滑在支持的应用中前进或后退。":old,g.pageSwipe,link.supportsPages);
                row(646,"试触","仅在本次试触中显示指位和数量，不操作 Mac。");
                add(PREVIEW,966,646,208,"开始试触");
                break;
            case 3:
                row(286,"平板亮度 · 系统最低","仅触控板窗口使用最低亮度，退出后由系统接管。");
                row(406,"触控栏亮度键","两个太阳图标调节 Mac 显示器亮度，不改变平板背光。");
                row(526,"闲置变暗","只调暗触控栏。使用板面不会重置计时，首次按键直接生效。");
                options(80,526,"闲置变暗",idle==10?0:idle==18?1:idle==30?2:3,"10 秒","18 秒","30 秒","不变暗");
                break;
            case 4:
                row(286,"USB 已连接","平板 "+BuildConfig.VERSION_NAME+"    ·    Mac 版本未提供");
                row(406,"本次可用能力",(link.supportsSpaces?"跟手切换":"快捷切换")+"    ·    "+
                    (link.supportsOverview?"跟手概览":"快捷概览")+"    ·    "+(link.supportsPinch?"连续缩放":"快捷缩放"));
                row(526,"扩展手势",(link.supportsPages?"翻页、查询和智能缩放可用":"翻页、查询和智能缩放本次不可用")+"    ·    "+
                    (link.doubleClickMs>0?"双击时限 "+link.doubleClickMs+" ms":"双击拖移本次不可用"));
                row(646,"切换模式","切换后将结束本次触控板连接。");
                add(31,590,646,288,"切换副屏");
                add(30,886,646,288,"返回阅读");
                break;
        }
        if (confirm) labels.add(new Label("再按一次，仅重置平板偏好",96,752,16,MUTED));
    }

    private void rect(Canvas c,RectF r,int radius,int color) {
        p.setColor(color); c.drawRoundRect(r,radius,radius,p);
    }
    private void text(Canvas c,String s,float x,float y,int size,int color,Paint.Align align) {
        p.setColor(color); p.setTextAlign(align); p.setTextSize(size);
        c.drawText(s,x,y-(p.ascent()+p.descent())/2,p);
    }
    void draw(Canvas c,Button pressed) {
        p.setColor(0xff191b20); c.drawRoundRect(64,130,1216,776,28,28,p);
        p.setColor(0xff33363d);
        c.drawRect(353,154,354,752,p); c.drawRect(386,236,1174,237,p);
        for (Label l:labels) text(c,l.text,l.x,l.y,l.size,l.color,Paint.Align.LEFT);
        for (Button b:buttons) {
            if (b.cap!=null) continue;
            float x=b.r.centerX(),y=b.r.centerY();
            if (b.id==SLIDER) {
                float thumb=TRACK_LEFT+TRACK_WIDTH*current()/1000f;
                p.setColor(0xff505663); c.drawRoundRect(TRACK_LEFT,y-4,TRACK_LEFT+TRACK_WIDTH,y+4,4,4,p);
                p.setColor(BLUE); c.drawRoundRect(TRACK_LEFT,y-4,thumb,y+4,4,4,p);
                if (b==pressed) { p.setColor(SELECTED); c.drawCircle(thumb,y,21,p); }
                p.setColor(WHITE); c.drawCircle(thumb,y,14,p);
                text(c,Speed.label(current()),1174,y,22,BLUE,Paint.Align.RIGHT);
                continue;
            }
            boolean nav=b.id>=90 && b.id<=94;
            int fg=b.selected?BLUE:b.enabled?WHITE:MUTED;
            rect(c,b.r,14,b==pressed?0xff435870:b.selected?SELECTED:nav?0xff191b20:0xff2a2d34);
            if (b.toggle && (b.selected || b.enabled)) {
                text(c,b.text,x-34,y,21,fg,Paint.Align.CENTER);
                p.setColor(b.selected?BLUE:0xff747984); c.drawRoundRect(x+5,y-14,x+55,y+14,14,14,p);
                p.setColor(0xff1b222b); c.drawCircle(x+(b.selected?41:19),y,11,p);
            } else {
                String prefix=b.selected && b.id!=DONE?"✓  ":"";
                text(c,prefix+b.text,x,y,b.enabled?21:19,fg,Paint.Align.CENTER);
            }
        }
    }
}
