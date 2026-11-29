"""Couleurs d'un lieu à l'éclairage très coloré (gymnase aux lampes jaunes) : conversion HLG (BT.2020) -> SDR (BT.709) avec
balance des blancs, rangée dans une table 3D (.cube) que assemble.py et teaser.py appliquent par rush (LUTS dans l'EDL).
La conversion habituelle des scripts garde la dominante du lieu et sature les jaunes ; celle-ci neutralise le blanc, calme
les jaunes, ramène au blanc les zones brûlées. rendre() sert aux aperçus comme à la table : ce qu'on voit est ce qui sera rendu.
Usage :
  python3 couleur.py mesurer RUSH SECONDES x0 y0 x1 y1     zone qui devrait être blanche (fractions de l'image) -> rapports R/V et B/V
  python3 couleur.py table SORTIE.cube RV BV [--part 0.92] [--jaune 0.38] [--expo 0.82] [--brule 0.86 0.97] [--rouge 1.0]
  python3 couleur.py apercu RUSH SECONDES TABLE.cube SORTIE.jpg
Réglages rodés sur un gymnase aux lampes jaunes (RV 1.28, BV 0.40) : ce sont les valeurs par défaut.
--rouge multiplie le gain du rouge, pour un rush que le téléphone a réglé autrement que les autres (par exemple 0.84).
--brule a b : niveaux du signal d'origine entre lesquels une zone brûlée redevient blanche (0.78 0.91 pour un visage très éclairé)."""
import os, sys, subprocess
import numpy as np

A_, B_, C_ = 0.17883277, 0.28466892, 0.55991073
M2020_709 = np.array([[1.660491, -0.587641, -0.072850], [-0.124550, 1.132900, -0.008349], [-0.018151, -0.100579, 1.118730]])
K2020 = np.array([0.2627, 0.6780, 0.0593]); K709 = np.array([0.2126, 0.7152, 0.0722])


def hlg_inv(e):
    e = np.clip(np.asarray(e, np.float64), 0, 1)
    return np.where(e <= 0.5, e * e / 3.0, (np.exp((e - C_) / A_) + B_) / 12.0)


def eotf_inv(x):
    """zimg traite le BT.709 d'affichage avec la courbe BT.1886 : gamma 2,4"""
    return np.power(np.clip(x, 0, 1), 1.0 / 2.4)


def mobius(x, j=0.3, peak=10.0):
    a = -j * j * (peak - 1.0) / (j * j - 2.0 * j + peak); b = (j * j - 2.0 * j * peak + peak) / max(peak - 1.0, 1e-6)
    return np.where(x <= j, x, (b * b + 2.0 * b * j + j * j) / (b - a) * (x + a) / (x + b))


def rendre(hlg, gains=(1.0, 1.0, 1.0), npl=130.0, ootf="rgb", sat=1.0, jaune=0.0, jaune_centre=52.0, jaune_larg=26.0,
           gamut="doux", hl_desat=0.0, expo=1.0, brule=(0.0, 0.0)):
    """hlg : tableau (..., 3) de valeurs HLG BT.2020 entre 0 et 1. Renvoie du R'G'B' BT.709 entre 0 et 1.
    brule=(a, b) : entre ces deux niveaux du signal d'origine, une zone brûlée (lampes) redevient blanche au lieu de
    prendre la teinte des gains de balance."""
    hlg = np.clip(np.asarray(hlg, np.float64), 0, 1)
    lin = hlg_inv(hlg) * np.asarray(gains, np.float64) * expo             # lumière de scène, BT.2020
    if brule[1] > brule[0]:
        w = np.clip((hlg.max(-1) - brule[0]) / (brule[1] - brule[0]), 0, 1); w = (w * w * (3 - 2 * w))[..., None]
        lin = lin * (1 - w) + lin.max(-1, keepdims=True) * w
    if ootf == "y":                                                       # OOTF HLG sur la luminance (gamma 1,2)
        ys = np.maximum(lin @ K2020, 1e-9); disp = lin * np.power(ys, 0.2)[..., None]
    else:                                                                 # par canal, comme zimg
        disp = np.power(np.maximum(lin, 0), 1.2)
    disp = disp * (1000.0 / npl)
    rgb = disp @ M2020_709.T                                              # primaires BT.709, linéaire
    y = np.maximum(rgb @ K709, 1e-9)
    if gamut == "doux":                                                   # hors gamut : on ramène vers le gris juste ce qu'il faut
        mn = rgb.min(-1)
        k = np.where(mn < 0, y / (y - mn), 1.0)
        rgb = y[..., None] + (rgb - y[..., None]) * k[..., None]
    rgb = np.maximum(rgb, 0)
    if jaune or sat != 1.0:                                               # saturation, avec un creux réglable autour du jaune
        mx = rgb.max(-1); mn = rgb.min(-1); d = mx - mn + 1e-12
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
        dh = np.abs(((h - jaune_centre + 180) % 360) - 180)
        w = np.clip(1 - dh / jaune_larg, 0, 1); w = w * w * (3 - 2 * w)
        chroma = d / (mx + 1e-12)
        s = sat * (1 - jaune * w * np.clip(chroma / 0.5, 0, 1))
        y = rgb @ K709
        rgb = np.maximum(y[..., None] + (rgb - y[..., None]) * s[..., None], 0)
    sig = np.maximum(rgb.max(-1), 1e-9)
    if hl_desat:                                                          # les hautes lumières tirent vers le blanc
        y = rgb @ K709
        t = np.clip((sig - 1.0) / 6.0, 0, 1) * hl_desat
        rgb = rgb * (1 - t[..., None]) + y[..., None] * t[..., None]; sig = np.maximum(rgb.max(-1), 1e-9)
    rgb = rgb * (mobius(sig) / sig)[..., None]
    return eotf_inv(rgb)


