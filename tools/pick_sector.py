"""Pick today's sector for Geoff (feed) or George (reel).
Never the same as your own last post; if possible also different from the other
producer's post from today or yesterday (Sydney), so the account doesn't double up.
Usage: python3 tools/pick_sector.py feed|reel"""
import json, random, sys, datetime, zoneinfo
me = sys.argv[1]
today = datetime.datetime.now(zoneinfo.ZoneInfo("Australia/Sydney")).date()
recent = {str(today), str(today - datetime.timedelta(days=1))}
feed = json.load(open("state/rotation.json"))["history"]
reel = json.load(open("reels/state/reels.json"))["history"]
own, other = (feed, reel) if me == "feed" else (reel, feed)
key_own, key_other = ("audience", "sector") if me == "feed" else ("sector", "audience")
last = own[-1].get(key_own) if own else None
others = {h.get(key_other) for h in other if str(h.get("date", ""))[:10] in recent}
all_s = ["accounting", "real estate", "legal"]
pool = [s for s in all_s if s != last]
pref = [s for s in pool if s not in others] or pool
print(random.choice(pref))
