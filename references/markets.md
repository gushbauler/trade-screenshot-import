# Tickers by market

Yahoo format is the exchange's code plus a suffix. US stocks have no suffix.

| Market | Suffix | Example | Notes |
|---|---|---|---|
| US | none | `HYMC` | Share classes use a dash: `BRK-B` |
| Hong Kong | `.HK` | `9988.HK` | At least four digits: 700 or 00700 is `0700.HK`. Drop extra leading zeros from five-digit codes |
| Tokyo | `.T` | `7203.T` | |
| Taiwan (TWSE) | `.TW` | `2330.TW` | Keep leading zeros, such as `0050.TW` |
| Taiwan (TPEx, OTC) | `.TWO` | `6488.TWO` | |
| Korea (KOSPI) | `.KS` | `005930.KS` | Six digits |
| Korea (KOSDAQ) | `.KQ` | `035900.KQ` | |
| Singapore | `.SI` | `D05.SI` | |
| Shanghai / Shenzhen | `.SS` / `.SZ` | `600519.SS`, `000001.SZ` | |
| Toronto / TSX Venture | `.TO` / `.V` | `SHOP.TO` | |
| London | `.L` | `VOD.L` | Usually priced in pence: currency `GBp` |
| Germany (Xetra) | `.DE` | `SAP.DE` | |
| Paris, Amsterdam, Brussels | `.PA`, `.AS`, `.BR` | `MC.PA` | |
| Milan, Madrid | `.MI`, `.MC` | `ENI.MI` | |
| Switzerland | `.SW` | `NESN.SW` | |
| Australia | `.AX` | `BHP.AX` | |
| Crypto | `-USD` | `BTC-USD` | Coin code, then the currency it was priced in |

The same company can trade in several places: Alibaba is `BABA` in New York and `9988.HK` in Hong Kong. Use the currency and market shown in the picture to tell which one it was. If they don't settle it, ask.

Use the ticker the broker shows, even if the company has since been renamed, and mention it if you know of a change.
