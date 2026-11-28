"""Render the private Phase 5F aggregate figures."""
import io
import os

from settings import LEAD, OUT, RAW, read, publish

cache = RAW / "mpl_cache"
cache.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(cache)

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np


def save(fig, name):
    data = io.BytesIO()
    fig.savefig(data, format="png", dpi=175, bbox_inches="tight", facecolor="white")
    publish(OUT/"figures"/name, data.getvalue())
    plt.close(fig)


def intervals(rows, labels, header, caption, name):
    fig, ax = plt.subplots(figsize=(9, max(4.3, .42*len(labels)+2.2)), layout="constrained")
    colors = {"loso":"#286b8e", "forward":"#bd5237"}
    for mode, shift in (("loso",-.12), ("forward",.12)):
        sub = rows[rows.validation.eq(mode)].set_index("model").loc[list(labels)]
        avg = sub.mean_log_loss_delta.to_numpy()
        bars = np.vstack([avg-sub.delta_lo.to_numpy(), sub.delta_hi.to_numpy()-avg]).clip(0)
        ax.errorbar(avg,np.arange(len(labels))+shift,xerr=bars,fmt="o",ms=5,capsize=3,
                    color=colors[mode],label="LOSO" if mode=="loso" else "Forward")
    ax.set_yticks(np.arange(len(labels)), list(labels.values()))
    ax.invert_yaxis()
    ax.axvline(0,color="#59626b",lw=1,ls="--")
    ax.set_xlabel(caption)
    ax.set_title(header,loc="left",fontweight="bold")
    ax.legend(loc="upper right")
    ax.spines[["top","right"]].set_visible(False)
    save(fig,name)


def main():
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"text.color":"#24323c"})
    names = dict(coach_program_year="Coaching program tenure",coach_prev_wins="Exact prior NCAA coaching wins",
                 conf_first_lost="Verified conference opener",pq_rotation="PQ200 rotation quality",
                 pq_return="Returning production share",pq_bench="True nonstarter production",
                 massey_bal_median="Balanced ranking median",massey_av_median="Available-system ranking median",
                 pre_rank="Independent preseason AP",ap_poll_week6="Independent Week 6 AP",
                 kill_margin_per_100_possessions_g90="Kill Shot margin, 90% gates")
    pred=read(RAW/"development_predictors.csv",["season",*names])
    by_year=pred.drop(columns="season").notna().groupby(pred.season).mean()
    fig,ax=plt.subplots(figsize=(12.2,5.9),layout="constrained")
    cmap=ax.imshow(by_year.T,aspect="auto",vmin=0,vmax=1,cmap="cividis")
    ax.set_xticks(range(len(by_year)), by_year.index, rotation=45,ha="right")
    ax.set_yticks(range(len(names)), list(names.values()))
    ax.set_title("Observed or verified entrant coverage",loc="left",fontweight="bold")
    cb=fig.colorbar(cmap,ax=ax,format=PercentFormatter(1),shrink=.82)
    cb.set_label("Share of full tournament field")
    save(fig,"entrant_coverage.png")
    labels=dict(zip("ABCDEFGHIJK",("Coaching experience","Prior NCAA coaching success","Conference tournaments",
        "Player production","Star, cast and depth","Returning and transfer value","Nonstarter production",
        "Balanced ranking level","Available-system ranking level","Ranking disagreement and trajectory","Independent AP additions"),strict=True))
    fixed=read(OUT/"fixed_leaderboard.csv")
    intervals(fixed,{f"{LEAD}__group_{k}":v for k,v in labels.items()},
              "Grouped additions to the Phase 5E reference",
              "Paired log-loss change in nats, 95% season bootstrap interval","grouped_feature_differences.png")
    names={f"snap_{lane}_{key}":f"{label} · {pair}" for lane,pair in (("B","A to B"),("C","B to C"))
           for key,label in (("core","Core"),("trap","Trapezoid"),("recent","Recent form"),("geometry","Geometry"))}
    intervals(read(OUT/"snapshot_comparison.csv"),names,"Cutoff and rating methodology comparisons",
              "Paired log-loss change in the later snapshot, nats","snapshot_pairing.png")


if __name__=="__main__":
    main()
