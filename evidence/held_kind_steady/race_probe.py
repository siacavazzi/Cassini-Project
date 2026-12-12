"""Judge 007RI N_1's held view while another thread swaps SPICE kernels the way the frame server's colour sets do
(color_image._year_kernels under color_image.spice_lock). Prints how often the verdict comes out held."""
import sys, threading, time, io, contextlib
sys.path.insert(0, "web/frames"); sys.path.insert(0, ".")
import obs_mosaic as om, color_image as ci, label_handler as lh
fid, tries = sys.argv[1], int(sys.argv[2])
u = om.unit_of(fid)[0]
stop = False
class L:  # a label of another year, as a colour set's frame would be
    def __init__(s, y): s.info = {"IMAGE_TIME": f"{y}-001T00:00:00"}
def churn():
    y = 0
    while not stop:
        with ci.spice_lock:
            ci._year_kernels(L(2012 + y % 2))
            time.sleep(0.01)
        y += 1
held = []
for k in range(tries):
    if k == tries // 2:
        th = threading.Thread(target=churn, daemon=True); th.start()
    om._ring_helds.clear()
    h = om._ring_held(u)
    held.append(h)
    print("RESULT", "churn" if k >= tries // 2 else "quiet", k, h, flush=True)
stop = True
q, c = held[:tries // 2], held[tries // 2:]
print("RESULT quiet held", sum(map(bool, q)), "/", len(q), " churn held", sum(map(bool, c)), "/", len(c))
