"""
Automatic 24/7 multi-coin crypto trading bot (Alpaca).

SAFE BY DEFAULT: runs on Alpaca PAPER trading (fake money) unless you
set LIVE_TRADING=yes. No bot can guarantee profit - test on paper first.

It watches every coin in its list (or every crypto Alpaca offers) and
buys whichever one shows a buy signal, up to MAX_POSITIONS at a time.

Strategy (simple trend-following, 15-minute candles), per coin:
  BUY  when fast EMA (9) crosses above slow EMA (21) AND price > EMA 50
  SELL when fast EMA crosses back below slow EMA,
       or price hits stop-loss (-3%) or take-profit (+5%)
Safety: stops trading for the day if the account drops MAX_DAILY_LOSS_PCT.

Usage:
  python trading_bot.py backtest   # test every coin on past ~90 days of prices
  python trading_bot.py run        # run the bot non-stop (computer/server)
  python trading_bot.py once       # check the market once (used by GitHub)
"""

import os
import sys
import time
import logging
from datetime import datetime, timedelta, timezone

import pandas as pd

# ---------------- Settings (change via environment variables) ----------------
API_KEY = os.getenv("ALPACA_API_KEY", "")
API_SECRET = os.getenv("ALPACA_API_SECRET", "")
LIVE = os.getenv("LIVE_TRADING", "no").lower() == "yes"

# "ALL" = every crypto Alpaca trades against USD, or a list like "BTC/USD,ETH/USD,SOL/USD"
SYMBOLS_SETTING = os.getenv("SYMBOLS", "ALL")
DEFAULT_COINS = [
    "BTC/USD", "ETH/USD", "SOL/USD", "DOGE/USD", "XRP/USD", "LTC/USD", "AVAX/USD",
    "LINK/USD", "DOT/USD", "BCH/USD", "UNI/USD", "AAVE/USD", "SHIB/USD", "PEPE/USD",
]
MAX_POSITIONS = int(os.getenv("MAX_POSITIONS", "1"))      # with $20, 1 is sensible
TRADE_DOLLARS = float(os.getenv("TRADE_DOLLARS", "18"))   # dollars per trade
FAST, SLOW, TREND = 9, 21, 50
STOP_LOSS_PCT = float(os.getenv("STOP_LOSS_PCT", "3")) / 100
TAKE_PROFIT_PCT = float(os.getenv("TAKE_PROFIT_PCT", "5")) / 100
MAX_DAILY_LOSS_PCT = float(os.getenv("MAX_DAILY_LOSS_PCT", "10")) / 100
FEE_PCT = 0.0025            # approx. Alpaca crypto taker fee per trade
CHECK_EVERY_SEC = 60

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    handlers=[logging.FileHandler("bot_log.txt"), logging.StreamHandler()],
)
log = logging.getLogger("bot")


def plain(sym: str) -> str:
    """BTC/USD -> BTCUSD (Alpaca position symbols have no slash)."""
    return sym.replace("/", "")


# ---------------- Strategy (shared by backtest and live) ----------------
def add_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ema_fast"] = df["close"].ewm(span=FAST, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=SLOW, adjust=False).mean()
    df["ema_trend"] = df["close"].ewm(span=TREND, adjust=False).mean()
    above = df["ema_fast"] > df["ema_slow"]
    df["cross_up"] = above & ~above.shift(1, fill_value=False)
    df["cross_down"] = ~above & above.shift(1, fill_value=False)
    df["buy_signal"] = df["cross_up"] & (df["close"] > df["ema_trend"])
    return df


def should_exit(price: float, entry: float, cross_down: bool) -> str | None:
    if price <= entry * (1 - STOP_LOSS_PCT):
        return "stop-loss"
    if price >= entry * (1 + TAKE_PROFIT_PCT):
        return "take-profit"
    if cross_down:
        return "trend reversed"
    return None


# ---------------- Coins & data ----------------
def get_symbols() -> list[str]:
    if SYMBOLS_SETTING.upper() != "ALL":
        return [s.strip().upper() for s in SYMBOLS_SETTING.split(",") if s.strip()]
    if API_KEY and API_SECRET:
        try:
            from alpaca.trading.client import TradingClient
            from alpaca.trading.requests import GetAssetsRequest
            from alpaca.trading.enums import AssetClass
            tc = TradingClient(API_KEY, API_SECRET, paper=not LIVE)
            assets = tc.get_all_assets(GetAssetsRequest(asset_class=AssetClass.CRYPTO))
            syms = [a.symbol for a in assets if a.tradable and a.symbol.endswith("/USD")]
            if syms:
                return sorted(syms)
        except Exception as e:
            log.info(f"Couldn't fetch coin list ({e}); using default list.")
    return DEFAULT_COINS


def get_bars(symbols: list[str], days: int) -> dict[str, pd.DataFrame]:
    from alpaca.data.historical import CryptoHistoricalDataClient
    from alpaca.data.requests import CryptoBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

    client = CryptoHistoricalDataClient()
    req = CryptoBarsRequest(
        symbol_or_symbols=symbols,
        timeframe=TimeFrame(15, TimeFrameUnit.Minute),
        start=datetime.now(timezone.utc) - timedelta(days=days),
    )
    df = client.get_crypto_bars(req).df
    out = {}
    for sym in symbols:
        try:
            d = df.xs(sym, level=0)[["open", "high", "low", "close", "volume"]]
            if len(d) > TREND + 2:
                out[sym] = d
        except KeyError:
            pass
    return out


