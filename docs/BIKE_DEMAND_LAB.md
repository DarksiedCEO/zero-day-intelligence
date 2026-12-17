# Public bike-demand retrospective laboratory

This is an alternative real-data proving ground while no licensed sports feed is available. It is **retrospective laboratory work**, not a live forecast, an independently hidden holdout, or certification.

## Source and rights

The vendored `data/public/uci-bike-sharing-dataset.zip` is the [UCI Bike Sharing Dataset](https://archive.ics.uci.edu/dataset/275/bike-sharing-dataset), Hadi Fanaee-T and João Gama, DOI 10.24432/C5W894, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original `Readme.txt` is retained inside the archive. This project uses it for local evaluation, with attribution and a pinned SHA-256 `b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401` (hour.csv SHA-256 `e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f`). No source rows are modified. The UCI page's instance count differs from the archive's 17,379 hourly rows; the code requires the latter.

## Task and leakage boundary

Predict whether the number of rentals in an hour exceeds **109**, the median count in 2011 training rows. Training: all 2011 rows (8,645). Validation: January–June 2012 (4,358). July–December 2012 (4,376) is deliberately unscored. The baseline probabilities use only 2011 labels: one global rate and one weekday/hour rate, each with Laplace smoothing. Weekday and hour can be known before an hour begins. Contemporaneous weather, `casual`, `registered`, and `cnt` must not enter the prediction inputs. Validation labels are opened only for scoring. The public archive contains every outcome, including the unscored portion; no part of it qualifies as an independently secret holdout.

Run from the repository root with `PYTHONPATH=src python tools/run_bike_demand.py`. The command performs no network or provider calls and emits only aggregate validation metrics. The archive hash, schema, row identities, count consistency, chronological order, and split sizes are verified before scoring. Results are builder-side evidence. The next gate is a separate prospective or independently held evaluation, followed by independent AEGIS review. Certification remains **HELD**.
