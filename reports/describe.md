# Dataset Description

## 1. Monthly Reconciliation

All 12 complete months in `coverage.json` matched the raw CSVs (`orders.csv` and `order_items.csv`) on order count and total value.

| Month | Orders (Dataset / Raw) | Customers (Dataset / Raw) | Total Value INR (Dataset / Raw) |
| --- | ---: | ---: | ---: |
| 2025-01 | 105 / 105 | 82 / 82 | 1,279,455 / 1,279,455 |
| 2025-02 | 149 / 149 | 102 / 102 | 1,570,930 / 1,570,930 |
| 2025-03 | 163 / 163 | 114 / 114 | 1,813,635 / 1,813,635 |
| 2025-04 | 175 / 175 | 121 / 121 | 2,211,960 / 2,211,960 |
| 2025-05 | 182 / 182 | 122 / 122 | 2,006,885 / 2,006,885 |
| 2025-06 | 195 / 195 | 129 / 129 | 2,091,005 / 2,091,005 |
| 2025-07 | 217 / 217 | 147 / 147 | 2,437,270 / 2,437,270 |
| 2025-08 | 247 / 247 | 158 / 158 | 2,983,760 / 2,983,760 |
| 2025-09 | 246 / 246 | 165 / 165 | 3,085,965 / 3,085,965 |
| 2025-10 | 245 / 245 | 162 / 162 | 2,915,680 / 2,915,680 |
| 2025-11 | 259 / 259 | 168 / 168 | 3,259,415 / 3,259,415 |
| 2025-12 | 254 / 254 | 172 / 172 | 3,147,305 / 3,147,305 |

## 2. New vs. Returning Fulfilled Order Value (Monthly)

New customers are those placing their first fulfilled order in that month; returning customers had an earlier fulfilled order.

| Month | New Orders | New Median (IQR) | Returning Orders | Returning Median (IQR) |
| --- | ---: | ---: | ---: | ---: |
| 2025-01 | 93 | 7,815.00 (15,840.00) | 0 | — |
| 2025-02 | 40 | 6,327.50 (12,573.75) | 88 | 6,662.50 (11,371.25) |
| 2025-03 | 35 | 7,840.00 (16,327.50) | 112 | 7,700.00 (13,542.50) |
| 2025-04 | 17 | 9,185.00 (20,730.00) | 140 | 9,462.50 (15,041.25) |
| 2025-05 | 21 | 6,000.00 (14,370.00) | 137 | 9,100.00 (12,840.00) |
| 2025-06 | 12 | 5,152.50 (5,660.00) | 157 | 7,400.00 (13,810.00) |
| 2025-07 | 23 | 10,690.00 (10,345.00) | 162 | 7,497.50 (13,427.50) |
| 2025-08 | 18 | 5,625.00 (11,365.00) | 185 | 8,160.00 (17,135.00) |
| 2025-09 | 14 | 11,867.50 (14,202.50) | 200 | 9,100.00 (15,177.50) |
| 2025-10 | 9 | 6,020.00 (9,650.00) | 203 | 7,270.00 (14,670.00) |
| 2025-11 | 7 | 9,540.00 (7,955.00) | 231 | 8,800.00 (15,310.00) |
| 2025-12 | 3 | 13,350.00 (5,370.00) | 227 | 8,815.00 (15,285.00) |

## 3. Whole-Year Median Difference (Returning minus New)

- **Observed difference in median order value:** `420.00` INR
- **95% customer-cluster bootstrap interval (2000 resamples of 233 customers, seed=42):** `[-1,290.00, 2,010.25]` INR
- **What this shows:** The 95% interval includes 0, so the data is consistent with little or no difference in typical order value between the two groups.
- **Scope note:** These figures describe observed patterns in past orders only; they do not establish that customer tenure or repeat status causes higher or lower order values.
