# Load only the open camera in movies

Cloud rig (real `frame_server.py` + `export.py` over `Image_index.csv`, synthetic pictures; `/mnt/project-files/movie-ui/rig`),
2005-07-07 00:00–12:00 (55 NAC + 33 WAC catalog frames), Narrow-angle Camera window closed, then drag + Edit.
`node flow.cjs PORT OUT LABEL` records it.

| | plan.json requests while highlighting | Movie Editor plan | Movie Editor strip |
|---|---|---|---|
| before | 24 × `cams=NW` | `cams=NW` (NAC 24 + WAC 11 listed) | NAC and WAC tabs |
| after | 24 × `cams=W` | `cams=W` (WAC 11 listed) | WAC tab + "NAC off · Load NAC too" |
| after, Load NAC too | | `cams=NW` | NAC and WAC tabs, as before |
