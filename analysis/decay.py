# %% [markdown]
# # How fast do orbits fall?
#
# This repo commits a fresh satellite catalog every day, so its git history is
# also a record of how every orbit has changed since March 2026. This notebook
# reads that history back out and asks three questions: **how often does the ISS
# need a push, how much does altitude matter to drag, and where is Starlink
# going?**
#
# Altitude here is the *mean* altitude implied by each orbit's period. Everything
# comes from `git show`, so run this in a full clone, not a shallow one.

# %%
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

# Same chart chrome and validated palette as coverage.py
SURFACE = "#1a1a19"
INK, INK2, MUTED = "#ffffff", "#c3c2b7", "#898781"
GRID, BASELINE = "#2c2c2a", "#383835"
C_BLUE, C_YELLOW = "#3987e5", "#c98500"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE, "figure.dpi": 110, "savefig.dpi": 165,
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "DejaVu Sans"],
    "text.color": INK2, "axes.labelcolor": INK2,
    "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": BASELINE, "axes.linewidth": 1.0,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlecolor": INK, "axes.titlesize": 13, "axes.titleweight": "bold",
})

# %% [markdown]
# ## Reading the history
#
# One snapshot per day (the last commit of each), keeping each orbit measurement
# once even if several snapshots repeat it.

# %%
def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          check=True).stdout


log = git("log", "--reverse", "--format=%h %as", "--", ":/tles.json")
snapshots = list({day: sha for sha, day in map(str.split, log.splitlines())}.values())


def load(sha):
    return [(t.get("norad") or int(t["line1"][2:7]), t["name"], t["category"],
             t["line1"][18:32], float(t["line2"][52:63]), float("0." + t["line2"][26:33]))
            for t in json.loads(git("show", f"{sha}:tles.json"))["tles"]]


with ThreadPoolExecutor(4) as pool:
    rows = [r for snap in pool.map(load, snapshots) for r in snap]

df = pd.DataFrame(rows, columns=["norad", "name", "category", "epoch", "rev_day", "ecc"])
df["norad"] = df.norad.astype(int)
df = df.drop_duplicates(["norad", "epoch"])
df["t"] = (pd.to_datetime("20" + df.epoch.str[:2], format="%Y")
           + pd.to_timedelta(df.epoch.str[2:].astype(float) - 1, unit="D"))
MU, EARTH_R = 398600.4418, 6378.137
df["alt"] = (MU / (df.rev_day * 2 * np.pi / 86400) ** 2) ** (1 / 3) - EARTH_R
df = df[df.t >= "2026-03-20"].sort_values(["norad", "t"])
print(f"{len(snapshots)} daily snapshots, {len(df):,} orbit measurements, "
      f"{df.norad.nunique():,} satellites, {df.t.min():%Y-%m-%d} to {df.t.max():%Y-%m-%d}")

# %% [markdown]
# ## 1. The ISS: falling, pushed, falling

# %%
iss = df[df.norad == 25544].set_index("t").alt
step = iss.diff()
boosts = step[step > 0.3]
days = iss.index.to_series().diff().dt.total_seconds() / 86400
sink = (step / days)[step < 0].median() * 1000

fig, ax = plt.subplots(figsize=(9.2, 4.8))
ax.plot(iss.index, iss, color=C_BLUE, lw=2)
for t, dz in boosts.items():
    ax.annotate(f"+{dz:.1f} km", (t, iss[t]), xytext=(0, 9),
                textcoords="offset points", ha="center", color=INK2, fontsize=9.5)
ax.set_ylim(iss.min() - 0.5, iss.max() + 1)
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
ax.set_ylabel("Mean altitude (km)")
ax.set_title("The ISS sinks every day until something pushes it back up")
fig.tight_layout()
fig.savefig("../docs/iss_reboosts.png", bbox_inches="tight")
plt.show()

print(f"typical sink rate {sink:.0f} m/day; {len(boosts)} jumps over 0.3 km")
print(boosts.round(2).to_string())
print(f"latest altitude {iss.iloc[-1]:.1f} km on {iss.index[-1]:%Y-%m-%d}; record low {iss.min():.1f} km")

# %% [markdown]
# Each sudden rise is a reboost: a visiting spacecraft or the station itself fires
# its engines. Between them the station loses roughly 40 m a day. The record ends
# at its lowest point, more than three months after the last boost.
#
# ## 2. Drag against altitude
#
# For satellites that appear to be coasting: near-circular orbit, at least 150 days
# of history, never a rise of more than 150 m between measurements, and a loss of at
# least 0.3 m a day (anything flatter is holding its altitude). Starlink is excluded
# because it manoeuvres constantly. Satellites lowered on purpose can still
# slip through, so read the median line, not individual dots.

