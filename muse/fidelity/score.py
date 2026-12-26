import json, math, sys
reference = json.load(open("llama.json"))
runs = {name: json.load(open(f"{name}.json")) for name in sys.argv[1:]}
for start, ref in reference.items():
    keep = [i for i in range(len(ref)) if all(run[start][i] for run in runs.values())]
    for name, run in runs.items():
        rows = run[start]
        agree = sum(max(rows[i], key=rows[i].get) == ref[i][0][2] for i in keep) / len(keep)
        gaps = sorted(abs(rows[i].get(ref[i][0][2], -12) - ref[i][0][1]) for i in keep)
        kl = sum(math.exp(l) * (l - rows[i].get(t, -12)) for i in keep for _, l, t in ref[i][:5]) / len(keep)
        print(f"{start:>6} {name:8} n={len(keep)} top1={agree:.3f} median_dlogp={gaps[len(keep) // 2]:.3f} p90={gaps[int(len(keep) * .9)]:.3f} kl5={kl:.3f}")
