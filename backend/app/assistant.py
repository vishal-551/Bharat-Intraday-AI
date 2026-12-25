"""Deterministic voice-command router; not an LLM or trading oracle."""
import re
from .strategy import build_signal
from .market import demo_candles

SYMBOLS = ["NIFTY 50", "BANKNIFTY", "RELIANCE", "HDFCBANK", "ICICIBANK"]

def handle_command(text: str) -> dict:
    q = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not q:
        return {"intent":"unknown","reply":"Command sunai nahi diya. Dobara boliye.","actions":[]}
    if any(x in q for x in ("help","commands","kya bol","madad")):
        return {"intent":"help","reply":"Aap bol sakte hain: market overview, analyse Nifty, analyse Bank Nifty, show my risk, paper mode, ya refresh market.","actions":[]}
    if any(x in q for x in ("market","overview","refresh")):
        return {"intent":"market_overview","reply":"Market overview khol raha hoon. Dhyan rahe, abhi feed live nahi hai.","actions":[{"type":"navigate","tab":"Overview"}]}
    if any(x in q for x in ("risk","capital","position size","stop loss")):
        return {"intent":"risk","reply":"Risk Manager khol raha hoon. Har trade mein pehle stop loss aur maximum rupee risk tay karein.","actions":[{"type":"navigate","tab":"Risk Manager"}]}
    if any(x in q for x in ("paper","simulation","journal","trade history")):
        return {"intent":"paper_trading","reply":"Paper Trading screen khol raha hoon. Is mode mein real order place nahi hota.","actions":[{"type":"navigate","tab":"Paper Trading"}]}
    if any(x in q for x in ("research","news","psychology","sentiment")):
        return {"intent":"research","reply":"Research centre khol raha hoon. News aur sentiment ko source aur timestamp ke saath verify karna zaroori hai.","actions":[{"type":"navigate","tab":"Research"}]}
    symbol = next((s for s in SYMBOLS if s.lower() in q or (s == "NIFTY 50" and "nifty" in q)), None)
    if symbol and any(x in q for x in ("analyse","analyze","signal","check","kya haal","dekho")):
        signal = build_signal(symbol, demo_candles(symbol))
        return {"intent":"analyse_symbol","symbol":symbol,"signal":signal,"reply":f"{symbol} ka demo technical analysis tayyar hai. Signal {signal.get('signal','HOLD')} hai. Ye live market data nahi hai; isse trade decision na lein.","actions":[{"type":"navigate","tab":"AI Signals"}]}
    return {"intent":"unknown","reply":"Ye command abhi supported nahi hai. Help bolkar available voice commands suniye.","actions":[]}