# %%
g = df.groupby("norad")
span = (g.t.max() - g.t.min()).dt.days
coasting = ((span >= 150) & (g.ecc.median() < 0.01)
            & (g.alt.apply(lambda a: a.diff().max()) <= 0.15)
            & (g.category.last() != "Starlink"))
c = df[df.norad.map(coasting)].copy()
c["d"] = (c.t - df.t.min()).dt.total_seconds() / 86400
c["dc"] = c.d - c.groupby("norad").d.transform("mean")
c["num"], c["den"] = c.dc * c.alt, c.dc ** 2
k = c.groupby("norad")
drag = pd.DataFrame({"alt": k.alt.first(), "loss": -k.num.sum() / k.den.sum() * 1000})
drag = drag[drag.alt.between(350, 700) & (drag.loss >= 0.3)]
bands = drag.groupby(pd.cut(drag.alt, np.arange(350, 701, 50))).loss.agg(["median", "count"])

fig, ax = plt.subplots(figsize=(9.2, 5.2))
ax.scatter(drag.alt, drag.loss, s=14, color=C_BLUE, alpha=0.45, lw=0,
           label="One satellite")
mid = [b.mid for b in bands.index]
ax.plot(mid, bands["median"], color=C_YELLOW, lw=2, marker="o", ms=8,
        mec=SURFACE, mew=2, label="Median per 50 km")
for x, y in zip(mid, bands["median"]):
    ax.annotate(f"{y:,.0f} m" if y >= 10 else f"{y:.1f} m", (x, y), xytext=(9, 7),
                textcoords="offset points", color=INK, fontsize=9.5, weight="bold")
ax.set_yscale("log")
ax.yaxis.set_major_formatter(lambda v, _: f"{v:g}")
ax.set_xlabel("Altitude at start of record (km)")
ax.set_ylabel("Altitude lost per day (m, log scale)")
ax.set_title("A little more altitude buys a lot less drag")
ax.legend(frameon=False, labelcolor=INK2)
fig.tight_layout()
fig.savefig("../docs/drag_by_altitude.png", bbox_inches="tight")
plt.show()
bands.round(1)

# %% [markdown]
# Going from about 375 km to 475 km cuts the daily loss by roughly a factor of ten.
# That is why low satellites need regular boosts and ones above 600 km can coast
# for years.
#
# ## 3. Where Starlink is going
#
# The share of tracked Starlink satellites at each altitude, week by week.
#
# One gap: until January 2027 this catalog left out satellites numbered 100000 and
# up, so Starlinks launched after mid-July 2026 are missing from this history.

# %%
sl = df[df.category == "Starlink"].copy()
sl["week"] = sl.t.dt.to_period("W").dt.start_time
weekly = sl.groupby(["week", "norad"]).alt.median().reset_index()
n_week = weekly.groupby("week").size()
weekly = weekly[weekly.week.map(n_week) > 5000]
edges = np.arange(250, 601, 10)
weeks = sorted(weekly.week.unique())
share = np.array([np.histogram(weekly.alt[weekly.week == w], edges)[0]
                  / n_week[w] * 100 for w in weeks])

fig, ax = plt.subplots(figsize=(9.2, 5.0))
cmap = LinearSegmentedColormap.from_list("blue", [SURFACE, C_BLUE, "#d6e6fb"])
x = list(weeks) + [weeks[-1] + pd.Timedelta(days=7)]
m = ax.pcolormesh(x, edges, share.T, cmap=cmap, vmin=0)
ax.grid(False)
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
ax.set_ylabel("Mean altitude (km)")
ax.set_title("Starlink has nearly emptied its orbits above 500 km")
cb = fig.colorbar(m, ax=ax, pad=0.02)
cb.set_label("% of Starlink satellites, per 10 km", color=INK2)
cb.outline.set_visible(False)
fig.tight_layout()
fig.savefig("../docs/starlink_altitudes.png", bbox_inches="tight")
plt.show()

summary = weekly.groupby("week").alt.agg(
    satellites="size", median="median",
    above_500=lambda a: (a > 500).mean() * 100, below_350=lambda a: (a < 350).mean() * 100)
print(summary.iloc[[0, 4, 8, 12, 16, 20, 24, 28, 32, -1]].round(1).to_string())
last = sl.groupby("norad").agg(t=("t", "max"), alt=("alt", "last"))
gone = last[last.t < df.t.max() - pd.Timedelta(days=14)]
print(f"{len(gone)} Starlinks left the catalog; {(gone.alt < 300).sum()} were last seen below 300 km")

# %% [markdown]
# In March more than a quarter of tracked Starlinks flew above 500 km. By the end
# of December almost none did: they moved down to about 465 km. Nearly every
# Starlink that left the catalog was last seen below 300 km, consistent with
# re-entry.
