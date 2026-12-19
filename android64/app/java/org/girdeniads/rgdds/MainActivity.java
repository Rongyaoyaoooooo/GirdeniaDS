package org.girdeniads.rgdds;

import android.app.Activity;
import android.app.Presentation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.hardware.display.DisplayManager;
import android.media.AudioTrack;
import android.media.AudioFormat;
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;
import android.view.Display;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.nio.ByteBuffer;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import android.view.Choreographer;
import java.io.RandomAccessFile;
import java.nio.channels.FileChannel;
import java.util.concurrent.ArrayBlockingQueue;

public final class MainActivity extends Activity implements DisplayManager.DisplayListener {
    private static final String ROM_HASH = "55f60590bb25add692b9865178f8da0a58b5810d36afcce84165ca26295c1319";
    private static final int PICK_ROM = 1;
    private final HandlerThread engineThread = new HandlerThread("SM64DS native game");
    private static final int MAIN_BYTES=1280*768*4, VIDEO_BYTES=MAIN_BYTES+320*192*4;
    private ByteBuffer video;
    private static final class Frame {
        Bitmap top, bottom;
        int sequence;
        long sampledNs;
        private Bitmap copy(Bitmap b, ByteBuffer src, int at, int width, int height) {
            if (b==null || b.getWidth()!=width)
                b=Bitmap.createBitmap(width,height,Bitmap.Config.ARGB_8888);
            src.position(at);
            b.copyPixelsFromBuffer(src);
            return b;
        }
        void receive(int seq, ByteBuffer src) {
            sequence=seq;
            int scale=(seq&0x10000000)!=0 ? 3 : 4;
            boolean swapped=(seq&0x20000000)!=0;
            top=swapped ? copy(top,src,MAIN_BYTES,320,192) : copy(top,src,0,320*scale,192*scale);
            bottom=swapped ? copy(bottom,src,0,256*scale,192*scale) : copy(bottom,src,MAIN_BYTES,256,192);
        }
    }
    private final ArrayBlockingQueue<Frame> free=new ArrayBlockingQueue<>(3);
    private final ArrayBlockingQueue<Frame> ready=new ArrayBlockingQueue<>(3);
    private Frame front;
    private long lastVsync;
    private int shown, late, worst;
    private long ageSumUs, ageMaxUs;
    private int ageCount;
    private final Choreographer.FrameCallback present = new Choreographer.FrameCallback() {
        @Override public void doFrame(long vsync) {
            if (!active || destroyed) return;
            Choreographer.getInstance().postFrameCallback(this);
            int period=front!=null && (front.sequence&0x40000000)!=0 ? 2 : 1;
            long elapsed=vsync-lastVsync;
            // The panel reports 60 Hz but measured scanout is ~60.08 Hz.
            // Measure the physical period even when callbacks skip a refresh.
            if (lastVsync==0 || elapsed>150000000L) {
                syncStart=vsync;
                refreshes=0;
            }
            if (lastVsync!=0 && elapsed < period*16666667L-4000000L) return;
            Frame next=ready.poll();
            if (next==null) return;
            if (lastVsync!=0) {
                int us=(int)(elapsed/1000);
                worst=Math.max(worst,us);
                if (us>period*16667+8000) late++;
            }
            if (syncStart!=vsync) {
                refreshes+=(int)((elapsed+8333333L)/16666667L);
                if (refreshes>=120) {
                    int hz=(int)Math.round(800e9*refreshes/(vsync-syncStart));
                    if (Math.abs(hz-48000)<240) vsyncRate=hz;
                    syncStart=vsync;
                    refreshes=0;
                }
            }
            lastVsync=vsync;
            Frame old=front;
            front=next;
            // From the worker's input snapshot to UI submission. Does not
            // count hardware polling or the display compositor's scanout.
            long ageUs=(System.nanoTime()-next.sampledNs)/1000;
            if (old!=null && elapsed>0 && elapsed<100000000L && ageUs<150000) {
                ageSumUs+=ageUs;
                ageMaxUs=Math.max(ageMaxUs,ageUs);
                ageCount++;
            }
            upper.show(next.top);
            if (lowerView!=null) lowerView.show(next.bottom);
            if (old!=null) free.add(old);
            // Rotate three bitmaps for the renderer but do not build a second
            // frame of latency in 30 Hz scenes. Refill on the return to 60 Hz.
            engine.post(renderFrame);
            if (period==2 && (next.sequence&0x40000000)==0) engine.post(renderFrame);
            if (next.sequence<0)
                android.widget.Toast.makeText(MainActivity.this,
                    "当前入口尚未开放，正在返回标题。",android.widget.Toast.LENGTH_LONG).show();
            if (++shown%120==0) {
                note("vsync shown="+shown+" late="+late+" max_us="+worst
                    +" upper="+next.top.getWidth()+"x"+next.top.getHeight()
                    +" sample_to_ui_us="+ageSumUs/Math.max(1,ageCount)+" max_age_us="+ageMaxUs);
                ageSumUs=ageMaxUs=ageCount=0;
                late=worst=0;
            }
        }
    };
    private final Object inputLock = new Object();
    private Handler engine;
    private DisplayManager displays;
    private Presentation lower;
    private FrameView upper;
    private FrameView lowerView;
    private TextView status;
    private LinearLayout main;
    private volatile boolean active;
    private volatile boolean destroyed;
    private int stickX, stickY, cameraX, cameraY, cameraMode;
    private boolean centerView;
    private static final String[] CAMERA_NAMES = {"DS 镜头", "N64 经典", "现代双摇杆"};
    private int heldKeys, hatKeys, queuedKeys, touchX = 255, touchY = 255;
    private boolean touchDown, touchQueued;
    private Process nativeProcess;
    private DataInputStream nativeInput;
    private DataOutputStream nativeOutput;
    private final byte[] pcm = new byte[6400];
    private volatile PlayLog playLog;
    private AudioTrack effects;
    private int soundFrames;
    private long writtenSamples;
    private int sampleRate;
    private volatile int vsyncRate=48000;
    private long syncStart;
    private int refreshes;
    private byte[] replay;
    private volatile int frames;
    private File rom;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        cameraMode = getPreferences(MODE_PRIVATE).getInt("cameraMode", 2);
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        rom = new File(getFilesDir(), "asmc.nds");
        engineThread.start();
        engine = new Handler(engineThread.getLooper());
        displays = getSystemService(DisplayManager.class);
        displays.registerDisplayListener(this, null);
        main = new LinearLayout(this);
        main.setOrientation(LinearLayout.VERTICAL);
        main.setBackgroundColor(Color.BLACK);
        upper = new FrameView(this, false);
        main.addView(upper, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(main);
        hideBars(getWindow());
        if (!rom.isFile()) showImporter(getString(R.string.rom_prompt));
    }

