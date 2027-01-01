# Import file format

The tracker reads Ghostfolio's layout. `meta.importMode` makes it add these trades instead of replacing the last import, so always include it.

```json
{
  "meta": {"importMode": "add"},
  "activities": [
    {
      "date": "2026-03-04",
      "type": "BUY",
      "symbol": "SLDP",
      "quantity": 100,
      "unitPrice": 1.64,
      "fee": 1.5,
      "currency": "USD"
    }
  ]
}
```

- `symbol` and `unitPrice` are Ghostfolio's names for the ticker and the price per share.
- `date` is a plain date. The tracker reads it as that day wherever the user is, while adding a time could move it to another day.
- Numbers are plain numbers: no currency signs, commas or quotes.
- `quantity` is positive for sales too. `fee` is for the whole trade, and is 0 only when the user or the picture says there was none.

Checks: quantity × price should match the gross amount, and the net amount should be gross + fee for a buy or gross − fee for a sell.
