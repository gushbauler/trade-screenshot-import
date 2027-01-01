# trade-screenshot-import

A skill for [Odysseus](https://github.com/pewdiepie-archdaemon/odysseus) that turns screenshots of stock, ETF or crypto trades into a JSON file for a local stock tracker. It is built for small local models, such as Qwen3.5 9B.

The model only copies text from the picture. `scripts/trades.py` does the rest: US trade dates, tickers, fees, checking the sums, and working out which questions to ask you.

## Install on a Mac

This needs Odysseus running directly on macOS (`start-macos.sh` or the app), not in Docker, and a model that can read images.

1. In Odysseus, open **Skills** and import `https://github.com/gushbauler/trade-screenshot-import`.
2. Turn off **Auto-approve skills**. While it is on, Odysseus hides imported skills until they pass its own automatic check.
3. Open the skill and click **Publish**.

To update, delete the old skill first and then import it again. Otherwise Odysseus adds a second copy under another name.

## Use

Switch the chat to **Agent**, attach a screenshot and send:

    /trade-screenshot-import log these trades

Answer any questions, compare the table with your picture, then import the file it saves in your Downloads folder. The tracker reads Ghostfolio's export layout, plus an `importMode` setting that adds the trades instead of replacing existing ones.

## Use the script by itself

`trades.py` needs Python 3.9 or later and nothing else. Run it without arguments for help.

An earlier version written for Claude is in this repository's history.
