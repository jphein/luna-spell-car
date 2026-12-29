package com.jphein.lunaspellcar;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.SystemClock;
import android.util.Log;

import com.CodeBySonu.VoxSherpa.VoiceEngine;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Rootha's own voice: Piper en_GB-cori-medium, inside the app, so she talks with no internet and no voice installed on
 * the tablet. VoxSherpa's engine-lib does the synthesis; this class unpacks the model, splits lines into sentences
 * (the first one plays while the next is being made), plays them, and hands a line to the tablet's own voice whenever
 * Piper can't speak it. One instance per process: the model takes a second or more to load.
 */
final class PiperVoice {
    static final String NAME = "piper-en_GB-cori-medium";
    static final String TAG = "LunaVoice";

    interface Listener {
        void event(String id, String ev);                       // "start" | "end" | "error", as Android's TextToSpeech
        void speakElsewhere(String text, String id, float rate); // Piper can't: use the tablet's voice
        boolean canSpeakOffline();                              // the tablet has an English voice that needs no internet
        void changed();                                         // Piper dropped out: the list of voices is different now
    }

    private static PiperVoice instance;
    static synchronized PiperVoice get(Context c) {
        if (instance == null) instance = new PiperVoice(c.getApplicationContext());
        return instance;
    }

    private static final class Line {
        final String text, id; final float rate; final int gen;
        volatile boolean given;                                 // handed to the tablet's voice
        final LinkedBlockingQueue<byte[]> sound = new LinkedBlockingQueue<>();
        Line(String text, String id, float rate, int gen) { this.text = text; this.id = id; this.rate = rate; this.gen = gen; }
    }
    private static final byte[] END = new byte[0], CANT = new byte[0];  // compared by identity

    private final Context app;
    private final VoiceEngine engine = new VoiceEngine();
    private final ExecutorService maker = Executors.newSingleThreadExecutor(), player = Executors.newSingleThreadExecutor();
    private final AtomicInteger gen = new AtomicInteger();          // stop() bumps it; older lines are dropped
    private final Object trackLock = new Object();
    private AudioTrack track;                                       // the line playing now
    private volatile boolean usable, loaded;
    private final long born = SystemClock.elapsedRealtime();
    /** Lines wait this long for the model; after that the tablet's voice says them until Cori is ready. */
    private static final long LOAD_PATIENCE_MS = 12000;
    private volatile Listener listener;
    private int sampleRate = 22050;

    /** Sentences she hears again and again ("Try again!") play at once. Used on the maker thread only. */
    private static final int CACHE_BYTES = 6 * 1024 * 1024;
    private int cached = 0;
    private final LinkedHashMap<String, byte[]> cache = new LinkedHashMap<>(64, 0.75f, true);

    private PiperVoice(Context app) {
        this.app = app;
        usable = bundled() && strikes() < MAX_STRIKES;
        Log.i(TAG, "bundled=" + bundled() + " strikes=" + strikes() + " usable=" + usable);
        if (usable) maker.execute(new Runnable() { @Override public void run() { load(); } });
    }

    void setListener(Listener l) { listener = l; }
    void clearListener(Listener l) { if (listener == l) listener = null; }  // an old activity must not silence the new one
    boolean usable() { return usable; }

    /* ---------- loading ---------- */

    private boolean bundled() {
        try (InputStream in = app.getAssets().open("voice/tokens.txt")) { return true; } catch (Exception e) { return false; }
    }

    private SharedPreferences prefs() { return app.getSharedPreferences("voice", Context.MODE_PRIVATE); }
    private String build() {
        try { return NAME + "@" + app.getPackageManager().getPackageInfo(app.getPackageName(), 0).lastUpdateTime; }
        catch (PackageManager.NameNotFoundException e) { return NAME; }
    }
    /** A native crash while loading takes the whole app down. Loads that never came back are counted, and after three the
        app stops trying (until the next install) and uses the tablet's voice: a plain voice, never a crash loop. Three,
        because closing the app in the middle of a load looks the same; and once a load has worked, none are counted. */
    private static final int MAX_STRIKES = 3;
    private int strikes() { SharedPreferences p = prefs(); return build().equals(p.getString("build", "")) ? p.getInt("strikes", 0) : 0; }
    private void setStrikes(int n) { prefs().edit().putString("build", build()).putInt("strikes", n).commit(); }
    private boolean workedBefore() { return build().equals(prefs().getString("worked", "")); }

