# trade-screenshot-import

A Claude skill that reads screenshots of stock, ETF or crypto trades and turns them into a JSON file for import into a local stock tracker. The file uses Ghostfolio's export layout, plus an `importMode` setting that tells the tracker to add the trades instead of replacing existing ones.

- `SKILL.md`: the instructions Claude follows
- `references/`: ticker formats by market, and the import file format
- `scripts/build_import.py`: checks the trades and writes the file (Python 3, no dependencies)

To use it, put these files in a folder named `trade-screenshot-import`, zip the folder and upload it where you manage your Claude skills. Then send Claude a screenshot and ask it to log the trades.

Claude reads the pictures, so crop out account numbers and balances first.
