#!/usr/bin/env python3
import json, subprocess, numpy as np, wave

G = "gfx"
T = json.load(open(f"{G}/timing.json"))
TW = T["ticker_w"]
FPS = 30


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-3000:]); raise SystemExit(1)


def seg(name, video, ov, caps, dur):
    inputs = ["-i", video, "-i", f"{G}/{ov}.png", "-loop", "1", "-i", f"{G}/ticker.png", "-i", f"{G}/ticker_label.png"]
    for c, a, b in caps:
        inputs += ["-i", f"{G}/{c}.png"]
    fc = [f"[0:v]fps={FPS},scale=1080:1920,setsar=1,fade=in:st=0:d=0.18:color=white[v0]",
          "[v0][1:v]overlay=0:0[v1]",
          f"[v1][2:v]overlay=x='-mod(t*110\\,{TW})':y=1560:shortest=1[v2]",
          "[v2][3:v]overlay=0:1560[v3]"]
    last = "v3"
    for i, (c, a, b) in enumerate(caps):
        nxt = f"c{i}"
        fc.append(f"[{last}][{4+i}:v]overlay=0:1322:enable='between(t,{a},{b})'[{nxt}]")
        last = nxt
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", f"[{last}]", "-map", "0:a",
         "-t", str(dur), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", f"{name}.mp4"])


def music(total, path="music.wav", sr=48000):
    t = np.arange(int(total * sr)) / sr
    bpm = 100; beat = 60 / bpm
    out = np.zeros_like(t)
    # pulsing low synth (news bed)
    notes = [110.0, 110.0, 130.81, 98.0]
    for i in range(int(total / beat) + 1):
        s = i * beat; n = notes[(i // 4) % 4]
        idx = (t >= s) & (t < s + beat)
        tt = t[idx] - s
        env = np.exp(-tt * 5)
        out[idx] += 0.18 * env * (np.sign(np.sin(2 * np.pi * n * tt)) * 0.3 + np.sin(2 * np.pi * n * tt))
        # tick
        k = (t >= s) & (t < s + 0.03)
        out[k] += 0.05 * np.random.default_rng(i).normal(0, 1, k.sum()) * np.exp(-(t[k] - s) * 120)
    # pad
    out += 0.05 * (np.sin(2 * np.pi * 220 * t) + np.sin(2 * np.pi * 277.18 * t) + np.sin(2 * np.pi * 329.63 * t)) / 3
    # sting at start: rising arpeggio
    for j, f0 in enumerate([523.25, 659.25, 783.99, 1046.5]):
        s = j * 0.09; idx = (t >= s) & (t < s + 0.9)
        tt = t[idx] - s
        out[idx] += 0.22 * np.exp(-tt * 4) * np.sin(2 * np.pi * f0 * tt)
    fade = np.minimum(1, (total - t) / 1.2)
    out *= fade
    out = np.clip(out, -1, 1)
    st = np.stack([out, out], 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((st * 32767 * 0.9).astype("<i2").tobytes())


def main():
    seg("segA", "lipA.mp4", "ovA", T["caps"]["A"], 12.64)
    seg("segR", "lipR.mp4", "ovR", T["caps"]["R"], 12.8)
    # product + end card with sign-off VO (skip leading 1.0 s of silence)
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{G}/p/%04d.png",
         "-loop", "1", "-t", "4.6", "-i", f"{G}/end.png",
         "-ss", "1.0", "-i", "vo_signoff.mp3",
         "-filter_complex",
         "[0:v]fps=30,format=yuv420p,fade=in:st=0:d=0.18:color=white[p];"
         "[1:v]fps=30,format=yuv420p,scale=1080:1920,zoompan=z='min(1.0+0.0006*on,1.04)':d=1:s=1080x1920:fps=30,fade=in:st=0:d=0.3[e];"
         "[p][e]concat=n=2:v=1:a=0[v];[2:a]apad,atrim=0:8.1,aformat=sample_rates=48000:channel_layouts=stereo[a]",
         "-map", "[v]", "-map", "[a]", "-t", "8.1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", "segPE.mp4"])
    open("list.txt", "w").write("file 'segA.mp4'\nfile 'segR.mp4'\nfile 'segPE.mp4'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"])
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "joined.mp4"]))
    music(dur)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4", "-i", "music.wav", "-filter_complex",
         "[1:a]volume=0.22[m];[0:a]volume=1.0[v];[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
         "AMLSG_AI_News_Presenter_Reel.mp4"])
    print("done", dur)


if __name__ == "__main__":
    main()
