"""Count isolated bright spikes in a picture: pixel above its 3x3 median by > max(K*robust sigma, floor), and a 3x3 local max."""
import numpy as np, cv2
def spikes(img, floor, K=8.0):
    a = np.asarray(img, dtype=np.float32)
    med = cv2.medianBlur(a, 3) if a.dtype == np.float32 and False else None
    # cv2.medianBlur needs uint8/uint16 for ksize 3 on float? float32 ok for ksize 3/5
    med = cv2.medianBlur(a, 3)
    r = a - med
    s = 1.4826*np.median(np.abs(r - np.median(r)))
    thr = max(K*s, floor)
    mx = cv2.dilate(a, np.ones((3, 3), np.uint8))
    hit = (r > thr) & (a >= mx)
    hit[:2, :] = hit[-2:, :] = False; hit[:, :2] = hit[:, -2:] = False
    return int(hit.sum()), float(s), float(thr)
