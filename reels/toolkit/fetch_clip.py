#!/usr/bin/env python3
"""Fetch a Pexels stock clip by video id straight from videos.pexels.com (no pexels.com page needed).

  fetch_clip.py ID [ID ...] --out clips/          download the best variant for each id, print a JSON summary
  fetch_clip.py ID --probe                        only list which variants exist (HEAD requests)

Preference: portrait UHD 1440x2560, then portrait HD 1080x1920, then landscape UHD 2560x1440 (crops well to 9:16),
then landscape HD 1920x1080. 3840x2160 variants are used only when nothing else exists and the file is under 150 MB.
Writes clips/clip_<id>.mp4 and clips/thumbs/<id>.jpg. Needs curl, ffmpeg, ffprobe and videos.pexels.com on the allowlist.
"""
import sys, os, json, subprocess, argparse

ORDER = ["uhd_1440_2560", "hd_1080_1920", "uhd_2560_1440", "hd_1920_1080", "uhd_2160_3840", "uhd_3840_2160"]
FPS = ["30", "25", "24", "29_97", "50", "60"]
MAX_MB = {"uhd_2160_3840": 150, "uhd_3840_2160": 150}


def head(url):
    r = subprocess.run(["curl", "-sIL", "-m", "20", "-o", "/dev/null", "-w", "%{http_code} %{size_download} %header{content-length}", url],
                       capture_output=True, text=True)
    try:
        parts = r.stdout.split()
        code = int(parts[0])
        size = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        return code, size
    except Exception:
        return 0, 0


def variants(vid):
    out = []
    for tag in ORDER:
        for f in FPS:
            url = f"https://videos.pexels.com/video-files/{vid}/{vid}-{tag}_{f}fps.mp4"
            code, size = head(url)
            if code == 200:
                out.append({"tag": tag, "fps": f, "url": url, "mb": round(size / 1e6, 1)})
                break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--out", default="clips")
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "thumbs"), exist_ok=True)
    res = []
    for vid in a.ids:
        vid = vid.strip()
        vs = variants(vid)
        if not vs:
            res.append({"id": vid, "error": "no variant reachable (bad id, or videos.pexels.com blocked)"})
            continue
        if a.probe:
            res.append({"id": vid, "variants": vs})
            continue
        pick = next((v for v in vs if v["mb"] <= MAX_MB.get(v["tag"], 1e9)), vs[0])
        path = os.path.join(a.out, f"clip_{vid}.mp4")
        subprocess.run(["curl", "-sL", "-m", "300", "-o", path + ".tmp", pick["url"]], check=True)
        os.rename(path + ".tmp", path)
        j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                                       "-of", "json", path], capture_output=True, text=True).stdout)
        st = j["streams"][0]
        dur = float(j["format"]["duration"])
        th = os.path.join(a.out, "thumbs", f"{vid}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{min(2.0, dur / 2):.1f}", "-i", path, "-frames:v", "1", "-vf", "scale=360:-1", th])
        res.append({"id": vid, "file": path, "variant": pick["tag"], "width": st["width"], "height": st["height"], "duration": round(dur, 2),
                    "orientation": "portrait" if st["height"] > st["width"] else "landscape", "thumb": th})
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
