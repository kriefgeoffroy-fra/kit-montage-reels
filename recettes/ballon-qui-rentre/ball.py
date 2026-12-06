"""trajectoire réelle du ballon (repère de référence), lissée, et extrapolation avant l'image 94"""
import json, numpy as np
raw = {int(k): v for k, v in json.load(open("ball_raw.json")).items()}
ok = [i for i in range(94, 118)]
xr = {i: raw[i]["xr"] for i in ok}; yr = {i: raw[i]["yr"] for i in ok}
# avant le choc (95..102) : x linéaire, y parabolique
ii = np.array(range(95, 103), float)
px = np.polyfit(ii, [xr[int(i)] for i in ii], 1); py = np.polyfit(ii, [yr[int(i)] for i in ii], 2)
print("x avant choc : %.2f px/image ; y : accél %.2f px/image²" % (px[0], 2 * py[0]))
for i in range(86, 95):
    xr[i] = float(np.polyval(px, i)); yr[i] = float(np.polyval(py, i))
for i in range(95, 103):
    print(i, "résidu x %.1f y %.1f" % (raw[i]["xr"] - np.polyval(px, i), raw[i]["yr"] - np.polyval(py, i)))
json.dump({"xr": xr, "yr": yr}, open("ball_ref.json", "w"))
import sys; sys.path.insert(0, "."); from base import *
for i in range(86, 96):
    print(i, "réf %.1f %.1f -> image %.1f %.1f" % (xr[i], yr[i], *from_ref(i, (xr[i], yr[i]))))