    private void load() {
        long t0 = SystemClock.elapsedRealtime();
        String result;
        try {
            // No-backup storage: the unpacked voice must not use up Android's 25 MB backup of Luna's own things.
            final File dir = new File(app.getNoBackupFilesDir(), "voice");
            File done = new File(dir, "done"), model = new File(dir, "cori-medium.onnx"), tokens = new File(dir, "tokens.txt");
            boolean fresh = !build().equals(read(done));
            if (fresh) {  // first start, an update, or an unpacking that was cut short
                wipe(dir);
                if (!dir.mkdirs()) throw new Exception("can't make " + dir);
                unpack("voice/cori-medium.onnx", model);
                unpack("voice/tokens.txt", tokens);
            }
            long t1 = SystemClock.elapsedRealtime();
            Context inDir = new ContextWrapper(app) { @Override public File getFilesDir() { return dir; } };  // where engine-lib unpacks espeak
            if (!workedBefore()) setStrikes(strikes() + 1);
            result = engine.loadModel(inDir, model.getPath(), tokens.getPath(), Math.min(4, Runtime.getRuntime().availableProcessors()));
            if ("Success".equals(result)) {
                sampleRate = engine.getSampleRate();
                if (fresh) try (OutputStream o = new FileOutputStream(done)) { o.write(build().getBytes("UTF-8")); }
                Log.i(TAG, "loaded unpack_ms=" + (t1 - t0) + " load_ms=" + (SystemClock.elapsedRealtime() - t1) + " rate=" + sampleRate);
                result = tryOut();
                prefs().edit().putString("worked", build()).commit();  // only now: a crash while trying out counts as a strike
                loaded = "Success".equals(result);
            }
        } catch (Throwable t) { result = String.valueOf(t); }
        setStrikes(0);
        if ("Success".equals(result)) return;
        Log.w(TAG, "not loaded: " + result);
        usable = false;
        Listener l = listener; if (l != null) l.changed();
    }

    /** On a slow tablet every new line would start after a long silence; there the tablet's own voice is the kinder one,
        if it can speak with no internet. A sentence is made and thrown away: over 3 s of work for each second of speech is
        too slow. It gets a second try, because the first sentence after a start is the slowest. */
    private String tryOut() {
        for (int go = 1; ; go++) {
            long t0 = SystemClock.elapsedRealtime();
            byte[] pcm = engine.generateAudioPCM("Hooray, you found the sparkle!", 1f, 1f);
            long make = SystemClock.elapsedRealtime() - t0, audio = pcm == null ? 0 : pcm.length / 2 * 1000L / sampleRate;
            Log.i(TAG, "speed make_ms=" + make + " audio_ms=" + audio);
            if (audio == 0) return "makes no sound";
            if (make <= audio * 3) return "Success";
            if (go == 2) break;
        }
        Listener l = listener;
        if (l != null && l.canSpeakOffline()) return "too slow on this tablet";
        Log.w(TAG, "slow, but the tablet has no voice of its own");
        return "Success";
    }

