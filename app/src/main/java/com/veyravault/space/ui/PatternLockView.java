package com.veyravault.space.ui;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/** Lightweight, density-aware 3x3 pattern surface using the current VeyraVault theme. */
public class PatternLockView extends View {
    public interface OnPatternListener {
        void onPatternComplete(String patternString);
    }

    private final List<Integer> selectedDots = new ArrayList<Integer>();
    private final Paint dotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint activePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float curX, curY;
    private boolean tracking = false;
    private OnPatternListener listener;

    public PatternLockView(Context context) {
        super(context);
        dotPaint.setColor(UiPalette.border(context));
        dotPaint.setStyle(Paint.Style.FILL);
        activePaint.setColor(UiPalette.accent(context));
        activePaint.setStyle(Paint.Style.FILL);
        linePaint.setColor(UiPalette.accentSecondary(context));
        linePaint.setStyle(Paint.Style.STROKE);
        linePaint.setStrokeWidth(dp(4));
        linePaint.setStrokeCap(Paint.Cap.ROUND);
        linePaint.setStrokeJoin(Paint.Join.ROUND);
        setFocusable(true);
        setClickable(true);
    }

    public void setOnPatternListener(OnPatternListener l) {
        this.listener = l;
    }

    public void clearPattern() {
        selectedDots.clear();
        tracking = false;
        invalidate();
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private float getDotX(int idx) {
        int col = idx % 3;
        float step = getWidth() / 4f;
        return step * (col + 1);
    }

    private float getDotY(int idx) {
        int row = idx / 3;
        float step = getHeight() / 4f;
        return step * (row + 1);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float normalRadius = dp(10);
        float selectedRadius = dp(14);
        for (int i = 0; i < selectedDots.size() - 1; i++) {
            int a = selectedDots.get(i);
            int b = selectedDots.get(i + 1);
            canvas.drawLine(getDotX(a), getDotY(a), getDotX(b), getDotY(b), linePaint);
        }
        if (tracking && !selectedDots.isEmpty()) {
            int last = selectedDots.get(selectedDots.size() - 1);
            canvas.drawLine(getDotX(last), getDotY(last), curX, curY, linePaint);
        }
        for (int i = 0; i < 9; i++) {
            boolean selected = selectedDots.contains(i);
            canvas.drawCircle(getDotX(i), getDotY(i),
                    selected ? selectedRadius : normalRadius,
                    selected ? activePaint : dotPaint);
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        curX = event.getX();
        curY = event.getY();
        switch (event.getAction()) {
            case MotionEvent.ACTION_DOWN:
                selectedDots.clear();
                tracking = true;
                checkHit(curX, curY);
                invalidate();
                return true;
            case MotionEvent.ACTION_MOVE:
                checkHit(curX, curY);
                invalidate();
                return true;
            case MotionEvent.ACTION_UP:
                tracking = false;
                invalidate();
                if (listener != null && !selectedDots.isEmpty()) {
                    StringBuilder sequence = new StringBuilder();
                    for (int dot : selectedDots) sequence.append(dot);
                    listener.onPatternComplete(sequence.toString());
                }
                return true;
            case MotionEvent.ACTION_CANCEL:
                clearPattern();
                return true;
        }
        return super.onTouchEvent(event);
    }

    private void checkHit(float x, float y) {
        // Keep targets larger than the visible dot while preventing adjacent-node overlap.
        float radius = Math.max(dp(22), Math.min(getWidth(), getHeight()) / 8f);
        for (int i = 0; i < 9; i++) {
            if (!selectedDots.contains(i)) {
                float dx = x - getDotX(i);
                float dy = y - getDotY(i);
                if (Math.sqrt(dx * dx + dy * dy) <= radius) {
                    selectedDots.add(i);
                }
            }
        }
    }
}
