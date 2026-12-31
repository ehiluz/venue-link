package org.venuereader.pad;

import android.graphics.Rect;
import android.os.Bundle;
import android.view.MotionEvent;
import android.view.accessibility.*;
import org.venuereader.pad.PadActivity.Button;
import static android.view.accessibility.AccessibilityNodeInfo.*;

/** Expose each drawn target under its own stable virtual ID on Android 5.1. */
final class PadAccessibility extends AccessibilityNodeProvider {
    private final PadActivity.Pad host;
    private int focus=-1,hovered=-1;
    PadAccessibility(PadActivity.Pad host) { this.host=host; }

    private Button find(int id) {
        for (Button b:host.buttons) if (b.id==id) return b;
        return null;
    }
    void changed() {
        if (find(focus)==null) focus=-1;
        host.sendAccessibilityEvent(AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED);
    }
    private void event(int id,int type) {
        Button b=find(id);
        if (b==null || host.getParent()==null) return;
        AccessibilityEvent e=AccessibilityEvent.obtain(type);
        e.setPackageName(host.getContext().getPackageName());
        e.setClassName("android.widget.Button");
        e.setSource(host,id); e.setContentDescription(b.name);
        host.getParent().requestSendAccessibilityEvent(host,e);
    }
    boolean hover(MotionEvent e) {
        AccessibilityManager manager=(AccessibilityManager)host.getContext()
                .getSystemService(android.content.Context.ACCESSIBILITY_SERVICE);
        if (!manager.isTouchExplorationEnabled()) return false;
        Button b=e.getActionMasked()==MotionEvent.ACTION_HOVER_EXIT?null:host.hit(e.getX(),e.getY());
        int id=b==null?-1:b.id;
        if (id!=hovered) {
            event(id,AccessibilityEvent.TYPE_VIEW_HOVER_ENTER);
            event(hovered,AccessibilityEvent.TYPE_VIEW_HOVER_EXIT);
            hovered=id;
        }
        return true;
    }
    @Override public AccessibilityNodeInfo createAccessibilityNodeInfo(int id) {
        if (id==HOST_VIEW_ID) {
            AccessibilityNodeInfo root=AccessibilityNodeInfo.obtain(host);
            host.onInitializeAccessibilityNodeInfo(root);
            for (Button b:host.buttons) root.addChild(host,b.id);
            return root;
        }
        Button b=find(id);
        if (b==null) return null;
        AccessibilityNodeInfo n=AccessibilityNodeInfo.obtain(host,id);
        n.setParent(host); n.setPackageName(host.getContext().getPackageName());
        n.setClassName(b.toggle?"android.widget.Switch":"android.widget.Button");
        n.setContentDescription(b.name);
        n.setEnabled(b.enabled); n.setClickable(b.enabled);
        n.setSelected(b.selected); n.setCheckable(b.toggle); n.setChecked(b.toggle && b.selected);
        if (id==SettingsPanel.SLIDER) {
            n.setClassName("android.widget.SeekBar"); n.setClickable(false);
            // On the Venue's API 22 build obtain() can return a cleared
            // pooled range (0..0). Never advertise it as the saved speed.
            float percent=b.value/10f;
            RangeInfo range=RangeInfo.obtain(RangeInfo.RANGE_TYPE_FLOAT,0,100,percent);
            if (range.getMax()!=100 || range.getCurrent()!=percent)
                range=RangeInfo.obtain(RangeInfo.RANGE_TYPE_FLOAT,0,100,percent);
            if (range.getMax()==100 && range.getCurrent()==percent) n.setRangeInfo(range);
            n.setText(Speed.label(b.value));
            if (b.value<1000) n.addAction(ACTION_SCROLL_FORWARD);
            if (b.value>0) n.addAction(ACTION_SCROLL_BACKWARD);
        } else if (b.enabled) n.addAction(ACTION_CLICK);
        n.setAccessibilityFocused(focus==id);
        n.addAction(focus==id?ACTION_CLEAR_ACCESSIBILITY_FOCUS:ACTION_ACCESSIBILITY_FOCUS);
        float s=host.scale;
        Rect r=new Rect(Math.round(b.r.left*s),Math.round(b.r.top*s),Math.round(b.r.right*s),Math.round(b.r.bottom*s));
        n.setBoundsInParent(r);
        int[] loc=new int[2]; host.getLocationOnScreen(loc);
        r.offset(loc[0],loc[1]); n.setBoundsInScreen(r);
        n.setVisibleToUser(host.isShown());
        return n;
    }
    @Override public AccessibilityNodeInfo findFocus(int type) {
        return type==FOCUS_ACCESSIBILITY && focus>=0?createAccessibilityNodeInfo(focus):null;
    }
    @Override public boolean performAction(int id,int action,Bundle extras) {
        if (id==HOST_VIEW_ID) return host.performAccessibilityAction(action,extras);
        Button b=find(id);
        if (b==null) return false;
        if (id==SettingsPanel.SLIDER) {
            if (action==ACTION_SCROLL_FORWARD) return host.activate(find(SettingsPanel.PLUS));
            if (action==ACTION_SCROLL_BACKWARD) return host.activate(find(SettingsPanel.MINUS));
        } else if (action==ACTION_CLICK) return host.activate(b);
        if (action==ACTION_ACCESSIBILITY_FOCUS && focus!=id) {
            event(focus,AccessibilityEvent.TYPE_VIEW_ACCESSIBILITY_FOCUS_CLEARED);
            focus=id; event(id,AccessibilityEvent.TYPE_VIEW_ACCESSIBILITY_FOCUSED); return true;
        }
        if (action==ACTION_CLEAR_ACCESSIBILITY_FOCUS && focus==id) {
            focus=-1; event(id,AccessibilityEvent.TYPE_VIEW_ACCESSIBILITY_FOCUS_CLEARED); return true;
        }
        return false;
    }
}
