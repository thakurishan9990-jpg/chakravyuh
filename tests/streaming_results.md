# Detection latency - mule chains

Stream of 6,345 transactions over 14.0 days, replayed at 20 checkpoints. Windowed replay: at each checkpoint the full feature matrix is rebuilt from all transactions seen so far and scored with the same path as batch detection.

| chain_id   |   accounts | caught   |   elapsed_days |   transactions_seen |   cash_out_prevented_pct |   victims_after_detection_pct |   members_caught_by_end | first_reason_codes                                                                                                                           |
|:-----------|-----------:|:---------|---------------:|--------------------:|-------------------------:|------------------------------:|------------------------:|:---------------------------------------------------------------------------------------------------------------------------------------------|
| M1         |          4 | True     |           5.21 |                2598 |                     53.8 |                          60   |                       4 | ['RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'CHAIN_DEPTH_4', 'CROSS_BANK_CHAIN_DEPTH_4', 'PASSTHROUGH_RATIO']                             |
| M2         |          7 | True     |           4.56 |                2285 |                     74.8 |                          78.9 |                       7 | ['RAPID_NEW_COUNTERPARTIES', 'RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'FAN_IN_FAN_OUT_SPIKE', 'PASSTHROUGH_RATIO']                      |
| M3         |          5 | True     |           1.2  |                 724 |                     80   |                          78.9 |                       5 | ['SAME_DAY_TURNOVER', 'RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'FAN_IN_FAN_OUT_SPIKE', 'PASSTHROUGH_RATIO']                             |
| M4         |          6 | True     |           3.1  |                1661 |                     59.7 |                          54.5 |                       6 | ['RAPID_NEW_COUNTERPARTIES', 'RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'FAN_IN_FAN_OUT_SPIKE', 'PASSTHROUGH_RATIO']                      |
| M5         |          6 | True     |           1.2  |                 724 |                     69   |                          73.7 |                       6 | ['RAPID_NEW_COUNTERPARTIES', 'RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'FAN_IN_FAN_OUT_SPIKE', 'PASSTHROUGH_RATIO']                      |
| M6         |          8 | True     |           0.62 |                 412 |                     98.2 |                          53.8 |                       7 | ['RAPID_NEW_COUNTERPARTIES', 'SAME_DAY_TURNOVER', 'RAPID_PASSTHROUGH', 'LOW_BALANCE_RETENTION', 'FAN_IN_FAN_OUT_SPIKE', 'PASSTHROUGH_RATIO'] |

## Timeline

|   checkpoint |   elapsed_days |   yes |   maybe |   tracked_caught_yes |   false_positive_yes |   legit_hubs_flagged |
|-------------:|---------------:|------:|--------:|---------------------:|---------------------:|---------------------:|
|            1 |           0.62 |     1 |       2 |                    1 |                    0 |                    0 |
|            2 |           1.2  |     6 |      17 |                    6 |                    0 |                    0 |
|            3 |           1.54 |     9 |      12 |                    9 |                    0 |                    0 |
|            4 |           2.4  |    10 |      12 |                   10 |                    0 |                    0 |
|            5 |           3.1  |     7 |      22 |                    7 |                    0 |                    0 |
|            6 |           3.86 |     7 |      24 |                    7 |                    0 |                    0 |
|            7 |           4.56 |    13 |      21 |                   13 |                    0 |                    0 |
|            8 |           5.21 |    30 |       9 |                   30 |                    0 |                    0 |
|            9 |           5.94 |    30 |       8 |                   30 |                    0 |                    0 |
|           10 |           6.68 |    31 |       7 |                   31 |                    0 |                    0 |
|           11 |           7.37 |    35 |       4 |                   35 |                    0 |                    0 |
|           12 |           8.08 |    35 |       4 |                   35 |                    0 |                    0 |
|           13 |           8.79 |    35 |       4 |                   35 |                    0 |                    0 |
|           14 |           9.57 |    35 |       4 |                   35 |                    0 |                    0 |
|           15 |          10.23 |    34 |       5 |                   34 |                    0 |                    0 |
|           16 |          10.96 |    34 |       6 |                   34 |                    0 |                    0 |
|           17 |          11.72 |    35 |       6 |                   35 |                    0 |                    0 |
|           18 |          12.53 |    33 |       7 |                   33 |                    0 |                    0 |
|           19 |          13.21 |    33 |       7 |                   33 |                    0 |                    0 |
|           20 |          13.99 |    35 |       5 |                   35 |                    0 |                    0 |

- **cash_out_prevented_pct** - share of the chain's eventual cash withdrawals that had not happened yet when it was first flagged YES: the money a freeze could still stop.
