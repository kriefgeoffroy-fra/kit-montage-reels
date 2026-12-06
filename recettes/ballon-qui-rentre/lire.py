"""lecture exacte des images d'un fichier (matrice bt709, comme le reste de la chaîne)"""
import subprocess, numpy as np
def lire(path, w=1080, h=1920):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=bgr24",
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    fr = []
    while True:
        b = p.stdout.read(w * h * 3)
        if len(b) < w * h * 3: break
        fr.append(np.frombuffer(b, np.uint8).reshape(h, w, 3).copy())
    p.wait(); return fr
def ecrire(frames, path, fps=30, crf=14):
    h, w = frames[0].shape[:2]
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an",
                          "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", str(crf), "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                          "-video_track_timescale", "15360", path], stdin=subprocess.PIPE)
    for f in frames: p.stdin.write(f.tobytes())
    p.stdin.close(); p.wait()