# ---------------- Backtest ----------------
def backtest_one(df: pd.DataFrame, start_cash: float = 20.0) -> dict:
    df = add_signals(df)
    cash, qty, entry = start_cash, 0.0, 0.0
    trades = []
    for ts, row in df.iloc[TREND:].iterrows():
        price = row["close"]
        if qty == 0 and row["buy_signal"]:
            spend = min(TRADE_DOLLARS, cash)
            qty = spend * (1 - FEE_PCT) / price
            cash -= spend
            entry = price
        elif qty > 0:
            reason = should_exit(price, entry, row["cross_down"])
            if reason:
                trades.append((price / entry - 1) * 100)
                cash += qty * price * (1 - FEE_PCT)
                qty = 0.0
    final = cash + qty * df["close"].iloc[-1]
    hold = start_cash * df["close"].iloc[-1] / df["close"].iloc[TREND]
    return {
        "bot_end": round(float(final), 2),
        "hold_end": round(float(hold), 2),
        "trades": len(trades),
        "win_rate_%": round(100 * sum(t > 0 for t in trades) / len(trades), 1) if trades else 0,
    }


def backtest(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = {sym: backtest_one(df) for sym, df in data.items()}
    table = pd.DataFrame(rows).T.sort_values("bot_end", ascending=False)
    table.index.name = "coin ($20 start)"
    return table


# ---------------- Phone notifications (free ntfy app) ----------------
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")


def notify(msg: str):
    """Push a notification to the ntfy app on your phone (if NTFY_TOPIC is set)."""
    if not NTFY_TOPIC:
        return
    try:
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}", data=msg.encode(),
            headers={"Title": "Crypto bot"}), timeout=10)
    except Exception as e:
        log.info(f"Notification failed: {e}")


# ---------------- One check of the market (used by both modes) ----------------
def step(tc, symbols: list[str]):
    from alpaca.trading.requests import MarketOrderRequest, GetOrdersRequest
    from alpaca.trading.enums import OrderSide, TimeInForce, QueryOrderStatus

    account = tc.get_account()
    equity = float(account.equity)
    yesterday_equity = float(account.last_equity or equity)
    if equity <= yesterday_equity * (1 - MAX_DAILY_LOSS_PCT):
        log.info("Daily loss limit hit - no new trades today.")
        return

    data = {s: add_signals(d) for s, d in get_bars(symbols, days=3).items()}
    positions = {plain(p.symbol): p for p in tc.get_all_positions()}

    # 1) Check exits on coins we hold
    for sym, df in data.items():
        pos = positions.get(plain(sym))
        if not pos:
            continue
        price = float(df["close"].iloc[-1])
        entry = float(pos.avg_entry_price)
        reason = should_exit(price, entry, bool(df["cross_down"].iloc[-2]))
        if reason:
            tc.close_position(plain(sym))
            positions.pop(plain(sym))
            pct = (price / entry - 1) * 100
            log.info(f"SELL {sym} ({reason}) {pct:+.2f}%")
            notify(f"SOLD {sym} ({reason}): {pct:+.2f}%  | account ${float(tc.get_account().equity):.2f}")

    # 2) Look for new buys, strongest uptrend first
    slots = MAX_POSITIONS - len(positions)
    if slots > 0:
        candidates = []
        for sym, df in data.items():
            bar = df.iloc[-2]                              # last completed candle
            if bar["buy_signal"] and plain(sym) not in positions:
                strength = bar["ema_fast"] / bar["ema_slow"] - 1
                candidates.append((strength, sym, df.index[-2]))
        for _, sym, bar_time in sorted(candidates, reverse=True):
            if slots <= 0:
                break
            # skip if we already traded this coin since that signal appeared
            try:
                recent = tc.get_orders(GetOrdersRequest(
                    status=QueryOrderStatus.ALL, after=bar_time, symbols=[sym]))
                if recent:
                    continue
            except Exception:
                pass
            if float(account.cash) < TRADE_DOLLARS:
                log.info("Not enough cash for another trade.")
                break
            tc.submit_order(MarketOrderRequest(
                symbol=sym, notional=TRADE_DOLLARS,
                side=OrderSide.BUY, time_in_force=TimeInForce.GTC))
            slots -= 1
            price = data[sym]["close"].iloc[-1]
            log.info(f"BUY {sym}")
            notify(f"BOUGHT {sym} ${TRADE_DOLLARS:.2f} at ~{price:.6g}")
            account = tc.get_account()

    # balance is NOT printed here, because cloud logs may be public
    log.info(f"Checked {len(data)} coins | holding: {', '.join(positions) or 'none'}")


def connect():
    if not API_KEY or not API_SECRET:
        sys.exit("Set ALPACA_API_KEY and ALPACA_API_SECRET first (see README).")
    from alpaca.trading.client import TradingClient
    return TradingClient(API_KEY, API_SECRET, paper=not LIVE)


def run():
    """Run forever on a computer/server."""
    tc = connect()
    symbols = get_symbols()
    log.info(f"Bot started | {'LIVE MONEY' if LIVE else 'PAPER (fake money)'} | "
             f"watching {len(symbols)} coins")
    while True:
        try:
            step(tc, symbols)
        except Exception as e:
            log.info(f"Error (will retry): {e}")
        time.sleep(CHECK_EVERY_SEC)


def once():
    """Check the market one time (used by GitHub every few minutes)."""
    tc = connect()
    log.info(f"Mode: {'LIVE MONEY' if LIVE else 'PAPER (fake money)'}")
    step(tc, get_symbols())


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "backtest"
    if cmd == "backtest":
        pd.set_option("display.width", 120)
        print(backtest(get_bars(get_symbols(), days=90)))
    elif cmd == "run":
        run()
    elif cmd == "once":
        once()
    elif cmd == "test-notify":
        notify("Your crypto bot can reach your phone!")
    else:
        print(__doc__)
