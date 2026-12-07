"""Vidéo de téléphone ramenée au format du kit avant tout le reste : 1080 x 1920, 30 i/s, BT.709 (SDR).
Usage : python3 sdr.py source.mp4 source_sdr.mp4

Un téléphone récent filme souvent en HDR (HLG ou PQ, HEVC 10 bits), en 4K et à 60 i/s, la vidéo couchée avec une rotation.
Les scripts du kit ne savent pas lire ces couleurs : sans conversion, l'image sort terne ou délavée, et chaque étape
décode de la 4K. La conversion est celle des épisodes (serie/assemble.py) : rotation appliquée, images en trop retirées
d'abord, recadrage au 9:16 au centre si besoin, HLG ou PQ ramené en BT.709 (tonemap mobius, 130 nits de référence).
Une vidéo déjà en SDR est seulement mise au format. Le son est copié tel quel : il ne se réencode qu'une fois, à la fin.

Durée : c'est le décodage de la 4K en 10 bits qui coûte, environ dix fois la durée de la vidéo sur un ordinateur à deux
cœurs (une prise de 2 minutes : une vingtaine de minutes). Lancer la conversion en tâche de fond, la transcription peut
tourner pendant ce temps sur le son de la source (analyze.py sur la source, puis transcribe.py)."""
import json
import subprocess
import sys

W, H, FPS = 1080, 1920, 30
HDR = ("arib-std-b67", "smpte2084")          # HLG, PQ


def sonde(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,color_transfer,pix_fmt:stream_tags=rotate:stream_side_data=rotation",
                        "-of", "json", src], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)["streams"][0]


def rotation(st):
    for d in st.get("side_data_list", []):
        if "rotation" in d:
            return int(float(d["rotation"]))
    return int(float((st.get("tags") or {}).get("rotate", 0) or 0))


def taille_affichee(st):
    """Largeur et hauteur telles qu'on voit la vidéo (rotation comprise)."""
    w, h = st["width"], st["height"]
    return (h, w) if abs(rotation(st)) % 180 == 90 else (w, h)


def images_par_seconde(st):
    n, _, d = st.get("r_frame_rate", "0/1").partition("/")
    return float(n) / float(d or 1) if float(d or 1) else 0.0


def a_convertir(st):
    """Les raisons de convertir, vide si la vidéo est déjà au format du kit."""
    w, h = taille_affichee(st)
    raisons = []
    if st.get("color_transfer") in HDR:
        raisons.append("HDR (%s)" % ("HLG" if st["color_transfer"] == "arib-std-b67" else "PQ"))
    if (w, h) != (W, H):
        raisons.append("%dx%d au lieu de %dx%d" % (w, h, W, H))
    if images_par_seconde(st) > FPS + 1:
        raisons.append("%.0f i/s au lieu de %d" % (images_par_seconde(st), FPS))
    return raisons


def filtre(st):
    w, h = taille_affichee(st)
    cw, ch = (w, int(w * 16 / 9) // 2 * 2) if w / h < 9 / 16 else (int(h * 9 / 16) // 2 * 2, h)
    cadre = "fps=%d,crop=%d:%d" % (FPS, min(cw, w), min(ch, h))
    if st.get("color_transfer") in HDR:
        return (cadre + ",zscale=w=%d:h=%d:filter=lanczos:t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,"
                "tonemap=tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p" % (W, H))
    return cadre + ",scale=%d:%d:flags=lanczos,format=yuv420p" % (W, H)


def convertir(src, dst):
    st = sonde(src)
    vf = filtre(st)
    subprocess.run(["ffmpeg", "-v", "error", "-stats", "-stats_period", "15", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", vf,
                    "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-colorspace", "bt709", "-c:a", "copy", "-movflags", "+faststart", dst], check=True)
    print("%s : %dx%d, %d i/s, BT.709%s" % (dst, W, H, FPS, " (HDR ramené en SDR)" if "zscale" in vf else ""))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__.split("\n\n")[0])
    convertir(sys.argv[1], sys.argv[2])
