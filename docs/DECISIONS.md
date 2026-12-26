# Decisions

Newest first. Each says what was decided and why.

## 2026-12-22

- **Score a gear by how smoothly its harmonics fade, not only by how loud they are.** The first scorer read 60 teeth as 30 with 86% confidence, because uneven teeth leave faint lines half way between the real ones. Random tooth counts had hidden this: they rarely share a factor. The benchmark now makes half its trains from round ratios such as 3:1.
- **Judge a line against others of its kind.** Every whole multiple of a shaft's speed carries some sound whatever the tooth counts are. Treating those lines as evidence made the first version pick a wrong two-stage train with 89% confidence.
- **Two scores, always.** Scaling every tooth count on a hidden shaft changes nothing that can be seen or heard, so most two-stage answers are a tie. We report "true mechanism in the top group" and "tooth counts exactly right" separately.
- **The whole order spectrum goes to inference, not a list of peaks.** A missing tone is evidence, and faint sidebands may be the only sign of a hidden shaft's speed.
- **Search and probabilities are separate stages.** `candidates` lists what is possible and `weigh` says how likely each one is, so two sessions can work on them and each can be tested alone.
- **Classical video tracking.** Unwrap each part into a strip and slide it against a reference. Published neural trackers are GPU-first and coarser. Comparing colour and not brightness ignores shadows, and refining each part's centre cut the crank's error from about 2° to 0.2°.
- **Search in numpy, no Rust for now.** On 11 million candidates Rust was up to twice as fast in the same run, and both finish within about a second.
- **The simple gear constraint stays soft.** Stiffer settings are 5 to 80 times more accurate but blew up on 7 or 8 of 24 random trains. Job 08 has the table.
- **MuJoCo runs in the browser** through its official package, so the twin in the viewer is the twin we export and not an animation of it.
- **Every stage keeps its simple version** in `src/replicore/simple/`, as the baseline that has to be beaten.
