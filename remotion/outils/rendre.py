"""Rend une composition Remotion du kit.

Usage :
  python3 outils/rendre.py COMPOSITION SORTIE [--props reglages.json] [--opaque]

Sans --opaque : SORTIE est un dossier d'images PNG avec transparence, le calque que poser.py pose sur une vidéo.
Avec --opaque : SORTIE est une vidéo mp4 (H.264, CRF 16), métadonnées retirées (Remotion y écrit « Made with Remotion »).

Le rendu passe par le Chrome du système (REMOTION_CHROME, sinon google-chrome ou chromium) : une session de Claude
ne peut pas télécharger celui de Remotion. Lancer d'abord bash outils/preparer.sh.
"""
import argparse, os, shutil, subprocess, sys

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def chrome():
    for c in (os.environ.get("REMOTION_CHROME"), shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        if c:
            return c
    return None


def rendre(composition, sortie, props=None, opaque=False):
    sortie = os.path.abspath(sortie)
    cmd = ["npx", "remotion", "render", "src/index.ts", composition]
    if opaque:
        brut = sortie[:-4] + ".brut.mp4" if sortie.endswith(".mp4") else sortie + ".brut.mp4"
        cmd += [brut, "--codec=h264", "--crf=16", "--pixel-format=yuv420p", "--color-space=bt709"]
    else:
        if os.path.isdir(sortie):
            shutil.rmtree(sortie)
        cmd += [sortie, "--sequence", "--image-format=png"]
    cmd += ["--log=error", f"--concurrency={max(1, os.cpu_count() or 1)}"]
    if props:
        cmd.append(f"--props={os.path.abspath(props)}")
    c = chrome()
    if c:
        cmd += [f"--browser-executable={c}", "--chrome-mode=chrome-for-testing"]
    subprocess.run(cmd, cwd=ICI, check=True)
    if opaque:
        final = sortie if sortie.endswith(".mp4") else sortie + ".mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", brut, "-map", "0", "-map_metadata", "-1", "-c", "copy",
                        "-bsf:v", "filter_units=remove_types=6", "-fflags", "+bitexact", "-flags:v", "+bitexact",
                        "-flags:a", "+bitexact", "-movflags", "+faststart", final], check=True)
        os.remove(brut)
        print("vidéo :", final)
    else:
        n = len([f for f in os.listdir(sortie) if f.endswith(".png")])
        print(f"calque : {sortie} ({n} images)")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("composition")
    a.add_argument("sortie")
    a.add_argument("--props")
    a.add_argument("--opaque", action="store_true")
    x = a.parse_args()
    rendre(x.composition, x.sortie, x.props, x.opaque)
