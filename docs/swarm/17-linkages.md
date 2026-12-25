# 17 Linkages

Crank-sliders and four-bars, where the ratio changes through the turn. The kickoff wants one real object with a closed linkage.

**Your files:** `benchmarks/linkages.py`, `tests/test_linkages.py`. Jobs 15 to 17 run one at a time, after the stages are finished, so you may also edit any stage package, for linkages only.

**Read:** the design in [notes/15-to-17.md](notes/15-to-17.md) first, with the lead's decisions at the top. Then the results pages of jobs 03, 05 and 08. Run `python benchmarks/limits.py`.

**What makes them hard**
- Only proportions can be seen, never size, unless something in the picture has a known length.
- The input's angle when the clip starts is unknown, and so is the output's zero. Both have to be fitted along with the lengths.
- A long rod looks like a perfect sine wave. From noise alone, with 300 frames, 0.5 px of error and a crank 40 px long, a rod 2 cranks long is known to 0.7%, one 5 cranks long to 2.0%, and one 8 cranks long to 3.2% (our calculation). Tilt will make it worse.
- For a four-bar tracked to 0.3°, the worst length is known to 1.6% in a typical case and 6.3% at p90 (our calculation).
- Several shapes can give nearly the same motion, and some linkages can be put together two ways.
- Gears hidden in front of the linkage show up as how many crank turns it takes for the output to repeat. By our calculation 36% of gear ratios don't repeat within 12 turns, so fit the ratio and don't wait for a repeat.

**Build**
- Tracking for a part that slides, with its direction found and not assumed.
- A fit over whole turns that starts from many points, and keeps every shape that explains the clip and not just the best one.
- Lengths as proportions with error bars, in both the posterior and `twin.json`.
- Twins that close their loop, start in the right position and don't lock at the dead points.

**Ask the lead for** a check in `measure.py` that accepts a sliding output. Today it says the output is missing.

**Done when,** on 100 new synthetic linkages, half of each kind and half with a hidden gear pair in front
- The kind of linkage and the gear ratio (score the ratio on its own too, because `clip.json` says whether the output slides) are in the top group at least 95% of the time, and claims near 90% are right 85 to 95% of the time.
- True lengths fall inside the 90% error bars 85 to 95% of the time, and you report how wide the bars are next to the limits above.
- The twin's output stays within 1° or 1% of the stroke on a clip it wasn't fitted on.
- The main benchmark's scores haven't dropped.