    private void unpack(String asset, File to) throws Exception {
        try (InputStream in = app.getAssets().open(asset); OutputStream out = new FileOutputStream(to)) {
            byte[] b = new byte[65536]; int n;
            while ((n = in.read(b)) > 0) out.write(b, 0, n);
        }
    }
    private static String read(File f) {
        try (InputStream in = new java.io.FileInputStream(f)) { byte[] b = new byte[256]; int n = in.read(b); return n < 0 ? "" : new String(b, 0, n, "UTF-8"); }
        catch (Exception e) { return ""; }
    }
    private static void wipe(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) wipe(k);
        f.delete();
    }

    /* ---------- speaking ---------- */

    /** Adds a line after the ones already waiting (lines said while the model still loads wait for it). */
    void speak(String text, String id, float rate) {
        final Line line = new Line(text, id, rate, gen.get());
        maker.execute(new Runnable() { @Override public void run() { make(line); } });
        player.execute(new Runnable() { @Override public void run() { play(line); } });
    }

    void stop() {
        gen.incrementAndGet();
        synchronized (trackLock) {
            if (track != null) try { track.pause(); track.flush(); } catch (IllegalStateException ignored) { }
        }
    }

    private boolean old(Line l) { return l.gen != gen.get(); }

    private void make(Line line) {
        boolean first = true;
        try {
            for (String s : sentences(line.text)) {
                if (old(line) || line.given) break;
                byte[] pcm = usable ? sound(s, line.rate) : null;
                if (pcm == null) { if (first) { line.sound.add(CANT); return; } continue; }
                line.sound.add(pcm); first = false;
            }
        } finally { line.sound.add(END); }  // whatever happened, the player never waits forever
    }

    private byte[] sound(String s, float rate) {
        String key = rate + "|" + s;
        byte[] pcm = cache.get(key);
        if (pcm != null) { Log.i(TAG, "sentence cached chars=" + s.length()); return pcm; }
        long t0 = SystemClock.elapsedRealtime();
        pcm = engine.generateAudioPCM(s, rate, 1f);  // Cori as she is: the app's pitch is meant for the tablet's plainer voices
        if (pcm == null || pcm.length == 0) { Log.w(TAG, "no sound for chars=" + s.length()); return null; }
        int peak = 0;
        for (int i = 1; i < pcm.length; i += 2) peak = Math.max(peak, Math.abs((pcm[i] << 8) | (pcm[i - 1] & 0xff)));
        Log.i(TAG, "sentence chars=" + s.length() + " make_ms=" + (SystemClock.elapsedRealtime() - t0)
                + " audio_ms=" + (pcm.length / 2 * 1000L / sampleRate) + " peak=" + peak);
        cache.put(key, pcm); cached += pcm.length;
        for (java.util.Iterator<Map.Entry<String, byte[]>> it = cache.entrySet().iterator(); cached > CACHE_BYTES && it.hasNext(); ) {
            cached -= it.next().getValue().length; it.remove();
        }
        return pcm;
    }

    private void play(Line line) {
        AudioTrack t = null; long frames = 0;
        try {
            while (!old(line)) {
                byte[] pcm = line.sound.poll(100, TimeUnit.MILLISECONDS);
                if (pcm == null) {
                    if (loaded || SystemClock.elapsedRealtime() - born < LOAD_PATIENCE_MS) continue;
                    line.given = true; tell(line, null); return;
                }
                if (pcm == CANT) { tell(line, null); return; }
                if (t == null) {
                    tell(line, "start");
                    if (pcm == END) { tell(line, "end"); return; }  // nothing sayable in it (only pictures)
                    t = open(line);
                    if (t == null) return;  // stopped meanwhile
                }
                if (pcm == END) {
                    long left = (frames - (t.getPlaybackHeadPosition() & 0xffffffffL)) * 1000 / sampleRate;
                    t.stop();  // plays out what is already written
                    long until = SystemClock.elapsedRealtime() + Math.max(0, left) + 60;
                    while (!old(line) && SystemClock.elapsedRealtime() < until) Thread.sleep(15);
                    if (!old(line)) tell(line, "end");
                    return;
                }
                for (int at = 0; at < pcm.length && !old(line); ) {
                    int n = t.write(pcm, at, Math.min(4096, pcm.length - at));
                    if (n < 0) throw new IllegalStateException("AudioTrack write " + n);
                    at += n; frames += n / 2;
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception e) {
            Log.w(TAG, "can't play", e);
            if (!old(line)) tell(line, "error");
        } finally {
            synchronized (trackLock) { track = null; if (t != null) t.release(); }
        }
    }

    private AudioTrack open(Line line) {
        int min = AudioTrack.getMinBufferSize(sampleRate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioTrack t = new AudioTrack(
            new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
            new AudioFormat.Builder().setSampleRate(sampleRate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build(),
            Math.max(min, sampleRate / 4 * 2), AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
        if (t.getState() != AudioTrack.STATE_INITIALIZED) { t.release(); throw new IllegalStateException("no AudioTrack"); }
        synchronized (trackLock) {
            if (old(line)) { t.release(); return null; }
            track = t; t.play();
        }
        return t;
    }

    private void tell(Line line, String ev) {
        Listener l = listener; if (l == null) return;
        if (ev == null) l.speakElsewhere(line.text, line.id, line.rate); else l.event(line.id, ev);
    }

    /** Pictures out (Piper would skip or mangle them), then one piece per sentence. */
    static List<String> sentences(String text) {
        List<String> out = new ArrayList<>();
        String clean = text.replaceAll("[\\p{So}\\p{Cn}\\p{Cs}\\p{Co}\\x{1F000}-\\x{1FAFF}\\x{FE0F}\\x{200D}]", " ").replaceAll("\\s+", " ").trim();
        for (String s : clean.split("(?<=[.!?…])\\s+")) if (s.matches(".*[\\p{L}\\p{N}].*")) out.add(s);
        return out;
    }
}
