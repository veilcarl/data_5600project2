# NCAA Crystal Ball · Phase 5F aggregate results

The MacFax-only development study tested whether basketball box production and roster construction improved championship forecasts over an existing seed-and-game-statistics model. It used 16 men's NCAA tournaments from 2005 through 2021, excluding 2020. Each prediction assigned probabilities to the full field. The evaluation used season-level leave-one-out and chronological expanding-window folds. Only development folds contributed to these results.

| MacFax-only comparison | Leave-one-season-out loss | Forward loss |
| --- | ---: | ---: |
| Existing fixed model with seed, team statistics and form | 2.0607 | 2.1566 |
| Fixed addition of rotation and supporting-cast production | 2.1004 | 2.1626 |
| Nested selection, minimum inner loss | 2.1341 | 2.3750 |
| Nested selection, conservative inner loss | 2.0423 | 2.2806 |

The fixed reference had Brier scores of 0.7448 in leave-one-season-out validation and 0.8016 in forward validation. It placed the eventual champion first in 7 of 16 leave-one-season-out tournaments and 2 of 8 forward tournaments. The conservative MacFax-only selector marginally lowered leave-one-season-out loss and raised chronological loss. The box-production addition did not improve aggregate log loss in either comparison.

These are internal development results from a small collection of tournaments, using training-fold imputation and a predeclared ridge grid. The report contains aggregate scores only. It includes no team-level records or results from models using third-party polls, ranking systems, or the Kaggle competition files.
