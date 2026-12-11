# Forecast accuracy

How the accuracy of the seven-day completion forecast is evaluated, and
what the evaluation can and cannot tell us.

**Measured results are not in this file.** The evaluation writes them to
[results/forecast-accuracy.md](results/forecast-accuracy.md) when it is
run. If that file does not exist, the evaluation has not been run yet, and
no claim about the forecast's accuracy should be made.

## The question

On days the forecast has not seen, how far are its predictions from what
actually happened? And is that better than the simplest reasonable
alternative, predicting the recent average for every day?

## Methods compared

| Method | Prediction for each of the next 7 days |
| --- | --- |
| **Weekday average** (ours) | Mean completions on that weekday over the last 8 weeks. This is the production function, `forecast_from_daily_counts`, called directly. |
| **7-day moving average** (the baseline) | Mean of the last 7 days, the same value for all 7 days |
| **56-day moving average** (a control) | Mean of the last 56 days, the same value for all 7 days |

The control was added because the weekday average differs from the
baseline in two ways at once: it looks at eight weeks instead of one, and
it treats each weekday separately. The 56-day average has the long window
without the weekday split, so comparing all three separates the two
effects.

No method has parameters fitted to the data. The window lengths are the
fixed constants already in the production code.

## Data

Synthetic users from `backend/benchmarks/dataset.py` (seed `20261207`):
125 users with one year of history each, in five groups of 25.

| Group | Behaviour | Why it is included |
| --- | --- | --- |
| `office_week` | Strong weekly pattern, quiet weekends | The case the forecast is designed for |
| `mild_week` | Mild weekly pattern | A weaker version of it |
| `steady` | No weekly pattern at all | Splitting by weekday cannot help here, only add noise |
| `growing` | Weekly pattern, activity doubling over the year | A trend, which the forecast does not model |
| `sparse` | Weekly pattern, under one task a day | Mostly zero days |

Within a group, users range from 1 to 8 tasks a day (0.15 to 0.8 for
`sparse`). Each user's series is their completions per local calendar day
(America/Toronto).

## Chronological holdout

```
day 1 ............................ day 275 | day 276 ............ day 365
            earlier history                 |        holdout (90 days)
```

- The **last 90 days** of every series are the holdout. The split is by
  time, never random: a random split would let a method "predict" a day
  using the days after it.
- **Rolling origin.** Each day in turn is treated as "today". The method
  receives the days *before* today and predicts the next seven. This is
  exactly the live situation: today is unfinished, so it is neither used
  nor predicted.
- A forecast is scored only if **all seven** of its target days are in the
  holdout. That gives 84 forecasts per user, 588 scored predictions per
  user and method, and 73,500 per method in total.
- Days before the holdout are used only as history. Holdout days that are
  already in the past at forecast time are also history, as they would be
  in real use.

### No leakage

- A method is a function of `(dates before today, counts before today,
  today)`. The evaluation passes it slices that end the day before
  "today"; the target days are not in what it receives.
- Nothing is tuned on the holdout: there are no fitted parameters, and the
  constants were fixed before this evaluation existed.
- A unit test rewrites a series from a given day onwards and checks that
  every forecast made on or before that day is unchanged.
- One caveat is listed under limitations: the forecast method and the data
  generator were written by the same author.

## Error measure

**Mean absolute error (MAE):** the mean of |predicted − actual| over all
scored predictions, in tasks per day. An MAE of 1.5 means predictions were
off by one and a half tasks a day on average. Lower is better.

MAE was chosen over percentage errors because many days have zero
completions, where a percentage error is undefined.

**Zero-completion days are included** as ordinary observations, both in
the history the methods see and in the days they are scored on. The report
also shows MAE separately for zero days and non-zero days.

Reported: MAE overall, per group, per days-ahead (1 to 7), for zero and
non-zero days, and the number of users for whom the weekday average had
the lower MAE.

## Running it

From the project root, in PowerShell. Takes a few seconds and needs no
database.

```powershell
docker compose --env-file .env.test -f compose.bench.yaml run --rm --build accuracy
```

Results appear on screen and in `docs\results\forecast-accuracy.md` and
`.json`. The same seed gives the same numbers on every run. Options
(`--seed`, `--users-per-group`, `--holdout-days`) go after
`accuracy python -m benchmarks.forecast_accuracy`.

## Limitations

- **The data is synthetic, and that is the main limitation.** The
  generator builds a weekday pattern into most users, and a forecast that
  averages by weekday is suited to exactly that. A good result here shows
  the method works when its assumption holds, and the `steady` and
  `growing` groups show what happens when it does not. It does not show
  how the method performs on real people's task histories. Real usage has
  holidays, illness, deadlines and changes of habit that the generator
  does not.
- **The group mix is a choice.** The overall MAE is an average over five
  equally sized groups. A different mix would give a different overall
  number, so the per-group figures matter more than the total.
- **Same author.** The generator and the forecast were written by the same
  person, who knew what the forecast assumes. The non-weekly groups are
  there to counter this, but it is not independent validation.
- **No statistical test.** Forecasts from neighbouring days overlap and
  share most of their history, so the 73,500 predictions are far from
  independent. No confidence interval or significance level is reported,
  and small differences between methods should not be read as real.
- **MAE is in absolute tasks,** so busy users dominate the overall figure
  and the `sparse` group contributes little to it.
- **One error measure.** MAE says nothing about whether a method is biased
  high or low, or about occasional large misses.
- **Only long-standing users.** Every evaluated forecast has the full
  eight weeks of history. The fallback for users with under two weeks of
  history is not evaluated.
- **The API still reports no accuracy figure.** These are properties of a
  method on a dataset, not a confidence level for any individual forecast.
