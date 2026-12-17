# Crypto Bot: iPhone Setup (runs free on GitHub)

The bot runs on GitHub's computers every 10 minutes, even when your phone is off. You get an iPhone notification every time it buys or sells. **It starts in PAPER mode with fake money.** It does not guarantee profit.

Do all of this in **Safari**. It takes about 20 minutes.

---

## Step 1: Get Alpaca practice keys
1. Go to **alpaca.markets** and sign up.
2. Switch to **Paper Trading** (top left).
3. On the right side, under API Keys, tap **Generate New Keys**.
4. Copy the **Key** and the **Secret** into the Notes app for now. The secret is shown only once.

## Step 2: Install the notification app
1. Install **ntfy** from the App Store (free).
2. Tap **+**, then make up a long, random topic name, for example `mybot-7x9k2q81z`. Anyone who knows the name can read it, so don't use a simple one.
3. Tap **Subscribe**.

## Step 3: Make a GitHub repository
1. Go to **github.com** and sign up.
2. Tap **+** (top right), then **New repository**.
3. Name it `crypto-bot`, choose **Public** (GitHub runs public ones for free), then tap **Create repository**.

## Step 4: Add the 3 files
On your repo page, tap **Add file**, then **Create new file**. Do this 3 times:

| File name (type exactly) | Paste the contents of |
|---|---|
| `trading_bot.py` | trading_bot.py |
| `requirements.txt` | requirements.txt |
| `.github/workflows/bot.yml` | bot.yml |

To get a file's contents: open the file in the Claude chat, tap the share button, then **Copy**. After pasting, tap **Commit changes**.

## Step 5: Add your secret keys
In your repo, tap **Settings**, then **Secrets and variables**, then **Actions**, then **New repository secret**. Add these 3:

| Name | Value |
|---|---|
| `ALPACA_API_KEY` | your Alpaca key |
| `ALPACA_API_SECRET` | your Alpaca secret |
| `NTFY_TOPIC` | your ntfy topic name |

Secrets are encrypted. Nobody can see them, even in a public repo.

## Step 6: Turn it on
1. Tap the **Actions** tab. If asked, tap **I understand… enable them**.
2. Tap **Crypto bot**, then **Run workflow**, to test it now.
3. Wait about a minute and tap the run. A green ✓ means it worked.

After that, it runs by itself every 10 minutes.

---

## Checking on it
- **Notifications:** You get "BOUGHT …" and "SOLD …" alerts in ntfy.
- **Fake-money balance:** Check the Alpaca app or website (Paper account).
- **Stopping it:** Go to Actions, then Crypto bot, tap **⋯**, then **Disable workflow**.

## Switching to real money (only after weeks of paper results)
1. In Alpaca, switch to your **Live** account, fund it, and generate live keys.
2. Replace the two Alpaca secrets with the live keys.
3. In Settings, go to Secrets and variables, then Actions, then the **Variables** tab, and add `LIVE_TRADING` = `yes`.

## Good to know
- GitHub sometimes starts runs late, so a check might happen every 10–20 minutes instead of exactly every 10.
- GitHub pauses scheduled runs if a public repo has no changes for 60 days. It emails you first. Tap the button in the email or re-enable it in Actions.
- The run logs are public, so the bot never prints your balance there. Your balance only appears in ntfy and Alpaca.

## Settings you can change
To change one, go to Settings, then Secrets and variables, then Actions, then the **Variables** tab, and add it:

| Name | Default | Meaning |
|---|---|---|
| SYMBOLS | ALL | `ALL` = every crypto, or a list like `BTC/USD,ETH/USD,SOL/USD` |
| MAX_POSITIONS | 1 | How many coins it can hold at once |
| TRADE_DOLLARS | 18 | Dollars per trade |
| STOP_LOSS_PCT | 3 | Sell if down this % |
| TAKE_PROFIT_PCT | 5 | Sell if up this % |
| MAX_DAILY_LOSS_PCT | 10 | No new buys if the account is down this % since yesterday |
