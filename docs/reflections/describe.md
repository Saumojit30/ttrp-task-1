# Reflection — `make describe` (Dataset Description & Bootstrap Analysis)

## 1. What I built

- **`src/describe.py`** (run by `make describe`):
  - Reconciles monthly `orders`, `customers`, and `total_value` between `data/processed/orders.parquet` (+ `customer_month.parquet` `orders_1m`) and `data/raw/orders.csv` + `data/raw/order_items.csv`, stopping with `BadInput` and naming the month on any mismatch.
  - Computes monthly `median`, `q25`, `q75`, and `iqr` of fulfilled order value separately for **new** customers (first fulfilled order in that month) and **returning** customers (had an earlier fulfilled order).
  - Estimates a 95% **customer-cluster bootstrap** confidence interval (`seed=42`, `2,000` resamples) for the whole-year difference in median order value (`returning - new`).
  - Writes **`reports/describe.json`** and **`reports/describe.md`**.
- **`tests/test_describe.py`**: Covers AC1 (reconciliation + mismatch error), AC2 (new vs. returning median and IQR), AC3 (reproducible customer-cluster bootstrap), and AC4 (report outputs without causal claims).

## 2. Why customer-level bootstrap instead of order-level bootstrap

Orders placed by the same customer are not independent. Resampling individual orders would understate uncertainty by treating repeat orders from one customer as separate independent observations. Resampling `customer_id`s with replacement keeps all of each customer's orders together and gives a realistic 95% interval (`[-1,290.00, 2,010.25]` INR around the `420.00` INR observed difference).

## 3. Interpretation & non-causal scope

The 95% interval includes `0`, so the data is consistent with little or no difference in typical order value between new and returning customers. All findings in `reports/describe.md` describe observed historical patterns only and do not make causal claims.
