"""The Geiger counter's radiation readings (web/cassini-os/src/make_radiation.py) and the page's reading of them
(sound.html: radiationAt, clickRate): what the builder writes is what the page decodes, a lone glitch is dropped,
missing readings are silent, and the click rate runs from one every two seconds to 40 a second.

  python web/test_geiger.py
"""
import json, os, re, shutil, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "cassini-os", "src"))
import make_radiation as M

# 1. the index: E4 and P7 weighted by their widths, fill (nan) left out, a lone glitch dropped, a real rise kept
e4 = np.array([1.0, 1.0, 1e4, 1.0, np.nan, 50.0, 60.0, 70.0])
p7 = np.array([0.0, 0.0, 0.0, 0.0, np.nan, 1.0, 1.0, 1.0])
r = M.index(None, e4, p7)
assert abs(r[0] - 3960) < 1e-6
assert np.isnan(r[2]), "a lone glitch over 1e5, 1000x its neighbours, is dropped"
assert np.isnan(r[4]), "no reading in either channel is no reading"
assert abs(r[5] - (50 * 3960 + 46801)) < 1e-6
rise = M.index(None, np.array([1.0, 1e3, 1e3, 1e3]), np.zeros(4))
assert not np.isnan(rise).any(), "a belt crossing (several minutes high) is kept"

# 2. the bytes: 0 = no reading, R <= 1 -> 1, 1e6 and over -> 255, log steps in between
b = M.encode(np.array([np.nan, 0.5, 1.0, 1e3, 1e6, 1e9]))
assert list(b[:3]) == [0, 1, 1] and b[4] == 255 and b[5] == 255
assert b[3] == 1 + round(3 / 6 * 254)

# 3. the page decodes what the builder wrote (the functions from sound.html, run in node)
node = shutil.which("node")
if not node:
    print("node not found: page decoding not checked")
    sys.exit(0)
src = open(os.path.join(HERE, "cassini-os", "src", "sound.html")).read()
body = src[src.index("  const RAD = {"):src.index("  // one click:")]
body = re.sub(r"function radiation\(\) \{.*?\n  \}\n", "", body, flags=re.S)
lg = np.array([np.nan] + [0.0, 1, 2, 3, 4, 5, 5.3, 6] + [np.nan, np.nan, 2.0])
bytes_ = M.encode(10 ** lg)
with tempfile.TemporaryDirectory() as tmp:
    js = os.path.join(tmp, "t.js")
    open(js, "w").write("let calm = false;\n" + body + f"""
RAD.bytes = Uint8Array.from({json.dumps([int(x) for x in bytes_])}); RAD.et0 = 1000; RAD.step = 600; RAD.logMax = 6;
const at = i => radiationAt(1000 + (i + 0.5) * 600);   // a bin's centre
const out = {{ lg: [], rate: [], mid: radiationAt(1000 + 2 * 600), before: radiationAt(0), after: radiationAt(1000 + 13 * 600),
  edge: radiationAt(1000 + 1.1 * 600) }};
for (let i = 0; i < RAD.bytes.length; i++) {{ out.lg.push(at(i)); out.rate.push(clickRate(at(i))); }}
console.log(JSON.stringify(out));
""")
    got = json.loads(subprocess.run([node, js], check=True, capture_output=True, text=True).stdout)
for i, want in enumerate(lg):
    if np.isnan(want):
        assert got["lg"][i] is None, (i, got["lg"][i])
    else:
        assert abs(got["lg"][i] - want) < 6 / 254, (i, got["lg"][i], want)
assert got["before"] is None and got["after"] is None, "outside the readings: silent"
assert got["lg"][9] is None and got["lg"][10] is None, "a gap in the readings is silent"
assert abs(got["mid"] - 0.5) < 0.03, "between two bins: halfway in log"
assert abs(got["edge"] - 0.0) < 0.03, "next to a missing bin: the reading that is there"
assert got["lg"][0] is None and got["rate"][0] == 0, "no reading, no clicks"
assert abs(got["rate"][1] - 0.5) < 0.01, "R ~ 1: a click every two seconds"
assert abs(got["rate"][7] - 40) < 0.5 and abs(got["rate"][8] - 40) < 0.5, "R 2e5 and over: 40 a second"
assert all(a <= b + 1e-9 for a, b in zip(got["rate"][1:9], got["rate"][2:9])), "more radiation, more clicks"
assert got["rate"][9] == 0 and got["rate"][10] == 0, "no reading, no clicks"
print("radiation index, bytes and the page's decoding agree; glitches dropped, gaps silent, 0.5 to 40 clicks/s")
