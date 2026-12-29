# Parking fees

A small module that works out what parking costs. It needs Python and no
package.

| Function | What it does |
|---|---|
| `minutes(text)` | reads a time such as `1:30` and returns the minutes |
| `fee(minutes)` | returns the fee in cents |
| `receipt(minutes)` | returns the line for the receipt, such as `1:30 h, 3.00 EUR` |

The first 30 minutes are free. After that every hour that has begun costs
1.50 EUR, counted from the start. A day costs at most 12.00 EUR.

Run the tests:

```
python -m unittest
```
