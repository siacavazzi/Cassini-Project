# Movie colour sets whose bodies moved between filters

Sam 2026-12-07, Dione with Tethys passing (2010-12-06 07:03, ISS_141DI_MUTUALEVE002 NAC pass 0): in movie mode the moons "turn yellow a little bit" with "weird artifacting", which colour mode does not show.

Each sheet: main | this branch | colour mode's own picture of the same set (8981, the v174 cache). Frames from the image bench's results (main 5566d8b5, branch dea66804).

- transit141-dione-movie.jpg: frames 30-34. Main: pink with green streaks (frames 30-31), cream/yellow (32-34). Fix: one colour, R/B on Dione 1.08 (colour mode 1.07; main 1.22 and 1.10).
- mutual158-titan-movie.jpg, photom028-mimas-movie.jpg, wind138-saturn-movie.jpg: the other targets. Saturn 138SA WIND2HR001: Enceladus crosses Saturn 70-130 px between filters, and colour mode cannot register those sets (it shows them grey); the movie takes the hue of the nearest set it can register, so Saturn keeps its colour without main's blue and orange blotches. Mimas 028MI: neutral, as colour mode (Saturn behind it no longer sets the hue).
- m-janus10-pass.jpg: main flashes Janus red and green frame to frame; the fix is neutral.
- bench-1e200cae/: the bench of the commit before the last two (NEEDS EYES, 0 unexplained). The final bench (merged with main 1dba1b82) is added when it finishes.
