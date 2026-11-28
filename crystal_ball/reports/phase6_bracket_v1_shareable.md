# NCAA Crystal Ball · Phase 6 shareable aggregate summary

This development study examined whether a team’s tournament placement can add information beyond team strength. The reference comparisons below use the project’s MacFax and v3 team predictors across 16 men’s NCAA tournaments from 2005 through 2021, excluding 2020. Every forecast retains the complete field. Forward validation begins after eight development editions.

| Reference or intrinsic strength model | Leave-one-season-out log loss | Forward log loss |
| --- | ---: | ---: |
| Seed alone | 2.5257 | 2.5968 |
| Stored MacFax adjusted efficiency alone | 2.6423 | 2.8329 |
| Seed and stored MacFax adjusted efficiency | 2.4078 | 2.5199 |
| Existing MacFax reference with seed, efficiency, free-throw percentage, form and rating geometry | 2.0607 | 2.1566 |

The existing MacFax reference had multiclass Brier scores of 0.7448 and 0.8016. It placed the eventual champion first in seven of 16 leave-one-season-out evaluations and two of eight forward evaluations. These measurements describe historical development performance.

Exact advancement probabilities can be computed by weighting each possible matchup by the chance its teams reach that round. In a synthetic four-team bracket, a team with a 75% chance against any opponent and two necessary wins has a 56.25% championship chance. Probabilities across all teams sum to one. This aggregate report includes the synthetic example and team-strength comparisons only. Licensed bracket, ranking and tournament game data and their empirical results remain in the local research release.
