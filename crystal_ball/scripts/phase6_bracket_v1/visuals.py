"""Local aggregate visualizations and outcome-blind case selections."""
import io

import numpy as np
import pandas as pd

from phase6 import KEY, OUT, P5_PREDICTORS, PRIVATE, STAGES, output, publish, read
from bracket import graph_data
from inventory import CASE_YEARS
from pairwise import NO_CONTEST

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter


def save(fig,name):
    image=io.BytesIO()
    fig.savefig(image,format="png",dpi=165,bbox_inches="tight",facecolor="white")
    publish(OUT/"figures"/name,image.getvalue())
    plt.close(fig)


def delta_plot():
    chosen={
        "CB-01_det_em":"CB-01 + deterministic opponent quality",
        "CB-01_weighted_em":"CB-01 + fixed weighted path",
        "CB-01_crossfit_em":"CB-01 + cross-fitted title chance",
        "CB-01_blend_em_25":"CB-01 + 25% direct efficiency",
        "CB-05_crossfit_em":"MacFax reference + title chance",
        "CB-07_crossfit_strict":"Strict reference + title chance",
        "nested_academic_conservative":"Academic conservative selection",
        "nested_macfax_strength_conservative":"MacFax strength conservative selection",
        "nested_strict_conservative":"Strict conservative selection",
    }
    z=read(OUT/"championship_leaderboard.csv")
    fig,ax=plt.subplots(figsize=(9.4,5.6),layout="constrained")
    for i,(mode,color) in enumerate((("loso","#266e93"),("forward","#b85037"))):
        r=z[z.validation.eq(mode)].set_index("model").loc[list(chosen)]
        mean=r.mean_log_loss_delta.to_numpy()
        bars=np.stack([mean-r.delta_lo.to_numpy(),r.delta_hi.to_numpy()-mean]).clip(0)
        ax.errorbar(mean,np.arange(len(r))+(i-.5)*.23,xerr=bars,fmt="o",capsize=3,color=color,
                    label="Leave one season out" if mode=="loso" else "Forward")
    ax.axvline(0,color="#444b55",lw=1,ls="--")
    ax.set_yticks(np.arange(len(chosen)),list(chosen.values()))
    ax.invert_yaxis()
    ax.set(xlabel="Paired change in championship log loss, nats",
           title="Path additions and nested selection versus matched references")
    ax.legend(loc="best")
    ax.spines[["right","top"]].set_visible(False)
    save(fig,"championship_paired_deltas.png")


def advancement_plot():
    z=read(OUT/"round_advancement_leaderboard.csv")
    z=z[z.window.eq("full") & z.validation.eq("loso")]
    fig,ax=plt.subplots(figsize=(9.1,4.6),layout="constrained")
    panels=(("seed","fixed","Seed","#716394"),("em","learned","Stored efficiency","#287895"),
            ("strict","learned","Strict efficiency","#bc6240"),("rank","learned","Balanced ranking","#4e8554"))
    for strength,arm,label,color in panels:
        d=z[z.strength.eq(strength)&z.arm.eq(arm)].set_index("stage").loc[list(STAGES)]
        ax.plot(np.arange(len(d)),d.brier,marker="o",label=label,color=color)
    ax.set_xticks(range(len(STAGES)),("Round of 64","Round of 32","Sweet 16","Elite 8","Final Four","Final","Title"),rotation=12)
    ax.set_ylabel("Mean entrant Brier score")
    ax.set_title("Advancement probabilities from exact bracket propagation",loc="left")
    ax.legend()
    ax.spines[["right","top"]].set_visible(False)
    save(fig,"round_advancement_brier.png")


def calibration_plot():
    z=read(OUT/"pairwise_calibration.csv")
    fig,axes=plt.subplots(1,2,figsize=(9.8,4.8),sharex=True,sharey=True,layout="constrained")
    cases=(("seed","fixed","Seed","#716394"),("em","learned","Stored efficiency","#287895"),
           ("strict","learned","Strict efficiency","#bc6240"),("rank","learned","Balanced ranking","#4e8554"))
    for ax,mode in zip(axes,("loso","forward"),strict=True):
        ax.plot([.5,1],[.5,1],color="#555b60",lw=1,ls="--")
        for k,arm,label,color in cases:
            q=z[z["mode"].eq(mode)&z.strength.eq(k)&z.arm.eq(arm)].sort_values("predicted")
            ax.plot(q.predicted,q.observed,"-o",color=color,label=label,ms=4)
        ax.set_title("Leave one season out" if mode=="loso" else "Forward")
        ax.set_xlabel("Mean predicted favorite win rate")
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_xlim(.49,1.01)
        ax.set_ylim(.44,1.01)
        ax.spines[["right","top"]].set_visible(False)
    axes[0].set_ylabel("Observed favorite win rate")
    axes[1].legend(loc="lower right")
    save(fig,"pairwise_calibration.png")


def cases():
    graphs=graph_data()
    x=read(PRIVATE/"fixed_path_predictors.csv")
    core=read(P5_PREDICTORS,KEY+["tournament_seed","adj_em","snapC_adj_em"])
    feature=x.merge(core,on=KEY,validate="one_to_one")
    p=read(PRIVATE/"case_oof_probabilities.csv")
    wide=p[p.validation.eq("loso")].pivot(index=KEY,columns="model",values="probability").reset_index()
    feature=feature.merge(wide,on=KEY,how="left",validate="one_to_one")
    rows=[]
    for y in CASE_YEARS:
        team=graphs[y][1][KEY+["kaggle_seed","region","play_in_slot","field_status"]]
        query=feature[feature.season.eq(y)].merge(team,on=KEY,validate="one_to_one").sort_values("team_id")
        chosen=[(query.cf_em_log_advantage.idxmax(),"largest_theoretical_same_seed_advantage"),
                (query.cf_em_log_advantage.idxmin(),"largest_theoretical_same_seed_disadvantage")]
        if y==NO_CONTEST[0]:
            for t,label in zip(NO_CONTEST[1:],("administrative_advance_Oregon","administrative_withdrawal_VCU"),strict=True):
                chosen.append((query.index[query.team_id.eq(int(t))].item(),label))
        for i,why in chosen:
            names=[*KEY,"kaggle_seed","region","play_in_slot","field_status","tournament_seed","adj_em","snapC_adj_em",
                   "cf_em_actual_champ","cf_em_mean_champ","cf_em_log_advantage","cf_em_options","d_em_r64_game_mean",
                   "d_em_region_top4","p_em_r64","p_em_r32","p_em_f4","CB-01","direct_learned_em"]
            rows.append(dict(selection=why,**query.loc[i,names].to_dict()))
    result=pd.DataFrame(rows)
    output(PRIVATE/"historical_case_paths.csv",result)


if __name__=="__main__":
    plt.rcParams.update({"font.size":10,"text.color":"#24323c"})
    delta_plot()
    advancement_plot()
    calibration_plot()
    cases()