    private static void hideBars(android.view.Window window) {
        WindowInsetsController controller = window.getInsetsController();
        if (controller != null) {
            controller.hide(WindowInsets.Type.systemBars());
            controller.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        }
    }

    // A Presentation lives on its own display and can cover the launcher
    // after the main activity goes into the background.
    private void detachLower() {
        if (lower != null) lower.dismiss();
        lower = null;
        lowerView = null;
    }

    private void attachLower() {
        if (!active || destroyed) return;
        detachLower();
        for (Display display : displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION)) {
            if (display.getState() == Display.STATE_OFF) continue;
            lower = new Presentation(this, display);
            lowerView = new FrameView(lower.getContext(), true);
            lower.setContentView(lowerView);
            lower.setOnKeyListener((dialog, code, event) -> handleKey(code, event));
            try {
                lower.show();
                hideBars(lower.getWindow());
                Log.i("SM64DSNative", "Lower screen attached display=" + display.getDisplayId());
            } catch (android.view.WindowManager.InvalidDisplayException error) {
                lower = null;
                lowerView = null;
                Log.w("SM64DSNative", "Lower screen became unavailable", error);
            }
            return;
        }
    }

    private void showImporter(String message) {
        if (destroyed) return;
        if (main.getChildCount() > 1) main.removeViewAt(1);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        status = new TextView(this);
        status.setText(message);
        status.setTextSize(16);
        status.setTextColor(Color.WHITE);
        row.addView(status, new LinearLayout.LayoutParams(0, -2, 1));
        Button choose = new Button(this);
        choose.setText(R.string.choose_rom);
        choose.setOnClickListener(view -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .putExtra(Intent.EXTRA_LOCAL_ONLY, true), PICK_ROM));
        row.addView(choose);
        main.addView(row);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_ROM || result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        status.setText(R.string.loading);
        engine.post(() -> {
            File temporary = null;
            try {
                temporary = File.createTempFile("asmc-", ".tmp", getFilesDir());
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                try (InputStream input = getContentResolver().openInputStream(uri);
                        FileOutputStream output = new FileOutputStream(temporary)) {
                    if (input == null) throw new IllegalStateException("无法读取所选文件");
                    byte[] buffer = new byte[65536];
                    int total = 0;
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        total += count;
                        if (total > 64 * 1024 * 1024) throw new IllegalStateException("ROM 文件过大");
                        digest.update(buffer, 0, count);
                        output.write(buffer, 0, count);
                    }
                    output.getFD().sync();
                }
                StringBuilder hex = new StringBuilder();
                for (byte value : digest.digest()) hex.append(String.format("%02x", value & 255));
                if (!ROM_HASH.contentEquals(hex)) throw new IllegalStateException("请选择已验证的神游中文版 ASMC ROM");
                Files.move(temporary.toPath(), rom.toPath(), StandardCopyOption.ATOMIC_MOVE,
                        StandardCopyOption.REPLACE_EXISTING);
                runOnUiThread(() -> {
                    if (destroyed) return;
                    if (main.getChildCount() > 1) main.removeViewAt(1);
                });
                startEngine();
            } catch (Exception error) {
                Log.e("SM64DSNative", "ROM import failed", error);
                String message = error.getMessage();
                runOnUiThread(() -> showImporter(message == null ? "导入失败，请重新选择 ROM" : message));
            } finally {
                if (temporary != null) temporary.delete();
            }
        });
    }

    private void startAudio() {
        if (effects != null) return;
        try {
            AudioFormat format = new AudioFormat.Builder().setSampleRate(48000)
                .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build();
            int min = AudioTrack.getMinBufferSize(48000, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT);
            effects = new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                .setAudioFormat(format).setBufferSizeInBytes(Math.max(25600, min * 2))
                .setTransferMode(AudioTrack.MODE_STREAM).build();
            soundFrames = 0;
            writtenSamples=0;
            sampleRate=48000;
            // Let the initial surface upload finish before starting the
            // audio clock. The first few PCM blocks stay queued in AudioTrack.
        } catch (RuntimeException error) {
            stopAudio();
            Log.w("SM64DSNative", "Audio unavailable", error);
        }
    }
    private void stopAudio() {
        if (effects != null) {
            effects.release();
            effects = null;
        }
    }
    private void writeAudio(int bytes) {
        if (effects == null) return;
        try {
            int n = effects.write(pcm, 0, bytes, AudioTrack.WRITE_BLOCKING);
            if (n != bytes) throw new IllegalStateException("Audio write " + n);
            for (int i=0;i<n;i++) if (pcm[i]!=0) { soundFrames++; break; }
            writtenSamples+=n/4;
            if (writtenSamples>=3200 && effects.getPlayState()!=AudioTrack.PLAYSTATE_PLAYING)
                effects.play();
            // Trim only the device playback clock. Keep engine sequencing,
            // pitch calculations and the number of samples per step intact.
            // Leave a full 30 Hz block free so a write cannot pace the video.
            if ((frames+1)%30==0) {
                int queued=(int)(writtenSamples-Integer.toUnsignedLong(effects.getPlaybackHeadPosition()));
                int trim=Math.max(-160,Math.min(160,(queued-3200)/10));
                int rate=vsyncRate+trim;
                if (Math.abs(sampleRate-rate)>=6 && effects.setPlaybackRate(rate)==AudioTrack.SUCCESS)
                    sampleRate=rate;
            }
            if ((frames+1)%300 == 0) {
                String stats = "AudioTrack frame=" + (frames+1)
                + " played=" + effects.getPlaybackHeadPosition() + " nonzero=" + soundFrames
                + " underruns=" + effects.getUnderrunCount()
                + " hz="+sampleRate+" panel="+vsyncRate
                + " queued="+(writtenSamples-Integer.toUnsignedLong(effects.getPlaybackHeadPosition()));
                Log.i("SM64DSNative", stats);
                note(stats);
            }
        } catch (RuntimeException error) {
            stopAudio();
            Log.w("SM64DSNative", "Audio stopped", error);
        }
    }
    private void startEngine() {
        if (destroyed || !active || !rom.isFile()) return;
        try {
            if (nativeProcess == null) {
                boolean test = getIntent().getBooleanExtra("courtyardTest", false);
                boolean castle = getIntent().getBooleanExtra("castleTest", false);
                // Private QA input stream uses the same per-frame pipe as the controller.
                // No file paths, save contents or engine state come from the intent.
                replay = castle ? Files.readAllBytes(new File(getFilesDir(), "castle-test.pad").toPath()) : null;
                if (replay != null && (replay.length % 16 != 0 || replay.length > 10800*16))
                    throw new java.io.IOException("Invalid replay length");
                File executable = new File(getApplicationInfo().nativeLibraryDir, "libsm64ds_worker.so");
                ProcessBuilder launch = new ProcessBuilder(executable.getAbsolutePath(), rom.getAbsolutePath(),
                        new File(getFilesDir(), castle ? "asmc-castle-test.sav" :
                            test ? "asmc-court-test.sav" : "asmc-native.sav").getAbsolutePath(), "--interactive");
                boolean qa = test || castle;
                playLog = new PlayLog(getFilesDir(),qa);
                if (!qa) {
                    try {
                        android.app.ActivityManager am=getSystemService(android.app.ActivityManager.class);
                        for (android.app.ApplicationExitInfo info :
                                am.getHistoricalProcessExitReasons(getPackageName(),0,1)) {
                            note("last_exit timestamp="+info.getTimestamp()+" reason="+info.getReason()
                                    +" status="+info.getStatus()+" importance="+info.getImportance());
                        }
                    } catch (RuntimeException ignored) { /* Optional OS diagnostics. */ }
                }
                File shared=File.createTempFile("video-", ".bin", getCacheDir());
                try (RandomAccessFile f=new RandomAccessFile(shared,"rw")) {
                    f.setLength(VIDEO_BYTES);
                    video=f.getChannel().map(FileChannel.MapMode.READ_WRITE,0,VIDEO_BYTES);
                    launch.environment().put("RGDDS_VIDEO_FILE",shared.getAbsolutePath());
                    nativeProcess=launch.start();
                    playLog.drain(nativeProcess.getErrorStream());
                    nativeInput = new DataInputStream(nativeProcess.getInputStream());
                    nativeOutput = new DataOutputStream(nativeProcess.getOutputStream());
                    readHeader();
                } finally {
                    shared.delete(); // mappings live until both processes release them
                }
                free.clear();
                ready.clear();
                for (int i=0;i<3;i++) free.add(new Frame());
                frames = 0;
                readyLimit=2;
                Log.i("SM64DSNative", "ARM64 native BOOT/title engine initialized");
            }
            startAudio();
            note("resume f="+frames);
            engine.removeCallbacks(renderFrame);
            for(int i=0;i<free.size();i++) engine.post(renderFrame);
        } catch (Exception error) {
            note("startup_error "+error);
            stopEngine();
            Log.e("SM64DSNative", "Native startup failed", error);
            runOnUiThread(() -> showImporter("原生启动失败，请重新启动应用"));
        }
    }

    private int readyLimit=2; // owned by the engine thread
    private final Runnable renderFrame = new Runnable() {
        @Override public void run() {
            if (!active || destroyed || nativeProcess == null) return;
            if (ready.size()>=readyLimit) return;
            Frame target=free.poll();
            if (target!=null) {
                try {
                    target.sampledNs=System.nanoTime();
                    if (replay != null && frames < replay.length / 16) {
                        nativeOutput.write(replay, frames*16, 16);
                    } else synchronized (inputLock) {
                        // Bit 15 marks physical input. Recorded DS packets keep their original layout.
                        int keys = 0x8000 | heldKeys | hatKeys | queuedKeys;
                        nativeOutput.writeInt((stickX<<16) | (centerView ? 0x4000 : 0) | ((cameraMode==0 ? 3 : cameraMode)<<12) | keys);
                        nativeOutput.writeInt((stickY<<16) | (touchDown || touchQueued ? 1 : 0));
                        nativeOutput.writeInt((cameraX<<16) | touchX);
                        nativeOutput.writeInt((cameraY<<16) | touchY);
                        centerView = false;
                        touchQueued = false;
                        queuedKeys = 0;
                    }
                    nativeOutput.flush();
                    int sequence = readHeader();
                    target.receive(sequence, video);
                    int audioBytes=(sequence & 0x40000000)!=0 ? 6400 : 3200;
                    nativeInput.readFully(pcm,0,audioBytes);
                    readyLimit=(sequence&0x40000000)!=0 ? 1 : 2;
                    ready.add(target);
                    writeAudio(audioBytes);
                    if (++frames == 1) Log.i("SM64DSNative", "First native dual-screen frame=" + sequence);
                } catch (Exception error) {
                    note("frame_error f="+frames+" "+error);
                    stopEngine();
                    Log.e("SM64DSNative", "Native frame failed", error);
                    runOnUiThread(() -> showImporter("原生渲染发生错误"));
                    return;
                }
            }

        }
    };

    private int readHeader() throws java.io.IOException {
        if (nativeInput.readInt() != 0x534D3635 || nativeInput.readInt() != 1280
                || nativeInput.readInt() != 768) throw new java.io.IOException("Invalid native frame protocol");
        return nativeInput.readInt();
    }

    private void stopEngine() {
        stopAudio();
        if (nativeProcess != null) {
            try { nativeOutput.close(); } catch (Exception ignored) { }
            try { nativeInput.close(); } catch (Exception ignored) { }
            nativeProcess.destroy();
            nativeProcess = null;
        }
    }

    @Override protected void onResume() {
        super.onResume();
        active = true;
        attachLower();
        lastVsync=0;
        Choreographer.getInstance().postFrameCallback(present);
        hideBars(getWindow());
        engine.post(this::startEngine);
    }

    @Override protected void onPause() {
        Choreographer.getInstance().removeFrameCallback(present);
        note("pause f="+frames);
        active = false;
        detachLower();
        synchronized (inputLock) {
            stickX = stickY = cameraX = cameraY = heldKeys = hatKeys = queuedKeys = 0;
            centerView = touchDown = touchQueued = false;
        }
        engine.removeCallbacks(renderFrame);
        engine.post(() -> {
            stopAudio();
            note("suspended f="+frames+" workerAlive="+(nativeProcess!=null && nativeProcess.isAlive()));
        });
        super.onPause();
    }

    @Override protected void onDestroy() {
        destroyed = true;
        active = false;
        displays.unregisterDisplayListener(this);
        detachLower();
        engine.removeCallbacks(renderFrame);
        engine.post(this::stopEngine);
        engineThread.quitSafely();
        super.onDestroy();
    }

    @Override public void onDisplayAdded(int id) { attachLower(); }
    @Override public void onDisplayRemoved(int id) { attachLower(); }
    @Override public void onDisplayChanged(int id) {
        if (lower == null) attachLower();
    }

    @Override public boolean onGenericMotionEvent(MotionEvent event) {
        if ((event.getSource() & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) {
            synchronized (inputLock) {
                stickX = axis(event, MotionEvent.AXIS_X);
                stickY = axis(event, MotionEvent.AXIS_Y);
                cameraX = axis(event, MotionEvent.AXIS_Z);
                cameraY = axis(event, MotionEvent.AXIS_RZ);
                // RG DDS can report the same D-pad via HAT axes and key events.
                // Queue short taps without clearing buttons held by the other source.
                int hx = axis(event, MotionEvent.AXIS_HAT_X);
                int hy = axis(event, MotionEvent.AXIS_HAT_Y);
                int hat = (hx > 2048 ? 0x10 : hx < -2048 ? 0x20 : 0)
                        | (hy < -2048 ? 0x40 : hy > 2048 ? 0x80 : 0);
                queuedKeys |= hat & ~hatKeys;
                hatKeys = hat;
            }
            return true;
        }
        return super.onGenericMotionEvent(event);
    }

    private static int axis(MotionEvent event, int axis) {
        return Math.round(4096 * Math.min(1f, Math.max(-1f, event.getAxisValue(axis))));
    }

    @Override public boolean onKeyDown(int code, KeyEvent event) {
        if (handleKey(code, event)) return true;
        return super.onKeyDown(code, event);
    }

    @Override public boolean onKeyUp(int code, KeyEvent event) {
        if (handleKey(code, event)) return true;
        return super.onKeyUp(code, event);
    }

    private boolean handleKey(int code, KeyEvent event) {
        if (code==KeyEvent.KEYCODE_BUTTON_THUMBL || code==KeyEvent.KEYCODE_BUTTON_THUMBR) {
            if (event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0) {
                synchronized (inputLock) {
                    if (code==KeyEvent.KEYCODE_BUTTON_THUMBR) {
                        centerView = true;
                    } else {
                        cameraMode = (cameraMode+1)%CAMERA_NAMES.length;
                        getPreferences(MODE_PRIVATE).edit().putInt("cameraMode",cameraMode).apply();
                        note("camera mode="+cameraMode+" frame="+frames);
                        android.widget.Toast.makeText(this,CAMERA_NAMES[cameraMode],android.widget.Toast.LENGTH_SHORT).show();
                    }
                }
            }
            return true;
        }
        if (code==KeyEvent.KEYCODE_BUTTON_R2) {
            if (event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0) {
                note("[mark] f="+frames);
                android.widget.Toast.makeText(this,"已标记测试位置",android.widget.Toast.LENGTH_SHORT).show();
            }
            return true;
        }
        int bit;
        switch (code) {
            case KeyEvent.KEYCODE_BUTTON_A: bit = 1; break;
            case KeyEvent.KEYCODE_BUTTON_B: bit = 2; break;
            case KeyEvent.KEYCODE_BUTTON_SELECT: bit = 4; break;
            case KeyEvent.KEYCODE_BUTTON_START: bit = 8; break;
            case KeyEvent.KEYCODE_DPAD_RIGHT: bit = 0x10; break;
            case KeyEvent.KEYCODE_DPAD_LEFT: bit = 0x20; break;
            case KeyEvent.KEYCODE_DPAD_UP: bit = 0x40; break;
            case KeyEvent.KEYCODE_DPAD_DOWN: bit = 0x80; break;
            case KeyEvent.KEYCODE_BUTTON_R1: bit = 0x100; break;
            case KeyEvent.KEYCODE_BUTTON_L1: bit = 0x200; break;
            case KeyEvent.KEYCODE_BUTTON_X: bit = 0x400; break;
            case KeyEvent.KEYCODE_BUTTON_Y: bit = 0x800; break;
            default: return false;
        }
        synchronized (inputLock) {
            if (event.getAction() == KeyEvent.ACTION_DOWN) { heldKeys |= bit; queuedKeys |= bit; }
            if (event.getAction() == KeyEvent.ACTION_UP) heldKeys &= ~bit;
        }
        return true;
    }

    private void note(String line) {
        PlayLog log=playLog;
        if (log!=null) log.write("[app] "+line);
    }

    // Drain native stderr even if storage is full. A failed trace must never
    // leave the worker blocked writing to its pipe. QA has a separate file.
    private static final class PlayLog {
        private final File root;
        private final boolean qa;
        private FileOutputStream trace,events;
        private long size,eventSize;
        private boolean closed;
        PlayLog(File files,boolean qa) {
            this.qa=qa;
            root=qa ? files : new File(files,"playlogs");
            try {
                if (!root.isDirectory() && !root.mkdirs()) throw new java.io.IOException("log directory");
                trace=qa ? new FileOutputStream(new File(root,"native-boot.log")) : rotate("trace",6);
                if (!qa) {
                    File index=new File(root,"events.0.log");
                    eventSize=index.length();
                    events=new FileOutputStream(index,true);
                }
                write("[app] start version=0.10.24 qa="+qa);
            } catch (java.io.IOException e) { Log.w("SM64DSNative","Log unavailable",e); }
        }
        private FileOutputStream rotate(String kind,int count) throws java.io.IOException {
            for(int i=count-1;i>0;--i) {
                File file=new File(root,kind+"."+(i-1)+".log");
                if (file.exists()) Files.move(file.toPath(),new File(root,kind+"."+i+".log").toPath(),
                                               StandardCopyOption.REPLACE_EXISTING);
            }
            return new FileOutputStream(new File(root,kind+".0.log"));
        }
        private static void close(FileOutputStream stream) {
            if(stream!=null) try { stream.close(); } catch(java.io.IOException ignored) {}
        }
        synchronized void write(String line) {
            if (closed || (trace==null && events==null)) return;
            boolean important=line.startsWith("[app]") || line.startsWith("[progress]") ||
                line.startsWith("[stage]") || line.startsWith("[save]") || line.contains("fault") ||
                line.contains("missing") || line.contains("failed") || line.startsWith("[sub]");
            byte[] bytes=((qa ? "" : System.currentTimeMillis()+" ")+line+"\n")
                .getBytes(java.nio.charset.StandardCharsets.UTF_8);
            if (trace!=null) try {
                if (!qa && size+bytes.length>2097152) {
                    close(trace); trace=rotate("trace",6); size=0;
                }
                trace.write(bytes); size+=bytes.length;
            } catch(java.io.IOException e) { close(trace); trace=null; Log.w("SM64DSNative","Trace stopped",e); }
            if (important && events!=null) try {
                if (eventSize+bytes.length>1048576) {
                    close(events); events=rotate("events",4); eventSize=0;
                }
                events.write(bytes); eventSize+=bytes.length;
            } catch(java.io.IOException e) { close(events); events=null; Log.w("SM64DSNative","Events stopped",e); }
        }
        void drain(InputStream stderr) {
            new Thread(() -> {
                try (java.io.BufferedReader reader=new java.io.BufferedReader(new java.io.InputStreamReader(stderr))) {
                    String line;
                    while ((line=reader.readLine())!=null) write(line);
                } catch (java.io.IOException e) { write("[app] stderr "+e); }
                finally {
                    synchronized(this) {
                        write("[app] worker stream closed");
                        close(trace); close(events); closed=true;
                    }
                }
            },"SM64DS session log").start();
        }
    }

    private final class FrameView extends View {
        private Bitmap bitmap;
        private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
        private final boolean touchscreen;
        FrameView(android.content.Context context, boolean touchscreen) {
            super(context);
            this.touchscreen = touchscreen;
            bitmap=Bitmap.createBitmap(touchscreen ? 256 : 320,192,Bitmap.Config.ARGB_8888);
            setFocusable(true);
            setFocusableInTouchMode(true);
            requestFocus();
        }
        @Override public boolean onGenericMotionEvent(MotionEvent event) {
            return MainActivity.this.onGenericMotionEvent(event);
        }
        @Override protected void onDraw(Canvas canvas) {
            canvas.drawColor(Color.BLACK);
            int w=touchscreen ? 256 : 320;
            float scale = Math.min(getWidth() / (float)w, getHeight() / 192f);
            float left = (getWidth() - scale * w) / 2;
            float top = (getHeight() - scale * 192) / 2;
            canvas.drawBitmap(bitmap, null, new RectF(left, top, left + scale * w, top + scale * 192), paint);
        }
        void show(Bitmap data) {
            bitmap=data;
            invalidate();
        }
        @Override public boolean onTouchEvent(MotionEvent event) {
            if (!touchscreen) return false;
            float scale = Math.min(getWidth() / 256f, getHeight() / 192f);
            float x = (event.getX() - (getWidth() - 256 * scale) / 2) / scale;
            float y = (event.getY() - (getHeight() - 192 * scale) / 2) / scale;
            synchronized (inputLock) {
                int action = event.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_MOVE) {
                    touchDown = x >= 0 && x < 256 && y >= 0 && y < 192;
                    if (touchDown) {
                        touchX = (int)x; touchY = (int)y;
                        if (action == MotionEvent.ACTION_DOWN) touchQueued = true;
                    }
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    touchDown = false;
                    if (action == MotionEvent.ACTION_CANCEL) touchQueued = false;
                }
            }
            return true;
        }
    }
}