def cube(path, n=65, **kw):
    """Table 3D pour ffmpeg (lut3d) : entrée HLG BT.2020 pleine échelle, sortie BT.709."""
    g = np.linspace(0, 1, n)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")                        # dans un .cube, le rouge varie le plus vite
    out = rendre(np.stack([r, gg, b], -1).reshape(-1, 3), **kw)
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        np.savetxt(f, out, fmt="%.6f")
    return path


def gains(rv, bv, part=0.92, rouge=1.0):
    """gains de balance tirés d'une zone blanche : on ne corrige qu'une part de l'écart, pour garder un peu de chaleur"""
    return ((1.0 / rv) ** part * rouge, 1.0, (1.0 / bv) ** part)


def image_hlg(rush, t, w=540, h=960):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from rushs import src
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", src(rush), "-frames:v", "1", "-vf",
                          f"zscale=w={w}:h={h}:filter=bicubic,format=gbrp16le", "-pix_fmt", "rgb48le", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<u2").reshape(h, w, 3).astype(np.float64) / 65535.0


def _opt(nom, n, defaut):
    if nom not in sys.argv: return defaut
    i = sys.argv.index(nom); v = [float(x) for x in sys.argv[i + 1:i + 1 + n]]
    return v[0] if n == 1 else tuple(v)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "mesurer":
        rush, t = sys.argv[2], float(sys.argv[3]); x0, y0, x1, y1 = [float(v) for v in sys.argv[4:8]]
        a = image_hlg(rush, t); H, W = a.shape[:2]
        m = np.median(hlg_inv(a[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]).reshape(-1, 3), axis=0)
        print(f"zone : R/V {m[0] / m[1]:.3f}, B/V {m[2] / m[1]:.3f}  ->  python3 couleur.py table lieu.cube {m[0] / m[1]:.2f} {m[2] / m[1]:.2f}")
    elif cmd == "table":
        g = gains(float(sys.argv[3]), float(sys.argv[4]), _opt("--part", 1, 0.92), _opt("--rouge", 1, 1.0))
        cube(sys.argv[2], gains=g, ootf="y", jaune=_opt("--jaune", 1, 0.38), expo=_opt("--expo", 1, 0.82), brule=_opt("--brule", 2, (0.86, 0.97)))
        print("table écrite :", sys.argv[2], "| gains", tuple(round(x, 3) for x in g))
    elif cmd == "apercu":
        rush, t, lut, out = sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5]
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from rushs import src
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", src(rush), "-frames:v", "1", "-vf",
                        f"zscale=w=1080:h=1920:filter=lanczos,format=gbrp16le,lut3d=file={lut}:interp=tetrahedral,"
                        "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p", "-q:v", "2", out], check=True)
        print("écrit", out)
